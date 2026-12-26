"""Dividends and corporate actions for the V2 root API."""
from __future__ import annotations

import math
from datetime import datetime, date
from typing import Any
from . import data as upstream
from .common import as_int, date_str, first_not_none, num, pct_change, round_or_none, safe_div, validate_symbol, today_date


def _stage(row: dict) -> dict:
    c = dict(row or {})
    status = str(c.get("status") or "").strip()
    agm = date_str(c.get("agmDate"))
    approved = date_str(c.get("approvedDate"))
    book = date_str(c.get("bookClosureDate"))
    listed = date_str(c.get("listingDate"))
    announce = date_str(c.get("announcementDate"))
    today = today_date().strftime("%Y-%m-%d")
    stages = {
        "proposed": bool(announce) and not approved and not agm and not book and not listed,
        "boardApproved": bool(approved) and not agm,
        "agmApproved": bool(agm) or bool(approved),
        "distributed": bool(listed),
        "bookClosureOpen": bool(book) and book >= today and status.upper() == "OPEN",
        "bookClosureClosed": bool(book) and book < today,
        "paymentStatus": None,
    }
    if listed:
        stage = "distributed_or_listed"
    elif book and book >= today:
        stage = "book_closure_open"
    elif book:
        stage = "book_closure_closed"
    elif agm or approved:
        stage = "agm_approved" if (agm or status.upper() != "NOTANNOUNCED") else "approved"
    elif status.upper() == "NOTANNOUNCED":
        stage = "proposed"
    else:
        stage = "announced"
    return {
        "stage": stage,
        "stages": stages,
        "note": "Upstream publishes announcement/approved/AGM/book-closure/listing dates but no single 'paymentStatus' field. 'distributed_or_listed' is inferred from a published listingDate; payment status is not published.",
    }


def _normalize_dividend(row: dict) -> dict:
    c = dict(row or {})
    stage = _stage(c)
    return {
        "id": as_int(c.get("id")),
        "symbol": str(c.get("symbol") or "").upper() or None,
        "name": c.get("name"),
        "iconUrl": c.get("iconUrl"),
        "fiscalYear": c.get("fiscalYear"),
        "bonusPercent": round_or_none(c.get("bonus"), 4),
        "cashPercent": round_or_none(c.get("cash"), 4),
        "totalPercent": round_or_none(c.get("total"), 4),
        "announcementDate": date_str(c.get("announcementDate")),
        "approvedDate": date_str(c.get("approvedDate")),
        "agmDate": date_str(c.get("agmDate")),
        "bookClosureDate": date_str(c.get("bookClosureDate")),
        "listingDate": date_str(c.get("listingDate")),
        "paymentStatus": None,
        "status": c.get("status"),
        "stage": stage["stage"],
        "stages": stage["stages"],
        "stageNote": stage["note"],
        "cashDividend": round_or_none(c.get("cash"), 4),
        "bonusShares": round_or_none(c.get("bonus"), 4),
        "totalDividendPercent": round_or_none(c.get("total"), 4),
    }


async def all_dividends() -> list[dict]:
    from ..cache import get_cache

    async def build():
        rows: list[dict] = []
        page = 1
        while page <= 12:
            data = await upstream.dividends({"Page": page, "Size": 500})
            content = data.get("content") or []
            rows.extend(content)
            if not data.get("hasNext") or len(content) < 500:
                break
            page += 1
        return rows

    rows = await get_cache().get("all-dividends", build, 300)
    out = []
    for r in rows:
        if isinstance(r, dict) and r.get("symbol"):
            out.append(_normalize_dividend(r))
    out.sort(key=lambda r: str(r.get("announcementDate") or ""), reverse=True)
    return out


def _filter_dividend(row: dict, *, symbol=None, fiscal_year=None, status=None, stage=None, from_date=None, to_date=None, only_bonus=False, only_cash=False) -> bool:
    if symbol and str(row.get("symbol") or "").upper() != symbol.upper():
        return False
    if fiscal_year and str(row.get("fiscalYear") or "") != str(fiscal_year):
        return False
    if status and str(row.get("status") or "").lower() != str(status).lower():
        return False
    if stage and str(row.get("stage") or "").lower() != str(stage).lower():
        return False
    if from_date and str(row.get("announcementDate") or "") < from_date:
        return False
    if to_date and str(row.get("announcementDate") or "") > to_date:
        return False
    if only_bonus and not (row.get("bonusPercent") and row.get("bonusPercent") > 0):
        return False
    if only_cash and not (row.get("cashPercent") and row.get("cashPercent") > 0):
        return False
    return True


