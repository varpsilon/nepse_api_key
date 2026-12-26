"""Stock / security normalization, history, screeners and rankings."""
from __future__ import annotations

import asyncio
import math
from datetime import date, datetime, timedelta, timezone
from typing import Any

from ..cache import get_cache
from ..config import get_settings
from ..errors import ApiError
from ..timeutils import NPT, today_npt
from . import data as upstream
from .common import (
    as_int,
    cache_ttl,
    date_str,
    first_not_none,
    num,
    pct_change,
    raw,
    round_or_none,
    safe_div,
    today_date,
    validate_symbol,
)
from .charts import normalize_time_window, window_cutoff

_STATUS_INFO: dict[str, tuple[str, str]] = {
    "A": ("active", "Active"),
    "D": ("inactive", "Dormant / not actively traded"),
    "N": ("new", "New / not yet traded"),
    "S": ("suspended", "Suspended"),
    "I": ("inactive", "Inactive / irregular"),
    "M": ("merged", "Merged"),
}


def trading_status(code: Any) -> dict:
    raw_code = str(code or "").strip().upper()
    status, label = _STATUS_INFO.get(raw_code, ("unknown", "Unknown" if raw_code else "Unspecified"))
    return {"code": raw_code or None, "status": status, "label": label, "isActive": raw_code == "A"}


def security_id(row: dict | None) -> int | None:
    if not isinstance(row, dict):
        return None
    return as_int(first_not_none(row.get("nepseSecurityId"), row.get("securityId"), row.get("securityID")))


