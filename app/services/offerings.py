"""Public offerings (IPO/FPO/Right/Auction/Debenture/PreferenceShare/MutualFund)."""
from __future__ import annotations

import math
from datetime import datetime, date
from typing import Any
from . import data as upstream
from .common import as_int, date_str, first_not_none, num, pct_change, round_or_none, safe_div, validate_symbol, today_date

# IPO-related status phases for derived display (upstream status is authoritative)
_OPEN_STATUSES = {"open", "active", "live"}
_COMING_STATUSES = {"comingsoon", "coming-soon", "proposed", "upcoming", "future"}


def _normalize_offering(row: dict) -> dict:
    c = dict(row or {})
    today = today_date().strftime("%Y-%m-%d")
    opening = date_str(c.get("openingDate"))
    closing = date_str(c.get("closingDate"))
    extended = date_str(c.get("extendedClosingDate"))
    result = date_str(c.get("resultPublishedDate"))
    listed = date_str(c.get("listingDate"))
    book = date_str(c.get("bookClosureDate"))
    status = str(c.get("status") or "").strip()
    effective_closing = extended or closing
    derived_phase = None
    if opening and effective_closing and opening <= today <= effective_closing:
        derived_phase = "open"
    elif opening and opening > today:
        derived_phase = "upcoming"
    elif effective_closing and effective_closing < today:
        derived_phase = "closed"
    return {
        "id": as_int(c.get("id")),
        "slug": c.get("slug"),
        "symbol": str(c.get("symbol") or "").upper() or None,
        "name": c.get("name"),
        "securityId": as_int(c.get("securityId")),
        "sector": c.get("sector"),
        "iconUrl": c.get("iconUrl"),
        "type": c.get("type"),
        "typeLabel": c.get("type"),
        "units": as_int(c.get("units")),
        "price": round_or_none(c.get("price"), 4),
        "priceUpto": round_or_none(c.get("priceUpto"), 4),
        "cutOffPrice": round_or_none(c.get("cutOffPrice"), 4),
        "totalAmount": round_or_none(c.get("totalAmount"), 2),
        "openingDate": opening,
        "closingDate": closing,
        "extendedClosingDate": extended,
        "resultPublishedDate": result,
        "listingDate": listed,
        "bookClosureDate": book,
        "issueManager": c.get("issueManager"),
        "remarks": c.get("remarks"),
        "rightShareRatio": c.get("rightShareRatio"),
        "prospectus": c.get("prospectus"),
        "newsUrl": c.get("newsUrl"),
        "ratingData": c.get("ratingData"),
        "for": c.get("for"),
        "targetGroup": c.get("for"),
        "isActive": bool(c.get("isActive")),
        "isSebonApproved": bool(c.get("isSebonApproved")) if c.get("isSebonApproved") is not None else None,
        "status": status or None,
        "derivedPhase": derived_phase,
        "faceValue": None,
        "applicationMinimum": None,
        "applicationMaximum": None,
        "ratingAgency": None,
        "issuingCompany": c.get("name"),
        "issuingCompanySymbol": str(c.get("symbol") or "").upper() or None,
        "prospectusUrl": c.get("prospectus"),
        "note": "Application minimum/maximum, face value and rating agency are not published by the public upstream feed.",
        "availability": {
            "faceValue": {"available": False, "note": "Not published per-offering."},
            "applicationMinimum": {"available": False, "note": "Not published by the public upstream feed."},
            "applicationMaximum": {"available": False, "note": "Not published by the public upstream feed."},
            "ratingAgency": {"available": False, "note": "Public upstream feed exposes structured rating data only via ratingData; no agency field."},
        },
    }


