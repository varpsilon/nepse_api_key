"""One-call research bundles combining multiple raw datasets concurrently."""
from __future__ import annotations

from typing import Any

from ..envelope import now_utc_iso
from ..errors import ApiError
from ..timeutils import is_market_open
from .collection import CollectionItem, execute_items, prepare_item, split_results
from .raw_datasets import DATASETS, DATASET_MAP, _validate_enum, _validate_symbol, example_request

_MOVER_SPEC = DATASET_MAP["top-gainers-losers"]
_DURATION_SPEC = next(p for p in _MOVER_SPEC.params if p.name == "duration")


def _stock_items(sym: str) -> list[CollectionItem]:
    return [
        prepare_item("quote", "mini-screener"),
        prepare_item("profile", "company-profile", path=sym),
        prepare_item("fundamentals", "fundamental-values", path=sym),
        prepare_item("industryAverage", "fundamental-industry-average", path=sym),
        prepare_item("technicalRatings", "technical-ratings", path=sym),
        prepare_item("peers", "security-peers", path=sym),
        prepare_item("changeSummary", "price-history-change-summary", path=sym),
        prepare_item(
            "priceHistory", "price-history",
            query_items=[("Symbol", sym), ("Page", "1"), ("Size", "100")],
        ),
        prepare_item(
            "dividends", "dividends",
            query_items=[("Symbol", sym), ("Page", "1"), ("Size", "25")],
        ),
        prepare_item(
            "announcements", "announcements",
            query_items=[("Symbol", sym), ("Page", "1"), ("Size", "25")],
        ),
        prepare_item(
            "stockActions", "stock-actions",
            query_items=[("Symbol", sym), ("Page", "1"), ("Size", "25")],
        ),
        prepare_item(
            "news", "stock-news",
            query_items=[("companySymbol", sym), ("page", "1"), ("limit", "15")],
        ),
        prepare_item(
            "rateTradeBreakdown", "rate-trade-breakdown",
            query_items=[("Symbol", sym)],
        ),
    ]


def _pick_quote(payload: Any, sym: str) -> dict | None:
    rows = payload if isinstance(payload, list) else (
        payload.get("content") if isinstance(payload, dict) and isinstance(payload.get("content"), list) else []
    )
    for row in rows or []:
        if isinstance(row, dict) and str(row.get("symbol") or "").upper() == sym:
            return row
    return None


async def build_stock_bundle(symbol: str) -> dict:
    sym = _validate_symbol(symbol, "symbol")
    items = _stock_items(sym)
    results, elapsed = await execute_items(items)
    for r in results:
        if r.get("label") == "quote" and r.get("ok"):
            r["data"] = _pick_quote(r.get("data"), sym)
    sections, errors, ok_count, failed = split_results(results)
    return {
        "symbol": sym,
        "generatedAt": now_utc_iso(),
        "marketOpen": is_market_open(),
        "elapsedMs": elapsed,
        "requested": len(items),
        "ok": ok_count,
        "failed": failed,
        **sections,
        "errors": errors,
    }


async def build_market_bundle(duration: str = "1W") -> dict:
    dur = _validate_enum(duration, _DURATION_SPEC)
    items = [
        prepare_item("marketStatus", "market-status"),
        prepare_item("homeSnapshot", "home-page-data"),
        prepare_item("indices", "index-list"),
        prepare_item("indexHistoryNepse", "index-datewise", query_items=[("IndexId", "1"), ("Page", "1"), ("Size", "100")]),
        prepare_item("topGainers", "top-gainers-losers", query_items=[("duration", dur), ("type", "GAINERS")]),
        prepare_item("topLosers", "top-gainers-losers", query_items=[("duration", dur), ("type", "LOSERS")]),
        prepare_item("circuitSetup", "circuit-setup"),
        prepare_item("highLow52w", "high-low-52w"),
        prepare_item("unusualTrades", "unusual-trades"),
    ]
    results, elapsed = await execute_items(items)
    sections, errors, ok_count, failed = split_results(results)
    return {
        "generatedAt": now_utc_iso(),
        "marketOpen": is_market_open(),
        "duration": dur,
        "elapsedMs": elapsed,
        "requested": len(items),
        "ok": ok_count,
        "failed": failed,
        **sections,
        "errors": errors,
    }


async def build_everything_bundle(ids: list[str] | None = None) -> dict:
    specs = []
    if ids:
        seen: set[str] = set()
        for raw in ids:
            ds = raw.strip()
            if not ds:
                continue
            if ds not in DATASET_MAP:
                raise ApiError(400, "INVALID_PARAM", f"Unknown dataset '{ds}'. See /catalog.")
            if ds not in seen:
                seen.add(ds)
                specs.append(DATASET_MAP[ds])
    else:
        specs = list(DATASETS)

    items: list[CollectionItem] = []
    for spec in specs:
        try:
            prepared = example_request(spec)
            items.append(CollectionItem(label=spec.id, dataset=spec.id, spec=spec, prepared=prepared))
        except ApiError as e:
            items.append(CollectionItem(label=spec.id, dataset=spec.id, spec=spec, error=e))

    results, elapsed = await execute_items(items)
    sections, errors, ok_count, failed = split_results(results)
    return {
        "generatedAt": now_utc_iso(),
        "marketOpen": is_market_open(),
        "elapsedMs": elapsed,
        "requested": len(specs),
        "ok": ok_count,
        "failed": failed,
        "sections": sections,
        "errors": errors,
    }
