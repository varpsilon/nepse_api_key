"""Market-level aggregations for the V2 root API."""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any
from . import data as upstream
from . import securities as sec
from .common import (
    as_int, date_str, first_not_none, num, pct_change, raw, round_or_none,
    safe_div, today_date, validate_symbol,
)

INDEX_ALIASES = {
    "nepse": "NEPSE", "main": "NEPSE", "main-nepse": "NEPSE", "nepse-index": "NEPSE",
    "sensitive": "SENSITIVE", "sensitive-index": "SENSITIVE",
    "float": "FLOAT", "float-index": "FLOAT",
    "senfloat": "SENFLOAT", "sensitive-float": "SENFLOAT", "sensitive-float-index": "SENFLOAT",
    "banking": "BANKING", "commercial banks": "BANKING", "commercial-banks": "BANKING",
    "hotels": "HOTELS", "hotels and tourism": "HOTELS", "hotels-and-tourism": "HOTELS",
    "others": "OTHERS",
    "hydropower": "HYDROPOWER", "hydro-power": "HYDROPOWER", "hydro-power-index": "HYDROPOWER",
    "devbank": "DEVBANK", "development bank": "DEVBANK", "development-bank": "DEVBANK",
    "manufacture": "MANUFACTURE", "manufacturing": "MANUFACTURE", "manufacturing and processing": "MANUFACTURE", "manufacturing-and-processing": "MANUFACTURE",
    "nonlifeinsu": "NONLIFEINSU", "non-life-insurance": "NONLIFEINSU", "non life insurance": "NONLIFEINSU",
    "finance": "FINANCE",
    "trading": "TRADING",
    "microfinance": "MICROFINANCE", "micro-finance": "MICROFINANCE",
    "lifeinsu": "LIFEINSU", "life-insurance": "LIFEINSU", "life insurance": "LIFEINSU",
    "mutual": "MUTUAL", "mutual fund": "MUTUAL", "mutual-fund": "MUTUAL",
    "investment": "INVESTMENT",
}


def _norm_key(v: Any) -> str:
    return "".join(ch for ch in str(v or "").lower() if ch.isalnum())


async def index_map() -> dict[str, dict]:
    rows = await upstream.index_list()
    out: dict[str, dict] = {}
    for idx in rows:
        sym = str(idx.get("symbol") or "").upper()
        if sym:
            out[sym] = idx
    for alias, sym in INDEX_ALIASES.items():
        if sym in out and _norm_key(alias) not in out:
            out[_norm_key(alias)] = out[sym]
    for idx in rows:
        sym = str(idx.get("symbol") or "").upper()
        if sym:
            for label in (idx.get("name"), idx.get("tmsSymbol"), sym):
                if label:
                    out[_norm_key(label)] = idx
    return out


async def resolve_index(ref: str) -> dict:
    from ..errors import ApiError

    s = str(ref or "").strip()
    if not s:
        raise ApiError(400, "INVALID_SYMBOL", "index is required")
    m = await index_map()
    key = _norm_key(s)
    if key in m:
        return m[key]
    try:
        by_id = next((i for i in await upstream.index_list() if int(i.get("id")) == int(s)), None)
        if by_id:
            return by_id
    except Exception:
        pass
    raise ApiError(404, "NOT_FOUND", f"Unknown index '{ref}'")