async def all_offerings() -> list[dict]:
    from ..cache import get_cache

    async def build():
        rows: list[dict] = []
        page = 1
        while page <= 12:
            data = await upstream.public_offerings({"Page": page, "Size": 500})
            content = data.get("content") or []
            rows.extend(content)
            if not data.get("hasNext") or len(content) < 500:
                break
            page += 1
        return rows

    rows = await get_cache().get("all-offerings", build, 300)
    out = []
    for r in rows:
        if isinstance(r, dict) and r.get("id") is not None:
            out.append(_normalize_offering(r))
    out.sort(key=lambda r: str(r.get("openingDate") or ""), reverse=True)
    return out


def _filter_offerings(rows, *, symbol=None, type=None, status=None, phase=None, search=None, open_now=None, upcoming=None, for_group=None):
    out = []
    for r in rows:
        if type and str(r.get("type") or "").lower() != str(type).lower():
            continue
        if for_group and str(r.get("for") or "").lower() != str(for_group).lower():
            continue
        if symbol and str(r.get("symbol") or "").upper() != symbol.upper():
            continue
        if status and str(r.get("status") or "").lower() != str(status).lower():
            continue
        if phase and str(r.get("derivedPhase") or "").lower() != str(phase).lower():
            continue
        if open_now is not None:
            today = today_date().strftime("%Y-%m-%d")
            opening = str(r.get("openingDate") or "")
            closing = str(r.get("extendedClosingDate") or r.get("closingDate") or "")
            effective = "open" if (opening and closing and opening <= today and today <= closing) else None
            if effective != ("open" if open_now else "closed"):
                continue
        if upcoming is not None:
            today = today_date().strftime("%Y-%m-%d")
            opening = str(r.get("openingDate") or "")
            if upcoming and not (opening and opening > today):
                continue
            if not upcoming and not (opening and opening <= today):
                continue
        if search:
            q = search.strip().lower()
            if q not in str(r.get("name") or "").lower() and q not in str(r.get("symbol") or "").lower() and q not in str(r.get("remarks") or "").lower() and q not in str(r.get("rightShareRatio") or "").lower():
                continue
        out.append(r)
    return out


def _paged(rows: list[dict], page: int, size: int) -> dict:
    total = len(rows)
    total_pages = math.ceil(total / size) if size else 0
    start = (page - 1) * size
    page_rows = rows[start:start + size]
    return {
        "pageIndex": page, "pageSize": size, "totalItems": total, "totalPages": total_pages,
        "hasPrevious": page > 1, "hasNext": page < total_pages, "count": len(page_rows),
        "offerings": page_rows,
    }


async def list_offerings(type=None, symbol=None, search=None, status=None, phase=None, for_group=None, page=1, size=50, upcoming=None, open_now=None) -> dict:
    rows = await all_offerings()
    rows = _filter_offerings(rows, symbol=symbol, type=type, status=status, phase=phase, search=search, open_now=open_now, upcoming=upcoming, for_group=for_group)
    return _paged(rows, page, size)


async def offering_detail(identifier: str) -> dict:
    rows = await all_offerings()
    s = str(identifier or "").strip()
    target_id = None
    try:
        target_id = int(s)
    except Exception:
        target_id = None
    for r in rows:
        if str(r.get("slug") or "").lower() == s.lower():
            return {"offering": r, "note": "Matched by slug."}
        if target_id is not None and r.get("id") == target_id:
            return {"offering": r, "note": "Matched by id."}
        if str(r.get("symbol") or "").upper() == s.upper() and str(target_id or "") == "":
            return {"offering": r, "note": "Matched by symbol."}
    from ..errors import ApiError
    raise ApiError(404, "NOT_FOUND", f"Offering '{identifier}' not found")


async def ipo_results(page: int = 1, size: int = 20) -> dict:
    rows = await all_offerings()
    rows = [r for r in rows if r.get("type") == "Ipo" and r.get("resultPublishedDate")]
    return _paged(rows, page, size)


async def mutual_fund_issues(page: int = 1, size: int = 20) -> dict:
    return await list_offerings(type="MutualFund", page=page, size=size)
