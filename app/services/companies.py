"""Company directory/profile builder for the V2 root API."""
from __future__ import annotations

from typing import Any
from . import data as upstream
from . import profile as profile_svc
from . import securities as sec
from .common import as_int, date_str, first_not_none, num, pct_change, round_or_none, safe_div, validate_symbol
from . import announcements as ann_svc

_MISSING_NOTE = "The public upstream feed does not publish this field."


async def company_rows() -> list[dict]:
    return await upstream.company_rows()


async def companies_list(*, search: str | None = None, sector: str | None = None, status: str | None = None, instrument_type: str | None = None, page: int = 1, size: int | None = None) -> dict:
    rows = await company_rows()
    mini = {str(r.get("symbol") or "").upper(): r for r in await sec.all_securities()}
    sector_target = await sec.resolve_sector_name(sector) if sector else None
    out = []
    for r in rows:
        sym = str(r.get("symbol") or "").upper()
        m = mini.get(sym) or {}
        if instrument_type and str(m.get("instrumentType") or "").lower() != instrument_type.strip().lower():
            continue
        if sector_target and str(r.get("sectorName") or "").strip().lower() != sector_target.strip().lower():
            continue
        if status and str(r.get("activeStatus") or "").upper() != status.strip().upper():
            continue
        if search:
            q = search.strip().lower()
            hay = " ".join([str(r.get("symbol") or ""), str(r.get("name") or ""), str(r.get("sectorName") or "")]).lower()
            if q not in hay:
                continue
        out.append({
            "id": r.get("id"),
            "symbol": sym,
            "name": r.get("name"),
            "sectorId": r.get("sectorId"),
            "sector": r.get("sectorName"),
            "nepseId": r.get("nepseId"),
            "website": r.get("website"),
            "email": r.get("email"),
            "imageUrl": r.get("imageUrl"),
            "contactNumbers": r.get("contactNumbers"),
            "registrationNumber": r.get("registrationNumber"),
            "activeStatus": r.get("activeStatus"),
            "tradingStatus": str(r.get("activeStatus") or "").upper(),
            "listedShares": m.get("listedShares"),
            "publicShares": m.get("publicShares"),
            "promoterShares": m.get("promoterShares"),
            "paidUpCapital": m.get("paidUpCapital"),
            "faceValue": m.get("faceValue"),
            "marketCap": m.get("marketCap"),
            "floatCap": m.get("floatCap"),
            "eps": m.get("eps"),
            "peRatio": m.get("peRatio"),
            "bookValue": m.get("bookValue"),
            "pricePerBookValue": m.get("pricePerBookValue"),
            "oneYearYield": m.get("oneYearYield"),
            "ltp": m.get("ltp"),
            "change": m.get("change"),
            "changePercent": m.get("changePercent"),
            "volume": m.get("volume"),
            "turnover": m.get("turnover"),
            "transactions": m.get("transactions"),
            "instrumentType": m.get("instrumentType"),
            "isPromoter": m.get("isPromoter"),
            "iconUrl": m.get("iconUrl"),
            "lastUpdatedTime": m.get("lastUpdatedTime"),
            "fiscalYear": m.get("fiscalYear"),
        })
    out.sort(key=lambda r: str(r.get("symbol") or ""))
    total = len(out)
    if size:
        start = (page - 1) * size
        rows_page = out[start:start + size]
    else:
        rows_page = out
        page = 1
        size = total
    import math
    total_pages = math.ceil(total / size) if size else 0
    return {
        "count": len(rows_page),
        "totalItems": total,
        "pageIndex": page,
        "pageSize": size or total,
        "totalPages": total_pages,
        "hasPrevious": page > 1,
        "hasNext": page < total_pages,
        "companies": rows_page,
    }


