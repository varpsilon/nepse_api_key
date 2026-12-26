"""Extra locally computed analytics derived from cached data."""
from __future__ import annotations

from fastapi import APIRouter

from ..envelope import ok
from ..errors import ApiError
from ..services.charts import normalize_time_window
from ..services.data import price_history
from ..services.indicators import compute_symbol_indicators
from ..services.raw_datasets import _validate_symbol

router = APIRouter()


@router.get("/analytics/indicators/{symbol}")
async def indicators(symbol: str, time: str = "1Y"):
    sym = _validate_symbol(symbol, "symbol")
    time_ = normalize_time_window(time, default="1Y")
    rows = await price_history(sym)
    if not rows:
        raise ApiError(400, "INVALID_SYMBOL", f"No price history for symbol '{sym}'")
    return ok(compute_symbol_indicators(sym, rows, time=time_))
