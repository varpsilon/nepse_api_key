"""Param validation helpers."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from .errors import ApiError

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def clean(v: Any) -> Any:
    if isinstance(v, str):
        s = v.strip()
        return s if s else None
    return v


def require_enum(v: str | None, allowed: set[str], what: str, default: str | None = None, code: str = "INVALID_PARAM") -> str | None:
    if v is None:
        return default
    vv = str(v).strip()
    for a in allowed:
        if a.lower() == vv.lower():
            return a
    raise ApiError(400, code, f"{what} must be one of: {', '.join(sorted(allowed))}")


def require_int(v: str | None, what: str, *, minimum: int, maximum: int, default: int | None = None, code: str = "INVALID_PARAM") -> int | None:
    if v is None:
        return default
    try:
        n = int(str(v).strip())
    except Exception:
        raise ApiError(400, code, f"{what} must be an integer")
    if n < minimum or n > maximum:
        raise ApiError(400, code, f"{what} must be between {minimum} and {maximum}")
    return n


def require_bool(v: str | None, what: str, default: bool | None = None) -> bool | None:
    if v is None:
        return default
    vv = str(v).strip().lower()
    if vv in ("true", "1", "yes", "on"):
        return True
    if vv in ("false", "0", "no", "off"):
        return False
    raise ApiError(400, "INVALID_PARAM", f"{what} must be true or false")


def require_date(v: str | None, what: str, *, allow_none: bool = False, code: str = "INVALID_DATE") -> str | None:
    if v is None:
        if allow_none:
            return None
        raise ApiError(400, code, f"{what} is required (YYYY-MM-DD)")
    vv = str(v).strip()[:10]
    if not DATE_RE.match(vv):
        raise ApiError(400, code, f"{what} must be in YYYY-MM-DD format")
    try:
        datetime.strptime(vv, "%Y-%m-%d")
    except ValueError:
        raise ApiError(400, code, f"{what} is not a valid date")
    return vv


def short_symbol(v: str | None, what: str, *, required: bool = True, code: str = "INVALID_SYMBOL") -> str | None:
    if v is None:
        if required:
            raise ApiError(400, code, f"{what} is required")
        return None
    vv = str(v).strip().upper()
    if not vv:
        raise ApiError(400, code, f"{what} is required")
    return vv
