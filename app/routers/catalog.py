"""Dataset catalog and full-field raw pass-through endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from ..envelope import ok
from ..errors import ApiError
from ..services.raw_datasets import (
    DATASET_MAP,
    DATASETS,
    catalog_public,
    dataset_public,
    prepare_request,
)
from ..services.raw_service import fetch_raw_dataset

router = APIRouter()


def _get_spec(dataset_id: str):
    spec = DATASET_MAP.get(dataset_id)
    if spec is None:
        raise ApiError(
            404,
            "NOT_FOUND",
            f"Unknown dataset '{dataset_id}'. See /catalog for all {len(DATASETS)} datasets.",
        )
    return spec


@router.get("/catalog")
async def get_catalog(
    category: str | None = None,
    search: str | None = None,
):
    data = catalog_public()
    datasets = data["datasets"]
    if category:
        cat_norm = category.strip().lower()
        datasets = [d for d in datasets if d["category"].lower() == cat_norm]
    if search:
        q = search.strip().lower()
        def _matches(d: dict) -> bool:
            hay = " ".join(
                [
                    d["id"],
                    d["title"],
                    d["description"],
                    d["category"],
                    " ".join(d.get("fields", [])),
                    " ".join(d.get("topFields", [])),
                ]
            ).lower()
            return q in hay
        datasets = [d for d in datasets if _matches(d)]
    if category or search:
        data["totalCount"] = data["count"]
        data["count"] = len(datasets)
        data["datasets"] = datasets
    return ok(data)


@router.get("/catalog/{dataset_id}")
async def get_catalog_dataset(dataset_id: str):
    spec = _get_spec(dataset_id)
    return ok(dataset_public(spec))


@router.get("/raw")
async def get_raw_index():
    rows = []
    for spec in DATASETS:
        entry = {
            "id": spec.id,
            "title": spec.title,
            "category": spec.category,
            "method": spec.method,
            "endpoint": f"/raw/{spec.id}",
            "pathStyleEndpoint": f"/raw/{spec.id}/{{value}}" if spec.path_params else None,
        }
        rows.append(entry)
    return ok({"count": len(rows), "datasets": rows})


async def _run_raw(
    request: Request,
    dataset_id: str,
    *,
    expected_method: str,
    path_value: str | None = None,
) -> dict:
    spec = _get_spec(dataset_id)
    if spec.method != expected_method:
        if spec.method == "POST":
            raise ApiError(
                405,
                "METHOD_NOT_ALLOWED",
                f"Dataset '{spec.id}' uses POST /raw/{spec.id} with a JSON body.",
            )
        raise ApiError(
            405,
            "METHOD_NOT_ALLOWED",
            f"Dataset '{spec.id}' uses GET /raw/{spec.id}.",
        )
    body: Any = None
    if expected_method == "POST":
        try:
            body = await request.json()
        except Exception:
            raise ApiError(400, "INVALID_JSON", "Request body must be valid JSON")
    prepared = prepare_request(
        spec,
        path_value=path_value,
        # api_key is consumed by the flexible-key middleware, not a dataset param.
        query_items=[
            (k, v)
            for k, v in request.query_params.multi_items()
            if k.lower() != "api_key"
        ],
        body=body,
    )
    payload = await fetch_raw_dataset(spec, prepared)
    return ok(payload)


@router.get("/raw/{dataset_id}")
async def raw_get(request: Request, dataset_id: str):
    return await _run_raw(request, dataset_id, expected_method="GET")


@router.get("/raw/{dataset_id}/{path_value:path}")
async def raw_get_path(request: Request, dataset_id: str, path_value: str):
    return await _run_raw(
        request,
        dataset_id,
        expected_method="GET",
        path_value=path_value,
    )


@router.post("/raw/{dataset_id}")
async def raw_post(request: Request, dataset_id: str):
    return await _run_raw(request, dataset_id, expected_method="POST")
