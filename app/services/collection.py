"""Concurrent, cached fan-out helpers for batch/bundle endpoints."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any

from ..config import get_settings
from ..errors import ApiError
from .raw_datasets import DATASET_MAP, DatasetSpec, PreparedRequest, prepare_request
from .raw_service import fetch_raw_dataset


@dataclass(slots=True)
class CollectionItem:
    label: str
    dataset: str
    spec: DatasetSpec | None = None
    prepared: PreparedRequest | None = None
    error: ApiError | None = None


def stringify_param(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (str, int, float)):
        return str(v)
    if v is None:
        return ""
    raise ApiError(400, "INVALID_PARAM", "Query parameter values must be strings, numbers, booleans or arrays")


def query_items_from_mapping(params: Any) -> list[tuple[str, str]]:
    """Convert a JSON params object into repeated query items for prepare_request."""
    if params is None:
        return []
    if not isinstance(params, dict):
        raise ApiError(400, "INVALID_PARAM", "params must be a JSON object")
    items: list[tuple[str, str]] = []
    for k, v in params.items():
        if not isinstance(k, str) or not k.strip():
            raise ApiError(400, "INVALID_PARAM", "params keys must be non-empty strings")
        if isinstance(v, (list, tuple)):
            for piece in v:
                if isinstance(piece, (dict, list)):
                    raise ApiError(400, "INVALID_PARAM", f"params['{k}'] array values must be scalars")
                if piece is not None:
                    items.append((k, stringify_param(piece)))
        elif v is not None:
            items.append((k, stringify_param(v)))
    return items


def prepare_item(
    label: str,
    dataset: Any,
    *,
    path: Any = None,
    query_items: list[tuple[str, str]] | None = None,
    body: Any = None,
) -> CollectionItem:
    """Validate one dataset request, recording validation errors per item."""
    if not isinstance(dataset, str) or not dataset.strip():
        return CollectionItem(label=label, dataset=str(dataset or ""), error=ApiError(400, "INVALID_PARAM", "dataset is required"))
    ds = dataset.strip()
    spec = DATASET_MAP.get(ds)
    if spec is None:
        return CollectionItem(
            label=label,
            dataset=ds,
            error=ApiError(404, "NOT_FOUND", f"Unknown dataset '{ds}'. See /catalog for all {len(DATASET_MAP)} datasets."),
        )
    if path is not None and not isinstance(path, str):
        return CollectionItem(label=label, dataset=ds, spec=spec, error=ApiError(400, "INVALID_PARAM", "path must be a string"))
    try:
        prepared = prepare_request(spec, path_value=path, query_items=query_items, body=body)
    except ApiError as e:
        return CollectionItem(label=label, dataset=ds, spec=spec, error=e)
    return CollectionItem(label=label, dataset=ds, spec=spec, prepared=prepared)


async def execute_items(items: list[CollectionItem]) -> tuple[list[dict], float]:
    """Execute prepared items concurrently with cache reuse; preserve input order."""
    s = get_settings()
    limit = max(1, int(s.fanout_concurrency or 10))
    sem = asyncio.Semaphore(limit)
    started = time.perf_counter()

    async def run_one(index: int, item: CollectionItem) -> dict:
        t0 = time.perf_counter()
        base = {
            "index": index,
            "label": item.label,
            "dataset": item.dataset,
        }
        if item.error is not None:
            e = item.error
            return {
                **base,
                "ok": False,
                "code": e.code,
                "message": e.message,
                "ms": round((time.perf_counter() - t0) * 1000, 2),
            }
        assert item.spec is not None and item.prepared is not None
        try:
            async with sem:
                data = await fetch_raw_dataset(item.spec, item.prepared)
            return {
                **base,
                "ok": True,
                "data": data,
                "ms": round((time.perf_counter() - t0) * 1000, 2),
            }
        except ApiError as e:
            return {
                **base,
                "ok": False,
                "code": e.code,
                "message": e.message,
                "ms": round((time.perf_counter() - t0) * 1000, 2),
            }
        except Exception as e:  # keep other batch items alive
            return {
                **base,
                "ok": False,
                "code": "INTERNAL_ERROR",
                "message": str(e)[:200],
                "ms": round((time.perf_counter() - t0) * 1000, 2),
            }

    results = await asyncio.gather(*(run_one(i, it) for i, it in enumerate(items)))
    elapsed = round((time.perf_counter() - started) * 1000, 2)
    return results, elapsed


def split_results(results: list[dict]) -> tuple[dict[str, Any], dict[str, dict], int, int]:
    """Map labels to sections/errors plus ok/failed counts."""
    sections: dict[str, Any] = {}
    errors: dict[str, dict] = {}
    ok = 0
    failed = 0
    for r in results:
        label = str(r.get("label"))
        if r.get("ok"):
            ok += 1
            sections[label] = r.get("data")
        else:
            failed += 1
            sections[label] = None
            errors[label] = {"code": r.get("code"), "message": r.get("message")}
    return sections, errors, ok, failed
