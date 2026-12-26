"""Chart response builders."""
from __future__ import annotations

from typing import Any
from .charts import (filter_window, rows_to_chart_json, normalize_time_window, TIME_RANGES)
from .data import index_history, price_history
from .profile import company_profile_data


async def build_index_charts(symbol: str, time: str | None) -> dict:
    time_ = normalize_time_window(time)
    from .data import index_list
    indices = await index_list()
    idx = _match_index(indices, symbol)
    if idx is None:
        from ..errors import ApiError
        raise ApiError(400, "INVALID_SYMBOL", f"Unknown index '{symbol}'")
    history = await index_history(int(idx["id"]))
    rows = filter_window(history, time_)
    rows = sorted(rows, key=lambda r: str(r.get("date") or ""))
    as_of = str(history[0].get("date") or "")[:10] if history else None
    return {
        "symbol": idx.get("symbol"),
        "name": idx.get("name"),
        "isSubIndex": idx.get("isSubIndex"),
        "indexId": idx.get("id"),
        "time": time_,
        "asOf": as_of,
        "count": len(rows),
        "rows": rows_to_chart_json(rows, with_full=False),
    }


def _match_index(indices: list[dict], symbol: str):
    sym = str(symbol).strip().upper()
    for idx in indices:
        if str(idx.get("symbol") or "").upper() == sym:
            return idx
    for idx in indices:
        if str(idx.get("name") or "").upper() == sym:
            return idx
    return None


async def build_price_history(symbol: str, time: str | None) -> dict:
    time_ = normalize_time_window(time, default="ALL")
    sym = str(symbol).strip().upper()
    from ..errors import ApiError
    if not sym:
        raise ApiError(400, "INVALID_SYMBOL", "symbol is required")
    history = await price_history(sym)
    if not history:
        from ..errors import ApiError
        raise ApiError(400, "INVALID_SYMBOL", f"No price history for symbol '{sym}'")
    rows = filter_window(history, time_)
    rows = sorted(rows, key=lambda r: str(r.get("date") or ""))
    as_of = str(history[0].get("date") or "")[:10] if history else None
    return {
        "symbol": sym,
        "time": time_,
        "asOf": as_of,
        "count": len(rows),
        "rows": rows_to_chart_json(rows, with_full=True),
    }
