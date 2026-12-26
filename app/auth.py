"""Optional flexible API-key middleware with scope enforcement.

Existing clients without a key keep working unless ``NEPSE_REQUIRE_KEY=1``.
When a valid key is supplied, its scopes are checked for data endpoints.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import Request
from fastapi.responses import JSONResponse

from .config import get_settings
from .services.api_keys import get_key_store

_NEPSE_PREFIX = "/data/api/v1/nepse-data"
_V2_PREFIXES = ("/v2", "/data/api/v2/nepse-data")
_V2_ROOT_SECTIONS = {
    "market", "indices", "stocks", "floorsheet", "brokers", "companies",
    "fundamentals", "financials", "dividends", "corporate-actions", "ipo",
    "fpo", "right-shares", "auctions", "debentures", "mutual-funds",
    "announcements", "news", "exchange", "market-depth", "history",
    "reference", "system",
}
_KEY_QUERY_NAMES = ("api_key",)


def extract_api_key(request: Request) -> str | None:
    key = request.headers.get("x-api-key")
    if key and key.strip():
        return key.strip()
    auth = request.headers.get("authorization")
    if auth:
        a = auth.strip()
        if a.lower().startswith("bearer "):
            v = a[7:].strip()
            if v:
                return v
    for name in _KEY_QUERY_NAMES:
        v = request.query_params.get(name)
        if v and v.strip():
            return v.strip()
    return None


def _is_public(path: str) -> bool:
    if path in ("/", "/explorer", "/health", "/metrics", "/openapi.json", "/redoc", "/favicon.ico", "/setup"):
        return True
    if path.startswith("/docs"):
        return True
    # Catalog/explorer discovery and key management are open (key management
    # has its own optional admin guard). /keys/me still checks the key itself.
    if path.startswith("/catalog") or path == "/keys" or path.startswith("/keys/"):
        return True
    # Developer account/auth and system status endpoints stay reachable when
    # NEPSE_REQUIRE_KEY=1 is enabled on the data API.
    if any(path.startswith(p + "/auth/") or path.startswith(p + "/account/") for p in _V2_PREFIXES):
        return True
    if any(path == p + "/system/health" or path == p + "/system/version" for p in _V2_PREFIXES):
        return True
    if path.startswith("/auth/") or path.startswith("/account/"):
        return True
    if path in ("/system/health", "/system/version"):
        return True
    return False


def required_scopes(path: str) -> list[str]:
    """Scopes that can satisfy ``path`` (any one is enough; ``*`` is universal)."""
    if path == _NEPSE_PREFIX or path.startswith(_NEPSE_PREFIX + "/"):
        rest = path[len(_NEPSE_PREFIX):].strip("/")
        first = rest.split("/")[0] if rest else ""
        out = ["nepse:read"]
        if first:
            out.insert(0, f"nepse:{first}")
        return out
    for prefix in _V2_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            rest = path[len(prefix):].strip("/")
            first = rest.split("/")[0] if rest else ""
            out = ["v2:read", "nepse:read"]
            if first:
                out = [f"v2:{first}", f"nepse:{first}", *out]
            return out
    rest = path.strip("/")
    first = rest.split("/")[0] if rest else ""
    if first in _V2_ROOT_SECTIONS:
        return [f"v2:{first}", f"nepse:{first}", "v2:read", "nepse:read"]
    if path == "/raw" or path.startswith("/raw/"):
        rest = path[len("/raw"):].strip("/")
        if not rest:
            return ["raw:read"]
        dataset = rest.split("/")[0]
        return [f"raw:{dataset}", "raw:read"]
    if path == "/batch" or path.startswith("/batch/"):
        return ["batch"]
    if path == "/bundle" or path.startswith("/bundle/"):
        rest = path[len("/bundle"):].strip("/")
        name = rest.split("/")[0] if rest else ""
        return ([f"bundle:{name}"] if name else []) + ["bundle"]
    if path == "/analytics" or path.startswith("/analytics/"):
        rest = path[len("/analytics"):].strip("/")
        name = rest.split("/")[0] if rest else ""
        return ([f"analytics:{name}"] if name else []) + ["analytics", "v2:analytics", "nepse:analytics"]
    return []


def scope_allowed(scopes: list[str] | tuple[str, ...] | None, candidates: list[str]) -> bool:
    if not candidates:
        return True
    sc = [str(s) for s in (scopes or [])]
    for s in sc:
        if s == "*":
            return True
        for cand in candidates:
            if s == cand:
                return True
            if s in ("raw", "nepse", "bundle", "analytics", "v2") and cand.startswith(s + ":"):
                return True
            if s.endswith("*") and cand.startswith(s[:-1]):
                return True
    return False


def _error(status: int, code: str, message: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"success": False, "code": code, "message": message, "data": None, "mask": None},
        headers=headers,
    )


async def api_key_middleware(request: Request, call_next):
    path = request.url.path
    raw_key = extract_api_key(request)
    rec = get_key_store().verify(raw_key) if raw_key else None
    if rec is not None:
        request.state.api_key = rec

    if _is_public(path):
        return await call_next(request)

    require = bool(get_settings().require_key)
    if rec is None:
        if require:
            return _error(
                401,
                "UNAUTHORIZED",
                "API key required. Send X-Api-Key, Authorization: Bearer <key>, or ?api_key=<key>.",
                {"WWW-Authenticate": "Bearer"},
            )
        # No key / unknown key with optional enforcement: keep legacy open access.
        return await call_next(request)

    candidates = required_scopes(path)
    if candidates and not scope_allowed(rec.get("scopes"), candidates):
        return _error(
            403,
            "FORBIDDEN",
            f"API key scope does not allow this endpoint. Allowed scopes include: {', '.join(candidates)}",
        )

    limit = int(rec.get("rateLimitPerMinute") or 0)
    daily_limit = int(rec.get("dailyLimit") or 0)
    if limit > 0 or daily_limit > 0:
        allowed, remaining, day_remaining, reason = get_key_store().check_limits(
            str(rec.get("id")), limit, daily_limit
        )
        headers = {
            "X-RateLimit-Limit": str(limit),
            "X-RateLimit-Remaining": str(remaining),
            "X-RateLimit-Day-Limit": str(daily_limit),
            "X-RateLimit-Day-Remaining": str(day_remaining),
        }
        if not allowed:
            if reason == "daily":
                now = datetime.now(timezone.utc)
                tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
                retry = max(1, int((tomorrow - now).total_seconds()))
                message = f"API key daily limit exceeded ({daily_limit} requests/day UTC). Retry after {retry} seconds."
            else:
                retry = 60
                message = f"API key rate limit exceeded ({limit} requests/minute). Retry shortly."
            headers["Retry-After"] = str(retry)
            return _error(429, "RATE_LIMITED", message, headers)
        response = await call_next(request)
        response.headers.update(headers)
        return response
    return await call_next(request)
