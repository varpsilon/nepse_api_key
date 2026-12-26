"""Broker analysis computed from the public floorsheet.

This is intentionally NOT a reimplementation of the paid ``floorsheet-analysis``
endpoint. It merges public per-day floorsheet pages (ShareHub's public v1
floorsheet API) into broker-level and stock-level aggregates. 1D / 7D / 15D /
30D / 1Y periods are supported; 1Y may leave useful results empty on the very
first cold call while background warmup is in progress.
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
from .data import floorsheet_page, trading_dates

_PERIOD_DAYS = {"1D": 1, "7D": 7, "15D": 15, "30D": 30}
_VALID = ("1D", "7D", "15D", "30D", "1Y")

_locks: dict[str, asyncio.Lock] = {}
_mem: dict[str, dict] = {}


def _lock(date: str) -> asyncio.Lock:
    lock = _locks.get(date)
    if lock is None:
        lock = _locks[date] = asyncio.Lock()
    return lock


def _fresh_agg() -> dict:
    return {"buyQty": 0, "sellQty": 0, "buyAmount": 0.0, "sellAmount": 0.0, "buyTx": 0, "sellTx": 0}


def _merge_agg(dst: dict, src: dict) -> dict:
    for k in ("buyQty", "sellQty", "buyTx", "sellTx"):
        dst[k] = dst.get(k, 0) + src.get(k, 0)
    for k in ("buyAmount", "sellAmount"):
        dst[k] = dst.get(k, 0.0) + src.get(k, 0.0)
    return dst


def _aggregate_row(agg: dict, row: dict) -> None:
    buyer = str(row.get("buyerMemberId") or row.get("buyerBrokerId") or "").zfill(2) if isinstance(row.get("buyerMemberId"), int) else str(row.get("buyerMemberId") or row.get("buyerBrokerId") or "").strip()
    seller = str(row.get("sellerMemberId") or row.get("sellerBrokerId") or "").zfill(2) if isinstance(row.get("sellerMemberId"), int) else str(row.get("sellerMemberId") or row.get("sellerBrokerId") or "").strip()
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


def _normalize_code(code: Any) -> str:
    if code is None:
        return ""
    if isinstance(code, int):
        return str(code).zfill(2)
    return str(code).strip()


async def ensure_day_aggregate(date: str) -> dict:
    """Return the aggregate for one trading day (cached + disk persisted)."""
    settings = get_settings()
    lock = _lock(date)
    async with lock:
        cached = _mem.get(date)
        if cached is not None and cached.get("date") == date and date != today_npt():
            return cached
        # disk
        disk_path = _disk_path(settings, date)
        if settings.disk_cache and date != today_npt() and os.path.exists(disk_path):
            try:
                with open(disk_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if data.get("date") == date:
                    _mem[date] = data
                    return data
            except Exception:
                pass
        # fetch
        page0 = await floorsheet_page(date, 0, 500)
        pages = [page0]
        total_pages = int(page0.get("totalPages") or 0)
        if total_pages > 1:
            sem = asyncio.Semaphore(settings.fanout_concurrency)

            async def extra(i: int):
                async with sem:
                    return await floorsheet_page(date, i, 500)

            extras = await asyncio.gather(*[extra(i) for i in range(1, total_pages)])
            pages.extend(extras)
        agg = {"date": date, "totalTrades": 0, "totalAmount": 0.0, "totalQty": 0, "brokers": {}, "brokerStocks": {}}
        for p in pages:
            for row in p.get("content", []) or []:
                # normalize row buyer/seller
                row = dict(row)
                buyer = _normalize_code(row.get("buyerMemberId") or row.get("buyerBrokerId"))
                seller = _normalize_code(row.get("sellerMemberId") or row.get("sellerBrokerId"))
                row["buyerMemberId"] = buyer
                row["sellerMemberId"] = seller
                _aggregate_row(agg, row)
        if settings.disk_cache and date != today_npt():
            try:
                os.makedirs(os.path.dirname(disk_path), exist_ok=True)
                tmp = disk_path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(agg, f)
                os.replace(tmp, disk_path)
            except Exception:
                pass
        _mem[date] = agg
        # Free the raw page cache for historical days: the compact aggregate above
        # is all we need from now on. Keeps memory bounded on long periods (1Y).
        if date != today_npt():
            cache = get_cache()
            for pi in range(total_pages):
                cache.delete(f"floor:{date}:{pi}:500")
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
    brokers: dict[str, dict] = {}
    by_symbol: dict[str, dict[str, dict]] = {}
    by_broker: dict[str, dict[str, dict]] = {}
    total_trades = 0
    total_amount = 0.0
    total_qty = 0
    day_sem = asyncio.Semaphore(3)

    async def _ensure(d: str):
        async with day_sem:
            return await ensure_day_aggregate(d)

    # Fetch missing days in parallel (per-day locks + shared upstream semaphore bound total work).
    aggs = await asyncio.gather(*[_ensure(d) for d in selected])
    for agg in aggs:
        total_trades += int(agg.get("totalTrades") or 0)
        total_amount += float(agg.get("totalAmount") or 0.0)
        total_qty += int(agg.get("totalQty") or 0)
        for code, ba in agg.get("brokers", {}).items():
            merged = brokers.setdefault(code, _fresh_agg())
            _merge_agg(merged, ba)
        for code, stocks in agg.get("brokerStocks", {}).items():
            stocks_map = by_broker.setdefault(code, {})
            for symbol, sa in stocks.items():
                merged = stocks_map.setdefault(symbol, _fresh_agg())
                _merge_agg(merged, sa)
                sym_map = by_symbol.setdefault(symbol, {})
                merged2 = sym_map.setdefault(code, _fresh_agg())
                _merge_agg(merged2, sa)
    return {
        "period": period,
        "asOf": latest,
        "tradingDays": len(selected),
        "dates": selected,
        "totalTrades": total_trades,
        "totalAmount": total_amount,
        "totalQty": total_qty,
        "brokers": brokers,
        "byBroker": by_broker,
        "bySymbol": by_symbol,
    }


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
