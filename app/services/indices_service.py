"""Index-level data and performance for the V2 root API."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from . import data as upstream
from .common import date_str, first_not_none, num, pct_change, round_or_none, safe_div
from .securities import compute_performance_from_rows
from .charts import normalize_time_window, window_cutoff
from . import market as mkt

_PERF_WINDOW_KEYS = ("1D", "1W", "1M", "3M", "6M", "1Y")


def _clean_index_rows(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        d = date_str(r.get("date"))
        close = num(r.get("close"))
        if not d or close is None:
            continue
        out.append({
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
        })
    out.sort(key=lambda r: r["date"])
    return out


async def index_history_clean(index_id: int) -> list[dict]:
    return _clean_index_rows(await upstream.index_history(index_id))


def _live_for_symbol(home: dict, symbol: str) -> dict:
    for row in (home or {}).get("indices") or []:
        if str(row.get("symbol") or "").upper() == symbol:
            return row
    for row in (home or {}).get("subIndices") or []:
        if str(row.get("symbol") or "").upper() == symbol:
            return row
    return {}


async def index_snapshot(ref: str) -> dict:
    idx = await mkt.resolve_index(ref)
    sym = str(idx.get("symbol") or "").upper()
    history = await index_history_clean(int(idx["id"]))
    home = await upstream.market_home()
    live = _live_for_symbol(home, sym)
    latest = history[-1] if history else None
    prev = history[-2] if len(history) >= 2 else None
    return {
        "symbol": sym,
        "name": idx.get("name"),
        "id": idx.get("id"),
        "nepseIndexId": idx.get("nepseIndexId"),
        "tmsSymbol": idx.get("tmsSymbol"),
        "isSubIndex": bool(idx.get("isSubIndex")),
        "sector": live.get("sector"),
        "currentValue": num(live.get("currentValue")) or (latest.get("close") if latest else None),
        "change": num(live.get("change")) or (latest.get("change") if latest else None),
        "changePercent": num(live.get("changePercent")) or (latest.get("changePercent") if latest else None),
        "open": latest.get("open") if latest else None,
        "high": latest.get("high") if latest else None,
        "low": latest.get("low") if latest else None,
        "close": latest.get("close") if latest else None,
        "turnover": latest.get("turnover") if latest else None,
        "volume": latest.get("volume") if latest else None,
        "transactions": latest.get("transactions") if latest else None,
        "asOf": date_str(latest.get("date")) if latest else None,
        "latestHistoryDate": date_str(latest.get("date")) if latest else None,
        "previousHistoryDate": date_str(prev.get("date")) if prev else None,
        "rows": history,
        "source": "index-history + home-page-data",
        "calculated": False,
    }


async def index_detail(ref: str) -> dict:
    snap = await index_snapshot(ref)
    prev_close = None
    if snap["currentValue"] is not None and snap["change"] is not None:
        prev_close = snap["currentValue"] - snap["change"]
    return {
        **snap,
        "previousClose": prev_close,
        "datetime": snap["close"],
        "source": "index-history + home",
        "note": "Constituents and weights are not published by NEPSE; see /indices/contributions for top index movers.",
    }


async def index_history(ref: str, *, time: str | None = "ALL", interval: str = "daily", from_date: str | None = None, to_date: str | None = None) -> dict:
    idx = await mkt.resolve_index(ref)
    time_ = normalize_time_window(time, default="ALL")
    rows = await index_history_clean(int(idx["id"]))
    cutoff = window_cutoff(time_)
    if cutoff:
        rows = [r for r in rows if r["date"] >= cutoff]
    if from_date:
        rows = [r for r in rows if r["date"] >= from_date]
    if to_date:
        rows = [r for r in rows if r["date"] <= to_date]
    from .securities import aggregate_history
    agg = aggregate_history(rows, interval) if interval != "daily" else [dict(r) for r in rows]
    return {
        "symbol": idx.get("symbol"),
        "name": idx.get("name"),
        "isSubIndex": bool(idx.get("isSubIndex")),
        "indexId": idx.get("id"),
        "time": time_,
        "interval": interval,
        "from": from_date or (agg[0]["date"] if agg else None),
        "to": to_date or (agg[-1]["date"] if agg else None),
        "asOf": agg[-1]["date"] if agg else None,
        "count": len(agg),
        "adjustedNote": None,
        "priceBasis": "raw_unadjusted",
        "adjustment": {
            "requested": False,
            "applied": False,
            "available": False,
            "note": "NEPSE index values are published as-is; no official adjustment factor time series is provided by upstream.",
        },
        "rows": agg,
    }


async def index_chart(ref: str, *, time: str | None = "1Y", interval: str = "daily") -> dict:
    hist = await index_history(ref, time=time, interval=interval)
    return {
        "symbol": hist["symbol"], "name": hist["name"], "isSubIndex": hist["isSubIndex"],
        "indexId": hist["indexId"], "time": hist["time"], "interval": hist["interval"],
        "asOf": hist["asOf"], "count": hist["count"],
        "priceBasis": "raw_unadjusted",
        "rows": hist["rows"],
    }


async def index_performance(ref: str) -> dict:
    snap = await index_snapshot(ref)
    perf = compute_performance_from_rows(snap["rows"])
    windows = {}
    for key, value in (perf.get("windows") or {}).items():
        if key in _PERF_WINDOW_KEYS or key == "YTD":
            windows[key] = value
    return {
        "symbol": snap["symbol"],
        "name": snap["name"],
        "isSubIndex": snap["isSubIndex"],
        "indexId": snap["id"],
        "asOf": perf.get("asOf"),
        "latestClose": perf.get("latestClose"),
        "currentValue": snap["currentValue"],
        "changePercent": snap["changePercent"],
        "priceBasis": "raw_unadjusted",
        "calculated": True,
        "official": False,
        "windows": windows,
    }


async def index_contributions(ref: str, *, date: str | None = None) -> dict:
    idx = await mkt.resolve_index(ref)
    sym = str(idx.get("symbol") or "").upper()
    from . import data as data_service
    from ..errors import ApiError

    data = await data_service.index_contribution(date, int(idx["id"]))
    if not isinstance(data, dict):
        raise ApiError(404, "NOT_FOUND", "Index contribution data not found")
    if date and str(data.get("date") or "")[:10] != date:
        raise ApiError(400, "INVALID_DATE", f"No contribution data for {date} on this index")
    pos = (data.get("positiveContributors") or {}).get("stocks") or []
    neg = (data.get("negativeContributors") or {}).get("stocks") or []
    constituents = []
    for row in pos:
        constituents.append({**row, "direction": "positive", "weightAvailable": False})
    for row in neg:
        constituents.append({**row, "direction": "negative", "weightAvailable": False})
    constituents.sort(key=lambda r: abs(num(r.get("contribution")) or 0), reverse=True)
    return {
        "symbol": idx.get("symbol"),
        "name": idx.get("name"),
        "isSubIndex": bool(idx.get("isSubIndex")),
        "indexId": idx.get("id"),
        "date": date_str(data.get("date")),
        "currentValue": num(data.get("currentValue")),
        "change": num(data.get("change")),
        "changePercent": num(data.get("changePercent")),
        "turnover": num(data.get("turnover")),
        "source": "index-contribution",
        "weightAvailable": False,
        "note": "Contribution percentages are computed shares of the index move; official constituent weights are not published in the public feed.",
        "positiveContributors": pos,
        "negativeContributors": neg,
        "constituents": constituents,
    }


async def sector_indices() -> list[dict]:
    home = await upstream.market_home()
    sub = home.get("subIndices") or []
    indices = await upstream.index_list()
    idx_map = {str(i.get("symbol") or "").upper(): i for i in indices}
    rows = []
    for s in sub:
        sym = str(s.get("symbol") or "").upper()
        idx = idx_map.get(sym) or {}
        rows.append({
            "indexId": idx.get("id"),
            "symbol": sym,
            "name": s.get("name") or idx.get("name"),
            "sector": s.get("sector"),
            "isSubIndex": True,
            "currentValue": num(s.get("currentValue")),
            "change": num(s.get("change")),
            "changePercent": num(s.get("changePercent")),
            "previousClose": round_or_none((num(s.get("currentValue")) - num(s.get("change"))) if (num(s.get("currentValue")) is not None and num(s.get("change")) is not None) else None, 4),
            "tmsSymbol": idx.get("tmsSymbol"),
        })
    return rows


async def index_summary_all() -> dict:
    indices = await upstream.index_list()
    home = await upstream.market_home()
    live = mkt._live_index_map(home)
    market = []
    sectors = []
    for idx in indices:
        sym = str(idx.get("symbol") or "").upper()
        l = live.get(sym) or {}
        entry = {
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
        }
        (market if not idx.get("isSubIndex") else sectors).append(entry)
    return {"marketIndices": market, "sectorIndices": sectors, "total": len(indices)}
