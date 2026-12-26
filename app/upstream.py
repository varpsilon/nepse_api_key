"""Async HTTP client for the upstream ShareHub public website APIs.

Everything is best-effort. Failures raise ``UpstreamError`` so the caller can
fall back to cached data instead of propagating half-a-response.
"""
from __future__ import annotations

import asyncio
from typing import Any

import httpx

from .config import get_settings
from .errors import UpstreamError

_client: httpx.AsyncClient | None = None
_semaphore: asyncio.Semaphore | None = None


def _headers() -> dict:
    s = get_settings()
    return {
        "User-Agent": s.user_agent,
        "Accept": s.accept,
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://sharehubnepal.com/",
        "Origin": "https://sharehubnepal.com",
    }


def _host_headers(url: str) -> dict:
    """Browser-like headers matching the upstream site that owns ``url``."""
    h = _headers()
    try:
        from urllib.parse import urlsplit
        host = (urlsplit(url).hostname or "").lower()
    except Exception:
        host = ""
    if host.endswith("arthakendra.com"):
        h["Referer"] = "https://arthakendra.com/"
        h["Origin"] = "https://arthakendra.com"
    return h


async def get_client() -> httpx.AsyncClient:
    global _client, _semaphore
    s = get_settings()
    if _client is None or _client.is_closed:
        limits = httpx.Limits(
            max_connections=max(16, s.concurrency * 2),
            max_keepalive_connections=max(8, s.concurrency),
        )
        _client = httpx.AsyncClient(timeout=s.timeout, limits=limits, headers=_headers(), follow_redirects=True)
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(s.concurrency)
    return _client


async def get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(get_settings().concurrency)
    return _semaphore


async def close_client():
    global _client, _semaphore
    if _client is not None:
        await _client.aclose()
        _client = None
    _semaphore = None


async def _fetch_raw(
    url: str,
    params: dict | list[tuple[str, Any]] | None,
    label: str,
    *,
    method: str = "GET",
    json_body: Any = None,
) -> httpx.Response:
    s = get_settings()
    sem = await get_semaphore()
    client = await get_client()
    last_exc: Exception | None = None
    backoff = s.backoff
    headers = _host_headers(url)

    for attempt in range(1, s.retries + 1):
        try:
            async with sem:
                if method.upper() == "POST":
                    r = await client.post(
                        url, params=params, json=json_body, headers=headers, timeout=s.timeout
                    )
                else:
                    r = await client.get(url, params=params, headers=headers, timeout=s.timeout)
            if r.status_code == 200:
                return r
            if r.status_code in (429, 500, 502, 503, 504):
                raise UpstreamError(f"UPSTREAM_{r.status_code}", f"{label}: upstream returned HTTP {r.status_code}", 503)
            if r.status_code in (401, 403):
                raise UpstreamError("UPSTREAM_FORBIDDEN", f"{label}: upstream returned HTTP {r.status_code}", 503)
            if r.status_code == 404:
                raise UpstreamError("UPSTREAM_NOT_FOUND", f"{label}: upstream returned HTTP 404", 404)
            raise UpstreamError("UPSTREAM_ERROR", f"{label}: upstream returned HTTP {r.status_code}", 503)
        except httpx.HTTPError as e:
            last_exc = e
            if attempt >= s.retries:
                break
            await asyncio.sleep(backoff * attempt)
            continue
        except UpstreamError as e:
            if attempt >= s.retries:
                raise
            await asyncio.sleep(backoff * attempt)
            continue

    if last_exc is not None:
        raise UpstreamError("UPSTREAM_CONNECT", f"{label}: could not connect to upstream", 503, str(last_exc))
    raise UpstreamError("UPSTREAM_ERROR", f"{label}: upstream request failed after {s.retries} attempts", 503)


async def get_json(url: str, params: dict | list[tuple[str, Any]] | None = None, *, label: str = "upstream") -> Any:
    r = await _fetch_raw(url, params, label)
    try:
        return r.json()
    except Exception as e:
        raise UpstreamError("UPSTREAM_BAD_JSON", f"{label}: invalid JSON from upstream", 503, str(e))


async def post_json(
    url: str,
    json_body: Any = None,
    params: dict | list[tuple[str, Any]] | None = None,
    *,
    label: str = "upstream",
) -> Any:
    r = await _fetch_raw(url, params, label, method="POST", json_body=json_body)
    try:
        return r.json()
    except Exception as e:
        raise UpstreamError("UPSTREAM_BAD_JSON", f"{label}: invalid JSON from upstream", 503, str(e))


async def get_text(url: str, params: dict | list[tuple[str, Any]] | None = None, *, label: str = "upstream") -> str:
    r = await _fetch_raw(url, params, label)
    return r.text


def unwrap_data(payload: Any, label: str = "upstream") -> Any:
    """Return upstream ``data`` for the standard {success, code, message, data, mask} envelope."""
    if not isinstance(payload, dict):
        return payload
    if "success" in payload and "data" in payload:
        if payload.get("success") is False:
            raise UpstreamError(str(payload.get("code") or "UPSTREAM_ERROR"), str(payload.get("message") or f"{label} failed"), 503)
        return payload.get("data")
    return payload
