"""Shared error model."""
from __future__ import annotations

from typing import Any


class ApiError(Exception):
    """An error we can translate straight into the ShareHub envelope."""

    def __init__(self, status: int, code: str, message: str, details: Any = None, headers: dict | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers

    def to_dict(self) -> dict:
        return {
            "success": False,
            "code": self.code,
            "message": self.message,
            "data": None,
            "mask": None,
        }


class UpstreamError(ApiError):
    def __init__(self, code: str, message: str, status: int = 503, details: Any = None):
        super().__init__(status=status, code=code, message=message, details=details)
