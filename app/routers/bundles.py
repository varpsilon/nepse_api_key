"""Research bundle endpoints: stock 360, market snapshot, everything."""
from __future__ import annotations

from fastapi import APIRouter

from ..envelope import ok
from ..services.bundles import build_everything_bundle, build_market_bundle, build_stock_bundle

router = APIRouter()


@router.get("/bundle/stock/{symbol}")
async def stock_bundle(symbol: str):
    return ok(await build_stock_bundle(symbol))


@router.get("/bundle/market")
async def market_bundle(duration: str = "1W"):
    return ok(await build_market_bundle(duration))


@router.get("/bundle/everything")
async def everything_bundle(ids: str | None = None):
    id_list = [x.strip() for x in ids.split(",") if x.strip()] if ids else None
    return ok(await build_everything_bundle(id_list))
