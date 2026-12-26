"""Response-shaping helpers. Kept deliberately small."""
from __future__ import annotations

from typing import Any


def normalize_symbol(s: str | None) -> str:
    return str(s or "").strip().upper()


def page_meta(upstream: dict) -> dict:
    if not isinstance(upstream, dict):
        return {"pageIndex": 1, "pageSize": 0, "totalItems": 0, "totalPages": 0, "hasPrevious": False, "hasNext": False}
    return {
        "pageIndex": upstream.get("pageIndex", 1),
        "pageSize": upstream.get("pageSize", 0),
        "totalItems": upstream.get("totalItems", 0),
        "totalPages": upstream.get("totalPages", 0),
        "hasPrevious": upstream.get("hasPrevious", False),
        "hasNext": upstream.get("hasNext", False),
    }


def page_payload(upstream: dict, content_key: str = "content") -> dict:
    if isinstance(upstream, dict):
        meta = {k: v for k, v in upstream.items() if k != content_key}
        content = upstream.get(content_key) or []
        return {"content": content, **meta}
    return {"content": upstream or [], "pageIndex": 1, "pageSize": 0, "totalItems": 0, "totalPages": 0, "hasPrevious": False, "hasNext": False}
