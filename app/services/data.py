"""Low-level upstream fetchers with caching.

All fetchers return unwrapped ``data`` from ShareHub's public endpoints. They
use the shared in-memory cache, single-flight refresh and stale fallback, so
no matter which endpoint a client hits first, the upstream sees one request.
"""
from __future__ import annotations

import asyncio
import time
from typing import Any
from urllib.parse import urlencode

from ..config import get_settings
from ..cache import get_cache

from ..timeutils import is_market_open, today_npt
from ..upstream import get_json, get_text, unwrap_data
from ..rsc import extract_initial_data, extract_company_payload


def fresh_ttl() -> int:
    s = get_settings()
    return s.fresh_ttl(is_market_open())


def symbol_upper(s: str | None) -> str | None:
    if not s:
        return None
    return str(s).strip().upper()


# ---------------------------------------------------------------- market ----

async def market_home() -> dict:
    s = get_settings()

    async def fetch():
        return await get_json(s.IR + "/nepselive/home-page-data", label="home-page-data")

    return await get_cache().get("home", fetch, fresh_ttl())


async def market_status() -> dict:
    s = get_settings()

    async def fetch():
        return await get_json(s.vH + "/nepselive/market-status", label="market-status")

    return await get_cache().get("market-status", fetch, fresh_ttl())


async def today_prices() -> list[dict]:
    s = get_settings()

    async def fetch():
        d = await get_json(s.vH + "/nepselive/todays-price", label="todays-price")
        data = unwrap_data(d, "todays-price")
        rows = data if isinstance(data, list) else (data.get("content") if isinstance(data, dict) else [])
        if rows is None:
            rows = []
        return rows

    return await get_cache().get("today-prices", fetch, fresh_ttl())


# ---------------------------------------------------------------- stocks ----

async def mini_screener() -> list[dict]:
    s = get_settings()

    async def fetch():
        d = await get_json(s.CJ + "/security/mini-screener", label="mini-screener")
        data = unwrap_data(d, "mini-screener")
        return data if isinstance(data, list) else []

    return await get_cache().get("mini-screener", fetch, fresh_ttl())


async def active_equities() -> list[dict]:
    rows = await mini_screener()
    return [r for r in rows if r.get("activeStatus") == "A" and r.get("instrumentType") == "Equity"]


async def equity_by_symbol() -> dict[str, dict]:
    rows = await active_equities()
    return {r["symbol"].upper(): r for r in rows if r.get("symbol")}


# ---------------------------------------------------------------- indices ----

async def index_list() -> list[dict]:
    s = get_settings()

    async def fetch():
        d = await get_json(s.CJ + "/index", {"Page": 1, "Size": 100}, label="index-list")
        data = unwrap_data(d, "index-list")
        rows = data.get("content") if isinstance(data, dict) else data
        return rows if isinstance(rows, list) else []

    return await get_cache().get("index-list", fetch, 3600)


async def index_history(index_id: int) -> list[dict]:
    """Return the full history for one index (newest first, chronological is caller-sorted)."""
    s = get_settings()

    async def fetch():
        rows: list[dict] = []
        page = 1
        while page <= 12:
            d = await get_json(s.CJ + "/index/date-wise-data", {"IndexId": index_id, "Page": page, "Size": 500}, label="index-history")
            data = unwrap_data(d, "index-history")
            if not isinstance(data, dict):
                break
            content = data.get("content") or []
            rows.extend(content)
            if not data.get("hasNext") or len(content) < 500:
                break
            page += 1
        return rows

    return await get_cache().get(f"index-history:{index_id}", fetch, get_settings().history_ttl)


# ------------------------------------------------------------- companies ----

async def company_rows() -> list[dict]:
    s = get_settings()

    async def fetch():
        rows: list[dict] = []
        for page in (1, 2):
            d = await get_json(s.CJ + "/company", {"Page": page, "Size": 500}, label="companies")
            data = unwrap_data(d, "companies")
            if isinstance(data, dict):
                content = data.get("content") or []
                rows.extend(content)
            elif isinstance(data, list):
                rows.extend(data)
            if not isinstance(data, dict) or data.get("hasNext") is not True:
                break
        return rows

    return await get_cache().get("companies", fetch, 3600)


