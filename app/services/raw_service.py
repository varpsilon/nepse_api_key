"""Cached raw pass-through fetcher for the dataset registry."""
from __future__ import annotations

import time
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
    """Fetch one raw dataset, using the shared TTL cache + single-flight + stale fallback.

    The upstream envelope is unwrapped only when present (``{success, data}``);
    the complete inner payload is returned untouched so every upstream field is
    preserved, including fields not yet listed in ``dataset_fields.py``.
    """
    async def fetch():
        payload = await _fetch_upstream(spec, prepared)
        return unwrap_data(payload, f"raw-{spec.id}")

    return await get_cache().get(prepared.cache_key, fetch, raw_ttl(spec))
