"""ShareHub-compatible NEPSE Data API endpoints."""
from __future__ import annotations

import math
import asyncio
from typing import Any
from datetime import datetime

from fastapi import APIRouter, Query, Request

from ..envelope import ok
from ..errors import ApiError
from ..timeutils import today_npt, current_year
from ..validation import require_enum, require_int, require_bool, require_date, short_symbol
from ._helpers import paged_shape, require_top

from ..services.data import (
    market_home, active_equities, equity_by_symbol, index_list, index_history,
    price_history, high_low_52w, announcements, dividends, holiday_calendar,
    public_offerings, index_contribution, trading_dates,
    floorsheet_volume_by_symbol, movers, peers, company_rows, fundamental_values, brokers as brokers_fetch,
)
from ..services.floorsheet_service import fetch_floorsheet_normalized, latest_session_date
from ..services.brokers import compute_period
from ..services.profile import company_profile_data
from ..services.charts_resp import build_index_charts, build_price_history

router = APIRouter()


def _num(v):
    try:
        return float(v) if v is not None else None
    except Exception:
        return None


# ----------------------------------------------------------------- market ----
@router.get("/market")
async def market():
    home = await market_home()
    return ok({
        "marketStatus": home.get("marketStatus"),
        "asOf": (home.get("marketStatus") or {}).get("time"),
        "marketSummary": home.get("marketSummary"),
        "stockSummary": home.get("stockSummary"),
        "indices": home.get("indices"),
        "subIndices": home.get("subIndices"),
        "topGainers": home.get("topGainers"),
        "topLosers": home.get("topLosers"),
        "topTurnover": home.get("topTurnover"),
        "topTradedShares": home.get("topTradedShares"),
        "topTransactions": home.get("topTransactions"),
        "demand": home.get("demand"),
        "supply": home.get("supply"),
        "liveCompanyData": home.get("liveCompanyData"),
    })


# ------------------------------------------------------------ stock-prices ----
@router.get("/stock-prices")
async def stock_prices(symbol: str | None = Query(default=None, alias="symbol")):
    rows = await active_equities()
    if symbol is None:
        return ok(rows)
    sym = short_symbol(symbol, "symbol")
    for r in rows:
        if str(r.get("symbol") or "").upper() == sym:
            return ok(r)
    raise ApiError(400, "INVALID_SYMBOL", f"Unknown symbol '{sym}'")


# -------------------------------------------------------------- sectors ----
@router.get("/sectors")
async def sectors():
    home = await market_home()
    sub = home.get("subIndices") or []
    indices = await index_list()
    idx_map = {str(i.get("symbol") or "").upper(): i.get("id") for i in indices}
    rows = await active_equities()
    by_sector: dict[str, list[dict]] = {}
    for r in rows:
        by_sector.setdefault(str(r.get("sector") or "").strip(), []).append(r)

    out = []
    for s in sub:
        sector = str(s.get("sector") or "").strip()
        list_rows = by_sector.get(sector, [])
        sector_ids = {int(r.get("sectorId")) for r in list_rows if r.get("sectorId") is not None}
        out.append({
            "symbol": s.get("symbol"),
            "indexId": idx_map.get(str(s.get("symbol") or "").upper()),
            "sectorId": next(iter(sector_ids), None),
            "name": s.get("name"),
            "sector": sector,
            "currentValue": s.get("currentValue"),
            "change": s.get("change"),
            "changePercent": s.get("changePercent"),
            "stockCount": len(list_rows),
            "advances": sum(1 for r in list_rows if (r.get("change") or 0) > 0),
            "declines": sum(1 for r in list_rows if (r.get("change") or 0) < 0),
            "unchanged": sum(1 for r in list_rows if (r.get("change") or 0) == 0),
            "turnover": sum(float(r.get("turnover") or 0) for r in list_rows),
            "volume": sum(int(r.get("volume") or 0) for r in list_rows),
            "transactions": sum(int(r.get("transactions") or 0) for r in list_rows),
            "marketCap": sum(float(r.get("marketCap") or 0) for r in list_rows),
        })
    return ok(out)


# ------------------------------------------------------------ companies ----
@router.get("/companies")
async def companies():
    rows = await company_rows()
    by_symbol = await equity_by_symbol()
    out = []
    for r in rows:
        sym = str(r.get("symbol") or "").upper()
        mini = by_symbol.get(sym)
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
            "listedShares": (mini or {}).get("listedShares"),
            "paidUpCapital": (mini or {}).get("paidUpCapital"),
            "faceValue": (mini or {}).get("faceValue"),
            "marketCap": (mini or {}).get("marketCap"),
            "floatCap": (mini or {}).get("floatCap"),
            "eps": (mini or {}).get("eps"),
            "peRatio": (mini or {}).get("peRatio"),
            "ltp": (mini or {}).get("ltp"),
        })
    out.sort(key=lambda r: str(r.get("symbol") or ""))
    return ok(out)


# --------------------------------------------------- index-charts ----
@router.get("/index-charts/{symbol}")
async def index_charts(symbol: str, time: str | None = Query(default=None, alias="time")):
    data = await build_index_charts(symbol, time)
    return ok(data)


# --------------------------------------------------- movers ----
_MOVERS_DURATIONS = {"2D", "3D", "5D", "7D", "1W", "1M", "3M", "4M", "6M", "1Y"}
_MOVERS_TYPES = {"GAINERS", "LOSERS"}