async def company_profile(symbol: str) -> dict | None:
    """RSC payload for a single company."""
    s = get_settings()
    sym = symbol_upper(symbol)
    if not sym:
        return None

    async def fetch():
        html = await get_text(s.upstream_host + f"/company/{sym}", {"_": str(int(time.time()))}, label="company-page")
        payload = extract_company_payload(html)
        return payload

    # no private helper to skip cache; keep ttl dynamic
    cached = await get_cache().get(f"company-page:{sym}", fetch, fresh_ttl())
    return cached


async def peers(symbol: str) -> list[dict]:
    s = get_settings()
    sym = symbol_upper(symbol)
    if not sym:
        return []

    async def fetch():
        d = await get_json(s.CJ + f"/security/peers/{sym}", label="peers")
        data = unwrap_data(d, "peers")
        return data if isinstance(data, list) else []

    return await get_cache().get(f"peers:{sym}", fetch, get_settings().history_ttl)


# ------------------------------------------------------------- fundamentals ----

async def fundamental_values(symbol: str) -> list[dict]:
    s = get_settings()
    sym = symbol_upper(symbol)
    if not sym:
        return []

    async def fetch():
        d = await get_json(s.CJ + f"/fundamental/values/{sym}", label="fundamental-values")
        data = unwrap_data(d, "fundamental-values")
        return data if isinstance(data, list) else []

    return await get_cache().get(f"fundamental-values:{sym}", fetch, 3600)


# --------------------------------------------------------------- dividends ----

async def dividends(params: dict) -> dict:
    s = get_settings()
    p = {k: v for k, v in params.items() if v is not None and v != ""}
    key = "dividends:" + urlencode(p)

    async def fetch():
        d = await get_json(s.CJ + "/dividend", p, label="dividends")
        data = unwrap_data(d, "dividends")
        return data if isinstance(data, dict) else {"content": [], "pageIndex": 1, "pageSize": 0, "totalItems": 0, "totalPages": 0}

    return await get_cache().get(key, fetch, fresh_ttl())


# -------------------------------------------------------------- holidays ----

async def holiday_calendar(year: int) -> list[dict]:
    s = get_settings()

    async def fetch():
        rows: list[dict] = []
        page = 1
        while page <= 12:
            d = await get_json(s.CJ + "/holiday", {"year": year, "Page": page, "Size": 500}, label="holidays")
            data = unwrap_data(d, "holidays")
            if isinstance(data, dict):
                rows.extend(data.get("content") or [])
                if not data.get("hasNext") or len(data.get("content") or []) < 500:
                    break
            elif isinstance(data, list):
                rows.extend(data)
                break
            page += 1
        return rows

    return await get_cache().get(f"holidays:{year}", fetch, 3600)


# ------------------------------------------------- public offerings IPO ----

async def public_offerings(params: dict) -> dict:
    s = get_settings()
    p = {k: v for k, v in params.items() if v is not None and v != ""}
    key = "public-offerings:" + urlencode(p)

    async def fetch():
        d = await get_json(s.CJ + "/public-offering", p, label="public-offerings")
        data = unwrap_data(d, "public-offerings")
        return data if isinstance(data, dict) else {"content": [], "pageIndex": 1, "pageSize": 0, "totalItems": 0, "totalPages": 0}

    return await get_cache().get(key, fetch, fresh_ttl())


# ------------------------------------------------------------ announcements ----

async def announcements(params: dict) -> dict:
    s = get_settings()
    p = {k: v for k, v in params.items() if v is not None and v != ""}
    key = "announcements:" + urlencode(p)

    async def fetch():
        d = await get_json(s.CJ + "/announcement", p, label="announcements")
        data = unwrap_data(d, "announcements")
        return data if isinstance(data, dict) else {"content": [], "pageIndex": 1, "pageSize": 0, "totalItems": 0, "totalPages": 0}

    return await get_cache().get(key, fetch, fresh_ttl())


# ------------------------------------------------------------- movers ----

