"""Mutual funds listed on NEPSE."""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any
from . import data as upstream
from .common import as_int, date_str, first_not_none, num, pct_change, round_or_none, safe_div, validate_symbol, today_date
from .securities import compute_performance_from_rows
from . import securities as sec

_MF_TYPES = {"Mutual Fund", "Open Ended Mutual Fund (SIP)"}


def scheme_type(row: dict) -> str:
    inst = str(row.get("instrumentType") or "").strip()
    if inst == "Open Ended Mutual Fund (SIP)":
        return "open-ended"
    if inst == "Mutual Fund":
        return "closed-ended"
    return "unknown"


async def all_mutual_funds() -> list[dict]:
    rows = await sec.all_securities()
    out = []
    for r in rows:
        if str(r.get("instrumentType") or "") not in _MF_TYPES:
            continue
        ltp = num(r.get("ltp"))
        market_cap = num(r.get("marketCap"))
        float_cap = num(r.get("floatCap"))
        fy = r.get("fiscalYear")
        out.append({
            "symbol": str(r.get("symbol") or "").upper() or None,
            "name": r.get("name"),
            "nepseSecurityId": as_int(first_not_none(r.get("nepseSecurityId"), r.get("securityId"))),
            "instrumentType": r.get("instrumentType"),
            "schemeType": scheme_type(r),
            "activeStatus": r.get("activeStatus"),
            "ltp": round_or_none(ltp, 4),
            "previousClose": round_or_none(num(r.get("previousClose")), 4),
            "change": round_or_none(num(r.get("change")), 4),
            "changePercent": round_or_none(num(r.get("changePercent")), 4),
            "volume": as_int(r.get("volume")),
            "turnover": round_or_none(num(r.get("turnover")), 2),
            "transactions": as_int(r.get("transactions")),
            "marketCap": round_or_none(market_cap, 2),
            "floatCap": round_or_none(float_cap, 2),
            "listedShares": as_int(r.get("listedShares")),
            "paidUpCapital": round_or_none(num(r.get("paidUpCapital")), 2),
            "faceValue": num(r.get("faceValue")),
            "eps": round_or_none(num(r.get("eps")), 4),
            "peRatio": round_or_none(num(r.get("peRatio")), 4),
            "bookValue": round_or_none(num(r.get("bookValue")), 4),
            "pricePerBookValue": round_or_none(num(r.get("pricePerBookValue")), 4),
            "oneYearYield": round_or_none(num(r.get("oneYearYield")), 4),
            "fiftyTwoWeekHigh": round_or_none(num(r.get("fiftyTwoWeekHigh")), 4),
            "fiftyTwoWeekLow": round_or_none(num(r.get("fiftyTwoWeekLow")), 4),
            "fiscalYear": fy,
            "iconUrl": r.get("iconUrl"),
            "fundManager": None,
            "expenseRatio": None,
            "totalNetAssets": None,
            "nav": None,
            "navAvailable": False,
            "premiumDiscountToNav": None,
            "portfolioAllocation": None,
            "note": "NAV/holdings/expense ratio are not published by the public upstream feed.",
        })
    out.sort(key=lambda r: str(r.get("symbol") or ""))
    return out


async def list_funds(scheme_type: str | None = None, status: str | None = None, search: str | None = None, sort_by: str = "symbol", order: str = "asc", top: int | None = None, page: int = 1, size: int | None = None) -> dict:
    rows = await all_mutual_funds()
    if scheme_type:
        rows = [r for r in rows if r.get("schemeType") == scheme_type]
    if status:
        rows = [r for r in rows if str(r.get("activeStatus") or "").upper() == status.strip().upper()]
    if search:
        q = search.strip().lower()
        rows = [r for r in rows if q in str(r.get("symbol") or "").lower() or q in str(r.get("name") or "").lower()]
    sort_map = {"symbol": "symbol", "ltp": "ltp", "change": "change", "changepercent": "changePercent", "marketcap": "marketCap", "turnover": "turnover", "volume": "volume", "yield": "oneYearYield", "oneyearyield": "oneYearYield"}
    key = sort_map.get(str(sort_by).replace("_", "").lower(), "symbol")
    rows.sort(key=lambda r: (num(r.get(key)) if key != "symbol" else str(r.get("symbol") or "")), reverse=(order.lower() == "desc"))
    total = len(rows)
    if top is not None:
        rows = rows[:top]
        page = 1
        size = len(rows)
    elif size is not None:
        start = (page - 1) * size
        rows = rows[start:start + size]
    else:
        size = total
    import math
    total_pages = math.ceil(total / size) if size else 0
    return {
        "count": len(rows),
        "totalItems": total,
        "pageIndex": page,
        "pageSize": size or total,
        "totalPages": total_pages,
        "hasPrevious": page > 1,
        "hasNext": page < total_pages,
        "closedEndedCount": sum(1 for r in rows if r.get("schemeType") == "closed-ended"),
        "openEndedCount": sum(1 for r in rows if r.get("schemeType") == "open-ended"),
        "schemeType": scheme_type,
        "funds": rows,
    }


