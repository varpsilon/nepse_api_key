"""Company profile builder."""
from __future__ import annotations

from .data import company_profile, company_rows, equity_by_symbol, peers


async def company_profile_data(symbol: str) -> dict:
    sym = str(symbol or "").strip().upper()
    rsc = await company_profile(sym)
    mini = (await equity_by_symbol()).get(sym)
    companies = await company_rows()
    company = next((c for c in companies if str(c.get("symbol") or "").upper() == sym), None)

    if not rsc and not company and not mini:
        from ..errors import ApiError
        raise ApiError(400, "INVALID_SYMBOL", f"Unknown stock symbol '{symbol}'")

    info = (rsc or {}).get("generalInfo") or {}
    security = (rsc or {}).get("securityData") or {}
    todays = (rsc or {}).get("todaysPriceData") or {}
    performance = info.get("performanceValue") or {}
    valuation = info.get("valuation") or {}
    sector_context = (rsc or {}).get("sectorContext") or {}
    dividend = (rsc or {}).get("dividendRightShareData") or {}

    name = security.get("name") or (company or {}).get("name") or (mini or {}).get("name")
    return {
        "symbol": sym,
        "name": name,
        "slug": security.get("slug"),
        "sector": security.get("sector") or (company or {}).get("sectorName") or (mini or {}).get("sector"),
        "sectorId": security.get("sectorId") or (company or {}).get("sectorId") or (mini or {}).get("sectorId"),
        "sectorName": security.get("sector") or (company or {}).get("sectorName"),
        "sectorCode": security.get("sectorCode"),
        "companyStatus": security.get("companyStatus") or (company or {}).get("activeStatus"),
        "activeStatus": (mini or {}).get("activeStatus") or (company or {}).get("activeStatus"),
        "nepseSecurityId": security.get("nepseSecurityId") or (company or {}).get("nepseId"),
        "nepseId": (company or {}).get("nepseId"),
        "listedShares": info.get("listedShares") or (mini or {}).get("listedShares"),
        "publicShares": info.get("publicShares") or (mini or {}).get("publicShares"),
        "promoterShares": info.get("promoterShares") or (mini or {}).get("promoterShares"),
        "localShares": info.get("localShares"),
        "faceValue": info.get("faceValue") or (mini or {}).get("faceValue"),
        "paidUpCapital": info.get("paidUpCapital") or (mini or {}).get("paidUpCapital"),
        "marketCap": info.get("marketCap") or (mini or {}).get("marketCap"),
        "floatCap": info.get("floatCap") or (mini or {}).get("floatCap"),
        "totalSharePercent": (mini or {}).get("totalSharePercent"),
        "floatSharePercent": (mini or {}).get("floatSharePercent"),
        "website": security.get("website") or (company or {}).get("website"),
        "email": security.get("email") or (company or {}).get("email"),
        "description": security.get("description") or (company or {}).get("description"),
        "imageUrl": (company or {}).get("imageUrl"),
        "iconUrl": security.get("logoUrl") or (mini or {}).get("iconUrl"),
        "registrationNumber": (company or {}).get("registrationNumber"),
        "contactNumbers": (company or {}).get("contactNumbers"),
        "listingDate": info.get("listingDate"),
        "unlockingDate": info.get("unlockingDate"),
        "unlocked": info.get("unlocked"),
        "ltp": todays.get("ltp") or (mini or {}).get("ltp"),
        "open": todays.get("open") or (mini or {}).get("open"),
        "high": todays.get("high") or (mini or {}).get("high"),
        "low": todays.get("low") or (mini or {}).get("low"),
        "previousClose": todays.get("prClose") or (mini or {}).get("previousClose"),
        "volume": todays.get("volume") or (mini or {}).get("volume"),
        "turnover": todays.get("turnover") or (mini or {}).get("turnover"),
        "transactions": todays.get("totalTrades") or (mini or {}).get("transactions"),
        "change": todays.get("change") or (mini or {}).get("change"),
        "changePercent": todays.get("changePercent") or (mini or {}).get("changePercent"),
        "lastUpdatedTime": todays.get("time") or (mini or {}).get("lastUpdatedTime"),
        "fiftyTwoWeekHigh": info.get("fiftyTwoWeekHigh") or (mini or {}).get("fiftyTwoWeekHigh"),
        "fiftyTwoWeekLow": info.get("fiftyTwoWeekLow") or (mini or {}).get("fiftyTwoWeekLow"),
        "fiftyTwoWeekHighAdj": info.get("fiftyTwoWeekHighAdj"),
        "fiftyTwoWeekLowAdj": info.get("fiftyTwoWeekLowAdj"),
        "average120Days": info.get("average120Days"),
        "average180Days": info.get("average180Days"),
        "average120DaysAdj": info.get("average120DaysAdj"),
        "average180DaysAdj": info.get("average180DaysAdj"),
        "allTimeHigh": info.get("allTimeHigh"),
        "allTimeHighDate": info.get("allTimeHighDate"),
        "allTimeHighAdj": info.get("allTimeHighAdj"),
        "allTimeHighAdjDate": info.get("allTimeHighAdjDate"),
        "allTimeLow": info.get("allTimeLow"),
        "allTimeLowDate": info.get("allTimeLowDate"),
        "allTimeLowAdj": info.get("allTimeLowAdj"),
        "allTimeLowAdjDate": info.get("allTimeLowAdjDate"),
        "performanceValue": performance,
        "valuation": valuation,
        "sectorContext": sector_context,
        "dividendRightShareData": dividend,
        "faqs": (rsc or {}).get("faqs") or [],
        "isPromoter": (mini or {}).get("isPromoter"),
        "group": (mini or {}).get("group"),
        "instrumentType": (mini or {}).get("instrumentType"),
        "eps": (mini or {}).get("eps") or valuation.get("eps") or performance.get("eps"),
        "peRatio": (mini or {}).get("peRatio") or valuation.get("peRatio") or performance.get("peRatio"),
        "bookValue": (mini or {}).get("bookValue") or valuation.get("bookValue") or performance.get("bookValue"),
        "pricePerBookValue": (mini or {}).get("pricePerBookValue") or valuation.get("pricePerBookValue") or performance.get("pricePerBookValue"),
        "oneYearYield": (mini or {}).get("oneYearYield") or valuation.get("oneYearYield") or performance.get("oneYearYield"),
        "netProfit": (mini or {}).get("netProfit"),
        "fiscalYear": (mini or {}).get("fiscalYear"),
        "fundamentalPeriod": (mini or {}).get("fundamentalPeriod"),
    }


async def company_peer_summary(symbol: str) -> dict:
    p = await peers(symbol)
    top = p[:10]
    return {"symbol": symbol.upper(), "peers": p, "topPeers": top}