async def movers(duration: str, mtype: str) -> dict:
    s = get_settings()
    key = f"movers:{duration}:{mtype}"

    async def fetch():
        d = await get_json(s.CJ + "/price-history/top-gainers-losers", {"duration": duration, "type": mtype}, label="movers")
        data = unwrap_data(d, "movers")
        return data if isinstance(data, dict) else {"content": [], "date": None}

    return await get_cache().get(key, fetch, fresh_ttl())


# ------------------------------------------------------ price history ----

async def price_history(symbol: str) -> list[dict]:
    s = get_settings()
    sym = symbol_upper(symbol)
    if not sym:
        return []

    async def fetch():
        rows: list[dict] = []
        page = 1
        while page <= 30:
            d = await get_json(s.CJ + "/price-history", {"Symbol": sym, "Page": page, "Size": 500}, label="price-history")
            data = unwrap_data(d, "price-history")
            if not isinstance(data, dict):
                break
            content = data.get("content") or []
            rows.extend(content)
            if not data.get("hasNext") or len(content) < 500:
                break
            page += 1
        return rows

    return await get_cache().get(f"price-history:{sym}", fetch, get_settings().history_ttl)


# ------------------------------------------------------ 52-week range ----

async def high_low_52w() -> list[dict]:
    s = get_settings()

    async def fetch():
        d = await get_json(s.CJ + "/price-history/52w-high-low", label="high-low-52w")
        data = unwrap_data(d, "52w-high-low")
        return data if isinstance(data, list) else []

    return await get_cache().get("high-low-52w", fetch, get_settings().history_ttl)


# -------------------------------------------------------- trading dates ----

async def trading_dates(count: int = 500) -> list[str]:
    """Return the latest trading days (descending, YYYY-MM-DD) from NEPSE index history."""
    s = get_settings()

    async def fetch():
        rows = await index_history(1)
        dates: list[str] = []
        for r in rows:
            d = str(r.get("date") or "")[:10]
            if d and d not in dates:
                dates.append(d)
            if len(dates) >= count:
                break
        return dates

    key = f"trading-dates:{count}"
    return await get_cache().get(key, fetch, get_settings().history_ttl)


# -------------------------------------------------------- index contribution ----

async def index_contribution(date: str | None, index_id: int | None) -> dict | None:
    s = get_settings()
    params: dict = {}
    if date:
        params["date"] = date
    if index_id is not None:
        params["indexId"] = index_id
    key = "index-contribution:" + urlencode(params)

    async def fetch():
        html = await get_text(s.upstream_host + "/nepse/index-contribution", {**params}, label="index-contribution")
        data = extract_initial_data(html, '"initialData":')
        return data

    return await get_cache().get(key, fetch, fresh_ttl())


# ----------------------------------------------------------- price-volume ----

def _parse_floorsheet(d: Any) -> dict:
    fs = d.get("floorsheets", d) if isinstance(d, dict) else {}
    if isinstance(fs, dict):
        return {
            "content": fs.get("content", []) or [],
            "totalElements": fs.get("totalElements", 0),
            "totalPages": fs.get("totalPages", 0),
            "totalAmount": d.get("totalAmount"),
            "totalQty": d.get("totalQty"),
            "totalTrades": d.get("totalTrades"),
        }
    return {"content": [], "totalElements": 0, "totalPages": 0, "totalAmount": 0, "totalQty": 0, "totalTrades": 0}


async def _fetch_floorsheet_page(date: str, page: int, page_size: int = 500) -> dict:
    s = get_settings()
    d = await get_json(s.vH + "/floorsheet", {"page": page, "pageSize": page_size, "date": date}, label="floorsheet")
    return _parse_floorsheet(d)