def _today_map(rows: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        sym = str(r.get("symbol") or "").upper()
        if sym:
            out[sym] = r
    return out


async def all_securities() -> list[dict]:
    """All securities from the upstream mini screener merged with today's prices."""
    return await upstream.mini_screener()


async def security_map() -> dict[str, dict]:
    return {str(r.get("symbol") or "").upper(): r for r in await all_securities() if r.get("symbol")}


async def get_security(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    row = (await security_map()).get(sym)
    if row is None:
        raise ApiError(400, "INVALID_SYMBOL", f"Unknown security symbol '{sym}'")
    return row


async def listed_equities(*, active_only: bool = False) -> list[dict]:
    rows = await all_securities()
    out = []
    for r in rows:
        if str(r.get("instrumentType") or "") != "Equity":
            continue
        if active_only and str(r.get("activeStatus") or "").upper() != "A":
            continue
        out.append(r)
    return out


async def active_equities_clean() -> list[dict]:
    rows = await listed_equities(active_only=True)
    return [r for r in rows if not r.get("isPromoter")]


def normalize_stock(row: dict, today: dict | None = None, extra: dict | None = None) -> dict:
    sym = str(row.get("symbol") or "").upper()
    t = today or {}
    e = extra or {}
    ltp = first_not_none(row.get("ltp"), t.get("lastUpdatedPrice"), t.get("closePrice"), e.get("ltp"))
    prev = first_not_none(row.get("previousClose"), t.get("previousDayClosePrice"), e.get("previousClose"))
    change = first_not_none(row.get("change"), e.get("change"))
    change_pct = first_not_none(row.get("changePercent"), e.get("changePercent"))
    if change_pct is None and ltp is not None and prev is not None and prev != 0:
        change_pct = round((ltp - prev) / prev * 100.0, 4)
    if change is None and ltp is not None and prev is not None:
        change = round(ltp - prev, 4)
    volume = first_not_none(row.get("volume"), t.get("totalTradedQuantity"), e.get("volume"))
    turnover = first_not_none(row.get("turnover"), t.get("totalTradedValue"), e.get("turnover"))
    transactions = first_not_none(row.get("transactions"), t.get("totalTrades"), e.get("transactions"))
    avg_price = first_not_none(t.get("averageTradedPrice"), safe_div(turnover, volume))
    market_cap = first_not_none(row.get("marketCap"), e.get("marketCap"))
    float_cap = first_not_none(row.get("floatCap"), e.get("floatCap"))
    listed_shares = first_not_none(row.get("listedShares"), e.get("listedShares"))
    public_shares = first_not_none(row.get("publicShares"), e.get("publicShares"))
    promoter_shares = first_not_none(row.get("promoterShares"), e.get("promoterShares"))
    float_shares = None
    if float_cap is not None and ltp not in (None, 0):
        float_shares = int(round(float(float_cap) / float(ltp)))
    elif row.get("floatSharePercent") is not None and listed_shares is not None:
        float_shares = int(round(float(listed_shares) * float(row.get("floatSharePercent") or 0) / 100.0))
    status = trading_status(row.get("activeStatus"))
    pbv = first_not_none(row.get("pricePerBookValue"), e.get("pricePerBookValue"))
    pe = first_not_none(row.get("peRatio"), e.get("peRatio"))
    eps = first_not_none(row.get("eps"), e.get("eps"))
    book_value = first_not_none(row.get("bookValue"), e.get("bookValue"))
    high52 = first_not_none(row.get("fiftyTwoWeekHigh"), t.get("fiftyTwoWeekHigh"), e.get("fiftyTwoWeekHigh"))
    low52 = first_not_none(row.get("fiftyTwoWeekLow"), t.get("fiftyTwoWeekLow"), e.get("fiftyTwoWeekLow"))
    return {
        "symbol": sym,
        "name": row.get("name") or t.get("securityName") or e.get("name"),
        "securityId": security_id(row) or security_id(t),
        "nepseSecurityId": security_id(row),
        "sector": row.get("sector") or e.get("sector"),
        "sectorId": row.get("sectorId") or e.get("sectorId"),
        "instrumentType": row.get("instrumentType"),
        "isPromoter": bool(row.get("isPromoter")),
        "group": row.get("group"),
        "activeStatus": row.get("activeStatus"),
        "tradingStatus": status["status"],
        "tradingStatusInfo": status,
        "ltp": round_or_none(ltp, 4),
        "lastTradedPrice": round_or_none(ltp, 4),
        "previousClose": round_or_none(prev, 4),
        "open": round_or_none(first_not_none(row.get("open"), t.get("openPrice"), e.get("open")), 4),
        "high": round_or_none(first_not_none(row.get("high"), t.get("highPrice"), e.get("high")), 4),
        "low": round_or_none(first_not_none(row.get("low"), t.get("lowPrice"), e.get("low")), 4),
        "close": round_or_none(first_not_none(t.get("closePrice"), ltp), 4),
        "change": round_or_none(change, 4),
        "changePercent": round_or_none(change_pct, 4),
        "volume": as_int(volume),
        "turnover": round_or_none(turnover, 2),
        "transactions": as_int(transactions),
        "averageTradedPrice": round_or_none(avg_price, 4),
        "marketCap": round_or_none(market_cap, 2),
        "floatCap": round_or_none(float_cap, 2),
        "peRatio": round_or_none(pe, 4),
        "pe": round_or_none(pe, 4),
        "pricePerBookValue": round_or_none(pbv, 4),
        "pbv": round_or_none(pbv, 4),
        "eps": round_or_none(eps, 4),
        "bookValue": round_or_none(book_value, 4),
        "netProfit": first_not_none(row.get("netProfit"), e.get("netProfit")),
        "oneYearYield": round_or_none(first_not_none(row.get("oneYearYield"), e.get("oneYearYield")), 4),
        "fiscalYear": first_not_none(row.get("fiscalYear"), e.get("fiscalYear")),
        "fundamentalPeriod": first_not_none(row.get("fundamentalPeriod"), e.get("fundamentalPeriod")),
        "listedShares": as_int(listed_shares),
        "publicShares": as_int(public_shares),
        "promoterShares": as_int(promoter_shares),
        "floatShares": as_int(float_shares),
        "paidUpCapital": first_not_none(row.get("paidUpCapital"), e.get("paidUpCapital")),
        "faceValue": first_not_none(row.get("faceValue"), e.get("faceValue")),
        "totalSharePercent": row.get("totalSharePercent"),
        "floatSharePercent": row.get("floatSharePercent"),
        "fiftyTwoWeekHigh": round_or_none(high52, 4),
        "fiftyTwoWeekLow": round_or_none(low52, 4),
        "lastUpdatedTime": first_not_none(row.get("lastUpdatedTime"), t.get("lastUpdatedTime"), e.get("lastUpdatedTime")),
        "businessDate": date_str(t.get("businessDate")),
        "iconUrl": first_not_none(row.get("iconUrl"), t.get("iconUrl"), e.get("iconUrl")),
    }


async def _profiles_for_symbols(symbols: list[str], concurrency: int | None = None) -> dict[str, dict]:
    s = get_settings()
    limit = max(1, min(int(concurrency or s.fanout_concurrency or 10), 16))
    sem = asyncio.Semaphore(limit)

    async def one(sym: str):
        async with sem:
            try:
                payload = await raw("company-profile", path=sym)
                return sym, payload if isinstance(payload, dict) else None
            except Exception:
                return sym, None

    results = await asyncio.gather(*(one(s) for s in symbols))
    return {sym: payload for sym, payload in results if payload}


async def _stock_profile_optional(sym: str) -> dict | None:
    try:
        return await upstream.company_profile(sym)
    except Exception:
        return None


async def stock_snapshot(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    rows = await security_map()
    row = rows.get(sym)
    if row is None:
        raise ApiError(400, "INVALID_SYMBOL", f"Unknown security symbol '{sym}'")
    today_rows = _today_map(await upstream.today_prices())
    today = today_rows.get(sym)
    profile = await _stock_profile_optional(sym)
    info = (profile or {}).get("generalInfo") or {}
    security = (profile or {}).get("securityData") or {}
    extra = {
        "name": info.get("name") or security.get("name"),
        "marketCap": info.get("marketCap"),
        "floatCap": info.get("floatCap"),
        "listedShares": info.get("listedShares"),
        "publicShares": info.get("publicShares"),
        "promoterShares": info.get("promoterShares"),
        "faceValue": info.get("faceValue"),
        "paidUpCapital": info.get("paidUpCapital"),
        "fiftyTwoWeekHigh": info.get("fiftyTwoWeekHigh"),
        "fiftyTwoWeekLow": info.get("fiftyTwoWeekLow"),
    }
    snap = normalize_stock(row, today, extra)
    snap.update(
        {
            "slug": security.get("slug"),
            "companyStatus": security.get("companyStatus"),
            "website": security.get("website"),
            "email": security.get("email"),
            "description": security.get("description"),
            "logoUrl": security.get("logoUrl"),
            "listingDate": info.get("listingDate"),
            "unlockingDate": info.get("unlockingDate"),
            "unlocked": info.get("unlocked"),
            "localShares": info.get("localShares"),
            "allTimeHigh": info.get("allTimeHigh"),
            "allTimeHighDate": info.get("allTimeHighDate"),
            "allTimeHighAdj": info.get("allTimeHighAdj"),
            "allTimeHighAdjDate": info.get("allTimeHighAdjDate"),
            "allTimeLow": info.get("allTimeLow"),
            "allTimeLowDate": info.get("allTimeLowDate"),
            "allTimeLowAdj": info.get("allTimeLowAdj"),
            "allTimeLowAdjDate": info.get("allTimeLowAdjDate"),
            "average120Days": info.get("average120Days"),
            "average180Days": info.get("average180Days"),
            "average120DaysAdj": info.get("average120DaysAdj"),
            "average180DaysAdj": info.get("average180DaysAdj"),
            "fiftyTwoWeekHighAdj": info.get("fiftyTwoWeekHighAdj"),
            "fiftyTwoWeekLowAdj": info.get("fiftyTwoWeekLowAdj"),
            "sectorCode": security.get("sectorCode"),
            "netWorthBasePrice": security.get("netWorthBasePrice"),
            "highRangeDpr": security.get("highRangeDpr"),
            "performanceValue": info.get("performanceValue"),
            "valuation": info.get("valuation"),
            "sectorContext": (profile or {}).get("sectorContext"),
            "dividendRightShareData": (profile or {}).get("dividendRightShareData") or {},
            "faqs": (profile or {}).get("faqs") or [],
            "titles": (profile or {}).get("titles") or {},
            "lastDividend": ((profile or {}).get("dividendRightShareData") or {}).get("lastDividend"),
            "lastRightShare": ((profile or {}).get("dividendRightShareData") or {}).get("lastRightShare"),
            "rangePositionPercent": (
                round((snap.get("ltp") - snap.get("fiftyTwoWeekLow")) / (snap.get("fiftyTwoWeekHigh") - snap.get("fiftyTwoWeekLow")) * 100.0, 4)
                if (snap.get("ltp") is not None and snap.get("fiftyTwoWeekHigh") is not None
                    and snap.get("fiftyTwoWeekLow") is not None and snap.get("fiftyTwoWeekHigh") > snap.get("fiftyTwoWeekLow"))
                else None
            ),
            "session": {
                "tradingDate": snap.get("businessDate") or date_str((profile or {}).get("todaysPriceData", {}).get("time")),
                "lastUpdatedTime": snap.get("lastUpdatedTime"),
                "lastTradedTime": (profile or {}).get("todaysPriceData", {}).get("time"),
                "openingTime": "11:00",
                "closingTime": "15:00",
                "timezone": "Asia/Kathmandu",
            },
        }
    )
    return snap


async def stock_quote(symbol: str) -> dict:
    snap = await stock_snapshot(symbol)
    keys = [
        "symbol", "name", "securityId", "sector", "instrumentType", "activeStatus", "tradingStatus",
        "ltp", "lastTradedPrice", "previousClose", "open", "high", "low", "close", "change", "changePercent",
        "volume", "turnover", "transactions", "averageTradedPrice", "marketCap", "floatCap",
        "peRatio", "pbv", "eps", "bookValue", "fiftyTwoWeekHigh", "fiftyTwoWeekLow",
        "lastUpdatedTime", "businessDate", "iconUrl",
    ]
    out = {k: snap.get(k) for k in keys}
    out["asOf"] = snap.get("lastUpdatedTime") or snap.get("businessDate")
    out["session"] = snap.get("session")
    return out


async def stock_ohlc(symbol: str) -> dict:
    snap = await stock_snapshot(symbol)
    return {
        "symbol": snap["symbol"],
        "name": snap.get("name"),
        "tradingDate": snap.get("businessDate"),
        "previousClose": snap.get("previousClose"),
        "open": snap.get("open"),
        "high": snap.get("high"),
        "low": snap.get("low"),
        "close": snap.get("close"),
        "ltp": snap.get("ltp"),
        "change": snap.get("change"),
        "changePercent": snap.get("changePercent"),
        "volume": snap.get("volume"),
        "turnover": snap.get("turnover"),
        "transactions": snap.get("transactions"),
        "averageTradedPrice": snap.get("averageTradedPrice"),
        "lastUpdatedTime": snap.get("lastUpdatedTime"),
        "session": snap.get("session"),
    }


def _clean_history_rows(rows: list[dict]) -> list[dict]:
    out: list[dict] = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        d = date_str(r.get("date"))
        if not d:
            continue
        close = num(r.get("close"))
        if close is None:
            continue
        out.append(
            {
                "date": d,
                "open": num(r.get("open")),
                "high": num(r.get("high")),
                "low": num(r.get("low")),
                "close": close,
                "volume": num(r.get("volume")),
                "transactions": num(r.get("transactions")),
                "turnover": num(r.get("turnover")),
                "change": num(r.get("change")),
                "changePercent": num(r.get("changePercent")),
                "averageTradedPrice": num(r.get("averageTradedPrice")),
                "fiftyTwoWeekHigh": num(r.get("fiftyTwoWeekHigh")),
                "fiftyTwoWeekLow": num(r.get("fiftyTwoWeekLow")),
            }
        )
    out.sort(key=lambda x: x["date"])
    return out


def _apply_date_range(
    rows: list[dict],
    *,
    time: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    default_time: str | None = None,
) -> tuple[list[dict], dict]:
    window = normalize_time_window(time, default=default_time)
    start = from_date
    end = to_date
    if start is None and window is not None:
        start = window_cutoff(window)
    out = []
    for r in rows:
        d = r["date"]
        if start and d < start:
            continue
        if end and d > end:
            continue
        out.append(r)
    return out, {"time": window, "from": start, "to": end}


def aggregate_history(rows: list[dict], interval: str = "daily") -> list[dict]:
    """Aggregate ascending daily OHLCV rows to daily / weekly / monthly."""
    if interval == "daily":
        out = []
        for r in rows:
            out.append(
                {
                    "date": r["date"],
                    "periodStart": r["date"],
                    "periodEnd": r["date"],
                    "open": round_or_none(r.get("open"), 4),
                    "high": round_or_none(r.get("high"), 4),
                    "low": round_or_none(r.get("low"), 4),
                    "close": round_or_none(r.get("close"), 4),
                    "volume": as_int(r.get("volume")),
                    "transactions": as_int(r.get("transactions")),
                    "turnover": round_or_none(r.get("turnover"), 2),
                    "averageTradedPrice": round_or_none(
                        first_not_none(r.get("averageTradedPrice"), safe_div(r.get("turnover"), r.get("volume"))), 4
                    ),
                    "change": round_or_none(r.get("change"), 4),
                    "changePercent": round_or_none(r.get("changePercent"), 4),
                }
            )
        return out

    groups: dict[str, list[dict]] = {}
    order: list[str] = []
    for r in rows:
        d = datetime.strptime(r["date"], "%Y-%m-%d").date()
        if interval == "weekly":
            iso = d.isocalendar()
            key = f"{iso.year}-W{iso.week:02d}"
        elif interval == "monthly":
            key = d.strftime("%Y-%m")
        else:
            key = r["date"]
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(r)

    out: list[dict] = []
    prev_close: float | None = None
    for key in order:
        g = groups[key]
        o = g[0].get("open")
        h = max((x["high"] for x in g if x.get("high") is not None), default=None)
        l = min((x["low"] for x in g if x.get("low") is not None), default=None)
        c = g[-1].get("close")
        vol = sum((x.get("volume") or 0) for x in g)
        txs = sum((x.get("transactions") or 0) for x in g)
        turn = sum((x.get("turnover") or 0) for x in g)
        chg = (c - prev_close) if (c is not None and prev_close not in (None, 0)) else None
        chg_pct = ((c / prev_close - 1.0) * 100.0) if (c is not None and prev_close not in (None, 0)) else None
        out.append(
            {
                "date": g[-1]["date"],
                "periodStart": g[0]["date"],
                "periodEnd": g[-1]["date"],
                "key": key,
                "open": round_or_none(o, 4),
                "high": round_or_none(h, 4),
                "low": round_or_none(l, 4),
                "close": round_or_none(c, 4),
                "volume": int(vol),
                "transactions": int(txs),
                "turnover": round_or_none(turn, 2),
                "averageTradedPrice": round_or_none(safe_div(turn, vol), 4),
                "change": round_or_none(chg, 4),
                "changePercent": round_or_none(chg_pct, 4),
            }
        )
        prev_close = c
    return out


async def stock_history(
    symbol: str,
    *,
    time: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    interval: str = "daily",
    adjusted: bool = False,
    default_time: str | None = "ALL",
) -> dict:
    sym = validate_symbol(symbol)
    rows = _clean_history_rows(await upstream.price_history(sym))
    if not rows:
        raise ApiError(400, "INVALID_SYMBOL", f"No price history for symbol '{sym}'")
    if from_date and to_date and from_date > to_date:
        raise ApiError(400, "INVALID_DATE", "from must be on or before to")
    filtered, meta = _apply_date_range(rows, time=time, from_date=from_date, to_date=to_date, default_time=default_time)
    agg = aggregate_history(filtered, interval)
    return {
        "symbol": sym,
        "interval": interval,
        "time": meta["time"],
        "from": meta["from"],
        "to": meta["to"],
        "adjusted": False,
        "adjustment": {
            "requested": bool(adjusted),
            "applied": False,
            "available": False,
            "priceBasis": "raw_unadjusted",
            "note": (
                "Upstream public price history is unadjusted. Bonus/right-share adjustment factors are not "
                "published as a time series, so adjusted and raw prices are never mixed."
            ),
        },
        "asOf": filtered[-1]["date"] if filtered else None,
        "count": len(agg),
        "sourceCount": len(filtered),
        "rows": agg,
    }


async def stock_chart(symbol: str, *, time: str | None = "1Y", interval: str = "daily") -> dict:
    data = await stock_history(symbol, time=time, interval=interval, default_time="1Y")
    return {
        "symbol": data["symbol"],
        "time": data["time"],
        "interval": data["interval"],
        "asOf": data["asOf"],
        "count": data["count"],
        "adjusted": False,
        "priceBasis": "raw_unadjusted",
        "rows": data["rows"],
    }


async def stock_52_week(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    rows = await security_map()
    row = rows.get(sym)
    if row is None:
        raise ApiError(400, "INVALID_SYMBOL", f"Unknown security symbol '{sym}'")
    today_rows = _today_map(await upstream.today_prices())
    snap = normalize_stock(row, today_rows.get(sym))
    high52 = snap.get("fiftyTwoWeekHigh")
    low52 = snap.get("fiftyTwoWeekLow")
    source = "mini-screener/todays-price"
    as_of = snap.get("businessDate")
    if high52 is None or low52 is None:
        try:
            hl = await upstream.high_low_52w()
            hr = next((x for x in hl if str(x.get("symbol") or "").upper() == sym), None)
            if hr:
                high52 = first_not_none(high52, num(hr.get("fiftyTwoWeekHigh")))
                low52 = first_not_none(low52, num(hr.get("fiftyTwoWeekLow")))
                as_of = date_str(hr.get("date")) or as_of
                source = "high-low-52w"
        except Exception:
            pass
    ltp = snap.get("ltp")
    position = None
    if ltp is not None and high52 is not None and low52 is not None and high52 > low52:
        position = round((ltp - low52) / (high52 - low52) * 100.0, 2)
    return {
        "symbol": sym,
        "name": snap.get("name"),
        "asOf": as_of,
        "ltp": ltp,
        "fiftyTwoWeekHigh": round_or_none(high52, 4),
        "fiftyTwoWeekLow": round_or_none(low52, 4),
        "distanceFromHighPercent": round_or_none(pct_change(ltp, high52), 4),
        "distanceFromLowPercent": round_or_none(pct_change(ltp, low52), 4),
        "rangePositionPercent": position,
        "source": source,
    }


async def stock_all_time(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    row = await get_security(sym)
    profile = await _stock_profile_optional(sym) or {}
    info = profile.get("generalInfo") or {}
    history: list[dict] = []
    high, low = info.get("allTimeHigh"), info.get("allTimeLow")
    high_date, low_date = info.get("allTimeHighDate"), info.get("allTimeLowDate")
    source = "company-profile"
    if high is None or low is None:
        history = await upstream.price_history(sym)
        clean = _clean_history_rows(history)
        if clean:
            hi_row = max(clean, key=lambda r: r["high"] if r.get("high") is not None else -math.inf)
            lo_row = min(clean, key=lambda r: r["low"] if r.get("low") is not None else math.inf)
            high = first_not_none(high, hi_row.get("high"))
            low = first_not_none(low, lo_row.get("low"))
            high_date = high_date or hi_row["date"]
            low_date = low_date or lo_row["date"]
            source = "price-history"
    return {
        "symbol": sym,
        "name": row.get("name") or info.get("name"),
        "asOf": today_npt(),
        "allTimeHigh": round_or_none(high, 4),
        "allTimeHighDate": date_str(high_date),
        "allTimeHighAdj": info.get("allTimeHighAdj"),
        "allTimeHighAdjDate": date_str(info.get("allTimeHighAdjDate")),
        "allTimeLow": round_or_none(low, 4),
        "allTimeLowDate": date_str(low_date),
        "allTimeLowAdj": info.get("allTimeLowAdj"),
        "allTimeLowAdjDate": date_str(info.get("allTimeLowAdjDate")),
        "source": source,
    }


def _ts_to_iso(ts: Any) -> str | None:
    x = num(ts)
    if x is None:
        return None
    if x > 1e12:
        x = x / 1000.0
    try:
        dt = datetime.fromtimestamp(x, timezone.utc)
        return dt.isoformat().replace("+00:00", "Z")
    except Exception:
        return None


async def stock_intraday(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    await get_security(sym)
    raw_ticks = await raw("intraday-graph", path=sym)
    ticks = raw_ticks if isinstance(raw_ticks, list) else []
    points = []
    for t in ticks:
        if not isinstance(t, dict):
            continue
        price = num(first_not_none(t.get("contractRate"), t.get("price"), t.get("rate")))
        qty = as_int(first_not_none(t.get("contractQuantity"), t.get("quantity")))
        ts = first_not_none(t.get("time"), t.get("timestamp"))
        iso = _ts_to_iso(ts)
        npt_iso = None
        if iso:
            try:
                dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(NPT)
                npt_iso = dt.isoformat()
            except Exception:
                pass
        points.append(
            {
                "timestamp": ts,
                "time": iso,
                "timeNpt": npt_iso,
                "price": price,
                "quantity": qty,
                "amount": round_or_none((price or 0) * (qty or 0), 2) if price is not None and qty is not None else None,
            }
        )
    points.sort(key=lambda p: (p.get("timestamp") is None, p.get("timestamp") or 0))
    prices = [p["price"] for p in points if p.get("price") is not None]
    total_qty = sum((p["quantity"] or 0) for p in points)
    total_amt = sum((p["amount"] or 0) for p in points)
    summary = None
    if points:
        summary = {
            "first": prices[0] if prices else None,
            "last": prices[-1] if prices else None,
            "high": max(prices) if prices else None,
            "low": min(prices) if prices else None,
            "vwap": round(total_amt / total_qty, 4) if total_qty else None,
            "totalQuantity": total_qty,
            "totalAmount": round(total_amt, 2),
            "ticks": len(points),
            "firstTime": points[0].get("time"),
            "lastTime": points[-1].get("time"),
        }
    return {
        "symbol": sym,
        "date": points[-1]["time"][:10] if points and points[-1].get("time") else None,
        "count": len(points),
        "summary": summary,
        "points": points,
    }


async def stock_trades(symbol: str, *, date: str | None = None, page: int = 1, size: int = 100) -> dict:
    from .floorsheet_ext import floorsheet_by_symbol

    return await floorsheet_by_symbol(symbol, date=date, page=page, size=size)


async def stock_price_volume(symbol: str, time: str | None = "1Y") -> dict:
    sym = validate_symbol(symbol)
    rows = _clean_history_rows(await upstream.price_history(sym))
    if not rows:
        raise ApiError(400, "INVALID_SYMBOL", f"No price history for symbol '{sym}'")
    filtered, meta = _apply_date_range(rows, time=time, default_time="1Y")
    out = []
    prev_vol = None
    prev_turn = None
    for r in filtered:
        avg = first_not_none(r.get("averageTradedPrice"), safe_div(r.get("turnover"), r.get("volume")))
        vol = r.get("volume")
        turn = r.get("turnover")
        out.append(
            {
                "date": r["date"],
                "close": round_or_none(r.get("close"), 4),
                "changePercent": round_or_none(r.get("changePercent"), 4),
                "volume": as_int(vol),
                "turnover": round_or_none(turn, 2),
                "transactions": as_int(r.get("transactions")),
                "averagePrice": round_or_none(avg, 4),
                "volumeChangePercent": round_or_none(pct_change(vol, prev_vol), 4) if prev_vol not in (None, 0) else None,
                "turnoverChangePercent": round_or_none(pct_change(turn, prev_turn), 4) if prev_turn not in (None, 0) else None,
                "upDay": (r.get("changePercent") or 0) > 0,
                "priceUpWithVolume": (r.get("changePercent") or 0) > 0 and (pct_change(vol, prev_vol) or 0) > 0,
            }
        )
        prev_vol, prev_turn = vol, turn
    vols = [r.get("volume") or 0 for r in out]
    closes = [r.get("close") or 0 for r in out]

    def corr(a: list[float], b: list[float]) -> float | None:
        n = min(len(a), len(b))
        if n < 3:
            return None
        a, b = a[:n], b[:n]
        ma = sum(a) / n
        mb = sum(b) / n
        num_ = sum((x - ma) * (y - mb) for x, y in zip(a, b))
        den = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
        return round(num_ / den, 4) if den else None

    return {
        "symbol": sym,
        "time": meta["time"],
        "asOf": out[-1]["date"] if out else None,
        "count": len(out),
        "summary": {
            "averageVolume": round(sum(vols) / len(vols), 2) if vols else None,
            "averageTurnover": round(sum((r.get("turnover") or 0) for r in out) / len(out), 2) if out else None,
            "priceVolumeCorrelation": corr(closes, vols),
            "totalVolume": sum(vols),
            "upDays": sum(1 for r in out if r["upDay"]),
            "downDays": sum(1 for r in out if (r.get("changePercent") or 0) < 0),
        },
        "rows": out,
    }


def _performance_windows() -> list[tuple[str, int | None]]:
    return [
        ("1D", 1),
        ("1W", 7),
        ("1M", 30),
        ("3M", 90),
        ("6M", 182),
        ("1Y", 365),
        ("3Y", 1095),
        ("5Y", 1825),
        ("YTD", None),
    ]


def compute_performance_from_rows(rows_asc: list[dict]) -> dict:
    """Compute historical returns from ascending OHLC rows with date/close."""
    if not rows_asc:
        return {"asOf": None, "latestClose": None, "windows": {}}
    latest = rows_asc[-1]
    latest_date = datetime.strptime(latest["date"], "%Y-%m-%d").date()
    latest_close = num(latest.get("close"))
    windows: dict[str, dict] = {}
    for name, days in _performance_windows():
        if name == "YTD":
            start_target = date(latest_date.year, 1, 1)
        else:
            start_target = latest_date - timedelta(days=days or 1)
        start_row = None
        for r in reversed(rows_asc):
            if datetime.strptime(r["date"], "%Y-%m-%d").date() <= start_target:
                start_row = r
                break
        if start_row is None:
            start_row = rows_asc[0]
        start_close = num(start_row.get("close"))
        chg = (latest_close - start_close) if (latest_close is not None and start_close is not None) else None
        pct = pct_change(latest_close, start_close)
        windows[name] = {
            "startDate": start_row["date"],
            "startClose": round_or_none(start_close, 4),
            "endDate": latest["date"],
            "endClose": round_or_none(latest_close, 4),
            "absoluteChange": round_or_none(chg, 4),
            "percentChange": round_or_none(pct, 4),
        }
    return {"asOf": latest["date"], "latestClose": round_or_none(latest_close, 4), "windows": windows}


async def stock_performance(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    rows = _clean_history_rows(await upstream.price_history(sym))
    if not rows:
        raise ApiError(400, "INVALID_SYMBOL", f"No price history for symbol '{sym}'")
    perf = compute_performance_from_rows(rows)
    return {
        "symbol": sym,
        "asOf": perf["asOf"],
        "latestClose": perf["latestClose"],
        "priceBasis": "raw_unadjusted",
        "calculated": True,
        "note": "Returns computed from raw unadjusted historical prices.",
        "windows": perf["windows"],
    }


async def stock_statistics(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    rows = _clean_history_rows(await upstream.price_history(sym))
    if not rows:
        raise ApiError(400, "INVALID_SYMBOL", f"No price history for symbol '{sym}'")
    closes = [r["close"] for r in rows]
    volumes = [r["volume"] or 0 for r in rows]
    highs = [r["high"] for r in rows if r.get("high") is not None]
    lows = [r["low"] for r in rows if r.get("low") is not None]
    last252 = rows[-252:]
    last30 = rows[-30:]
    last20 = rows[-20:]
    last60 = rows[-60:]

    def avg(nums: list[float]) -> float | None:
        return round(sum(nums) / len(nums), 4) if nums else None

    def std_annual(rows_subset: list[dict]) -> float | None:
        rets = []
        for prev, cur in zip(rows_subset, rows_subset[1:]):
            p = pct_change(cur["close"], prev["close"])
            if p is not None:
                rets.append(p / 100.0)
        if len(rets) < 2:
            return None
        m = sum(rets) / len(rets)
        var = sum((x - m) ** 2 for x in rets) / (len(rets) - 1)
        return round(math.sqrt(var) * math.sqrt(252) * 100.0, 4)

    def max_drawdown(rows_subset: list[dict]) -> float | None:
        peak = None
        mdd = 0.0
        for r in rows_subset:
            c = r["close"]
            if peak is None or c > peak:
                peak = c
            elif peak:
                dd = (c / peak - 1.0) * 100.0
                mdd = min(mdd, dd)
        return round(mdd, 4) if peak is not None else None

    avg_vol_20 = avg(volumes[-20:])
    return {
        "symbol": sym,
        "asOf": rows[-1]["date"],
        "sourceCount": len(rows),
        "latestClose": round_or_none(closes[-1], 4),
        "periodHigh": round_or_none(max(highs), 4) if highs else None,
        "periodLow": round_or_none(min(lows), 4) if lows else None,
        "allTimeHigh": round_or_none(max(highs), 4) if highs else None,
        "allTimeLow": round_or_none(min(lows), 4) if lows else None,
        "fiftyTwoWeekHigh": round_or_none(max((r["high"] for r in last252 if r.get("high") is not None), default=None), 4),
        "fiftyTwoWeekLow": round_or_none(min((r["low"] for r in last252 if r.get("low") is not None), default=None), 4),
        "averageVolume": {
            "5d": avg(volumes[-5:]),
            "20d": avg_vol_20,
            "30d": avg(volumes[-30:]),
            "60d": avg(volumes[-60:]),
            "252d": avg(volumes[-252:]),
        },
        "averageTurnover": {
            "20d": avg([r.get("turnover") or 0 for r in last20]),
            "60d": avg([r.get("turnover") or 0 for r in last60]),
        },
        "volatilityAnnualizedPercent": {
            "20d": std_annual(last20),
            "60d": std_annual(last60),
            "252d": std_annual(last252),
        },
        "maxDrawdownPercent": {
            "60d": max_drawdown(last60),
            "252d": max_drawdown(last252),
            "all": max_drawdown(rows),
        },
        "returns": compute_performance_from_rows(rows)["windows"],
        "volumeVs20dAveragePercent": round_or_none(pct_change(volumes[-1], avg_vol_20), 4) if avg_vol_20 else None,
        "calculated": True,
    }


async def resolve_sector_name(sector: str) -> str:
    target = str(sector or "").strip()
    if not target:
        return target
    lower = target.lower()
    try:
        home = await upstream.market_home()
        for s in home.get("subIndices") or []:
            sector_name = str(s.get("sector") or "").strip()
            if not sector_name:
                continue
            aliases = {
                lower,
                sector_name.lower(),
                str(s.get("name") or "").strip().lower(),
                str(s.get("symbol") or "").strip().lower(),
                str(s.get("name") or "").strip().lower().replace(" ", ""),
            }
            if lower in aliases:
                return sector_name
    except Exception:
        pass
    return target


async def stock_screener(
    *,
    sector: str | None = None,
    symbol: str | None = None,
    status: str | None = None,
    instrument_type: str | None = None,
    include_inactive: bool = False,
    promoter: bool | None = None,
    ltp_min: float | None = None,
    ltp_max: float | None = None,
    market_cap_min: float | None = None,
    market_cap_max: float | None = None,
    eps_min: float | None = None,
    eps_max: float | None = None,
    pe_min: float | None = None,
    pe_max: float | None = None,
    pb_min: float | None = None,
    pb_max: float | None = None,
    dividend_yield_min: float | None = None,
    dividend_yield_max: float | None = None,
    change_percent_min: float | None = None,
    change_percent_max: float | None = None,
    volume_min: float | None = None,
    volume_max: float | None = None,
    turnover_min: float | None = None,
    turnover_max: float | None = None,
    high_52w_min: float | None = None,
    high_52w_max: float | None = None,
    low_52w_min: float | None = None,
    low_52w_max: float | None = None,
    range_position_min: float | None = None,
    range_position_max: float | None = None,
    sort_by: str = "symbol",
    order: str = "asc",
    top: int | None = None,
    page: int = 1,
    size: int | None = None,
) -> dict:
    rows = await all_securities()
    today = _today_map(await upstream.today_prices())
    sector_target = await resolve_sector_name(sector) if sector else None
    sy = symbol.strip().upper() if symbol else None

    out: list[dict] = []
    for r in rows:
        inst = str(r.get("instrumentType") or "")
        if instrument_type:
            if inst.lower() != instrument_type.strip().lower():
                continue
        elif not include_inactive and status is None and promoter is None:
            # Default screener universe: listed equities.
            if inst != "Equity":
                continue
        if status:
            wanted = {s.strip().upper() for s in str(status).split(",") if s.strip()}
            if str(r.get("activeStatus") or "").upper() not in wanted:
                continue
        elif not include_inactive and not instrument_type:
            if str(r.get("activeStatus") or "").upper() != "A":
                continue
        if instrument_type is None and not include_inactive and status is None and promoter is None:
            if str(r.get("activeStatus") or "").upper() != "A":
                continue
        if promoter is not None and bool(r.get("isPromoter")) != promoter:
            continue
        if sector_target:
            if str(r.get("sector") or "").strip().lower() != sector_target.strip().lower():
                continue
        if sy and sy not in str(r.get("symbol") or "").upper() and sy not in str(r.get("name") or "").upper():
            continue
        n = normalize_stock(r, today.get(str(r.get("symbol") or "").upper()))
        ltp, high52, low52 = n.get("ltp"), n.get("fiftyTwoWeekHigh"), n.get("fiftyTwoWeekLow")
        pos = None
        if ltp is not None and high52 is not None and low52 is not None and high52 > low52:
            pos = (ltp - low52) / (high52 - low52) * 100.0
        n["rangePositionPercent"] = round_or_none(pos, 2)

        def outside(val: float | None, lo: float | None, hi: float | None) -> bool:
            if lo is not None:
                if val is None or val < lo:
                    return True
            if hi is not None:
                if val is None or val > hi:
                    return True
            return False

        if outside(n.get("ltp"), ltp_min, ltp_max):
            continue
        if outside(n.get("marketCap"), market_cap_min, market_cap_max):
            continue
        if outside(n.get("eps"), eps_min, eps_max):
            continue
        if outside(n.get("peRatio"), pe_min, pe_max):
            continue
        if outside(n.get("pricePerBookValue"), pb_min, pb_max):
            continue
        if outside(n.get("oneYearYield"), dividend_yield_min, dividend_yield_max):
            continue
        if outside(n.get("changePercent"), change_percent_min, change_percent_max):
            continue
        if outside(n.get("volume"), volume_min, volume_max):
            continue
        if outside(n.get("turnover"), turnover_min, turnover_max):
            continue
        if outside(high52, high_52w_min, high_52w_max):
            continue
        if outside(low52, low_52w_min, low_52w_max):
            continue
        if outside(pos, range_position_min, range_position_max):
            continue
        out.append(n)

    sort_map = {
        "symbol": "symbol",
        "ltp": "ltp",
        "change": "change",
        "changepercent": "changePercent",
        "marketcap": "marketCap",
        "eps": "eps",
        "pe": "peRatio",
        "pb": "pricePerBookValue",
        "pbv": "pricePerBookValue",
        "dividendyield": "oneYearYield",
        "oneyearyield": "oneYearYield",
        "volume": "volume",
        "turnover": "turnover",
        "transactions": "transactions",
        "range": "rangePositionPercent",
        "rangePosition": "rangePositionPercent",
    }
    key = sort_map.get(str(sort_by).replace("_", "").lower())
    if key is None:
        raise ApiError(400, "INVALID_SORT", f"sortBy must be one of: {', '.join(sorted(sort_map))}")
    order_norm = str(order or "asc").strip().lower()
    if order_norm not in ("asc", "desc"):
        raise ApiError(400, "INVALID_SORT", "order must be 'asc' or 'desc'")
    non_null = [r for r in out if num(r.get(key)) is not None or (key == "symbol" and r.get("symbol"))]
    nulls = [r for r in out if r not in non_null]
    if key == "symbol":
        non_null.sort(key=lambda r: str(r.get("symbol") or ""), reverse=(order_norm == "desc"))
    else:
        non_null.sort(key=lambda r: num(r.get(key)) if num(r.get(key)) is not None else -math.inf, reverse=(order_norm == "desc"))
    rows_sorted = non_null + nulls

    total = len(rows_sorted)
    if top is not None:
        rows_sorted = rows_sorted[:top]
        page = 1
        size = len(rows_sorted)
    elif size is not None:
        start = (page - 1) * size
        rows_sorted = rows_sorted[start:start + size]
    else:
        if page != 1:
            rows_sorted = rows_sorted[(page - 1) * 100:]
            size = 100
        else:
            page = 1
            size = total or 0
    pages = math.ceil(total / size) if size else 0
    return {
        "count": len(rows_sorted),
        "totalItems": total,
        "pageIndex": page,
        "pageSize": size or total,
        "totalPages": pages,
        "hasPrevious": page > 1 if size else False,
        "hasNext": page < pages if size else False,
        "sortBy": key,
        "order": order_norm,
        "filters": {
            "sector": sector_target,
            "symbol": sy,
            "status": status,
            "instrumentType": instrument_type,
            "includeInactive": include_inactive,
            "promoter": promoter,
            "ltpMin": ltp_min,
            "ltpMax": ltp_max,
            "marketCapMin": market_cap_min,
            "marketCapMax": market_cap_max,
            "epsMin": eps_min,
            "epsMax": eps_max,
            "peMin": pe_min,
            "peMax": pe_max,
            "pbMin": pb_min,
            "pbMax": pb_max,
            "dividendYieldMin": dividend_yield_min,
            "dividendYieldMax": dividend_yield_max,
            "changePercentMin": change_percent_min,
            "changePercentMax": change_percent_max,
            "volumeMin": volume_min,
            "volumeMax": volume_max,
            "turnoverMin": turnover_min,
            "turnoverMax": turnover_max,
            "high52Min": high_52w_min,
            "high52Max": high_52w_max,
            "low52Min": low_52w_min,
            "low52Max": low_52w_max,
            "rangePositionMin": range_position_min,
            "rangePositionMax": range_position_max,
        },
        "rows": rows_sorted,
    }


async def ranking_rows(
    *,
    metric: str,
    direction: str = "desc",
    top: int = 20,
    sector: str | None = None,
    positive_only: bool = False,
    negative_only: bool = False,
) -> dict:
    rows = await active_equities_clean()
    today = _today_map(await upstream.today_prices())
    sector_target = await resolve_sector_name(sector) if sector else None
    items = []
    metric_map = {
        "changepercent": "changePercent",
        "turnover": "turnover",
        "volume": "volume",
        "transactions": "transactions",
    }
    key = metric_map.get(metric.replace("_", "").lower(), metric)
    for r in rows:
        n = normalize_stock(r, today.get(str(r.get("symbol") or "").upper()))
        if sector_target and str(n.get("sector") or "").strip().lower() != sector_target.lower():
            continue
        val = num(n.get(key))
        if val is None:
            continue
        if positive_only and val <= 0:
            continue
        if negative_only and val >= 0:
            continue
        items.append(n)
    items.sort(key=lambda x: num(x.get(key)) or 0, reverse=(direction == "desc"))
    total = len(items)
    items = items[:top]
    for i, r in enumerate(items):
        r["rank"] = i + 1
        r["rankValue"] = r.get(key)
    return {"metric": key, "order": direction, "totalItems": total, "count": len(items), "sector": sector_target, "rows": items}


async def high_low_ranking(
    kind: str,
    *,
    tolerance_percent: float = 0.0,
    top: int = 50,
    sector: str | None = None,
) -> dict:
    hl = await upstream.high_low_52w()
    by_sym = await security_map()
    today = _today_map(await upstream.today_prices())
    sector_target = await resolve_sector_name(sector) if sector else None
    is_high = kind == "high"
    tol = max(0.0, float(tolerance_percent or 0.0)) / 100.0
    out = []
    for r in hl:
        sym = str(r.get("symbol") or "").upper()
        mini = by_sym.get(sym)
        if mini is None:
            continue
        n = normalize_stock(mini, today.get(sym))
        if sector_target and str(n.get("sector") or "").strip().lower() != sector_target.lower():
            continue
        ltp = first_not_none(n.get("ltp"), num(r.get("lastTradedPrice")))
        high = num(r.get("fiftyTwoWeekHigh"))
        low = num(r.get("fiftyTwoWeekLow"))
        if ltp is None or high is None or low is None or high <= 0 or low <= 0:
            continue
        if is_high:
            if ltp < high * (1.0 - tol):
                continue
            distance = (ltp / high - 1.0) * 100.0
            ratio = ltp / high
        else:
            if ltp > low * (1.0 + tol):
                continue
            distance = (ltp / low - 1.0) * 100.0
            ratio = ltp / low
        out.append(
            {
                "symbol": sym,
                "name": r.get("name") or n.get("name"),
                "ltp": round_or_none(ltp, 4),
                "change": round_or_none(first_not_none(n.get("change"), r.get("change")), 4),
                "changePercent": round_or_none(
                    first_not_none(n.get("changePercent"), r.get("changePercentage")), 4
                ),
                "fiftyTwoWeekHigh": round_or_none(high, 4),
                "fiftyTwoWeekLow": round_or_none(low, 4),
                "distancePercent": round_or_none(distance, 4),
                "ratio": round_or_none(ratio, 6),
                "volume": n.get("volume"),
                "turnover": n.get("turnover"),
                "sector": n.get("sector"),
                "asOf": date_str(r.get("date")),
                "iconUrl": n.get("iconUrl") or r.get("logo"),
            }
        )
    out.sort(key=lambda x: (x["ratio"] if is_high else -x["ratio"]), reverse=True)
    out = out[:top]
    for i, row in enumerate(out):
        row["rank"] = i + 1
    return {
        "type": f"52-week-{'highs' if is_high else 'lows'}",
        "tolerancePercent": tolerance_percent,
        "count": len(out),
        "rows": out,
    }


_ALL_TIME_CACHE_TTL = 6 * 3600


async def _all_time_scan() -> list[dict]:
    async def build() -> list[dict]:
        equities = await active_equities_clean()
        symbols = [str(r.get("symbol") or "").upper() for r in equities if r.get("symbol")]
        profiles = await _profiles_for_symbols(symbols)
        out = []
        for row in equities:
            sym = str(row.get("symbol") or "").upper()
            prof = profiles.get(sym) or {}
            info = prof.get("generalInfo") or {}
            out.append(
                {
                    "symbol": sym,
                    "name": row.get("name"),
                    "sector": row.get("sector"),
                    "ltp": row.get("ltp"),
                    "change": row.get("change"),
                    "changePercent": row.get("changePercent"),
                    "volume": row.get("volume"),
                    "turnover": row.get("turnover"),
                    "marketCap": row.get("marketCap"),
                    "allTimeHigh": info.get("allTimeHigh"),
                    "allTimeHighDate": date_str(info.get("allTimeHighDate")),
                    "allTimeLow": info.get("allTimeLow"),
                    "allTimeLowDate": date_str(info.get("allTimeLowDate")),
                    "iconUrl": row.get("iconUrl"),
                }
            )
        return out

    return await get_cache().get("v2:all-time-scan", build, _ALL_TIME_CACHE_TTL)


async def all_time_ranking(kind: str, *, tolerance_percent: float = 0.0, top: int = 50, sector: str | None = None) -> dict:
    scan = await _all_time_scan()
    sector_target = await resolve_sector_name(sector) if sector else None
    is_high = kind == "high"
    tol = max(0.0, float(tolerance_percent or 0.0)) / 100.0
    out = []
    for r in scan:
        if sector_target and str(r.get("sector") or "").strip().lower() != sector_target.lower():
            continue
        ltp = num(r.get("ltp"))
        high = num(r.get("allTimeHigh"))
        low = num(r.get("allTimeLow"))
        if ltp is None or high is None or low is None or high <= 0 or low <= 0:
            continue
        if is_high:
            if ltp < high * (1.0 - tol):
                continue
            ratio = ltp / high
            distance = (ratio - 1.0) * 100.0
        else:
            if ltp > low * (1.0 + tol):
                continue
            ratio = ltp / low
            distance = (ratio - 1.0) * 100.0
        out.append(
            {
                **{k: v for k, v in r.items() if k not in {"allTimeHighDate", "allTimeLowDate"}},
                "distancePercent": round_or_none(distance, 4),
                "ratio": round_or_none(ratio, 6),
                "asOf": r.get("allTimeHighDate") if is_high else r.get("allTimeLowDate"),
            }
        )
    out.sort(key=lambda x: (x["ratio"] if is_high else -x["ratio"]), reverse=True)
    out = out[:top]
    for i, row in enumerate(out):
        row["rank"] = i + 1
    return {
        "type": f"all-time-{'highs' if is_high else 'lows'}",
        "tolerancePercent": tolerance_percent,
        "count": len(out),
        "rows": out,
        "calculated": False,
        "note": "All-time highs/lows come from ShareHub company profile fundamentals; compared with the latest LTP.",
    }


def _percentile_ranks(values: list[tuple[str, float]], *, reverse: bool = False) -> dict[str, float]:
    ordered = sorted(values, key=lambda x: x[1], reverse=reverse)
    n = len(ordered)
    if n == 0:
        return {}
    if n == 1:
        return {ordered[0][0]: 100.0}
    return {key: round((n - 1 - i) / (n - 1) * 100.0, 4) if not reverse else round(i / (n - 1) * 100.0, 4) for i, (key, _) in enumerate(ordered)}


async def valuation_ranking(kind: str, *, top: int = 20, sector: str | None = None) -> dict:
    rows = await active_equities_clean()
    today = _today_map(await upstream.today_prices())
    sector_target = await resolve_sector_name(sector) if sector else None
    universe = []
    for r in rows:
        if sector_target and str(r.get("sector") or "").strip().lower() != sector_target.lower():
            continue
        n = normalize_stock(r, today.get(str(r.get("symbol") or "").upper()))
        if n.get("ltp") is None:
            continue
        if n.get("pricePerBookValue") is None and n.get("peRatio") is None:
            continue
        universe.append(n)

    def ranks_for(field: str, *, reverse: bool = False) -> dict[str, float]:
        vals = [(r["symbol"], float(r[field])) for r in universe if num(r.get(field)) is not None]
        ordered = sorted(vals, key=lambda x: x[1], reverse=reverse)
        n = len(ordered)
        if n == 0:
            return {}
        if n == 1:
            return {ordered[0][0]: 100.0}
        return {k: round((n - 1 - i) / (n - 1) * 100.0, 4) for i, (k, _) in enumerate(ordered)}

    if kind == "undervalued":
        pb_rank = ranks_for("pricePerBookValue", reverse=False)   # low P/B -> high score
        pe_rank = ranks_for("peRatio", reverse=False)             # low P/E -> high score
        y_rank = ranks_for("oneYearYield", reverse=True)          # high yield -> high score
        label = "Undervalued (computed)"
        methodology = "Composite percentile score of low P/B, low P/E and high dividend yield. Calculated interpretation, not an official NEPSE ranking."
    else:
        pb_rank = ranks_for("pricePerBookValue", reverse=True)    # high P/B -> high score
        pe_rank = ranks_for("peRatio", reverse=True)              # high P/E -> high score
        y_rank = ranks_for("oneYearYield", reverse=False)         # low yield -> high score
        label = "Overvalued (computed)"
        methodology = "Composite percentile score of high P/B, high P/E and low dividend yield. Calculated interpretation, not an official NEPSE ranking."

    scored = []
    for r in universe:
        sym = r["symbol"]
        parts = [m[sym] for m in (pb_rank, pe_rank, y_rank) if sym in m]
        if not parts:
            continue
        score = sum(parts) / len(parts)
        row = dict(r)
        row["valuationScore"] = round(score, 2)
        row["scoreComponents"] = {
            "pbPercentile": pb_rank.get(sym),
            "pePercentile": pe_rank.get(sym),
            "yieldPercentile": y_rank.get(sym),
        }
        scored.append(row)
    scored.sort(key=lambda x: x["valuationScore"], reverse=True)
    scored = scored[:top]
    for i, row in enumerate(scored):
        row["rank"] = i + 1
    return {
        "type": kind,
        "label": label,
        "calculated": True,
        "official": False,
        "methodology": methodology,
        "disclaimer": "Calculated interpretation from reported fundamentals and market prices — not investment advice.",
        "count": len(scored),
        "rows": scored,
    }


async def all_listed_stocks(*, sector: str | None = None, instrument_type: str | None = None, status: str | None = None, top: int | None = None) -> list[dict]:
    rows = await all_securities()
    today = _today_map(await upstream.today_prices())
    sector_target = await resolve_sector_name(sector) if sector else None
    statuses = {s.strip().upper() for s in str(status).split(",") if s.strip()} if status else None
    out = []
    for r in rows:
        if instrument_type and str(r.get("instrumentType") or "").lower() != instrument_type.lower():
            continue
        if sector_target and str(r.get("sector") or "").strip().lower() != sector_target.lower():
            continue
        if statuses and str(r.get("activeStatus") or "").upper() not in statuses:
            continue
        out.append(normalize_stock(r, today.get(str(r.get("symbol") or "").upper())))
    out.sort(key=lambda r: str(r.get("symbol") or ""))
    if top is not None:
        out = out[:top]
    return out