def _live_index_map(home: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for row in (home or {}).get("indices") or []:
        out[str(row.get("symbol") or "").upper()] = row
    for row in (home or {}).get("subIndices") or []:
        sym = str(row.get("symbol") or "").upper()
        if sym and sym not in out:
            out[sym] = row
    return out


async def market_summary_data() -> dict:
    home = await upstream.market_home()
    summary = {str(x.get("name") or "").strip().lower(): x.get("value") for x in (home.get("marketSummary") or [])}
    indices_live = _live_index_map(home)
    stocks = await sec.active_equities_clean()
    live = {str(r.get("symbol") or "").upper(): r for r in (home.get("liveCompanyData") or [])}
    traded = sum(1 for r in home.get("liveCompanyData") or [] if num(r.get("totalTradeQuantity")))
    stock_summary = home.get("stockSummary") or {}
    total_listed = len(stocks)
    nepse_live = indices_live.get("NEPSE") or {}
    sensitive_live = indices_live.get("SENSITIVE") or {}
    float_live = indices_live.get("FLOAT") or {}
    senfloat_live = indices_live.get("SENFLOAT") or {}

    history = await upstream.index_history(1)
    history_rows = sorted([r for r in history if isinstance(r, dict) and r.get("date")], key=lambda r: str(r.get("date") or ""))
    prev_row = history_rows[-2] if len(history_rows) >= 2 else None
    latest_row = history_rows[-1] if history_rows else None

    status = home.get("marketStatus") or {}
    as_of = status.get("time")
    return {
        "asOf": as_of,
        "tradingDate": date_str(as_of),
        "marketOpen": bool(str(status.get("status") or "").lower().startswith(("open", "continue"))),
        "marketStatus": status,
        "totalTurnover": round_or_none(summary.get("total turnover rs:"), 2),
        "totalTradedShares": as_int(summary.get("total traded shares")),
        "totalTransactions": as_int(summary.get("total transactions")),
        "tradedCompanies": as_int(summary.get("total scrip trades")) or traded,
        "totalMarketCap": round_or_none(summary.get("total market capitalization rs:"), 2),
        "totalFloatMarketCap": round_or_none(summary.get("total float market capitalization rs:"), 2),
        "totalListedEquities": total_listed,
        "totalListedSecurities": total_listed + len([r for r in await sec.all_securities() if r.get("instrumentType") != "Equity"]),
        "advancingCompanies": as_int(stock_summary.get("advanced")),
        "decliningCompanies": as_int(stock_summary.get("declined")),
        "unchangedCompanies": as_int(stock_summary.get("unchanged")),
        "positiveCircuit": as_int(stock_summary.get("positiveCircuit")),
        "negativeCircuit": as_int(stock_summary.get("negativeCircuit")),
        "advanceDeclineRatio": round_or_none(safe_div(stock_summary.get("advanced"), stock_summary.get("declined")), 4),
        "indices": {
            "nepse": {
                "symbol": "NEPSE",
                "value": num(nepse_live.get("currentValue")),
                "change": num(nepse_live.get("change")),
                "changePercent": num(nepse_live.get("changePercent")),
            },
            "sensitive": {
                "symbol": "SENSITIVE",
                "value": num(sensitive_live.get("currentValue")),
                "change": num(sensitive_live.get("change")),
                "changePercent": num(sensitive_live.get("changePercent")),
            },
            "float": {
                "symbol": "FLOAT",
                "value": num(float_live.get("currentValue")),
                "change": num(float_live.get("change")),
                "changePercent": num(float_live.get("changePercent")),
            },
            "sensitiveFloat": {
                "symbol": "SENFLOAT",
                "value": num(senfloat_live.get("currentValue")),
                "change": num(senfloat_live.get("change")),
                "changePercent": num(senfloat_live.get("changePercent")),
            },
        },
        "lastTradingDay": {
            "date": date_str(latest_row.get("date")) if latest_row else None,
            "close": num(latest_row.get("close")) if latest_row else None,
            "changePercent": num(latest_row.get("changePercent")) if latest_row else None,
            "turnover": num(latest_row.get("turnover")) if latest_row else None,
            "volume": num(latest_row.get("volume")) if latest_row else None,
            "transactions": num(latest_row.get("transactions")) if latest_row else None,
        },
        "previousSession": {
            "date": date_str(prev_row.get("date")) if prev_row else None,
            "close": num(prev_row.get("close")) if prev_row else None,
            "changePercent": num(prev_row.get("changePercent")) if prev_row else None,
            "turnover": num(prev_row.get("turnover")) if prev_row else None,
            "volume": num(prev_row.get("volume")) if prev_row else None,
            "transactions": num(prev_row.get("transactions")) if prev_row else None,
        },
        "summaryRaw": home.get("marketSummary") or [],
        "stockSummary": stock_summary,
        "liveCompanyData": home.get("liveCompanyData") or [],
        "source": "sharehub-home-page-data/index-history",
    }


async def market_statistics_data() -> dict:
    home = await upstream.market_home()
    stocks = await sec.active_equities_clean()
    rows = await sec.all_securities()
    stock_summary = home.get("stockSummary") or {}
    by_status: dict[str, int] = {}
    for r in rows:
        by_status[str(r.get("activeStatus") or "?").upper()] = by_status.get(str(r.get("activeStatus") or "?").upper(), 0) + 1
    traded = sum(1 for r in home.get("liveCompanyData") or [] if num(r.get("totalTradeQuantity")))
    return {
        "asOf": (home.get("marketStatus") or {}).get("time"),
        "totalEquities": sum(1 for r in rows if r.get("instrumentType") == "Equity"),
        "activeEquities": sum(1 for r in rows if r.get("instrumentType") == "Equity" and str(r.get("activeStatus") or "").upper() == "A"),
        "tradedEquities": traded,
        "advancing": as_int(stock_summary.get("advanced")),
        "declining": as_int(stock_summary.get("declined")),
        "unchanged": as_int(stock_summary.get("unchanged")),
        "suspended": as_int(sum(1 for r in rows if str(r.get("activeStatus") or "").upper() == "S")),
        "inactive": as_int(sum(1 for r in rows if str(r.get("activeStatus") or "").upper() == "D")),
        "new": as_int(sum(1 for r in rows if str(r.get("activeStatus") or "").upper() == "N")),
        "positiveCircuit": as_int(stock_summary.get("positiveCircuit")),
        "negativeCircuit": as_int(stock_summary.get("negativeCircuit")),
        "advanceDeclineRatio": round_or_none(safe_div(stock_summary.get("advanced"), stock_summary.get("declined")), 4),
        "unchangedRatio": round_or_none(safe_div(stock_summary.get("unchanged"), stock_summary.get("advanced")), 4),
        "activeStatusMix": by_status,
    }


async def breadth_data() -> dict:
    stats = await market_statistics_data()
    adv = num(stats.get("advancing")) or 0.0
    dec = num(stats.get("declining")) or 0.0
    unch = num(stats.get("unchanged")) or 0.0
    return {
        "asOf": stats.get("asOf"),
        "advancing": as_int(stats.get("advancing")),
        "declining": as_int(stats.get("declining")),
        "unchanged": as_int(stats.get("unchanged")),
        "suspended": stats.get("suspended"),
        "advanceDeclineRatio": round_or_none(safe_div(adv, dec), 4),
        "declineAdvanceRatio": round_or_none(safe_div(dec, adv), 4),
        "unchangedRatio": round_or_none(safe_div(unch, adv + dec + unch), 4),
        "advancePercent": round_or_none(adv / (adv + dec + unch) * 100.0 if (adv + dec + unch) else None, 2),
        "declinePercent": round_or_none(dec / (adv + dec + unch) * 100.0 if (adv + dec + unch) else None, 2),
    }


async def indices_overview() -> list[dict]:
    home = await upstream.market_home()
    indices = await upstream.index_list()
    live = _live_index_map(home)
    out = []
    for idx in indices:
        sym = str(idx.get("symbol") or "").upper()
        l = live.get(sym) or {}
        out.append({
            "id": idx.get("id"),
            "nepseIndexId": idx.get("nepseIndexId"),
            "symbol": sym,
            "tmsSymbol": idx.get("tmsSymbol"),
            "name": idx.get("name"),
            "isSubIndex": bool(idx.get("isSubIndex")),
            "sector": l.get("sector"),
            "currentValue": num(l.get("currentValue")),
            "change": num(l.get("change")),
            "changePercent": num(l.get("changePercent")),
            "previousClose": round_or_none((num(l.get("currentValue")) - num(l.get("change"))) if (num(l.get("currentValue")) is not None and num(l.get("change")) is not None) else None, 4),
        })
    return out


async def sector_rows(limit: int | None = None) -> list[dict]:
    home = await upstream.market_home()
    sub = home.get("subIndices") or []
    indices = await upstream.index_list()
    idx_map = {str(i.get("symbol") or "").upper(): i.get("id") for i in indices}
    rows = await sec.active_equities_clean()
    by_sector: dict[str, list[dict]] = {}
    for r in rows:
        by_sector.setdefault(str(r.get("sector") or "").strip(), []).append(r)
    sub_out = []
    for s in sub:
        sector = str(s.get("sector") or "").strip()
        list_rows = by_sector.get(sector, [])
        sector_ids = {int(r.get("sectorId")) for r in list_rows if r.get("sectorId") is not None}
        sub_out.append({
            "symbol": s.get("symbol"),
            "indexId": idx_map.get(str(s.get("symbol") or "").upper()),
            "sectorId": next(iter(sector_ids), None),
            "name": s.get("name"),
            "sector": sector,
            "currentValue": num(s.get("currentValue")),
            "change": num(s.get("change")),
            "changePercent": num(s.get("changePercent")),
            "previousClose": round_or_none((num(s.get("currentValue")) - num(s.get("change"))) if (num(s.get("currentValue")) is not None and num(s.get("change")) is not None) else None, 4),
            "stockCount": len(list_rows),
            "advances": sum(1 for r in list_rows if num(r.get("change")) and r.get("change") > 0),
            "declines": sum(1 for r in list_rows if num(r.get("change")) and r.get("change") < 0),
            "unchanged": sum(1 for r in list_rows if num(r.get("change")) == 0),
            "turnover": round_or_none(sum(num(r.get("turnover")) or 0 for r in list_rows), 2),
            "volume": as_int(sum(num(r.get("volume")) or 0 for r in list_rows)),
            "transactions": as_int(sum(num(r.get("transactions")) or 0 for r in list_rows)),
            "marketCap": round_or_none(sum(num(r.get("marketCap")) or 0 for r in list_rows), 2),
        })
    if limit:
        sub_out = sub_out[:limit]
    return sub_out


async def heatmap_data() -> dict:
    home = await upstream.market_home()
    sub = home.get("subIndices") or []
    rows = await sec.active_equities_clean()
    by_sector: dict[str, list[dict]] = {}
    for r in rows:
        by_sector.setdefault(str(r.get("sector") or "").strip(), []).append(r)
    sectors_out = []
    for s in sub:
        sector = str(s.get("sector") or "").strip()
        list_rows = by_sector.get(sector, [])
        stocks = [{
            "symbol": r.get("symbol"), "name": r.get("name"), "iconUrl": r.get("iconUrl"),
            "ltp": round_or_none(r.get("ltp"), 4), "change": round_or_none(r.get("change"), 4),
            "changePercent": round_or_none(r.get("changePercent"), 4),
            "turnover": round_or_none(r.get("turnover"), 2), "volume": as_int(r.get("volume")),
            "transactions": as_int(r.get("transactions")), "marketCap": round_or_none(r.get("marketCap"), 2),
            "fiftyTwoWeekHigh": round_or_none(r.get("fiftyTwoWeekHigh"), 4),
            "fiftyTwoWeekLow": round_or_none(r.get("fiftyTwoWeekLow"), 4),
        } for r in list_rows]
        sectors_out.append({
            "symbol": s.get("symbol"), "name": s.get("name"), "sector": sector,
            "currentValue": num(s.get("currentValue")), "change": num(s.get("change")),
            "changePercent": num(s.get("changePercent")),
            "stockCount": len(list_rows),
            "advances": sum(1 for r in list_rows if num(r.get("change")) and r.get("change") > 0),
            "declines": sum(1 for r in list_rows if num(r.get("change")) and r.get("change") < 0),
            "unchanged": sum(1 for r in list_rows if num(r.get("change")) == 0),
            "turnover": round_or_none(sum(num(r.get("turnover")) or 0 for r in list_rows), 2),
            "volume": as_int(sum(num(r.get("volume")) or 0 for r in list_rows)),
            "transactions": as_int(sum(num(r.get("transactions")) or 0 for r in list_rows)),
            "marketCap": round_or_none(sum(num(r.get("marketCap")) or 0 for r in list_rows), 2),
            "stocks": stocks,
        })
    return {
        "asOf": (home.get("marketStatus") or {}).get("time"),
        "sectors": sectors_out,
        "totals": {
            "stockCount": len(rows),
            "volume": as_int(sum(num(r.get("volume")) or 0 for r in rows)),
            "turnover": round_or_none(sum(num(r.get("turnover")) or 0 for r in rows), 2),
            "marketCap": round_or_none(sum(num(r.get("marketCap")) or 0 for r in rows), 2),
        },
    }


async def price_volume_data() -> dict:
    from .data import floorsheet_volume_by_symbol, trading_dates

    dates = await trading_dates(2)
    if not dates:
        return {"asOf": None, "previousDate": None, "rows": []}
    latest, prev = dates[0], (dates[1] if len(dates) > 1 else None)
    rows = await sec.active_equities_clean()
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
        qty = as_int(r.get("volume")) or 0
        pq = as_int(p.get("volume")) or 0
        out.append({
            "symbol": sym, "name": r.get("name"), "sector": r.get("sector"),
            "ltp": round_or_none(r.get("ltp"), 4), "previousClose": round_or_none(r.get("previousClose"), 4),
            "change": round_or_none(r.get("change"), 4), "changePercent": round_or_none(r.get("changePercent"), 4),
            "volume": qty, "turnover": round_or_none(r.get("turnover"), 2),
            "transactions": as_int(r.get("transactions")), "marketCap": round_or_none(r.get("marketCap"), 2),
            "previousVolume": pq if prev else None,
            "previousTurnover": round_or_none(p.get("turnover"), 2) if prev else None,
            "previousTransactions": as_int(p.get("transactions")) if prev else None,
            "volumeChange": (qty - pq) if prev else None,
            "volumeChangePercent": round_or_none(pct_change(qty, pq), 4) if (prev and pq) else None,
        })
    out.sort(key=lambda r: str(r.get("symbol") or ""))
    return {"asOf": latest, "previousDate": prev, "rows": out}


async def calendar_data(year: int) -> dict:
    from .data import trading_dates

    trading = set(await trading_dates(500))
    holidays = await upstream.holiday_calendar(year)
    holiday_map = {date_str(h.get("date")): h for h in holidays if date_str(h.get("date"))}
    trading_dates_year = sorted([d for d in trading if d.startswith(f"{year}-")])
    events = []
    for d in range(365):  # unused guard
        pass
    rows = []
    start = datetime(year, 1, 1)
    for offset in range(366):
        dt = start + timedelta(days=offset)
        if dt.year != year:
            break
        iso = dt.strftime("%Y-%m-%d")
        weekday = dt.weekday()  # Monday=0
        if weekday in (4, 5):
            rows.append({"date": iso, "type": "weekend", "isTradingDay": False, "isHoliday": False, "description": None})
            continue
        if iso in holiday_map:
            rows.append({"date": iso, "type": "holiday", "isTradingDay": False, "isHoliday": True, "description": holiday_map[iso].get("description")})
            continue
        is_trading = iso in trading
        rows.append({"date": iso, "type": "trading" if is_trading else "projected", "isTradingDay": is_trading, "isHoliday": False, "description": None})
    trading_count = sum(1 for r in rows if r["isTradingDay"])
    holiday_count = sum(1 for r in rows if r["isHoliday"])
    return {
        "year": year,
        "timezone": "Asia/Kathmandu",
        "sessions": {
            "opensAt": "11:00",
            "closesAt": "15:00",
            "tradingDays": ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"],
            "sessionTimezone": "Asia/Kathmandu",
        },
        "tradingDays": trading_dates_year,
        "holidays": [{"date": date_str(h.get("date")), "description": h.get("description"), "isActive": bool(h.get("isActive"))} for h in holidays if date_str(h.get("date"))],
        "calendar": rows,
        "tradingDaysCount": trading_count,
        "holidayCount": holiday_count,
        "projectedDaysCount": sum(1 for r in rows if r["type"] == "projected"),
        "note": "Dates marked 'trading' come from upstream index history. Future projected days are calendar-derived and not official; verify with the exchange.",
    }


async def marcap_data() -> dict:
    home = await upstream.market_home()
    summary = {str(x.get("name") or "").strip().lower(): x.get("value") for x in (home.get("marketSummary") or [])}
    rows = await sec.all_securities()
    equities = [r for r in rows if r.get("instrumentType") == "Equity"]
    active = [r for r in equities if str(r.get("activeStatus") or "").upper() == "A" and not r.get("isPromoter")]
    by_sector: dict[str, dict] = {}
    for r in active:
        sector = str(r.get("sector") or "").strip() or "Unknown"
        entry = by_sector.setdefault(sector, {"sector": sector, "stockCount": 0, "listedShares": 0, "marketCap": 0.0, "floatCap": 0.0, "turnover": 0.0})
        entry["stockCount"] += 1
        entry["listedShares"] += as_int(r.get("listedShares")) or 0
        entry["marketCap"] += float(num(r.get("marketCap")) or 0.0)
        entry["floatCap"] += float(num(r.get("floatCap")) or 0.0)
        entry["turnover"] += float(num(r.get("turnover")) or 0.0)
    for entry in by_sector.values():
        entry["marketCap"] = round_or_none(entry["marketCap"], 2)
        entry["floatCap"] = round_or_none(entry["floatCap"], 2)
        entry["turnover"] = round_or_none(entry["turnover"], 2)
    sectors_out = sorted(by_sector.values(), key=lambda e: e["marketCap"] or 0, reverse=True)
    return {
        "asOf": (home.get("marketStatus") or {}).get("time"),
        "totalMarketCap": round_or_none(summary.get("total market capitalization rs:"), 2),
        "totalFloatMarketCap": round_or_none(summary.get("total float market capitalization rs:"), 2),
        "summableEquitiesMarketCap": round_or_none(sum(float(num(r.get("marketCap")) or 0.0) for r in equities), 2),
        "summableActiveEquitiesMarketCap": round_or_none(sum(float(num(r.get("marketCap")) or 0.0) for r in active), 2),
        "summableEquitiesFloatCap": round_or_none(sum(float(num(r.get("floatCap")) or 0.0) for r in equities), 2),
        "totalListedEquities": len(equities),
        "totalActiveEquities": len(active),
        "sectorBreakdown": sectors_out,
        "note": "Market caps come from upstream live summary and mini-screener. The summable total only covers securities with published marketCap in the latest snapshot.",
        "calculated": False,
    }


async def marcap_history_data(time: str = "1Y") -> dict:
    """Estimate historical market cap from the NEPSE index (clearly labelled)."""
    home = await upstream.market_home()
    summary = {str(x.get("name") or "").strip().lower(): x.get("value") for x in (home.get("marketSummary") or [])}
    latest_total = num(summary.get("total market capitalization rs:"))
    latest_float = num(summary.get("total float market capitalization rs:"))
    rows = sorted(
        [r for r in await upstream.index_history(1) if isinstance(r, dict) and num(r.get("close")) is not None],
        key=lambda r: str(r.get("date") or ""),
    )
    from .charts import normalize_time_window, window_cutoff
    time_ = normalize_time_window(time, default="1Y")
    cutoff = window_cutoff(time_)
    filtered = [r for r in rows if not cutoff or str(r.get("date") or "")[:10] >= cutoff]
    latest_close = num(filtered[-1].get("close")) if filtered else None
    out_rows = []
    for r in filtered:
        close = num(r.get("close"))
        est_total = None
        est_float = None
        if latest_close and latest_close > 0 and latest_total is not None:
            est_total = round_or_none(latest_total * close / latest_close, 2)
        if latest_close and latest_close > 0 and latest_float is not None:
            est_float = round_or_none(latest_float * close / latest_close, 2)
        out_rows.append({
            "date": date_str(r.get("date")),
            "nepseClose": close,
            "change": num(r.get("change")),
            "changePercent": num(r.get("changePercent")),
            "turnover": num(r.get("turnover")),
            "volume": num(r.get("volume")),
            "transactions": num(r.get("transactions")),
            "estimatedTotalMarketCap": est_total,
            "estimatedFloatMarketCap": est_float,
        })
    return {
        "time": time_,
        "asOf": out_rows[-1]["date"] if out_rows else None,
        "count": len(out_rows),
        "latestEstimatedTotalMarketCap": out_rows[-1]["estimatedTotalMarketCap"] if out_rows else None,
        "latestEstimatedFloatMarketCap": out_rows[-1]["estimatedFloatMarketCap"] if out_rows else None,
        "basis": "NEPSE-index-scaled estimate",
        "calculated": True,
        "official": False,
        "note": "Historical totals are not published by upstream. This estimate scales the latest official total market cap / float market cap by the NEPSE index ratio. Not an official NEPSE figure.",
        "rows": out_rows,
    }


async def market_overview_data() -> dict:
    home = await upstream.market_home()
    status = home.get("marketStatus") or {}
    return {
        "asOf": status.get("time"),
        "marketStatus": status,
        "marketSummary": home.get("marketSummary") or [],
        "indices": home.get("indices") or [],
        "subIndices": home.get("subIndices") or [],
        "stockSummary": home.get("stockSummary") or {},
        "topGainers": home.get("topGainers") or [],
        "topLosers": home.get("topLosers") or [],
        "topTurnover": home.get("topTurnover") or [],
        "topTradedShares": home.get("topTradedShares") or [],
        "topTransactions": home.get("topTransactions") or [],
        "demand": home.get("demand") or [],
        "supply": home.get("supply") or [],
        "summary": await market_summary_data(),
        "statistics": await market_statistics_data(),
        "breadth": await breadth_data(),
    }


async def market_status_data() -> dict:
    from .common import raw
    status = await raw("market-status")
    home = await upstream.market_home()
    market_status = home.get("marketStatus") or {}
    state = first_not_none(status.get("isOpen"), status.get("status"), market_status.get("status"), "UNKNOWN")
    as_of = first_not_none(status.get("asOf"), status.get("time"), market_status.get("time"))
    is_open = bool(str(state).upper().startswith(("OPEN", "CONTINUE", "PRE", "POST")))
    phase = (
        "closed" if str(state).upper() in ("CLOSE", "CLOSED") else
        "pre_open" if str(state).upper().startswith("PRE") else
        "continuous_trading" if str(state).upper().startswith("OPEN") else
        "post_market" if str(state).upper().startswith("POST") else
        "unknown"
    )
    return {
        "isOpen": is_open,
        "status": str(state).upper(),
        "phase": phase,
        "asOf": as_of,
        "lastUpdate": as_of,
        "tradingDate": date_str(as_of),
        "marketOpen": is_open,
        "sessions": {
            "tradingDays": ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"],
            "opensAt": "11:00",
            "closesAt": "15:00",
            "timezone": "Asia/Kathmandu",
        },
        "source": "market-status + home-page-data",
        "note": "Status is derived from upstream live feeds. 'continuous_trading' reflects an open/live state.",
    }
