"""Announcements/news/exchange notices service (V2)."""
from __future__ import annotations

import math
import re
from datetime import datetime, timedelta
from typing import Any
from . import data as upstream
from .common import date_str, first_not_none, num, strip_html, validate_symbol
from .raw_datasets import DATASET_MAP, prepare_request
from .raw_service import fetch_raw_dataset
from .collection import query_items_from_mapping


def normalize_announcement(row: dict) -> dict:
    c = dict(row or {})
    details = c.get("details")
    summary = strip_html(details, 300) if details else None
    return {
        "id": as_int(c.get("id")) or c.get("id"),
        "title": c.get("title"),
        "subTitle": c.get("subTitle"),
        "symbol": str(c.get("symbol") or "").upper() or None,
        "securityName": c.get("securityName"),
        "company": c.get("securityName"),
        "iconUrl": c.get("iconUrl"),
        "category": c.get("category"),
        "source": c.get("source"),
        "type": c.get("type"),
        "publicationDate": date_str(c.get("announcementDate")),
        "announcementDate": c.get("announcementDate"),
        "effectiveDate": date_str(c.get("eventDate")),
        "eventDate": c.get("eventDate"),
        "isEvent": bool(c.get("isEvent")),
        "details": details,
        "summary": summary,
        "summaryGenerated": bool(summary),
        "originalSourceUrl": c.get("newsUrl") or c.get("attachmentUrl"),
        "attachmentUrl": c.get("attachmentUrl"),
        "newsUrl": c.get("newsUrl"),
        "attachmentUrls": [c.get("attachmentUrl")] if c.get("attachmentUrl") else [],
        "documentType": document_type(c.get("attachmentUrl")),
        "time": c.get("time"),
        "lastUpdated": c.get("announcementDate"),
    }


def as_int(v):
    from .common import as_int as _a
    return _a(v)


def document_type(url: str | None) -> str | None:
    if not url:
        return None
    s = str(url).lower().split("?")[0]
    for ext in (".pdf", ".doc", ".docx", ".jpg", ".jpeg", ".png", ".xls", ".xlsx", ".zip"):
        if s.endswith(ext):
            return ext.lstrip(".")
    return "unknown"


async def list_announcements(*, symbol: str | None = None, type: str | None = None, category: str | None = None, source: str | None = None, is_event: bool | None = None, date_from: str | None = None, date_to: str | None = None, search: str | None = None, page: int = 1, size: int = 20) -> dict:
    params: dict = {"Page": page, "Size": size}
    if symbol:
        params["Symbol"] = symbol
    if type:
        params["Type"] = type
    if category:
        params["Category"] = category
    if source:
        params["Source"] = source
    if is_event is not None:
        params["IsEvent"] = "true" if is_event else "false"
    if date_from:
        params["DateFrom"] = date_from
    if date_to:
        params["DateTo"] = date_to
    if search:
        return await _search_announcements(search, symbol=symbol, type=type, category=category, source=source, is_event=is_event, date_from=date_from, date_to=date_to, page=page, size=size)
    data = await upstream.announcements(params)
    content = data.get("content") or []
    rows = [normalize_announcement(r) for r in content]
    return {
        "pageIndex": int(data.get("pageIndex") or page),
        "pageSize": int(data.get("pageSize") or size),
        "totalItems": int(data.get("totalItems") or 0),
        "totalPages": int(data.get("totalPages") or (math.ceil(int(data.get("totalItems") or 0) / size) if size else 0)),
        "hasPrevious": bool(data.get("hasPrevious")),
        "hasNext": bool(data.get("hasNext")),
        "count": len(rows),
        "announcements": rows,
    }


async def _fetch_all_announcements():
    from ..cache import get_cache

    async def build():
        data = await upstream.announcements({"Page": 1, "Size": 500})
        total_pages = int(data.get("totalPages") or 1)
        rows = list(data.get("content") or [])
        for page in range(2, total_pages + 1):
            d = await upstream.announcements({"Page": page, "Size": 500})
            rows.extend(d.get("content") or [])
        return rows

    from ..config import get_settings
    from ..timeutils import is_market_open
    ttl = get_settings().fresh_ttl(is_market_open())
    return await get_cache().get("all-announcements", build, ttl)


