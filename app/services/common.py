"""Shared helpers for the extended v2 API modules."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable

from ..errors import ApiError
from ..timeutils import today_npt
from .collection import query_items_from_mapping
from .raw_datasets import DATASET_MAP, prepare_request
from .raw_service import fetch_raw_dataset


def num(v: Any) -> float | None:
    """Best-effort finite float conversion."""
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
    except Exception:
        return None
    return x if math.isfinite(x) else None


def as_int(v: Any) -> int | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        return int(float(v))
    except Exception:
        return None


def round_or_none(v: Any, nd: int = 4) -> float | None:
    x = num(v)
    if x is None:
        return None
    return round(x, nd)


def pct_change(new: Any, old: Any) -> float | None:
    n, o = num(new), num(old)
    if n is None or o in (None, 0):
        return None
    return (n / o - 1.0) * 100.0


def safe_div(a: Any, b: Any) -> float | None:
    x, y = num(a), num(b)
    if x is None or y in (None, 0):
        return None
    return x / y


def first_not_none(*values: Any) -> Any:
    for v in values:
        if v is not None:
            return v
    return None


def date_str(v: Any) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    if not s:
        return None
    return s[:10]


def parse_date(v: str | None, what: str, *, required: bool = False) -> str | None:
    from ..validation import require_date

    if v is None or str(v).strip() == "":
        if required:
            return require_date(None, what)
        return None
    return require_date(str(v), what)


def q_int(v: Any, what: str, *, default: int, minimum: int = 1, maximum: int = 1_000_000) -> int:
    if v is None or str(v).strip() == "":
        return default
    try:
        n = int(str(v).strip())
    except Exception:
        raise ApiError(400, "INVALID_PARAM", f"{what} must be an integer")
    if n < minimum or n > maximum:
        raise ApiError(400, "INVALID_PARAM", f"{what} must be between {minimum} and {maximum}")
    return n


def q_float(v: Any, what: str, *, default: float | None = None) -> float | None:
    if v is None or str(v).strip() == "":
        return default
    x = num(str(v).strip())
    if x is None:
        raise ApiError(400, "INVALID_PARAM", f"{what} must be a number")
    return x


def q_bool(v: Any, what: str, *, default: bool = False) -> bool:
    if v is None or str(v).strip() == "":
        return default
    s = str(v).strip().lower()
    if s in ("1", "true", "yes", "on"):
        return True
    if s in ("0", "false", "no", "off"):
        return False
    raise ApiError(400, "INVALID_PARAM", f"{what} must be true or false")


def q_enum(v: Any, allowed: Iterable[str], what: str, *, default: str | None = None) -> str | None:
    if v is None or str(v).strip() == "":
        return default
    s = str(v).strip().lower()
    for a in allowed:
        if a.lower() == s:
            return a
    opts = ", ".join(sorted(allowed))
    raise ApiError(400, "INVALID_PARAM", f"{what} must be one of: {opts}")


def validate_symbol(raw: Any, what: str = "symbol") -> str:
    from .raw_datasets import _validate_symbol

    return _validate_symbol(raw, what)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def cache_ttl(kind: str = "live") -> int:
    from ..config import get_settings
    from ..timeutils import is_market_open

    s = get_settings()
    if kind == "static":
        return 3600
    if kind == "history":
        return s.history_ttl
    return s.fresh_ttl(is_market_open())


async def raw(dataset_id: str, *, path: Any = None, params: dict | None = None, body: Any = None) -> Any:
    """Fetch one registered raw dataset through the shared cache/disk layer."""
    spec = DATASET_MAP.get(dataset_id)
    if spec is None:
        raise ApiError(404, "NOT_FOUND", f"Unknown dataset '{dataset_id}'")
    items = query_items_from_mapping(params) if params else []
    prepared = prepare_request(spec, path_value=path, query_items=items, body=body)
    return await fetch_raw_dataset(spec, prepared)


def paginate(items: list, *, page: int = 1, size: int = 100) -> tuple[list, dict]:
    total = len(items)
    total_pages = math.ceil(total / size) if size else 0
    start = (page - 1) * size
    end = start + size
    meta = {
        "pageIndex": page,
        "pageSize": size,
        "totalItems": total,
        "totalPages": total_pages,
        "hasPrevious": page > 1,
        "hasNext": page < total_pages,
    }
    return items[start:end], meta


def normalize_page_payload(data: Any) -> tuple[list[dict], dict]:
    """Extract content + pagination metadata from an upstream paged payload."""
    if isinstance(data, list):
        content = data
        total = len(content)
        return content, {
            "pageIndex": 1,
            "pageSize": total,
            "totalItems": total,
            "totalPages": 1 if total else 0,
            "hasPrevious": False,
            "hasNext": False,
        }
    if not isinstance(data, dict):
        return [], {
            "pageIndex": 1,
            "pageSize": 0,
            "totalItems": 0,
            "totalPages": 0,
            "hasPrevious": False,
            "hasNext": False,
        }
    content = data.get("content")
    if content is None and isinstance(data.get("floorsheets"), dict):
        inner = data["floorsheets"]
        content = inner.get("content") or []
        page_index = int(inner.get("number") or 0) + 1
        page_size = int(inner.get("size") or len(content))
        total_items = int(inner.get("totalElements") or len(content))
        total_pages = int(inner.get("totalPages") or 0)
    else:
        content = content or []
        page_index = int(data.get("pageIndex") or data.get("page") or 1)
        page_size = int(data.get("pageSize") or data.get("size") or len(content))
        total_items = int(data.get("totalItems") or data.get("totalElements") or len(content))
        total_pages = int(data.get("totalPages") or (math.ceil(total_items / page_size) if page_size else 0))
    return list(content), {
        "pageIndex": page_index,
        "pageSize": page_size,
        "totalItems": total_items,
        "totalPages": total_pages,
        "hasPrevious": bool(data.get("hasPrevious", page_index > 1)),
        "hasNext": bool(data.get("hasNext", page_index < total_pages)),
    }


def date_windows_ago(anchor: date, days: int) -> str:
    return (anchor - timedelta(days=days)).strftime("%Y-%m-%d")


def today_date() -> date:
    return datetime.strptime(today_npt(), "%Y-%m-%d").date()


def strip_html(text: Any, limit: int | None = None) -> str | None:
    if text is None:
        return None
    import re

    s = str(text)
    s = re.sub(r"<script[\s\S]*?</script>", " ", s, flags=re.I)
    s = re.sub(r"<style[\s\S]*?</style>", " ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
    s = re.sub(r"\s+", " ", s).strip()
    if limit and len(s) > limit:
        return s[: limit - 1].rstrip() + "…"
    return s or None