async def floorsheet_volume_by_symbol(date: str) -> dict[str, dict]:
    """Aggregate quantity/turnover per symbol for a day — used by price-volume."""
    key = f"day-volume:{date}"

    async def fetch():
        page0 = await _fetch_floorsheet_page(date, 0, 500)
        total_pages = int(page0.get("totalPages") or 0)
        totals: dict[str, dict] = {}

        def add_rows(rows: list[dict]) -> None:
            for row in rows:
                sym = str(row.get("stockSymbol") or row.get("symbol") or "").upper()
                if not sym:
                    continue
                t = totals.setdefault(sym, {"volume": 0, "turnover": 0.0, "transactions": 0})
                t["volume"] += int(row.get("contractQuantity") or 0)
                t["turnover"] += float(row.get("contractAmount") or 0.0)
                t["transactions"] += 1

        add_rows(page0.get("content") or [])
        if total_pages > 1:
            sem = asyncio.Semaphore(get_settings().fanout_concurrency)

            async def extra(i: int):
                async with sem:
                    p = await _fetch_floorsheet_page(date, i, 500)
                    add_rows(p.get("content") or [])
                    # page is dropped right after folding into totals (no cached pages)

            await asyncio.gather(*[extra(i) for i in range(1, total_pages)])
        return totals

    ttl = fresh_ttl() if date == today_npt() else 3600
    return await get_cache().get(key, fetch, ttl)


# ---------------------------------------------------------- floorsheet ----

async def floorsheet_page(date: str, page: int, page_size: int = 500, *, use_cache: bool = True) -> dict:
    if not use_cache:
        return await _fetch_floorsheet_page(date, page, page_size)
    ttl = fresh_ttl() if date == today_npt() else 3600

    async def fetch():
        return await _fetch_floorsheet_page(date, page, page_size)

    return await get_cache().get(f"floor:{date}:{page}:{page_size}", fetch, ttl)


async def floorsheet_day_meta(date: str) -> dict:
    s = get_settings()
    page0 = await floorsheet_page(date, 0, 500)
    return {"totalPages": page0.get("totalPages", 0), "totalElements": page0.get("totalElements", 0), "page0": page0}


# --------------------------------------------------------- brokers ----

async def brokers() -> list[dict]:
    s = get_settings()

    async def fetch():
        rows: list[dict] = []
        page = 1
        while page <= 12:
            d = await get_json(s.CJ + "/broker", {"Page": page, "Size": 500}, label="brokers")
            data = unwrap_data(d, "brokers")
            content = data.get("content") if isinstance(data, dict) else data
            if not isinstance(content, list):
                content = []
            rows.extend(content)
            if not isinstance(data, dict) or data.get("hasNext") is not True:
                break
            page += 1
        # merge mini-analysis analytics by code
        try:
            d2 = await get_json(s.CJ + "/broker/mini-analysis", label="broker-mini-analysis")
            data2 = unwrap_data(d2, "broker-mini-analysis")
            mini = {str(m.get("code")): m for m in (data2 if isinstance(data2, list) else []) if m.get("code")}
            merged: list[dict] = []
            for r in rows:
                mc = mini.get(str(r.get("code")))
                if not mc:
                    merged.append(r)
                    continue
                nr = dict(r)
                nr.update({
                    "thirtyDaysTurnover": mc.get("thirtyDaysTurnover"),
                    "latestTurnover": mc.get("latestTurnover"),
                    "totalBranches": mc.get("totalBranches"),
                    "averageRating": mc.get("averageRating"),
                    "totalRatings": mc.get("totalRatings"),
                    "averageShareTransferDays": mc.get("averageShareTransferDays"),
                    "averageCashDepositDays": mc.get("averageCashDepositDays"),
                    "slug": mc.get("slug"),
                    "tmsUrl": mc.get("tmsUrl") or r.get("tmsUrl"),
                })
                merged.append(nr)
            rows = merged
        except Exception:
            pass
        return rows

    return await get_cache().get("brokers", fetch, 3600)


async def mini_analysis_brokers() -> list[dict]:
    """Broker analytics (30-day turnover) without branches; used for active-brokers fallback."""
    s = get_settings()

    async def fetch():
        d = await get_json(s.CJ + "/broker/mini-analysis", label="broker-mini-analysis")
        data = unwrap_data(d, "broker-mini-analysis")
        return data if isinstance(data, list) else []

    return await get_cache().get("broker-mini-analysis", fetch, 3600)
