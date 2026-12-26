"""Shared helpers for the NEPSE router."""
from __future__ import annotations

import math
from typing import Any

from ..errors import ApiError


def is_valid_symbol(s: str) -> bool:
    if not s:
        return False
    return len(s) <= 12 and s.isalnum() and s.upper() == s


def require_top(v: str | None, default: int = 10, *, maximum: int = 100) -> int:
    if v is None:
        return default
    try:
        n = int(v)
    except Exception:
        raise ApiError(400, "INVALID_PARAM", "top must be an integer")
    if n < 1 or n > maximum:
        raise ApiError(400, "INVALID_PARAM", f"top must be between 1 and {maximum}")
    return n


def paged_shape(content: list, page_index: int, page_size: int, total: int, total_pages: int | None = None) -> dict:
    if total_pages is None:
        total_pages = math.ceil(total / page_size) if page_size else 0
    return {
        "content": content,
        "pageIndex": page_index,
        "pageSize": page_size,
        "totalItems": total,
        "totalPages": total_pages,
        "hasPrevious": page_index > 1,
        "hasNext": page_index < total_pages,
    }