def _paged(rows: list[dict], page: int, size: int) -> dict:
    total = len(rows)
    total_pages = math.ceil(total / size) if size else 0
    start = (page - 1) * size
    page_rows = rows[start:start + size]
    return {
        "pageIndex": page,
        "pageSize": size,
        "totalItems": total,
        "totalPages": total_pages,
        "hasPrevious": page > 1,
        "hasNext": page < total_pages,
        "count": len(page_rows),
        "dividends": page_rows,
    }


async def list_dividends(symbol=None, fiscal_year=None, status=None, stage=None, from_date=None, to_date=None, search=None, page=1, size=50) -> dict:
    rows = await all_dividends()
    if search:
        q = search.strip().lower()
        rows = [r for r in rows if q in str(r.get("symbol") or "").lower() or q in str(r.get("name") or "").lower() or q in str(r.get("fiscalYear") or "").lower()]
    rows = [r for r in rows if _filter_dividend(r, symbol=symbol, fiscal_year=fiscal_year, status=status, stage=stage, from_date=from_date, to_date=to_date)]
    return _paged(rows, page, size)


async def upcoming_dividends(days: int = 90, limit: int = 50) -> dict:
    from datetime import date, timedelta
    rows = await all_dividends()
    today = today_date()
    future = today + timedelta(days=days)
    events = []
    for r in rows:
        if r.get("stages", {}).get("bookClosureOpen"):
            d = str(r.get("bookClosureDate") or "")
            if d and d <= future.strftime("%Y-%m-%d"):
                events.append({"type": "book_closure", "date": d, "row": r})
        if r.get("agmDate") and r.get("agmDate") >= today.strftime("%Y-%m-%d") and r.get("agmDate") <= future.strftime("%Y-%m-%d"):
            events.append({"type": "agm", "date": r.get("agmDate"), "row": r})
    events.sort(key=lambda e: str(e.get("date") or ""))
    events = events[:limit]
    return {
        "asOf": today.strftime("%Y-%m-%d"),
        "days": days,
        "count": len(events),
        "events": [{"type": e["type"], "date": e["date"], "symbol": e["row"].get("symbol"), "name": e["row"].get("name"), "cashPercent": e["row"].get("cashPercent"), "bonusPercent": e["row"].get("bonusPercent"), "totalPercent": e["row"].get("totalPercent"), "status": e["row"].get("status"), "stage": e["row"].get("stage")} for e in events],
    }


async def historical_dividends(symbol=None, fiscal_year=None, page=1, size=50) -> dict:
    rows = await all_dividends()
    rows = [r for r in rows if str(r.get("bookClosureDate") or "") < today_date().strftime("%Y-%m-%d") or r.get("listingDate")]
    rows = [r for r in rows if _filter_dividend(r, symbol=symbol, fiscal_year=fiscal_year)]
    return _paged(rows, page, size)


