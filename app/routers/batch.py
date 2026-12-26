"""Concurrent batch fetch endpoint (POST /batch)."""
from __future__ import annotations

from fastapi import APIRouter, Request

from ..envelope import ok
from ..errors import ApiError
from ..services.collection import (
    CollectionItem,
    execute_items,
    prepare_item,
    query_items_from_mapping,
)

router = APIRouter()

MAX_BATCH_ITEMS = 50


async def _json_obj(request: Request) -> dict:
    try:
        body = await request.json()
    except Exception:
        raise ApiError(400, "INVALID_JSON", "Request body must be valid JSON")
    if not isinstance(body, dict):
        raise ApiError(400, "INVALID_PARAM", "Request body must be a JSON object")
    return body


@router.post("/batch")
async def batch(request: Request):
    body = await _json_obj(request)
    allowed = {"requests"}
    extra = [k for k in body if k not in allowed]
    if extra:
        raise ApiError(400, "INVALID_PARAM", f"Unknown field(s): {', '.join(map(str, extra))}")
    reqs = body.get("requests")
    if not isinstance(reqs, list) or not reqs:
        raise ApiError(400, "INVALID_PARAM", "requests must be a non-empty array")
    if len(reqs) > MAX_BATCH_ITEMS:
        raise ApiError(400, "INVALID_PARAM", f"requests can contain at most {MAX_BATCH_ITEMS} entries")

    items: list[CollectionItem] = []
    for i, raw in enumerate(reqs):
        if not isinstance(raw, dict):
            raise ApiError(400, "INVALID_PARAM", f"requests[{i}] must be an object")
        extra_keys = [k for k in raw if k not in {"dataset", "path", "params", "body", "label"}]
        if extra_keys:
            raise ApiError(400, "INVALID_PARAM", f"Unknown field(s) in requests[{i}]: {', '.join(map(str, extra_keys))}")
        dataset = raw.get("dataset")
        label = raw.get("label") if isinstance(raw.get("label"), str) and raw.get("label").strip() else (
            dataset if isinstance(dataset, str) and dataset.strip() else f"request{i}"
        )
        try:
            q_items = query_items_from_mapping(raw.get("params"))
        except ApiError as e:
            items.append(CollectionItem(label=label, dataset=str(dataset or ""), error=e))
            continue
        items.append(
            prepare_item(
                label,
                dataset,
                path=raw.get("path"),
                query_items=q_items,
                body=raw.get("body"),
            )
        )

    results, elapsed = await execute_items(items)
    ok_count = sum(1 for r in results if r.get("ok"))
    data = {
        "count": len(results),
        "ok": ok_count,
        "failed": len(results) - ok_count,
        "elapsedMs": elapsed,
        "results": results,
    }
    return ok(data)