async def company_detail(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    profile = await profile_svc.company_profile_data(sym)
    rows = await company_rows()
    company = next((c for c in rows if str(c.get("symbol") or "").upper() == sym), None)
    mini = (await sec.security_map()).get(sym) or {}
    security_security = profile.get("securityData") or {}
    security = profile.get("security") or profile.get("securityData") or {}
    register = None
    if company:
        register = {
            "registrationNumber": company.get("registrationNumber"),
            "activeStatus": company.get("activeStatus"),
            "sectorId": company.get("sectorId"),
            "nepseId": company.get("nepseId"),
        }
    init_date = profile.get("listingDate")
    return {
        "symbol": sym,
        "name": profile.get("name") or (company or {}).get("name") or mini.get("name"),
        "slug": profile.get("slug") or security.get("slug"),
        "securityId": mini.get("nepseSecurityId") or profile.get("nepseSecurityId"),
        "id": (company or {}).get("id"),
        "sector": profile.get("sectorName") or (company or {}).get("sectorName") or mini.get("sector"),
        "sectorId": (company or {}).get("sectorId") or profile.get("sectorId"),
        "sectorCode": security.get("sectorCode"),
        "companyStatus": profile.get("companyStatus") or mini.get("activeStatus") or (company or {}).get("activeStatus"),
        "activeStatus": mini.get("activeStatus") or (company or {}).get("activeStatus"),
        "nepseSecurityId": mini.get("nepseSecurityId"),
        "nepseId": (company or {}).get("nepseId"),
        "companyName": (company or {}).get("name"),
        "sectorName": (company or {}).get("sectorName"),
        "registrationNumber": (company or {}).get("registrationNumber"),
        "activeStatusCode": (company or {}).get("activeStatus"),
        "website": profile.get("website") or (company or {}).get("website"),
        "email": profile.get("email") or (company or {}).get("email"),
        "description": profile.get("description") or (company or {}).get("description"),
        "imageUrl": (company or {}).get("imageUrl"),
        "iconUrl": profile.get("iconUrl") or mini.get("iconUrl") or security.get("logoUrl"),
        "contactNumbers": (company or {}).get("contactNumbers"),
        "listingDate": profile.get("listingDate"),
        "unlockingDate": profile.get("unlockingDate"),
        "unlocked": profile.get("unlocked"),
        "incorporationDate": None,
        "authorizedCapital": None,
        "registeredAddress": None,
        "regulator": "Securities Board of Nepal (SEBON)",
        "listedShares": profile.get("listedShares") or mini.get("listedShares"),
        "publicShares": profile.get("publicShares") or mini.get("publicShares"),
        "promoterShares": profile.get("promoterShares") or mini.get("promoterShares"),
        "localShares": profile.get("localShares"),
        "paidUpCapital": profile.get("paidUpCapital") or mini.get("paidUpCapital"),
        "faceValue": profile.get("faceValue") or mini.get("faceValue"),
        "marketCap": profile.get("marketCap") or mini.get("marketCap"),
        "floatCap": profile.get("floatCap") or mini.get("floatCap"),
        "totalSharePercent": mini.get("totalSharePercent"),
        "floatSharePercent": mini.get("floatSharePercent"),
        "floatShares": as_int(safe_div(profile.get("floatCap"), mini.get("ltp") or profile.get("ltp"))),
        "ltp": profile.get("ltp") or mini.get("ltp"),
        "open": profile.get("open") or mini.get("open"),
        "high": profile.get("high") or mini.get("high"),
        "low": profile.get("low") or mini.get("low"),
        "previousClose": profile.get("previousClose") or mini.get("previousClose"),
        "volume": profile.get("volume") or mini.get("volume"),
        "turnover": profile.get("turnover") or mini.get("turnover"),
        "transactions": profile.get("transactions") or mini.get("transactions"),
        "change": profile.get("change") or mini.get("change"),
        "changePercent": profile.get("changePercent") or mini.get("changePercent"),
        "fiftyTwoWeekHigh": profile.get("fiftyTwoWeekHigh"),
        "fiftyTwoWeekLow": profile.get("fiftyTwoWeekLow"),
        "allTimeHigh": profile.get("allTimeHigh"),
        "allTimeHighDate": profile.get("allTimeHighDate"),
        "allTimeLow": profile.get("allTimeLow"),
        "allTimeLowDate": profile.get("allTimeLowDate"),
        "eps": profile.get("eps"),
        "peRatio": profile.get("peRatio"),
        "bookValue": profile.get("bookValue"),
        "pricePerBookValue": profile.get("pricePerBookValue"),
        "oneYearYield": profile.get("oneYearYield"),
        "netProfit": profile.get("netProfit"),
        "fiscalYear": profile.get("fiscalYear") or mini.get("fiscalYear"),
        "fundamentalPeriod": profile.get("fundamentalPeriod") or mini.get("fundamentalPeriod"),
        "isPromoter": mini.get("isPromoter"),
        "group": mini.get("group"),
        "instrumentType": mini.get("instrumentType") or profile.get("instrumentType"),
        "lastUpdatedTime": profile.get("lastUpdatedTime") or mini.get("lastUpdatedTime"),
        "sectorContext": profile.get("sectorContext"),
        "performanceValue": profile.get("performanceValue"),
        "valuation": profile.get("valuation"),
        "dividendRightShareData": profile.get("dividendRightShareData"),
        "faqs": profile.get("faqs") or [],
        "lastDividend": (profile.get("dividendRightShareData") or {}).get("lastDividend"),
        "lastRightShare": (profile.get("dividendRightShareData") or {}).get("lastRightShare"),
        "availability": {
            "incorporationDate": {"available": False, "note": _MISSING_NOTE},
            "authorizedCapital": {"available": False, "note": _MISSING_NOTE},
            "registeredAddress": {"available": False, "note": _MISSING_NOTE},
            "management": {"available": False, "note": _MISSING_NOTE},
        },
    }


async def company_ownership(symbol: str) -> dict:
    snap = await company_detail(symbol)
    listed = snap.get("listedShares")
    public = snap.get("publicShares")
    promoter = snap.get("promoterShares")

    def _share_pct(part):
        ratio = safe_div(part, listed)
        return round_or_none(ratio * 100.0, 3) if ratio is not None else None

    return {
        "symbol": snap["symbol"],
        "name": snap["name"],
        "listedShares": listed,
        "publicShares": public,
        "promoterShares": promoter,
        "localShares": snap.get("localShares"),
        "floatShares": snap.get("floatShares"),
        "publicSharePercent": _share_pct(public),
        "promoterSharePercent": _share_pct(promoter),
        "floatSharePercent": snap.get("floatSharePercent"),
        "totalSharePercent": snap.get("totalSharePercent"),
        "publicPercentNet": _share_pct(public),
        "note": "Public vs promoter split comes from upstream ownership metadata; float shares are derived as floatCap/LTP and are estimates.",
    }


async def company_capital(symbol: str) -> dict:
    snap = await company_detail(symbol)
    listed = snap.get("listedShares")
    face = snap.get("faceValue")
    paid_up = snap.get("paidUpCapital")
    market = snap.get("marketCap")
    float_cap = snap.get("floatCap")
    return {
        "symbol": snap["symbol"],
        "name": snap["name"],
        "paidUpCapital": paid_up,
        "listedShares": listed,
        "faceValue": face,
        "averagePaidUpPerShare": round_or_none(safe_div(paid_up, listed), 4),
        "marketCap": market,
        "floatCap": float_cap,
        "authorizedCapital": None,
        "issuedCapital": None,
        "moneyCapitalRaised": None,
        "note": "Authorized capital is not published by the public upstream feed.",
        "calculated": False,
    }


async def company_sector(symbol: str) -> dict:
    snap = await company_detail(symbol)
    home = await upstream.market_home()
    sub = home.get("subIndices") or []
    sector_name = snap.get("sector")
    sub_row = next((s for s in sub if str(s.get("sector") or "").strip().lower() == str(sector_name or "").strip().lower()), None)
    return {
        "symbol": snap["symbol"],
        "name": snap["name"],
        "sector": sector_name,
        "sectorId": snap.get("sectorId"),
        "sectorCode": snap.get("sectorCode"),
        "sectorName": sub_row.get("name") if sub_row else None,
        "sectorIndex": {
            "symbol": sub_row.get("symbol") if sub_row else None,
            "currentValue": num(sub_row.get("currentValue")) if sub_row else None,
            "change": num(sub_row.get("change")) if sub_row else None,
            "changePercent": num(sub_row.get("changePercent")) if sub_row else None,
        } if sub_row else None,
        "sectorContext": snap.get("sectorContext"),
        "index": sub_row,
    }


async def company_securities(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    rows = await sec.security_map()
    snap = await company_detail(sym)
    rows_by_name = [r for r in rows.values() if str(r.get("name") or "").strip().lower() == str(snap.get("name") or "").strip().lower()]
    out = []
    for r in rows_by_name:
        out.append({
            "symbol": r.get("symbol"),
            "name": r.get("name"),
            "instrumentType": r.get("instrumentType"),
            "isPromoter": r.get("isPromoter"),
            "activeStatus": r.get("activeStatus"),
            "ltp": round_or_none(r.get("ltp"), 4),
            "marketCap": r.get("marketCap"),
            "floatCap": r.get("floatCap"),
            "listedShares": r.get("listedShares"),
            "iconUrl": r.get("iconUrl"),
        })
    out.sort(key=lambda r: (str(r.get("instrumentType") or ""), str(r.get("symbol") or "")))
    return {"symbol": sym, "name": snap.get("name"), "count": len(out), "securities": out}


async def company_announcements(symbol: str, page: int = 1, size: int = 20) -> dict:
    sym = validate_symbol(symbol)
    return await ann_svc.company_announcements(sym, page=page, size=size)


async def company_actions(symbol: str) -> dict:
    from .announcements import company_actions_record
    return await company_actions_record(symbol)


async def company_management(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    return {
        "symbol": sym,
        "available": False,
        "management": None,
        "boardOfDirectors": [],
        "note": "The public upstream API does not publish management, director, or key-executive details for companies.",
    }