async def fund_detail(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    rows = await all_mutual_funds()
    row = next((r for r in rows if str(r.get("symbol") or "").upper() == sym), None)
    if row is None:
        from ..errors import ApiError
        raise ApiError(404, "NOT_FOUND", f"Listed mutual fund '{sym}' not found")
    profile = None
    try:
        profile = await upstream.company_profile(sym)
    except Exception:
        profile = None
    info = (profile or {}).get("generalInfo") or {}
    security = (profile or {}).get("securityData") or {}
    return {
        **row,
        "slug": security.get("slug"),
        "description": security.get("description") or info.get("description"),
        "logoUrl": security.get("logoUrl") or row.get("iconUrl"),
        "sectorContext": (profile or {}).get("sectorContext"),
        "listingDate": info.get("listingDate"),
        "unlocked": info.get("unlocked"),
        "allTimeHigh": info.get("allTimeHigh"),
        "allTimeHighDate": info.get("allTimeHighDate"),
        "allTimeLow": info.get("allTimeLow"),
        "allTimeLowDate": info.get("allTimeLowDate"),
        "average120Days": info.get("average120Days"),
        "average180Days": info.get("average180Days"),
        "ownership": {
            "listedShares": row.get("listedShares"),
            "paidUpCapital": row.get("paidUpCapital"),
            "faceValue": row.get("faceValue"),
        },
        "performanceValue": info.get("performanceValue"),
        "valuation": info.get("valuation"),
        "assets": {
            "marketCap": row.get("marketCap"),
            "floatCap": row.get("floatCap"),
            "paidUpCapital": row.get("paidUpCapital"),
        },
        "liquidity": {
            "average120Days": info.get("average120Days"),
            "average180Days": info.get("average180Days"),
        },
        "risk": {
            "fiftyTwoWeekHigh": row.get("fiftyTwoWeekHigh"),
            "fiftyTwoWeekLow": row.get("fiftyTwoWeekLow"),
            "allTimeHigh": info.get("allTimeHigh"),
            "allTimeLow": info.get("allTimeLow"),
        },
        "nav": None,
        "navAvailable": False,
        "navNote": "Upstream public datasets do not provide mutual fund NAV; premium/discount cannot be computed.",
        "expenseRatio": None,
        "holdings": None,
        "portfolioAllocation": None,
    }


async def fund_nav(symbol: str) -> dict:
    row = await fund_detail(symbol)
    return {
        "symbol": row["symbol"],
        "name": row["name"],
        "nav": None,
        "navAvailable": False,
        "marketPrice": row.get("ltp"),
        "premiumDiscountToNav": None,
        "note": "Upstream public datasets do not publish mutual fund NAV.",
        "asOf": row.get("lastUpdatedTime") or today_date().strftime("%Y-%m-%d"),
    }


async def fund_nav_history(symbol: str) -> dict:
    row = await fund_detail(symbol)
    return {
        "symbol": row["symbol"],
        "name": row["name"],
        "available": False,
        "rows": [],
        "note": "Upstream public datasets do not publish historical NAV for listed mutual funds.",
    }


async def fund_holdings(symbol: str) -> dict:
    row = await fund_detail(symbol)
    return {
        "symbol": row["symbol"],
        "name": row["name"],
        "holdings": [],
        "available": False,
        "note": "Upstream public datasets do not publish mutual fund portfolio holdings.",
    }


async def fund_dividends(symbol: str) -> dict:
    from .corporate_actions import company_dividends
    result = await company_dividends(symbol)
    return {**result, "note": "Dividends recorded for mutual funds may reflect payouts or bonus distributions; upstream uses the same dividend feed."}


async def fund_performance(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    try:
        rows = await upstream.price_history(sym)
    except Exception:
        rows = []
    if not rows:
        return {"symbol": sym, "available": False, "note": "No price history for this fund.", "windows": {}}
    clean = []
    for r in rows:
        if isinstance(r, dict) and r.get("date") and num(r.get("close")) is not None:
            clean.append({"date": date_str(r.get("date")), "open": num(r.get("open")), "high": num(r.get("high")), "low": num(r.get("low")), "close": num(r.get("close"))})
    clean.sort(key=lambda r: r["date"])
    perf = compute_performance_from_rows(clean)
    return {
        "symbol": sym,
        "name": (await fund_detail(sym)).get("name"),
        "asOf": perf.get("asOf"),
        "latestClose": perf.get("latestClose"),
        "priceBasis": "raw_unadjusted",
        "calculated": True,
        "official": False,
        "windows": perf.get("windows") or {},
    }


async def compare_funds(symbols: list[str], include_performance: bool = False) -> dict:
    rows = await all_mutual_funds()
    by_symbol = {r["symbol"]: r for r in rows}
    out = []
    for sym in symbols:
        sym = str(sym or "").strip().upper()
        if not sym:
            continue
        r = by_symbol.get(sym)
        if not r:
            out.append({"symbol": sym, "available": False})
            continue
        entry = {
            "symbol": sym,
            "name": r.get("name"),
            "schemeType": r.get("schemeType"),
            "activeStatus": r.get("activeStatus"),
            "ltp": r.get("ltp"),
            "change": r.get("change"),
            "changePercent": r.get("changePercent"),
            "marketCap": r.get("marketCap"),
            "oneYearYield": r.get("oneYearYield"),
            "peRatio": r.get("peRatio"),
            "eps": r.get("eps"),
            "bookValue": r.get("bookValue"),
            "fiftyTwoWeekHigh": r.get("fiftyTwoWeekHigh"),
            "fiftyTwoWeekLow": r.get("fiftyTwoWeekLow"),
            "available": True,
        }
        if include_performance:
            try:
                perf = await fund_performance(sym)
                entry["performance"] = {k: v for k, v in (perf.get("windows") or {}).items() if k in {"1M", "3M", "1Y"}}
            except Exception:
                entry["performance"] = None
        out.append(entry)
    return {"count": len(out), "symbols": symbols, "funds": out, "note": "Listed mutual funds as per upstream public feed; not an official NAV-based comparison."}
