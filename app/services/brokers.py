"""Broker analysis computed from the public floorsheet.

This is intentionally NOT a reimplementation of the paid ``floorsheet-analysis``
endpoint. It merges public per-day floorsheet pages (ShareHub's public v1
floorsheet API) into broker-level and stock-level aggregates. 1D / 7D / 15D /
30D / 1Y periods are supported; the first 1Y call on a cold cache has to fetch
the older trading days and can take several minutes (the rest are warmed at
startup and reused from disk).

Memory is bounded: historical pages are never cached (folded into the daily
aggregate as they stream in), only the most recently used ``_MEM_MAX_DAYS``
daily aggregates stay in RAM, and completed period merges are cached with a
TTL so repeated requests are instant.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any
from datetime import datetime, timedelta

from ..cache import get_cache
from ..config import get_settings
from ..timeutils import today_npt
from .data import floorsheet_page, fresh_ttl, trading_dates

_PERIOD_DAYS = {"1D": 1, "7D": 7, "15D": 15, "30D": 30}
_VALID = ("1D", "7D", "15D", "30D", "1Y")

# Keep only the most recently used daily aggregates in memory; older days are
# reloaded from the disk cache when a period needs them. This bounds memory even
# for 1Y requests (~230 trading days).
_MEM_MAX_DAYS = 45

_locks: dict[str, asyncio.Lock] = {}
_mem: dict[str, dict] = {}


def _lock(date: str) -> asyncio.Lock:
    lock = _locks.get(date)
    if lock is None:
        lock = _locks[date] = asyncio.Lock()
    return lock


def _mem_get(date: str) -> dict | None:
    data = _mem.get(date)
    if data is not None:
        # refresh insertion order (most recently used last)
        _mem.pop(date, None)
        _mem[date] = data
    return data


def _mem_put(date: str, data: dict) -> None:
    _mem.pop(date, None)
    _mem[date] = data
    while len(_mem) > _MEM_MAX_DAYS:
        _mem.pop(next(iter(_mem)))


def _fresh_agg() -> dict:
    return {"buyQty": 0, "sellQty": 0, "buyAmount": 0.0, "sellAmount": 0.0, "buyTx": 0, "sellTx": 0}


def _merge_agg(dst: dict, src: dict) -> dict:
    for k in ("buyQty", "sellQty", "buyTx", "sellTx"):
        dst[k] = dst.get(k, 0) + src.get(k, 0)
    for k in ("buyAmount", "sellAmount"):
        dst[k] = dst.get(k, 0.0) + src.get(k, 0.0)
    return dst


def normalize_code(code: Any) -> str:
    """Canonical broker code: '49', '5' (leading zeros removed; ints and strings agree)."""
    if code is None:
        return ""
    s = str(code).strip()
    if s.isdigit():
        return str(int(s))
    return s


def _aggregate_row(agg: dict, row: dict) -> None:
    buyer = normalize_code(row.get("buyerMemberId") or row.get("buyerBrokerId"))
    seller = normalize_code(row.get("sellerMemberId") or row.get("sellerBrokerId"))
    symbol = str(row.get("stockSymbol") or row.get("symbol") or "").upper()
    qty = int(row.get("contractQuantity") or 0)
    amt = float(row.get("contractAmount") or 0.0)
    if not buyer and not seller:
        return
    for code in {buyer, seller}:
        if not code:
            continue
        b = agg["brokers"].setdefault(code, _fresh_agg())
        if code == buyer:
            b["buyQty"] += qty; b["buyAmount"] += amt; b["buyTx"] += 1
        if code == seller:
            b["sellQty"] += qty; b["sellAmount"] += amt; b["sellTx"] += 1
        if symbol and code:
            sb = agg["brokerStocks"].setdefault(code, {})
            sa = sb.setdefault(symbol, _fresh_agg())
            if code == buyer:
                sa["buyQty"] += qty; sa["buyAmount"] += amt; sa["buyTx"] += 1
            if code == seller:
                sa["sellQty"] += qty; sa["sellAmount"] += amt; sa["sellTx"] += 1
    agg["totalTrades"] = int(agg.get("totalTrades") or 0) + 1
    agg["totalAmount"] = float(agg.get("totalAmount") or 0.0) + amt
    agg["totalQty"] = int(agg.get("totalQty") or 0) + qty


async def ensure_day_aggregate(date: str) -> dict:
    """Return the aggregate for one trading day (cached + disk persisted)."""
    settings = get_settings()
    lock = _lock(date)
    async with lock:
        is_today = date == today_npt()
        cached = _mem_get(date)
        if cached is not None and cached.get("date") == date and not is_today:
            return cached
        # disk
        disk_path = _disk_path(settings, date)
        if settings.disk_cache and not is_today and os.path.exists(disk_path):
            try:
                with open(disk_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if data.get("date") == date:
                    _mem_put(date, data)
                    return data
            except Exception:
                pass
        # fetch: fold each page into the aggregate as soon as it arrives, so only
        # a handful of pages are alive at once (instead of a whole day's pages).
        # Historical pages bypass the shared cache entirely (use_cache=False);
        # today's pages stay cached so /floorsheet can reuse them.
        page0 = await floorsheet_page(date, 0, 500, use_cache=is_today)
        total_pages = int(page0.get("totalPages") or 0)
        agg = {"date": date, "totalTrades": 0, "totalAmount": 0.0, "totalQty": 0, "brokers": {}, "brokerStocks": {}}

        def add_page(page: dict) -> None:
            for row in page.get("content", []) or []:
                _aggregate_row(agg, row)

        add_page(page0)
        del page0
        if total_pages > 1:
            next_index = 1

            async def worker():
                nonlocal next_index
                while True:
                    i = next_index
                    next_index += 1
                    if i >= total_pages:
                        return
                    page = await floorsheet_page(date, i, 500, use_cache=is_today)
                    add_page(page)

            n_workers = max(1, min(settings.fanout_concurrency, total_pages - 1))
            await asyncio.gather(*[worker() for _ in range(n_workers)])

        if settings.disk_cache and not is_today:
            try:
                os.makedirs(os.path.dirname(disk_path), exist_ok=True)
                tmp = disk_path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(agg, f)
                os.replace(tmp, disk_path)
            except Exception:
                pass
        _mem_put(date, agg)
        return agg


def _disk_path(settings, date: str) -> str:
    return os.path.join(settings.cache_dir, "broker", f"{date}.json")


def _period_dates(period: str, dates: list[str]) -> list[str]:
    if period == "1Y":
        latest = datetime.strptime(dates[0], "%Y-%m-%d") if dates else None
        if latest is None:
            return []
        cutoff = (latest - timedelta(days=365)).strftime("%Y-%m-%d")
        return [d for d in dates if d >= cutoff]
    n = _PERIOD_DAYS.get(period, 1)
    return dates[:n]


async def compute_period(period: str) -> dict:
    """Merge every trading day in the requested period into one aggregate."""
    period = period.upper()
    if period not in _VALID:
        raise ValueError("unsupported period: %s" % period)
    dates = await trading_dates(500)
    if not dates:
        return _empty_period(period)
    latest = dates[0]
    selected = _period_dates(period, dates)

    async def build() -> dict:
        brokers: dict[str, dict] = {}
        by_symbol: dict[str, dict[str, dict]] = {}
        by_broker: dict[str, dict[str, dict]] = {}
        totals = {"trades": 0, "amount": 0.0, "qty": 0}

        def merge_day(agg: dict) -> None:
            totals["trades"] += int(agg.get("totalTrades") or 0)
            totals["amount"] += float(agg.get("totalAmount") or 0.0)
            totals["qty"] += int(agg.get("totalQty") or 0)
            for code, ba in agg.get("brokers", {}).items():
                _merge_agg(brokers.setdefault(code, _fresh_agg()), ba)
            for code, stocks in agg.get("brokerStocks", {}).items():
                stocks_map = by_broker.setdefault(code, {})
                for symbol, sa in stocks.items():
                    _merge_agg(stocks_map.setdefault(symbol, _fresh_agg()), sa)
                    sym_map = by_symbol.setdefault(symbol, {})
                    _merge_agg(sym_map.setdefault(code, _fresh_agg()), sa)

        # Bounded-concurrency pipeline: at most 3 days in flight, and each day's
        # aggregate is merged and released immediately (no big list of all days).
        queue: asyncio.Queue[str] = asyncio.Queue()
        for d in selected:
            queue.put_nowait(d)

        async def worker() -> None:
            while True:
                try:
                    d = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                agg = await ensure_day_aggregate(d)
                merge_day(agg)
                del agg

        tasks = [asyncio.create_task(worker()) for _ in range(max(1, min(3, len(selected))))]
        try:
            await asyncio.gather(*tasks)
        except BaseException:
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise

        return {
            "period": period,
            "asOf": latest,
            "tradingDays": len(selected),
            "dates": selected,
            "totalTrades": totals["trades"],
            "totalAmount": totals["amount"],
            "totalQty": totals["qty"],
            "brokers": brokers,
            "byBroker": by_broker,
            "bySymbol": by_symbol,
        }

    ttl = fresh_ttl() if latest == today_npt() else get_settings().history_ttl
    return await get_cache().get(f"broker-period:{period}:{latest}", build, ttl)


def _empty_period(period: str) -> dict:
    return {
        "period": period, "asOf": None, "tradingDays": 0, "dates": [],
        "totalTrades": 0, "totalAmount": 0.0, "totalQty": 0,
        "brokers": {}, "byBroker": {}, "bySymbol": {},
    }


async def warm_period(period: str, days: int) -> None:
    """Background warm-up: fetch the most recent N trading days."""
    dates = await trading_dates(500)
    selected = dates[:max(1, days)]
    day_sem = asyncio.Semaphore(3)

    async def _ensure(d: str):
        async with day_sem:
            try:
                await ensure_day_aggregate(d)
            except Exception:
                return
    await asyncio.gather(*[_ensure(d) for d in selected])