@router.get("/movers")
async def movers_endpoint(
    duration: str | None = Query(default="1W", alias="duration"),
    type: str | None = Query(default="gainers", alias="type"),
):
    d = require_enum(duration, _MOVERS_DURATIONS, "duration", default="1W", code="INVALID_TIME")
    t = require_enum(type, _MOVERS_TYPES, "type", default="gainers", code="INVALID_PARAM")
    data = await movers(d, t)
    return ok({"duration": d, "type": t, "date": data.get("date"), "content": data.get("content") or []})


# --------------------------------------------------- stocks ----
_SORTBY_FIELDS = {
    "ltp": "ltp", "change": "change", "changepercent": "changePercent",
    "turnover": "turnover", "volume": "volume", "transactions": "transactions",
    "eps": "eps", "pe": "peRatio", "bookvalue": "bookValue", "pbv": "pricePerBookValue",
    "netprofit": "netProfit", "marketcap": "marketCap", "paidupcapital": "paidUpCapital",
}

@router.get("/stocks")
async def stocks(
    sector: str | None = Query(default=None, alias="sector"),
    sectorId: str | None = Query(default=None, alias="sectorId"),
    sortBy: str | None = Query(default=None, alias="sortBy"),
    order: str | None = Query(default=None, alias="order"),
    top: str | None = Query(default=None, alias="top"),
):
    rows = await active_equities()
    if sector is not None:
        sector_norm = str(sector).strip().lower()
        indices = await index_list()
        name_to_sector: dict[str, str] = {}
        sector_to_ids: dict[str, set[int]] = {}
        for i in indices:
            if i.get("isSubIndex"):
                nm = str(i.get("name") or "").strip().lower()
                sym = str(i.get("symbol") or "").strip().lower()
                if nm:
                    name_to_sector[nm] = sym
                # map name/symbol to sector name is resolved at runtime below
        sub_map = {str(i.get("symbol") or "").upper(): i for i in indices}
        home = await market_home()
        for s_ in home.get("subIndices") or []:
            sym = str(s_.get("symbol") or "").upper()
            name = str(s_.get("name") or "").strip().lower()
            sector_str = str(s_.get("sector") or "").strip()
            name_to_sector[name] = sector_str
            # also sub-index symbol/normalization
            sector_to_ids[sym] = {int(i.get("id")) for i in indices if i.get("symbol") == sym}
        target_sector = sector_norm
        aliased = name_to_sector.get(sector_norm) or sector_norm
        rows = [r for r in rows if str(r.get("sector") or "").strip().lower() == aliased.lower()]
        if not rows:
            # fallback: match by sub-index symbol or indexId
            sub_sym = sector_norm.upper()
            idx = sub_map.get(sub_sym)
            if idx:
                # find sector name for that sub-index
                for s_ in home.get("subIndices") or []:
                    if str(s_.get("symbol") or "").upper() == sub_sym:
                        rows = [r for r in rows if str(r.get("sector") or "").strip().lower() == str(s_.get("sector") or "").strip().lower()]
                        break
            if not rows:
                rows = [r for r in rows if str(r.get("sector") or "").strip().lower() == sector_norm]
    if sectorId is not None:
        try:
            sid = int(sectorId)
        except Exception:
            raise ApiError(400, "INVALID_PARAM", "sectorId must be an integer")
        rows = [r for r in rows if int(r.get("sectorId") or 0) == sid]

    if sortBy is not None:
        key = _SORTBY_FIELDS.get(str(sortBy).strip().lower())
        if key is None:
            raise ApiError(400, "INVALID_SORT", f"sortBy must be one of: {', '.join(sorted(_SORTBY_FIELDS))}")
        order_norm = str(order or "desc").strip().lower()
        if order_norm not in ("asc", "desc"):
            raise ApiError(400, "INVALID_SORT", "order must be 'asc' or 'desc'")
        non_null = [r for r in rows if _num(r.get(key)) is not None]
        nulls = [r for r in rows if _num(r.get(key)) is None]
        non_null.sort(key=lambda r: _num(r.get(key)), reverse=(order_norm == "desc"))
        rows = non_null + nulls
    else:
        rows = sorted(rows, key=lambda r: str(r.get("symbol") or ""))

    if top is not None:
        top_n = require_top(str(top), default=1000, maximum=1000)
        rows = rows[:top_n]

    out = []
    for r in rows:
        out.append({
            "symbol": r.get("symbol"),
            "name": r.get("name"),
            "sector": r.get("sector"),
            "sectorId": r.get("sectorId"),
            "ltp": r.get("ltp"),
            "previousClose": r.get("previousClose"),
            "open": r.get("open"),
            "high": r.get("high"),
            "low": r.get("low"),
            "change": r.get("change"),
            "changePercent": r.get("changePercent"),
            "turnover": r.get("turnover"),
            "volume": r.get("volume"),
            "transactions": r.get("transactions"),
            "eps": r.get("eps"),
            "pe": r.get("peRatio"),
            "bookValue": r.get("bookValue"),
            "pbv": r.get("pricePerBookValue"),
            "netProfit": r.get("netProfit"),
            "marketCap": r.get("marketCap"),
            "paidUpCapital": r.get("paidUpCapital"),
            "fiftyTwoWeekHigh": r.get("fiftyTwoWeekHigh"),
            "fiftyTwoWeekLow": r.get("fiftyTwoWeekLow"),
            "oneYearYield": r.get("oneYearYield"),
            "floatCap": r.get("floatCap"),
            "iconUrl": r.get("iconUrl"),
            "lastUpdatedTime": r.get("lastUpdatedTime"),
        })
    return ok(out)


