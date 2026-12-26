"""Reference data and system information (V2)."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from . import data as upstream
from . import securities as sec
from . import market as mkt
from . import brokers_ext
from . import corporate_actions as corp_actions
from . import market as mkt_svc
from .common import as_int, date_str, first_not_none, num, round_or_none, safe_div, validate_symbol, today_date
from .raw_datasets import DATASET_MAP


async def sectors_directory() -> dict:
    home = await upstream.market_home()
    sub = home.get("subIndices") or []
    rows = await sec.active_equities_clean()
    counts: dict[str, int] = {}
    for r in rows:
        counts[str(r.get("sector") or "").strip()] = counts.get(str(r.get("sector") or "").strip(), 0) + 1
    sectors = []
    for s in sub:
        sector = str(s.get("sector") or "").strip()
        sectors.append({
            "symbol": s.get("symbol"),
            "name": s.get("name"),
            "sector": sector,
            "currentValue": num(s.get("currentValue")),
            "change": num(s.get("change")),
            "changePercent": num(s.get("changePercent")),
            "stockCount": counts.get(sector, 0),
        })
    return {"count": len(sectors), "sectors": sectors, "totalStocks": sum(counts.values())}


async def securities_directory(instrument_type: str | None = None, status: str | None = None, search: str | None = None, limit: int | None = None) -> dict:
    rows = await sec.all_securities()
    if instrument_type:
        rows = [r for r in rows if str(r.get("instrumentType") or "").lower() == instrument_type.strip().lower()]
    if status:
        wanted = {s.strip().upper() for s in str(status).split(",") if s.strip()}
        rows = [r for r in rows if str(r.get("activeStatus") or "").upper() in wanted]
    if search:
        q = search.strip().lower()
        rows = [r for r in rows if q in str(r.get("symbol") or "").lower() or q in str(r.get("name") or "").lower() or q in str(r.get("sector") or "").lower()]
    rows.sort(key=lambda r: str(r.get("symbol") or ""))
    total = len(rows)
    if limit:
        rows = rows[:limit]
    return {
        "count": len(rows),
        "totalItems": total,
        "securities": [{
            "symbol": r.get("symbol"),
            "name": r.get("name"),
            "nepseSecurityId": as_int(first_not_none(r.get("nepseSecurityId"), r.get("securityId"))),
            "instrumentType": r.get("instrumentType"),
            "sector": r.get("sector"),
            "sectorId": r.get("sectorId"),
            "activeStatus": r.get("activeStatus"),
            "tradingStatus": (r.get("activeStatus") or "").upper(),
            "ltp": round_or_none(r.get("ltp"), 4),
            "previousClose": round_or_none(r.get("previousClose"), 4),
            "change": round_or_none(r.get("change"), 4),
            "changePercent": round_or_none(r.get("changePercent"), 4),
            "marketCap": r.get("marketCap"),
            "floatCap": r.get("floatCap"),
            "listedShares": r.get("listedShares"),
            "faceValue": r.get("faceValue"),
            "isPromoter": r.get("isPromoter"),
            "iconUrl": r.get("iconUrl"),
            "lastUpdatedTime": r.get("lastUpdatedTime"),
        } for r in rows],
    }


async def companies_directory(sector: str | None = None, search: str | None = None, limit: int | None = None) -> dict:
    from .companies import companies_list
    data = await companies_list(sector=sector, search=search, size=None)
    rows = data.get("companies") or []
    total = len(rows)
    if limit:
        rows = rows[:limit]
    return {"count": len(rows), "totalItems": total, "companies": rows, "note": "Directory based on upstream company list merged with latest mini-screener."}


async def brokers_directory() -> dict:
    brokers = await brokers_ext.all_brokers()
    return {"count": len(brokers), "brokers": brokers}


async def instruments_directory() -> dict:
    rows = await sec.all_securities()
    buckets: dict[str, dict] = {}
    for r in rows:
        inst = str(r.get("instrumentType") or "").strip() or "Unknown"
        b = buckets.setdefault(inst, {"instrumentType": inst, "count": 0, "active": 0, "inactive": 0, "new": 0, "suspended": 0, "merged": 0})
        b["count"] += 1
        s = str(r.get("activeStatus") or "").upper()
        if s == "A":
            b["active"] += 1
        elif s == "D":
            b["inactive"] += 1
        elif s == "N":
            b["new"] += 1
        elif s == "S":
            b["suspended"] += 1
        elif s == "M":
            b["merged"] += 1
    out = sorted(buckets.values(), key=lambda b: b["count"], reverse=True)
    return {"count": len(out), "instruments": out, "note": "Instrument types as published upstream."}


async def holiday_calendar(year: int) -> dict:
    rows = await upstream.holiday_calendar(year)
    today = today_date().strftime("%Y-%m-%d")
    return {
        "year": year,
        "count": len(rows),
        "holidays": [{"id": as_int(r.get("id")), "date": date_str(r.get("date")), "description": r.get("description"), "isActive": bool(r.get("isActive")), "isPast": date_str(r.get("date")) < today if date_str(r.get("date")) else None} for r in rows],
    }


async def trading_calendar(year: int) -> dict:
    return await mkt_svc.calendar_data(year)


async def status_codes() -> dict:
    return {
        "trading": {
            "A": {"name": "Active", "description": "Listed and actively traded."},
            "D": {"name": "Dormant/Not Active", "description": "Listed but not actively traded in the latest snapshot."},
            "N": {"name": "New", "description": "New listing or not yet traded."},
            "S": {"name": "Suspended", "description": "Trade suspended."},
            "I": {"name": "Inactive", "description": "Inactive/irregular."},
            "M": {"name": "Merged", "description": "Merged/demerged into another security."},
        },
        "market": {
            "CLOSE": {"name": "Closed", "description": "Market is closed."},
            "OPEN": {"name": "Open", "description": "Market is trading."},
            "PRE_OPEN": {"name": "Pre-open", "description": "Pre-open phase."},
            "POST_MARKET": {"name": "Post-market", "description": "Post-market phase."},
        },
        "dividend": {
            "NotAnnounced": {"name": "Not Announced", "description": "Upstream status; announcement exists but is not final."},
            "Open": {"name": "Open", "description": "Book closure is open."},
            "Closed": {"name": "Closed", "description": "Book closure has closed."},
        },
        "offering": {
            "Proposed": {"name": "Proposed"},
            "ComingSoon": {"name": "Coming Soon"},
            "Open": {"name": "Open"},
            "Closed": {"name": "Closed"},
            "Active": {"name": "Active"},
        },
        "exchange": {
            "activeStatus": "A",
        },
    }


async def exchange_info() -> dict:
    rows = await sec.all_securities()
    companies = await upstream.company_rows()
    brokers = await brokers_ext.all_brokers()
    indices = await upstream.index_list()
    return {
        "name": "Nepal Stock Exchange Ltd. (NEPSE)",
        "country": "Nepal",
        "currency": "NPR",
        "timezone": "Asia/Kathmandu",
        "tradingDays": ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"],
        "session": {"opensAt": "11:00", "closesAt": "15:00", "timezone": "Asia/Kathmandu"},
        "listedSecurities": len(rows),
        "listedCompanies": len(companies),
        "listedBrokers": len(brokers),
        "totalIndices": len(indices),
        "marketCapTotal": None,
        "note": "Exchange metadata assembled from upstream public feeds; not an official NEPSE document.",
    }


async def data_sources() -> dict:
    return {
        "sources": [
            {"name": "ShareHub Public (data/api/v1)", "host": "sharehubnepal.com", "usedFor": "Companies, fundamentals, dividends, offerings, announcements, price history, indices, brokers, holidays, IPO/FPO/right/auction data, floorsheet v1"},
            {"name": "ShareHub Public (live/api/v2)", "host": "sharehubnepal.com", "usedFor": "Live home snapshot, sector indices, market summary"},
            {"name": "ShareHub Public (live/api/v1)", "host": "sharehubnepal.com", "usedFor": "Live prices, market depth, circuit setup, floorsheet v2, intraday graph"},
            {"name": "Arthakendra Public", "host": "arthakendra.com", "usedFor": "Stock news"},
            {"name": "ShareHub Public (account/api/v1)", "host": "sharehubnepal.com", "usedFor": "Public broker ratings/reviews"},
        ],
        "note": "All data is fetched from public websites; no paid ShareHub key is used.",
        "privateEndpointsExcluded": True,
    }


async def system_health() -> dict:
    from ..main import app  # noqa
    from ..timeutils import is_market_open
    from ..cache import get_cache
    from ..config import get_settings
    c = get_cache().stats()
    settings = get_settings()
    return {
        "status": "ok",
        "now": datetime.utcnow().isoformat() + "Z",
        "marketOpen": is_market_open(),
        "cache": c,
        "datasets": len(DATASET_MAP),
        "asOf": today_date().strftime("%Y-%m-%d"),
        "apiKeyRequired": bool(settings.require_key),
    }


async def system_status() -> dict:
    from ..timeutils import is_market_open
    from ..cache import get_cache
    from ..config import get_settings
    c = get_cache().stats()
    s = get_settings()
    return {
        "status": "ok",
        "marketOpen": is_market_open(),
        "cache": c,
        "cacheHitRatio": round_or_none(safe_div(c.get("hits"), (c.get("hits") or 0) + (c.get("misses") or 0)), 4) if c and (c.get("hits") or c.get("misses")) else None,
        "upstreamHosts": ["sharehubnepal.com", "arthakendra.com"],
        "apiKeyRequired": bool(s.require_key),
        "uptime": "in-process (single process; no per-host uptime tracking)",
        "degraded": False,
    }


async def system_freshness() -> dict:
    from ..timeutils import is_market_open
    from ..cache import get_cache
    c = get_cache().stats()
    try:
        status = await upstream.market_status()
    except Exception:
        status = None
    return {
        "marketOpen": is_market_open(),
        "asOf": status.get("asOf") if isinstance(status, dict) else None,
        "status": status.get("isOpen") if isinstance(status, dict) else None,
        "cache": c,
        "ttlPolicy": {
            "live": "20s during market hours / 300s when closed",
            "history": "10 minutes",
            "static": "1 hour",
        },
        "note": "Freshness is best-effort. Some datasets do not expose a last-updated timestamp and are approximated from upstream market status.",
    }


async def system_version() -> dict:
    return {
        "apiVersion": "2.0.0",
        "legacyCompatibility": "/data/api/v1/nepse-data",
        "rootApiVersion": "2.0.0",
        "modules": [
            "market", "indices", "stocks", "floorsheet", "brokers", "companies", "fundamentals",
            "financials", "dividends", "corporate-actions", "ipo", "fpo", "right-shares", "auctions",
            "debentures", "mutual-funds", "announcements", "news", "exchange", "market-depth",
            "history", "analytics", "indicators", "reference", "system", "ws", "auth", "account",
        ],
        "docsUrl": "/docs",
        "openapiUrl": "/openapi.json",
        "explorerUrl": "/explorer",
        "catalogUrl": "/catalog",
    }


async def system_coverage() -> dict:
    from .data import trading_dates
    dates = await trading_dates(500)
    start = dates[-1] if dates else None
    latest = dates[0] if dates else None
    return {
        "tradingDates": {
            "count": len(dates),
            "latest": latest,
            "earliest": start,
        },
        "index": {
            "symbol": "NEPSE",
            "historyAvailable": True,
            "source": "index-history",
        },
        "marketCap": {
            "available": True,
            "source": "home-page-data",
            "history": "estimated only (NEPSE-index-scaled estimate)",
        },
        "stockHistory": {
            "available": True,
            "source": "price-history",
            "adjusted": False,
            "note": "Public price history is raw and unadjusted.",
        },
        "floorsheet": {
            "available": True,
            "source": "floorsheet-v2/floorsheet-v1",
            "earliestAvailable": latest,
        },
        "brokers": {
            "available": True,
            "source": "broker-directory/broker-mini-analysis",
        },
        "fundamentalHistory": {
            "available": True,
            "source": "fundamental-values",
        },
        "note": "Coverage is expressed in terms of available upstream datasets, not a completeness guarantee.",
    }