async def company_dividends(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    rows = await all_dividends()
    rows = [r for r in rows if str(r.get("symbol") or "").upper() == sym]
    return {
        "symbol": sym,
        "count": len(rows),
        "lastDividend": rows[0] if rows else None,
        "totalCashPercent": round_or_none(sum(num(r.get("cashPercent")) or 0.0 for r in rows), 4),
        "totalBonusPercent": round_or_none(sum(num(r.get("bonusPercent")) or 0.0 for r in rows), 4),
        "dividends": rows,
    }


async def corporate_actions_record(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    div = await company_dividends(sym)
    offerings = await _offerings_for_symbol(sym)
    rows = []
    for r in div.get("dividends") or []:
        if r.get("bonusPercent") and r.get("bonusPercent") > 0:
            rows.append({"type": "bonus", **r, "actionDate": r.get("bookClosureDate") or r.get("announcementDate"), "status": r.get("stage")})
        if r.get("cashPercent") and r.get("cashPercent") > 0:
            rows.append({"type": "cash", **r, "actionDate": r.get("bookClosureDate") or r.get("announcementDate"), "status": r.get("stage")})
        if r.get("bookClosureDate"):
            rows.append({"type": "book_closure", **r, "actionDate": r.get("bookClosureDate"), "status": r.get("stage")})
    for o in offerings:
        if o.get("type") == "Right":
            rows.append({
                "type": "right",
                "id": o.get("id"),
                "symbol": sym,
                "name": o.get("name"),
                "actionDate": o.get("closingDate") or o.get("openingDate"),
                "status": o.get("status"),
                "rightShareRatio": o.get("rightShareRatio"),
                "price": o.get("price"),
                "totalAmount": o.get("totalAmount"),
                "units": o.get("units"),
                "issuingCompany": o.get("name"),
            })
    return {
        "symbol": sym,
        "name": offerings[0].get("issuingCompanyName") if offerings else None,
        "count": len(rows),
        "actions": sorted(rows, key=lambda r: str(r.get("actionDate") or ""), reverse=True),
    }


async def corporate_actions_list(type: str | None = None, symbol: str | None = None, page: int = 1, size: int = 50) -> dict:
    actions: list[dict] = []
    rows = await all_dividends()
    for r in rows:
        if symbol and r.get("symbol") != symbol.upper():
            continue
        if r.get("bonusPercent") and r.get("bonusPercent") > 0:
            actions.append({"actionType": "bonus", **r, "actionDate": r.get("bookClosureDate") or r.get("announcementDate")})
        if r.get("cashPercent") and r.get("cashPercent") > 0:
            actions.append({"actionType": "cash", **r, "actionDate": r.get("bookClosureDate") or r.get("announcementDate")})
        if r.get("bookClosureDate"):
            actions.append({"actionType": "book_closure", **r, "actionDate": r.get("bookClosureDate")})
    offerings = await _all_offerings_for_symbols(symbol)
    for o in offerings:
        if o.get("type") == "Right" and (not type or type in ("right", "rights")):
            actions.append({
                "actionType": "right",
                "id": o.get("id"),
                "symbol": o.get("symbol"),
                "name": o.get("name"),
                "actionDate": o.get("closingDate") or o.get("openingDate"),
                "status": o.get("status"),
                "rightShareRatio": o.get("rightShareRatio"),
                "price": o.get("price"),
                "totalAmount": o.get("totalAmount"),
                "units": o.get("units"),
                "issuingCompany": o.get("name"),
            })
    if type:
        t = type.lower()
        if t in ("bonus",):
            actions = [a for a in actions if a["actionType"] == "bonus"]
        elif t in ("cash",):
            actions = [a for a in actions if a["actionType"] == "cash"]
        elif t in ("right", "rights"):
            actions = [a for a in actions if a["actionType"] == "right"]
        elif t in ("book", "book_closure", "book-closure", "book_closures", "book-closures"):
            actions = [a for a in actions if a["actionType"] == "book_closure"]
        else:
            actions = [a for a in actions if a["actionType"] == t]
    actions.sort(key=lambda a: str(a.get("actionDate") or ""), reverse=True)
    total = len(actions)
    start = (page - 1) * size
    page_rows = actions[start:start + size]
    return {
        "count": len(page_rows), "totalItems": total, "pageIndex": page, "pageSize": size,
        "totalPages": math.ceil(total / size) if size else 0,
        "hasPrevious": page > 1, "hasNext": start + size < total,
        "actions": page_rows,
    }


async def _all_offerings_for_symbols(symbol: str | None = None) -> list[dict]:
    from .offerings import all_offerings
    rows = await all_offerings()
    if symbol:
        rows = [r for r in rows if str(r.get("symbol") or "").upper() == symbol.upper()]
    return rows


async def _offerings_for_symbol(sym: str) -> list[dict]:
    return await _all_offerings_for_symbols(sym)


async def mergers_and_splits(keyword_type: str, page: int = 1, size: int = 20) -> dict:
    from .announcements import category_announcements
    keywords = {
        "mergers": ["merger", "mergers", "acquisition", "amalgamation", "takeover"],
        "splits": ["split", "stock split", "share split", "subdivision", "reverse split"],
    }[keyword_type]
    data = await category_announcements(keywords, page=page, size=size)
    data["announcements"] = [a for a in data.get("announcements") or [] if a.get("type") in ("Announcement", "AnnouncementAndEvent", "Event", "NewsAndAlert")]
    data["totalItems"] = data.get("totalItems") or 0
    data["count"] = len(data.get("announcements") or [])
    data["note"] = "Mergers/splits are derived from public announcement titles/summaries. Upstream publishes no structured merger/split event type; absence is not proof that none occurred."
    return data