# --------------------------------------------------- high-low ----
@router.get("/high-low")
async def high_low():
    rows = await high_low_52w()
    return ok(rows)


@router.get("/high-low/{symbol}")
async def high_low_symbol(symbol: str):
    sym = short_symbol(symbol, "symbol")
    rows52 = await high_low_52w()
    row = next((r for r in rows52 if str(r.get("symbol") or "").upper() == sym), None)
    history = await price_history(sym)
    if row is None and not history:
        raise ApiError(400, "INVALID_SYMBOL", f"Unknown symbol '{sym}'")
    out = {}
    if row:
        out.update({
            "date": row.get("date"),
            "symbol": sym,
            "name": row.get("name"),
            "logo": row.get("logo"),
            "fiftyTwoWeekHigh": row.get("fiftyTwoWeekHigh"),
            "fiftyTwoWeekLow": row.get("fiftyTwoWeekLow"),
            "lastTradedPrice": row.get("lastTradedPrice"),
            "previousClose": row.get("previousClose"),
            "change": row.get("change"),
            "changePercentage": row.get("changePercentage"),
        })
    else:
        out.update({"symbol": sym, "name": None})
    if history:
        high_rows = [r for r in history if r.get("high") is not None]
        low_rows = [r for r in history if r.get("low") is not None]
        if high_rows:
            max_high = max(float(r["high"]) for r in high_rows)
            out["allTimeHigh"] = max_high
            out["allTimeHighDate"] = str(next((r.get("date") for r in high_rows if float(r["high"]) == max_high), ""))[:10]
        if low_rows:
            min_low = min(float(r["low"]) for r in low_rows)
            out["allTimeLow"] = min_low
            out["allTimeLowDate"] = str(next((r.get("date") for r in low_rows if float(r["low"]) == min_low), ""))[:10]
    if not history:
        out.setdefault("allTimeHigh", None)
        out.setdefault("allTimeLow", None)
    return ok(out)


# --------------------------------------------------- companies/{symbol} ----
@router.get("/companies/{symbol}")
async def company_detail(symbol: str):
    sym = short_symbol(symbol, "symbol")
    data = await company_profile_data(sym)
    return ok(data)


# --------------------------------------------------- financial-ratios ----
@router.get("/financial-ratios")
async def financial_ratios():
    rows = await active_equities()
    out = []
    for r in rows:
        out.append({
            "symbol": r.get("symbol"),
            "name": r.get("name"),
            "sector": r.get("sector"),
            "sectorId": r.get("sectorId"),
            "ltp": r.get("ltp"),
            "eps": r.get("eps"),
            "pe": r.get("peRatio"),
            "bookValue": r.get("bookValue"),
            "pbv": r.get("pricePerBookValue"),
            "oneYearYield": r.get("oneYearYield"),
            "netProfit": r.get("netProfit"),
            "marketCap": r.get("marketCap"),
            "paidUpCapital": r.get("paidUpCapital"),
            "floatCap": r.get("floatCap"),
            "fiscalYear": r.get("fiscalYear"),
            "fundamentalPeriod": r.get("fundamentalPeriod"),
            "iconUrl": r.get("iconUrl"),
        })
    out.sort(key=lambda r: str(r.get("symbol") or ""))
    return ok(out)


@router.get("/financial-ratios/{symbol}")
async def financial_ratios_symbol(symbol: str):
    sym = short_symbol(symbol, "symbol")
    rows = await active_equities()
    mini = next((r for r in rows if str(r.get("symbol") or "").upper() == sym), None)
    profile = await company_profile_data(sym)
    vals = await fundamental_values(sym)
    latest = vals[0] if vals else None
    values_map = {}
    if latest:
        for v in latest.get("values") or []:
            values_map[v.get("key")] = v.get("value")
    valuation = profile.get("valuation") or {}
    performance = profile.get("performanceValue") or {}
    out = {
        "symbol": sym,
        "name": (mini or {}).get("name") or profile.get("name"),
        "sector": (mini or {}).get("sector") or profile.get("sector"),
        "sectorId": (mini or {}).get("sectorId") or profile.get("sectorId"),
        "fiscalYear": valuation.get("fiscalYear") or (mini or {}).get("fiscalYear"),
        "quarter": valuation.get("quarter") or (mini or {}).get("fundamentalPeriod"),
        "isAnnualReport": valuation.get("isAnnualReport"),
        "publishedDate": valuation.get("publishedDate"),
        "reportLabel": valuation.get("reportLabel"),
        "eps": (mini or {}).get("eps") or valuation.get("eps") or performance.get("eps") or values_map.get("eps"),
        "peRatio": (mini or {}).get("peRatio") or valuation.get("peRatio") or performance.get("peRatio"),
        "bookValue": (mini or {}).get("bookValue") or valuation.get("bookValue") or performance.get("bookValue") or values_map.get("net_worth"),
        "pricePerBookValue": (mini or {}).get("pricePerBookValue") or valuation.get("pricePerBookValue") or performance.get("pricePerBookValue"),
        "oneYearYield": (mini or {}).get("oneYearYield") or valuation.get("oneYearYield") or performance.get("oneYearYield"),
        "netProfit": (mini or {}).get("netProfit") or values_map.get("net_profit"),
        "netDpsProfit": values_map.get("net_dps_profit"),
        "operatingProfit": values_map.get("operating_profit"),
        "distributableProfit": values_map.get("distributable_profit"),
        "roe": values_map.get("roe"),
        "roa": values_map.get("roa"),
        "dps": values_map.get("dps"),
        "netWorth": values_map.get("net_worth"),
        "paidUpCapital": (mini or {}).get("paidUpCapital") or values_map.get("paidup_capital"),
        "marketCap": (mini or {}).get("marketCap"),
        "floatCap": (mini or {}).get("floatCap"),
        "ltp": (mini or {}).get("ltp"),
        "pe": (mini or {}).get("peRatio"),
        "pbv": (mini or {}).get("pricePerBookValue"),
        "fundamentalPeriod": (mini or {}).get("fundamentalPeriod"),
        "valuation": valuation,
        "performanceValue": performance,
        "latestValues": values_map,
        "iconUrl": (mini or {}).get("iconUrl"),
    }
    return ok(out)


