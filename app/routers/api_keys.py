"""Flexible API key management endpoints."""
from __future__ import annotations

import json
import re
import secrets
import threading
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Request

from ..config import get_settings
from ..envelope import now_utc_iso, ok
from ..errors import ApiError
from ..services.api_keys import all_key_types, get_key_store, key_type_public, normalize_key_type

router = APIRouter()


def _public_base_url(request: Request) -> str:
    """Best-effort public base URL (honours proxies and NEPSE_PUBLIC_URL)."""
    configured = (get_settings().public_url or "").strip()
    if configured:
        return configured.rstrip("/")
    headers = request.headers
    xf_proto = (headers.get("x-forwarded-proto") or "").split(",")[0].strip()
    xf_host = (headers.get("x-forwarded-host") or "").split(",")[0].strip()
    host = xf_host or headers.get("host") or request.url.netloc
    proto = xf_proto or request.url.scheme or "http"
    host_only = host.split(":")[0].lower()
    is_local = host_only in ("localhost", "127.0.0.1", "::1") or host_only.startswith("192.168.")
    is_ip = bool(re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host_only))
    # TLS-terminating proxies sometimes omit X-Forwarded-Proto; public domain
    # hosts are HTTPS in practice.
    if proto == "http" and not is_local and not is_ip and ":" not in host:
        proto = "https"
    return f"{proto}://{host}".rstrip("/")


def _admin_guard(request: Request) -> None:
    admin = (get_settings().admin_key or "").strip()
    if not admin:
        return
    provided = (request.headers.get("x-admin-key") or "").strip()
    if not provided or not secrets.compare_digest(provided, admin):
        raise ApiError(401, "UNAUTHORIZED", "Valid X-Admin-Key header required for key management")


_quick_lock = threading.Lock()
_quick_windows: dict[str, deque[float]] = defaultdict(deque)


def _client_ip(request: Request) -> str:
    xff = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    return xff or (request.client.host if request.client else "unknown")


def _quick_rate_guard(request: Request) -> None:
    """Public key issuance has a per-IP hourly cap unless a valid admin key is sent."""
    settings = get_settings()
    admin = (settings.admin_key or "").strip()
    provided = (request.headers.get("x-admin-key") or "").strip()
    if admin and provided and secrets.compare_digest(provided, admin):
        return
    limit = int(getattr(settings, "quick_rate_per_hour", 20) or 0)
    if limit <= 0:
        return
    ip = _client_ip(request)
    now = time.monotonic()
    window = 3600.0
    with _quick_lock:
        q = _quick_windows[ip]
        cutoff = now - window
        while q and q[0] <= cutoff:
            q.popleft()
        if len(q) >= limit:
            retry = max(1, int(window - (now - q[0])) + 1)
            raise ApiError(
                429,
                "RATE_LIMITED",
                f"Too many quick keys from this IP ({limit}/hour). Retry after {retry} seconds.",
                headers={"Retry-After": str(retry)},
            )
        q.append(now)
        if len(_quick_windows) > 10000:
            for k in [k for k, v in _quick_windows.items() if not v]:
                _quick_windows.pop(k, None)


async def _json_obj(request: Request) -> dict:
    try:
        body = await request.json()
    except Exception:
        raise ApiError(400, "INVALID_JSON", "Request body must be valid JSON")
    if not isinstance(body, dict):
        raise ApiError(400, "INVALID_PARAM", "Request body must be a JSON object")
    return body


def _body_key_type(body: dict):
    if "type" in body and body.get("type") is not None:
        return body.get("type")
    return body.get("keyType")


@router.post("/keys")
async def create_key(request: Request):
    _admin_guard(request)
    body = await _json_obj(request)
    allowed = {"name", "scopes", "expiresInDays", "rateLimitPerMinute", "dailyLimit", "type", "keyType"}
    extra = [k for k in body if k not in allowed]
    if extra:
        raise ApiError(400, "INVALID_PARAM", f"Unknown field(s): {', '.join(map(str, extra))}")
    rec = get_key_store().create(
        name=body.get("name"),
        scopes=body.get("scopes"),
        expires_in_days=body.get("expiresInDays"),
        rate_limit_per_minute=body.get("rateLimitPerMinute"),
        daily_limit=body.get("dailyLimit"),
        key_type=_body_key_type(body),
    )
    return ok(rec)


@router.post("/keys/quick")
async def quick_key(request: Request):
    """One-call key setup with copy-paste usage snippets (per-IP rate-limited)."""
    _quick_rate_guard(request)
    try:
        raw = await request.body()
        body = json.loads(raw) if raw.strip() else {}
    except Exception:
        raise ApiError(400, "INVALID_JSON", "Request body must be valid JSON")
    if not isinstance(body, dict):
        raise ApiError(400, "INVALID_PARAM", "Request body must be a JSON object")
    allowed = {"name", "scopes", "expiresInDays", "rateLimitPerMinute", "dailyLimit", "type", "keyType"}
    extra = [k for k in body if k not in allowed]
    if extra:
        raise ApiError(400, "INVALID_PARAM", f"Unknown field(s): {', '.join(map(str, extra))}")
    rec = get_key_store().create(
        name=body.get("name"),
        scopes=body.get("scopes"),
        expires_in_days=body.get("expiresInDays"),
        rate_limit_per_minute=body.get("rateLimitPerMinute"),
        daily_limit=body.get("dailyLimit"),
        key_type=_body_key_type(body),
    )
    key = rec["key"]
    base = _public_base_url(request)
    kt_info = key_type_public(rec.get("keyType") or "custom")
    example_path = (kt_info or {}).get("examplePath") or "/raw/market-status"
    rec.update({
        "baseUrl": base,
        "header": "X-Api-Key",
        "keyTypeInfo": kt_info,
        "env": f"NEPSE_API_KEY={key}",
        "curlExample": f"curl -H 'X-Api-Key: {key}' '{base}{example_path}'",
        "queryExample": f"{base}{example_path}?api_key={key}",
        "catalogUrl": f"{base}/catalog",
        "explorerUrl": f"{base}/explorer?api_key={key}",
        "docsUrl": f"{base}/docs",
        "createdNote": "Save this key now — the store keeps only a hash.",
    })
    return ok(rec)


