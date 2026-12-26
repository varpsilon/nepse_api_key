"""Nepal timezone helpers."""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

NPT = ZoneInfo("Asia/Kathmandu")


def now_npt() -> datetime:
    return datetime.now(NPT)


def today_npt() -> str:
    return now_npt().strftime("%Y-%m-%d")


def current_year() -> int:
    return now_npt().year


def is_market_open() -> bool:
    """Heuristic trading-hours check.

    NEPSE trades Sunday–Thursday (English calendar) from 11:00 to 15:00 NPT.
    This is a local approximation that is only used to pick cache TTL — the
    upstream ``market-status`` endpoint remains the source of truth.
    """
    now = now_npt()
    # NEPSE trades Sunday-Thursday. Friday/Saturday are closed.
    if now.weekday() in (4, 5):
        return False
    day_start = datetime(now.year, now.month, now.day, 11, 0, tzinfo=NPT)
    day_end = datetime(now.year, now.month, now.day, 15, 0, tzinfo=NPT)
    return day_start <= now <= day_end


def previous_trading_days_from(dates_desc: list[str], n: int) -> list[str]:
    return dates_desc[:n]


def years_ago_date(anchor: str, years: int) -> str:
    d = datetime.strptime(anchor, "%Y-%m-%d")
    return (d.replace(year=d.year - years)).strftime("%Y-%m-%d")


def days_ago_date(anchor: str, days: int) -> str:
    d = datetime.strptime(anchor, "%Y-%m-%d")
    return (d - timedelta(days=days)).strftime("%Y-%m-%d")