# --------------------------------------------------- price-history ----
@router.get("/price-history/{symbol}")
async def price_history_symbol(symbol: str, time: str | None = Query(default=None, alias="time")):
    data = await build_price_history(symbol, time)
    return ok(data)


# --------------------------------------------------- announcements ----
_ANN_TYPES = {"Announcement", "AnnouncementAndEvent", "Event", "NewsAndAlert"}
_ANN_CATEGORIES = {"Nepse Circular", "Nepse News and Alert", "Financials", "IPO/FPO Update", "Right Shares", "Auction", "AGM/SGM", "Corporate Announcement", "Dividend", "Other"}
_ANN_SOURCES = {"Nepse", "Company", "Registrars", "Other"}

@router.get("/announcements")
async def announcements_endpoint(
    Symbol: str | None = Query(default=None, alias="Symbol"),
    IsEvent: str | None = Query(default=None, alias="IsEvent"),
    Type: str | None = Query(default=None, alias="Type"),
    Category: str | None = Query(default=None, alias="Category"),
    Source: str | None = Query(default=None, alias="Source"),
    DateFrom: str | None = Query(default=None, alias="DateFrom"),
    DateTo: str | None = Query(default=None, alias="DateTo"),
    Page: str | None = Query(default=None, alias="Page"),
    Size: str | None = Query(default=None, alias="Size"),
):
    p: dict[str, Any] = {}
    if Symbol:
        p["Symbol"] = short_symbol(Symbol, "Symbol")
    if IsEvent:
        p["IsEvent"] = str(require_bool(IsEvent, "IsEvent")).lower()
    if Type:
        p["Type"] = require_enum(Type, _ANN_TYPES, "Type")
    if Category:
        p["Category"] = require_enum(Category, _ANN_CATEGORIES, "Category")
    if Source:
        p["Source"] = require_enum(Source, _ANN_SOURCES, "Source")
    if DateFrom:
        p["DateFrom"] = require_date(DateFrom, "DateFrom")
    if DateTo:
        p["DateTo"] = require_date(DateTo, "DateTo")
    if Page:
        p["Page"] = require_int(Page, "Page", minimum=1, maximum=100000, code="INVALID_PARAM")
    if Size:
        p["Size"] = require_int(Size, "Size", minimum=1, maximum=500, code="INVALID_PARAM")
    data = await announcements(p)
    out = paged_shape(data.get("content") or [], data.get("pageIndex", 1), data.get("pageSize", 0), data.get("totalItems", 0), data.get("totalPages"))
    return ok(out)


# --------------------------------------------------- dividends ----
@router.get("/dividends")
async def dividends_endpoint(
    FiscalYear: str | None = Query(default=None, alias="FiscalYear"),
    Symbol: str | None = Query(default=None, alias="Symbol"),
    ListedStocksOnly: str | None = Query(default=None, alias="ListedStocksOnly"),
    SectorId: str | None = Query(default=None, alias="SectorId"),
    InstrumentId: str | None = Query(default=None, alias="InstrumentId"),
    IsPromoter: str | None = Query(default=None, alias="IsPromoter"),
    Search: str | None = Query(default=None, alias="Search"),
    OrderBy: str | None = Query(default=None, alias="OrderBy"),
    Order: str | None = Query(default=None, alias="Order"),
    Page: str | None = Query(default=None, alias="Page"),
    Size: str | None = Query(default=None, alias="Size"),
):
    p: dict[str, Any] = {}
    if FiscalYear:
        p["FiscalYear"] = FiscalYear.strip()
    if Symbol:
        p["Symbol"] = short_symbol(Symbol, "Symbol")
    if ListedStocksOnly:
        p["ListedStocksOnly"] = str(require_bool(ListedStocksOnly, "ListedStocksOnly")).lower()
    if SectorId:
        p["SectorId"] = require_int(SectorId, "SectorId", minimum=1, maximum=100000, code="INVALID_PARAM")
    if InstrumentId:
        p["InstrumentId"] = require_int(InstrumentId, "InstrumentId", minimum=1, maximum=100000, code="INVALID_PARAM")
    if IsPromoter:
        p["IsPromoter"] = str(require_bool(IsPromoter, "IsPromoter")).lower()
    if Search:
        p["Search"] = Search.strip()
    if OrderBy:
        p["OrderBy"] = OrderBy.strip()
    if Order:
        p["Order"] = require_enum(Order, {"asc", "desc"}, "Order", code="INVALID_SORT")
    if Page:
        p["Page"] = require_int(Page, "Page", minimum=1, maximum=100000, code="INVALID_PARAM")
    if Size:
        p["Size"] = require_int(Size, "Size", minimum=1, maximum=500, code="INVALID_PARAM")
    data = await dividends(p)
    out = paged_shape(data.get("content") or [], data.get("pageIndex", 1), data.get("pageSize", 0), data.get("totalItems", 0), data.get("totalPages"))
    return ok(out)