def _matches(row: dict, q: str) -> bool:
    hay = " ".join([
        str(row.get("title") or ""),
        str(row.get("subTitle") or ""),
        str(row.get("details") or ""),
        str(row.get("securityName") or ""),
        str(row.get("symbol") or ""),
    ]).lower()
    return q.lower() in hay


async def _search_announcements(search: str, *, symbol=None, type=None, category=None, source=None, is_event=None, date_from=None, date_to=None, page=1, size=20) -> dict:
    rows = await _fetch_all_announcements()
    rows = [r for r in rows if _matches(r, search)]
    if symbol:
        rows = [r for r in rows if str(r.get("symbol") or "").upper() == symbol.upper()]
    if type:
        rows = [r for r in rows if str(r.get("type") or "") == type]
    if category:
        rows = [r for r in rows if str(r.get("category") or "") == category]
    if source:
        rows = [r for r in rows if str(r.get("source") or "") == source]
    if is_event is not None:
        rows = [r for r in rows if bool(r.get("isEvent")) == bool(is_event)]
    if date_from:
        rows = [r for r in rows if date_str(r.get("announcementDate")) and date_str(r.get("announcementDate")) >= date_from]
    if date_to:
        rows = [r for r in rows if date_str(r.get("announcementDate")) and date_str(r.get("announcementDate")) <= date_to]
    total = len(rows)
    start = (page - 1) * size
    page_rows = rows[start:start + size]
    return {
        "pageIndex": page,
        "pageSize": size,
        "totalItems": total,
        "totalPages": math.ceil(total / size) if size else 0,
        "hasPrevious": page > 1,
        "hasNext": start + size < total,
        "count": len(page_rows),
        "announcements": [normalize_announcement(r) for r in page_rows],
    }


async def find_announcement(identifier: int) -> dict:
    rows = await _fetch_all_announcements()
    target = str(identifier).strip()
    for r in rows:
        if str(r.get("id") or "") == target:
            return normalize_announcement(r)
    # fallback: direct upstream match by Symbol=NONE? not possible; rely on local.
    from ..errors import ApiError
    raise ApiError(404, "NOT_FOUND", f"Announcement {identifier} not found")


async def company_announcements(symbol: str, page: int = 1, size: int = 20) -> dict:
    sym = validate_symbol(symbol)
    return await list_announcements(symbol=sym, page=page, size=size)


async def nepse_announcements(page: int = 1, size: int = 20, category: str | None = None) -> dict:
    return await list_announcements(source="Nepse", category=category, page=page, size=size)


async def category_announcements(keywords: list[str], page: int = 1, size: int = 20, symbol: str | None = None) -> dict:
    rows = await _fetch_all_announcements()
    matches = []
    for r in rows:
        if symbol and str(r.get("symbol") or "").upper() != symbol.upper():
            continue
        hay = " ".join([str(r.get("title") or ""), str(r.get("subTitle") or ""), str(r.get("details") or "")]).lower()
        if any(re.search(rf"\b{re.escape(kw)}\b", hay, re.I) for kw in keywords):
            matches.append(r)
    total = len(matches)
    start = (page - 1) * size
    page_rows = matches[start:start + size]
    return {
        "pageIndex": page, "pageSize": size, "totalItems": total,
        "totalPages": math.ceil(total / size) if size else 0,
        "hasPrevious": page > 1, "hasNext": start + size < total,
        "count": len(page_rows),
        "announcements": [normalize_announcement(r) for r in page_rows],
    }


async def exchange_notices(page: int = 1, size: int = 20, category: str | None = None) -> dict:
    return await nepse_announcements(page=page, size=size, category=category)


async def exchange_circulars(page: int = 1, size: int = 20) -> dict:
    return await nepse_announcements(page=page, size=size, category="Nepse Circular")


