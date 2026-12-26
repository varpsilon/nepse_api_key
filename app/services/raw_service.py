"""Cached raw pass-through fetcher for the dataset registry.

Three layers keep it fast and resilient:
1. shared in-memory TTL cache with single-flight + stale fallback,
2. optional persistent disk cache under ``<cache>/raw`` (survives restarts),
3. upstream fetch with retries.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

from ..cache import get_cache
from ..config import get_settings
from ..errors import UpstreamError
from ..rsc import extract_company_payload
from ..timeutils import is_market_open
from ..upstream import get_json, get_text, post_json, unwrap_data
from .raw_datasets import DatasetSpec, PreparedRequest


def raw_ttl(spec: DatasetSpec) -> int:
    s = get_settings()
    if spec.ttl == "static":
        return 3600
    if spec.ttl == "history":
        return s.history_ttl
    return s.fresh_ttl(is_market_open())


def _raw_disk_path(cache_key: str) -> Path:
    s = get_settings()
    name = hashlib.sha1(cache_key.encode("utf-8")).hexdigest() + ".json"
    return Path(s.cache_dir) / "raw" / name


def _disk_read(cache_key: str) -> dict | None:
    s = get_settings()
    if not s.disk_cache or not s.raw_disk_cache:
        return None
    path = _raw_disk_path(cache_key)
    try:
        if not path.exists():
            return None
        obj = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(obj, dict) or "data" not in obj:
            return None
        return {"data": obj.get("data"), "expiresAt": float(obj.get("expiresAt") or 0)}
    except Exception:
        return None


def _disk_prune(directory: Path, max_files: int) -> None:
    try:
        files = list(directory.glob("*.json"))
        if len(files) <= max_files:
            return
        files.sort(key=lambda p: p.stat().st_mtime)
        for p in files[: len(files) - max_files]:
            try:
                p.unlink()
            except Exception:
                pass
    except Exception:
        pass


def _disk_write(cache_key: str, data: Any, ttl: float) -> None:
    s = get_settings()
    if not s.disk_cache or not s.raw_disk_cache:
        return
    path = _raw_disk_path(cache_key)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        now = time.time()
        tmp = path.with_name(path.name + ".tmp")
        payload = {
            "cacheKey": cache_key,
            "storedAt": now,
            "expiresAt": now + ttl,
            "data": data,
        }
        tmp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, path)
        max_files = max(16, int(s.raw_disk_max_files or 512))
        if len(list(path.parent.glob("*.json"))) > max_files:
            _disk_prune(path.parent, max_files)
    except Exception:
        # Disk persistence is best-effort; never fail the request over it.
        pass


async def _fetch_upstream(spec: DatasetSpec, prepared: PreparedRequest) -> Any:
    label = f"raw-{spec.id}"
    if spec.extractor == "company_rsc":
        html = await get_text(
            prepared.url,
            {"_": str(int(time.time()))},
            label=label,
        )
        payload = extract_company_payload(html)
        if payload is None:
            raise UpstreamError(
                "UPSTREAM_BAD_PAYLOAD",
                f"{label}: could not extract company profile payload from upstream page",
                503,
            )
        return payload
    if spec.method == "POST":
        return await post_json(
            prepared.url,
            prepared.body,
            params=prepared.params or None,
            label=label,
        )
    return await get_json(
        prepared.url,
        prepared.params or None,
        label=label,
    )


async def fetch_raw_dataset(spec: DatasetSpec, prepared: PreparedRequest) -> Any:
    """Fetch one raw dataset, using memory + disk cache + stale fallback.

    The upstream envelope is unwrapped only when present (``{success, data}``);
    the complete inner payload is returned untouched so every upstream field is
    preserved, including fields not yet listed in ``dataset_fields.py``.
    """
    ttl = raw_ttl(spec)

    async def fetch():
        disk = _disk_read(prepared.cache_key)
        if disk is not None and disk["expiresAt"] > time.time():
            return disk["data"]
        try:
            payload = await _fetch_upstream(spec, prepared)
            data = unwrap_data(payload, f"raw-{spec.id}")
        except Exception:
            if disk is not None:
                # Stale disk fallback (also serves cached data after restart
                # when the upstream is unavailable).
                return disk["data"]
            raise
        _disk_write(prepared.cache_key, data, ttl)
        return data

    return await get_cache().get(prepared.cache_key, fetch, ttl)