# --------------------------------------------------- holidays ----
@router.get("/holidays")
async def holidays_endpoint(year: str | None = Query(default=None, alias="year")):
    if year:
        year_n = require_int(year, "year", minimum=2000, maximum=2100, code="INVALID_DATE")
    else:
        year_n = current_year()
    rows = await holiday_calendar(int(year_n))
    return ok({"year": int(year_n), "holidays": rows, "count": len(rows)})


# --------------------------------------------------- public-offerings ----
_OFF_FOR = {"LocalPeople", "MigrantWorkers", "GeneralPublic", "EligibleInvestors"}
_OFF_TYPES = {"Ipo", "Fpo", "Right", "MutualFund", "BondOrDebenture", "PreferenceShare", "Auction"}

@router.get("/public-offerings")
async def public_offerings_endpoint(
    For: str | None = Query(default=None, alias="For"),
    Type: str | None = Query(default=None, alias="Type"),
    Symbol: str | None = Query(default=None, alias="Symbol"),
    Search: str | None = Query(default=None, alias="Search"),
    OrderBy: str | None = Query(default=None, alias="OrderBy"),
    Order: str | None = Query(default=None, alias="Order"),
    Page: str | None = Query(default=None, alias="Page"),
    Size: str | None = Query(default=None, alias="Size"),
):
    p: dict[str, Any] = {}
    if For:
        p["For"] = require_enum(For, _OFF_FOR, "For")
    if Type:
        p["Type"] = require_enum(Type, _OFF_TYPES, "Type")
    if Symbol:
        p["Symbol"] = short_symbol(Symbol, "Symbol")
    if Search:
        p["Search"] = Search.strip()
    if OrderBy:
        p["OrderBy"] = OrderBy.strip()
    if Order:
        p["Order"] = require_enum(Order, {"asc", "desc"}, "Order", code="INVALID_SORT")
    if Page:
        p["Page"] = require_int(Page, "Page", minimum=1, maximum=100000, code="INVALID_PARAM")
    if Size:
        p["Size"] = require_int(Size, "Size", minimum=1, maximum=500, code="INVALID_PARAM")
    data = await public_offerings(p)
    out = paged_shape(data.get("content") or [], data.get("pageIndex", 1), data.get("pageSize", 0), data.get("totalItems", 0), data.get("totalPages"))
    return ok(out)


# --------------------------------------------------- heatmap ----
@router.get("/heatmap")
async def heatmap():
    home = await market_home()
    sub = home.get("subIndices") or []
    indices = await index_list()
    idx_map = {str(i.get("symbol") or "").upper(): i.get("id") for i in indices}
    rows = await active_equities()
    by_sector: dict[str, list[dict]] = {}
    for r in rows:
        by_sector.setdefault(str(r.get("sector") or "").strip(), []).append(r)

    sectors_out = []
    for s in sub:
        sector = str(s.get("sector") or "").strip()
        list_rows = by_sector.get(sector, [])
        stocks = [{
            "symbol": r.get("symbol"),
            "name": r.get("name"),
            "iconUrl": r.get("iconUrl"),
            "ltp": r.get("ltp"),
            "change": r.get("change"),
            "changePercent": r.get("changePercent"),
            "turnover": r.get("turnover"),
            "volume": r.get("volume"),
            "transactions": r.get("transactions"),
            "marketCap": r.get("marketCap"),
            "fiftyTwoWeekHigh": r.get("fiftyTwoWeekHigh"),
            "fiftyTwoWeekLow": r.get("fiftyTwoWeekLow"),
        } for r in list_rows]
        sector_ids = {int(r.get("sectorId")) for r in list_rows if r.get("sectorId") is not None}
        sectors_out.append({
            "symbol": s.get("symbol"),
            "indexId": idx_map.get(str(s.get("symbol") or "").upper()),
            "sectorId": next(iter(sector_ids), None),
            "name": s.get("name"),
            "sector": sector,
            "currentValue": s.get("currentValue"),
            "change": s.get("change"),
            "changePercent": s.get("changePercent"),
            "stockCount": len(list_rows),
            "advances": sum(1 for r in list_rows if (r.get("change") or 0) > 0),
            "declines": sum(1 for r in list_rows if (r.get("change") or 0) < 0),
            "unchanged": sum(1 for r in list_rows if (r.get("change") or 0) == 0),
            "turnover": sum(float(r.get("turnover") or 0) for r in list_rows),
            "volume": sum(int(r.get("volume") or 0) for r in list_rows),
            "transactions": sum(int(r.get("transactions") or 0) for r in list_rows),
            "marketCap": sum(float(r.get("marketCap") or 0) for r in list_rows),
            "stocks": stocks,
        })
    totals = {
        "stockCount": len(rows),
        "volume": sum(int(r.get("volume") or 0) for r in rows),
        "turnover": sum(float(r.get("turnover") or 0) for r in rows),
        "marketCap": sum(float(r.get("marketCap") or 0) for r in rows),
    }
    return ok({
        "date": (home.get("marketStatus") or {}).get("time"),
        "asOf": (home.get("marketStatus") or {}).get("time"),
        "sectors": sectors_out,
        "totals": totals,
    })


