"""ShareHub response envelope helpers."""
from __future__ import annotations

from typing import Any
from datetime import datetime, timezone


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def ok(data: Any, *, message: str = "Fetched Successfully from Share Hub", code: str = "SUCCESS") -> dict:
    return {
        "success": True,
        "code": code,
        "message": message,
        "data": data,
        "mask": None,
    }


def error(code: str, message: str, details: Any = None) -> dict:
    return {
        "success": False,
        "code": code,
        "message": message,
        "data": None,
        "mask": None,
    }
