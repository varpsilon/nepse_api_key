"""Chart-like derivations: time windows, filtering and sorting helpers."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from ..errors import ApiError

TIME_RANGES: dict[str, int | None] = {
    "1W": 7,
    "1M": 30,
    "3M": 90,
    "6M": 180,
    "1Y": 365,
    "5Y": 1825,
    "ALL": None,
}


def normalize_time_window(time: str | None, *, default: str | None = "1Y", code: str = "INVALID_TIME") -> str | None:
    if time is None or time == "":
        return default
    vv = time.strip().upper()
    if vv not in TIME_RANGES:
        raise ApiError(400, code, f"time must be one of: {', '.join(sorted(TIME_RANGES))}")
    return vv


def window_cutoff(time: str | None) -> str | None:
    """Return an inclusive YYYY-MM-DD cutoff for the requested window (None = all)."""
    if time is None or time == "ALL":
        return None
    days = TIME_RANGES.get(time.upper())
    if days is None:
        return None
    return (datetime.now().date() - timedelta(days=days)).strftime("%Y-%m-%d")


def filter_window(rows: list[dict], time: str | None) -> list[dict]:
    cutoff = window_cutoff(time)
    if cutoff is None:
        return list(rows)
    return [r for r in rows if str(r.get("date") or "")[:10] >= cutoff]


def rows_to_chart_json(rows: list[dict], *, with_full: bool = True) -> list[dict]:
    out = []
    for r in rows:
        row = {
            "date": str(r.get("date") or "")[:10],
            "open": r.get("open"),
            "high": r.get("high"),
            "low": r.get("low"),
            "close": r.get("close"),
            "volume": r.get("volume"),
            "transactions": r.get("transactions"),
            "turnover": r.get("turnover"),
            "change": r.get("change"),
            "changePercent": r.get("changePercent"),
        }
        if with_full:
            row["averageTradedPrice"] = r.get("averageTradedPrice")
            row["fiftyTwoWeekHigh"] = r.get("fiftyTwoWeekHigh")
            row["fiftyTwoWeekLow"] = r.get("fiftyTwoWeekLow")
        out.append(row)
    return out