# --------------------------------------------------- index-contribution ----
@router.get("/index-contribution")
async def index_contribution_endpoint(
    date: str | None = Query(default=None, alias="date"),
    indexId: str | None = Query(default=None, alias="indexId"),
):
    indices = await index_list()
    idx_map = {int(i.get("id")): i for i in indices if i.get("id") is not None}
    if indexId is None or indexId == "":
        index_id_value = 1
    else:
        try:
            index_id_value = int(indexId)
        except Exception:
            raise ApiError(400, "INVALID_SYMBOL", "indexId must be an integer")
        if index_id_value not in idx_map:
            raise ApiError(400, "INVALID_SYMBOL", f"Unknown indexId {index_id_value}")
    date_s = require_date(date, "date", allow_none=True) if date else None
    data = await index_contribution(date_s, index_id_value)
    if not isinstance(data, dict):
        raise ApiError(404, "NOT_FOUND", "Index contribution data not found")
    if date_s and str(data.get("date") or "")[:10] != date_s:
        raise ApiError(400, "INVALID_DATE", f"No contribution data for {date_s} on this index")
    return ok(data)


# --------------------------------------------------- price-volume ----
@router.get("/price-volume")
async def price_volume():
    dates = await trading_dates(2)
    if not dates:
        raise ApiError(503, "MARKET_UNAVAILABLE", "No trading dates available")
    latest, prev = dates[0], (dates[1] if len(dates) > 1 else None)
    rows = await active_equities()
    prev_agg = {}
    if prev:
        try:
            prev_agg = await floorsheet_volume_by_symbol(prev)
        except Exception:
            prev_agg = {}
    out = []
    for r in rows:
        sym = str(r.get("symbol") or "").upper()
        p = prev_agg.get(sym) or {}
        qty = int(r.get("volume") or 0)
        pq = int(p.get("volume") or 0)
        out.append({
            "symbol": sym,
            "name": r.get("name"),
            "sector": r.get("sector"),
            "ltp": r.get("ltp"),
            "previousClose": r.get("previousClose"),
            "change": r.get("change"),
            "changePercent": r.get("changePercent"),
            "volume": qty,
            "turnover": r.get("turnover"),
            "transactions": r.get("transactions"),
            "marketCap": r.get("marketCap"),
            "previousVolume": int(p.get("volume") or 0) if prev else None,
            "previousTurnover": p.get("turnover") if prev else None,
            "previousTransactions": int(p.get("transactions") or 0) if prev else None,
            "volumeChange": (qty - pq) if prev else None,
            "volumeChangePercent": ((qty - pq) / pq * 100.0) if (prev and pq) else None,
        })
    out.sort(key=lambda r: str(r.get("symbol") or ""))
    return ok({"asOf": latest, "previousDate": prev, "rows": out})


# --------------------------------------------------- floorsheet ----
@router.get("/floorsheet")
async def floorsheet(
    lastId: str | None = Query(default=None, alias="lastId"),
    size: str | None = Query(default=None, alias="size"),
):
    if lastId is None or lastId == "":
        last_id = None
    else:
        try:
            last_id = int(str(lastId).strip())
        except Exception:
            raise ApiError(400, "INVALID_PARAM", "lastId must be an integer contractId")
    if size is None:
        size_n = 200
    else:
        size_n = require_int(size, "size", minimum=1, maximum=2000, code="INVALID_PARAM")
    date = await latest_session_date()
    result = await fetch_floorsheet_normalized(date, last_id, size_n)
    total = result.get("totalTrades", 0) or 0
    content = result["rows"]
    total_pages = math.ceil(total / size_n) if size_n else 0
    has_more = bool(result.get("hasMore"))
    return ok({
        "date": result["date"],
        "content": content,
        "pageIndex": 1,
        "pageSize": size_n,
        "totalItems": total,
        "totalPages": total_pages,
        "lastId": result.get("lastId"),
        "hasNext": has_more,
        "hasPrevious": False,
        "totalAmount": result.get("totalAmount"),
        "totalQty": result.get("totalQty"),
    })


# --------------------------------------------------- brokers ----
@router.get("/brokers")
async def brokers_endpoint():
    rows = await brokers_fetch()
    out = []
    for b in rows:
        out.append({
            "id": b.get("id"),
            "code": b.get("code"),
            "name": b.get("name"),
            "address": b.get("address"),
            "website": b.get("website"),
            "email": b.get("email"),
            "imageUrl": b.get("imageUrl"),
            "tmsUrl": b.get("tmsUrl"),
            "slug": b.get("slug"),
            "brokerContacts": b.get("brokerContacts"),
            "totalBranches": b.get("totalBranches"),
            "averageRating": b.get("averageRating"),
            "totalRatings": b.get("totalRatings"),
            "averageShareTransferDays": b.get("averageShareTransferDays"),
            "averageCashDepositDays": b.get("averageCashDepositDays"),
            "thirtyDaysTurnover": b.get("thirtyDaysTurnover"),
            "latestTurnover": b.get("latestTurnover"),
        })
    def _code_key(b):
        try:
            return (0, int(str(b.get("code") or "0").split(".")[0]))
        except Exception:
            return (1, str(b.get("code") or ""))
    out.sort(key=_code_key)
    return ok(out)