def _norm_news_row(row: dict) -> dict:
    c = dict(row or {})
    return {
        "id": c.get("id"),
        "title": c.get("title"),
        "summary": c.get("summary"),
        "imageUrl": c.get("imageUrl"),
        "publishedDate": c.get("publishedDate"),
        "timeAgo": c.get("timeAgo"),
        "stockSymbols": c.get("stockSymbols") or [],
        "language": c.get("language"),
        "source": "Arthakendra",
        "originalUrl": None,
    }


async def _fetch_raw_news(company_symbol: str | None = None, search: str | None = None, page: int = 1, limit: int = 20) -> dict:
    spec = DATASET_MAP["stock-news"]
    params: dict = {"page": page, "limit": limit}
    if company_symbol:
        params["companySymbol"] = company_symbol
    if search:
        params["search"] = search
    prepared = prepare_request(spec, query_items=query_items_from_mapping(params))
    return await fetch_raw_dataset(spec, prepared)


async def list_news(page: int = 1, size: int = 20, symbol: str | None = None, search: str | None = None) -> dict:
    data = await _fetch_raw_news(symbol, search, page, size)
    content = data.get("content") or []
    rows = [_norm_news_row(r) for r in content]
    return {
        "pageIndex": int(data.get("pageIndex") or page),
        "pageSize": int(data.get("pageSize") or size),
        "totalItems": int(data.get("totalItems") or 0),
        "totalPages": int(data.get("totalPages") or 0),
        "hasPrevious": bool(data.get("hasPrevious")),
        "hasNext": bool(data.get("hasNext")),
        "count": len(rows),
        "news": rows,
    }


async def find_news_by_id(identifier: int) -> dict:
    from ..errors import ApiError
    data = await _fetch_raw_news(None, None, 1, 500)
    target = str(identifier).strip()
    for r in data.get("content") or []:
        if str(r.get("id") or "") == target:
            return _norm_news_row(r)
    # paginate fallback
    if int(data.get("totalPages") or 1) > 1:
        for page in range(2, int(data.get("totalPages") or 1) + 1):
            d = await _fetch_raw_news(None, None, page, 500)
            for r in d.get("content") or []:
                if str(r.get("id") or "") == target:
                    return _norm_news_row(r)
    raise ApiError(404, "NOT_FOUND", f"News item {identifier} not found")


async def news_alerts(page: int = 1, size: int = 20, symbol: str | None = None, severity: str | None = None, category: str | None = None) -> dict:
    spec = DATASET_MAP["stock-actions"]
    params: dict = {"Page": page, "Size": size}
    if symbol:
        params["Symbol"] = symbol
    if severity:
        params["Severity"] = severity
    if category:
        params["Category"] = category
    prepared = prepare_request(spec, query_items=query_items_from_mapping(params))
    data = await fetch_raw_dataset(spec, prepared)
    content = data.get("content") or []
    rows = []
    for r in content:
        c = dict(r or {})
        rows.append({
            "id": c.get("id"),
            "symbol": c.get("symbol"),
            "securityName": c.get("securityName"),
            "code": c.get("code"),
            "title": c.get("title"),
            "description": c.get("description"),
            "category": c.get("category"),
            "severity": c.get("severity"),
            "badgeType": c.get("badgeType"),
            "sessionDate": date_str(c.get("sessionDate")),
            "createdDate": c.get("createdDate"),
            "timeAgo": c.get("timeAgo"),
        })
    return {
        "pageIndex": int(data.get("pageIndex") or page),
        "pageSize": int(data.get("pageSize") or size),
        "totalItems": int(data.get("totalItems") or 0),
        "totalPages": int(data.get("totalPages") or 0),
        "hasPrevious": bool(data.get("hasPrevious")),
        "hasNext": bool(data.get("hasNext")),
        "count": len(rows),
        "alerts": rows,
        "disclaimer": "Alerts come from upstream signal events; they are technical observations, not investment recommendations.",
    }


async def company_actions_record(symbol: str) -> dict:
    from . import corporate_actions as corp_actions
    return await corp_actions.corporate_actions_record(symbol)