@router.get("/setup")
async def setup_info(request: Request):
    """Public quick-start metadata (no secrets)."""
    base = _public_base_url(request)
    s = get_settings()
    return ok({
        "name": "NEPSE Data API",
        "baseUrl": base,
        "generatedAt": now_utc_iso(),
        "apiKeyRequired": bool(s.require_key),
        "quickKey": {
            "method": "POST",
            "url": f"{base}/keys/quick",
            "body": {"type": "universal"},
            "typesUrl": f"{base}/keys/types",
            "availableTypes": [t["type"] for t in all_key_types()],
            "description": "One call creates a key (default universal). Pass {\"type\":\"v1|v2|raw|standard|research|trial\"} for a preset, optionally overriding name/scopes/expiresInDays/rateLimitPerMinute/dailyLimit. Public issuance is rate-limited per IP; admins can bypass with X-Admin-Key.",
        },
        "keyManagement": {
            "create": "POST /keys",
            "quick": "POST /keys/quick",
            "types": "GET /keys/types",
            "type": "GET /keys/types/{type}",
            "list": "GET /keys",
            "me": "GET /keys/me",
            "update": "PATCH /keys/{id}",
            "rotate": "POST /keys/{id}/rotate",
            "delete": "DELETE /keys/{id}",
            "scopes": _scope_help(),
            "adminHeader": "X-Admin-Key (only if NEPSE_ADMIN_KEY is configured)",
        },
        "keyTypes": all_key_types(),
        "auth": {
            "headers": ["X-Api-Key: <key>", "Authorization: Bearer <key>"],
            "query": "api_key",
            "envBootstrap": "NEPSE_BOOTSTRAP_KEY",
            "requireEnv": "NEPSE_REQUIRE_KEY=1",
        },
        "discovery": {
            "catalog": f"{base}/catalog",
            "explorer": f"{base}/explorer",
            "docs": f"{base}/docs",
            "health": f"{base}/health",
            "batch": f"{base}/batch",
            "bundles": [f"{base}/bundle/stock/{{symbol}}", f"{base}/bundle/market", f"{base}/bundle/everything"],
            "analytics": f"{base}/analytics/indicators/{{symbol}}?time=1Y",
        },
    })


@router.get("/keys/types")
async def list_key_types():
    """Public catalogue of ready-made key types."""
    rows = all_key_types()
    return ok({
        "count": len(rows),
        "types": rows,
        "usage": {
            "quick": "POST /keys/quick  body: {\"type\":\"v2\"}",
            "admin": "POST /keys  body: {\"type\":\"research\",\"name\":\"team-key\"}",
            "overrides": "Any of scopes, expiresInDays, rateLimitPerMinute, dailyLimit override the preset.",
        },
        "auth": {
            "headers": ["X-Api-Key: <key>", "Authorization: Bearer <key>"],
            "query": "api_key",
            "optionalByDefault": True,
        },
    })


@router.get("/keys/types/{key_type}")
async def get_key_type(key_type: str):
    try:
        kt = normalize_key_type(key_type)
    except ApiError:
        kt = None
    info = key_type_public(kt) if kt else None
    if info is None:
        raise ApiError(404, "NOT_FOUND", f"Unknown key type '{key_type}'")
    return ok(info)


@router.get("/keys")
async def list_keys(request: Request):
    _admin_guard(request)
    rows = get_key_store().list()
    return ok({"count": len(rows), "keys": rows, "scopes": _scope_help(), "keyTypes": all_key_types()})


@router.get("/keys/me")
async def current_key(request: Request):
    rec = getattr(request.state, "api_key", None)
    if not rec:
        raise ApiError(
            401,
            "UNAUTHORIZED",
            "Provide a valid API key via X-Api-Key, Authorization: Bearer <key>, or ?api_key=<key>.",
        )
    info = key_type_public(rec.get("keyType") or "custom")
    return ok({**rec, "keyTypeInfo": info, "whatYouCanCall": info.get("description") if info else None})


@router.patch("/keys/{key_id}")
async def update_key(key_id: str, request: Request):
    _admin_guard(request)
    body = await _json_obj(request)
    rec = get_key_store().update(key_id, body)
    return ok(rec)


@router.post("/keys/{key_id}/rotate")
async def rotate_key(key_id: str, request: Request):
    _admin_guard(request)
    rec = get_key_store().rotate(key_id)
    return ok(rec)


@router.delete("/keys/{key_id}")
async def delete_key(key_id: str, request: Request):
    _admin_guard(request)
    rec = get_key_store().delete(key_id)
    return ok({"id": rec["id"], "name": rec.get("name"), "revoked": True})


def _scope_help() -> dict:
    return {
        "universal": "*",
        "raw": ["raw:read", "raw:*", "raw:<dataset> (e.g. raw:floorsheet)"],
        "normalized": ["nepse:read", "nepse:*", "nepse:<endpoint> (e.g. nepse:market)"],
        "batch": "batch",
        "bundles": ["bundle", "bundle:*", "bundle:stock", "bundle:market", "bundle:everything"],
        "analytics": ["analytics", "analytics:*", "analytics:indicators"],
        "v2": ["v2:read", "v2:*", "v2:<section> (e.g. v2:market, v2:stocks, v2:analytics)"],
        "keys": "keys",
    }