# --------------------------------------------------- broker-analysis ----
_PERIODS = {"1D", "7D", "15D", "30D", "1Y"}


def _broker_totals_row(code: str, agg: dict, name: str | None) -> dict:
    buy_qty = int(agg.get("buyQty") or 0)
    sell_qty = int(agg.get("sellQty") or 0)
    buy_amt = float(agg.get("buyAmount") or 0.0)
    sell_amt = float(agg.get("sellAmount") or 0.0)
    buy_tx = int(agg.get("buyTx") or 0)
    sell_tx = int(agg.get("sellTx") or 0)
    total_amt = buy_amt + sell_amt
    total_qty = buy_qty + sell_qty
    return {
        "code": code,
        "name": name,
        "buyQuantity": buy_qty,
        "sellQuantity": sell_qty,
        "buyAmount": buy_amt,
        "sellAmount": sell_amt,
        "buyTransactions": buy_tx,
        "sellTransactions": sell_tx,
        "totalQuantity": total_qty,
        "totalAmount": total_amt,
        "totalTransactions": buy_tx + sell_tx,
        "netQuantity": buy_qty - sell_qty,
        "netAmount": buy_amt - sell_amt,
        "averageBuyRate": (buy_amt / buy_qty) if buy_qty else None,
        "averageSellRate": (sell_amt / sell_qty) if sell_qty else None,
        "buyQuantityPercent": (buy_qty / total_qty * 100.0) if total_qty else None,
        "sellQuantityPercent": (sell_qty / total_qty * 100.0) if total_qty else None,
        "buyAmountPercent": (buy_amt / total_amt * 100.0) if total_amt else None,
        "sellAmountPercent": (sell_amt / total_amt * 100.0) if total_amt else None,
    }


async def _broker_names() -> dict[str, str]:
    try:
        rows = await brokers_fetch()
        return {str(b.get("code")): b.get("name") or str(b.get("code")) for b in rows}
    except Exception:
        return {}


@router.get("/broker-analysis")
async def broker_analysis(period: str | None = Query(default="1D", alias="period")):
    p = require_enum(period, _PERIODS, "period", default="1D", code="INVALID_TIME")
    period_data = await compute_period(p)
    names = await _broker_names()
    rows = [ _broker_totals_row(code, agg, names.get(str(code))) for code, agg in period_data["brokers"].items() ]
    rows.sort(key=lambda r: r["totalAmount"] or 0, reverse=True)
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    return ok({
        "period": p,
        "asOf": period_data.get("asOf"),
        "tradingDays": period_data.get("tradingDays"),
        "totalTrades": period_data.get("totalTrades"),
        "totalAmount": period_data.get("totalAmount"),
        "totalQuantity": period_data.get("totalQty"),
        "totalBrokers": len(rows),
        "brokers": rows,
    })


@router.get("/broker-analysis/{broker}")
async def broker_analysis_one(broker: str, period: str | None = Query(default="1D", alias="period")):
    p = require_enum(period, _PERIODS, "period", default="1D", code="INVALID_TIME")
    code = short_symbol(broker, "broker")
    if not code.isdigit():
        # tolerate zero-padded codes like '05'
        code = str(int(code))
    period_data = await compute_period(p)
    broker_totals = period_data["brokers"].get(code)
    if not broker_totals:
        raise ApiError(400, "INVALID_SYMBOL", f"Unknown broker code '{code}'")
    names = await _broker_names()
    try:
        from ..services.data import equity_by_symbol
        names_map = {s: (r.get("name") or s) for s, r in (await equity_by_symbol()).items()}
    except Exception:
        names_map = {}
    by_stock = period_data.get("byBroker", {}).get(code, {})
    stocks_rows = []
    for symbol, sa in by_stock.items():
        stocks_rows.append({
            "symbol": symbol,
            "name": names_map.get(symbol, symbol),
            "buyQuantity": int(sa.get("buyQty") or 0),
            "sellQuantity": int(sa.get("sellQty") or 0),
            "buyAmount": float(sa.get("buyAmount") or 0.0),
            "sellAmount": float(sa.get("sellAmount") or 0.0),
            "buyTransactions": int(sa.get("buyTx") or 0),
            "sellTransactions": int(sa.get("sellTx") or 0),
            "netQuantity": int(sa.get("buyQty") or 0) - int(sa.get("sellQty") or 0),
            "netAmount": float(sa.get("buyAmount") or 0.0) - float(sa.get("sellAmount") or 0.0),
            "averageBuyRate": (float(sa.get("buyAmount") or 0.0) / int(sa.get("buyQty") or 1)) if sa.get("buyQty") else None,
            "averageSellRate": (float(sa.get("sellAmount") or 0.0) / int(sa.get("sellQty") or 1)) if sa.get("sellQty") else None,
        })
    stocks_rows.sort(key=lambda r: (r["buyAmount"] + r["sellAmount"]), reverse=True)
    totals = _broker_totals_row(code, broker_totals, names.get(code))
    return ok({
        "broker": code,
        "name": names.get(code) or code,
        "period": p,
        "asOf": period_data.get("asOf"),
        "tradingDays": period_data.get("tradingDays"),
        "totalTrades": period_data.get("totalTrades"),
        "totalAmount": period_data.get("totalAmount"),
        "totalQuantity": period_data.get("totalQty"),
        "totals": totals,
        "stocks": stocks_rows,
    })


# --------------------------------------------------- stock-broker-analysis ----
@router.get("/stock-broker-analysis")
async def stock_broker_analysis(
    symbol: str | None = Query(default=None, alias="symbol"),
    period: str | None = Query(default="1D", alias="period"),
):
    sym = short_symbol(symbol, "symbol")
    p = require_enum(period, _PERIODS, "period", default="1D", code="INVALID_TIME")
    period_data = await compute_period(p)
    by_symbol = period_data.get("bySymbol", {}).get(sym)
    if not by_symbol:
        raise ApiError(400, "INVALID_SYMBOL", f"No broker data for symbol '{sym}'")
    names = await _broker_names()
    try:
        eq_assets = await equity_by_symbol()
        name_of = (eq_assets.get(sym) or {}).get("name") or sym
    except Exception:
        name_of = sym
    rows = [ _broker_totals_row(code, agg, names.get(str(code))) for code, agg in by_symbol.items() ]
    rows.sort(key=lambda r: r["buyAmount"], reverse=True)
    total_trades = sum(int(r.get("buyTransactions") or 0) for r in rows)
    total_qty = sum(int(r.get("buyQuantity") or 0) for r in rows)
    total_amt = sum(float(r.get("buyAmount") or 0.0) for r in rows)
    return ok({
        "symbol": sym,
        "name": name_of,
        "period": p,
        "asOf": period_data.get("asOf"),
        "totalQuantity": total_qty,
        "totalAmount": total_amt,
        "totalTrades": total_trades,
        "brokers": rows,
    })


# --------------------------------------------------- broker-favourites ----
@router.get("/broker-favourites")
async def broker_favourites(
    period: str | None = Query(default="1D", alias="period"),
    rankBy: str | None = Query(default="amount", alias="rankBy"),
    broker: str | None = Query(default=None, alias="broker"),
):
    p = require_enum(period, _PERIODS, "period", default="1D", code="INVALID_TIME")
    by_key = require_enum(rankBy, {"amount", "quantity"}, "rankBy", default="amount", code="INVALID_SORT")
    period_data = await compute_period(p)
    names = await _broker_names()
    try:
        eq_assets = await equity_by_symbol()
    except Exception:
        eq_assets = {}
    out = []
    if broker:
        codes = [str(broker).strip()]
    else:
        codes = list(period_data["byBroker"].keys())
    for code in codes:
        by_stock = period_data["byBroker"].get(code)
        if not by_stock:
            continue
        stocks = []
        for symbol, agg in by_stock.items():
            amount = float(agg.get("buyAmount") or 0.0) + float(agg.get("sellAmount") or 0.0)
            qty = int(agg.get("buyQty") or 0) + int(agg.get("sellQty") or 0)
            rank_value = amount if by_key == "amount" else qty
            stocks.append({
                "symbol": symbol,
                "name": (eq_assets.get(symbol) or {}).get("name") or symbol,
                "buyQuantity": int(agg.get("buyQty") or 0),
                "sellQuantity": int(agg.get("sellQty") or 0),
                "buyAmount": float(agg.get("buyAmount") or 0.0),
                "sellAmount": float(agg.get("sellAmount") or 0.0),
                "totalQuantity": qty,
                "totalAmount": amount,
                "rankValue": rank_value,
            })
        stocks.sort(key=lambda s: s["rankValue"], reverse=True)
        out.append({
            "code": code,
            "name": names.get(code) or code,
            "rankBy": by_key,
            "period": p,
            "asOf": period_data.get("asOf"),
            "stocks": stocks[:5],
        })
    return ok({
        "period": p,
        "asOf": period_data.get("asOf"),
        "rankBy": by_key,
        "broker": str(broker).strip() if broker else None,
        "brokers": out,
    })


# --------------------------------------------------- active-brokers ----
@router.get("/active-brokers")
async def active_brokers(
    period: str | None = Query(default="1D", alias="period"),
    rankBy: str | None = Query(default="turnover", alias="rankBy"),
    top: str | None = Query(default="10", alias="top"),
):
    p = require_enum(period, _PERIODS, "period", default="1D", code="INVALID_TIME")
    by_key = require_enum(rankBy, {"turnover", "transactions"}, "rankBy", default="turnover", code="INVALID_SORT")
    top_n = require_top(top, default=10, maximum=100)
    period_data = await compute_period(p)
    names = await _broker_names()
    rows = []
    for code, agg in period_data["brokers"].items():
        r = _broker_totals_row(code, agg, names.get(str(code)))
        r["rankValue"] = r["totalAmount"] if by_key == "turnover" else r["totalTransactions"]
        rows.append(r)
    rows.sort(key=lambda r: r["rankValue"], reverse=True)
    rows = rows[:top_n]
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    return ok({
        "period": p,
        "asOf": period_data.get("asOf"),
        "rankBy": by_key,
        "top": top_n,
        "brokers": rows,
    })


# --------------------------------------------------- my-ip ----
@router.get("/my-ip")
async def my_ip(request: Request):
    fwd = request.headers.get("x-forwarded-for")
    ip = (fwd.split(",")[0].strip() if fwd else None) or (request.client.host if request.client else None) or "203.0.113.25"
    return ok({"ip": ip})
