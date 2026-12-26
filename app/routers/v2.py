"""V2 root API: market, indices, stocks, rankings, floorsheet, brokers,
companies, fundamentals, corporate actions, offerings, mutual funds,
announcements, market depth, history, analytics, indicators, reference,
system, streaming and developer account endpoints.

Existing ShareHub-compatible and raw/batch/bundle/analytics routes remain
unchanged; these endpoints are additive and use the same envelope.
"""
from __future__ import annotations

import asyncio
import csv
import io
import json
import math
import re
from datetime import datetime, timedelta
from typing import Any
from fastapi import APIRouter, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, Response

from ..envelope import ok, now_utc_iso
from ..errors import ApiError
from ..validation import require_enum, require_int, require_bool, require_date, short_symbol
from ..config import get_settings
from ..services import data as upstream
from ..services import securities as sec
from ..services import market as mkt
from ..services import indices_service as idx_svc
from ..services import brokers_ext as brokers_svc
from ..services import companies as companies_svc
from ..services import fundamentals as fundamentals_svc
from ..services import corporate_actions as corp_actions
from ..services import offerings as offerings_svc
from ..services import mutual_funds as mutual_funds_svc
from ..services import announcements as announcements_svc
from ..services import market_depth as market_depth_svc
from ..services import history_analytics as history_svc
from ..services import technical as technical_svc
from ..services import reference as reference_svc
from ..services import accounts as accounts_svc
from ..services.common import (
    as_int, date_str, first_not_none, num, pct_change, round_or_none,
    safe_div, validate_symbol, q_int, q_float, q_bool, q_enum, normalize_page_payload,
    paginate, today_date,
)

router = APIRouter()


# ---------------------------------------------------------------- helpers ---

def _page_size(v: str | None, default: int = 20, minimum: int = 1, maximum: int = 500) -> int:
    return q_int(v, "size", default=default, minimum=minimum, maximum=maximum)


def _page(v: str | None, default: int = 1) -> int:
    return q_int(v, "page", default=default, minimum=1, maximum=100000)


def _symbol(v: str | None, required: bool = True) -> str | None:
    if v is None or str(v).strip() == "":
        if required:
            raise ApiError(400, "INVALID_SYMBOL", "symbol is required")
        return None
    return validate_symbol(v, "symbol")


def _date(v: str | None, required: bool = False, code: str = "INVALID_DATE") -> str | None:
    if v is None or str(v).strip() == "":
        if required:
            raise ApiError(400, code, "date is required (YYYY-MM-DD)")
        return None
    return require_date(v, "date", code=code)


def _period(v: str | None, default: str = "1D") -> str:
    v = (v or default).strip().upper()
    if v not in {"1D", "7D", "15D", "30D", "1Y"}:
        raise ApiError(400, "INVALID_PERIOD", "period must be one of: 1D, 7D, 15D, 30D, 1Y")
    return v


def _time(v: str | None, default: str = "1Y") -> str:
    if v is None or str(v).strip() == "":
        return default
    return v.strip().upper()


def _top(v: str | None, default: int = 20, maximum: int = 500) -> int:
    return q_int(v, "top", default=default, minimum=1, maximum=maximum)


def _int_param(v: str | None, what: str, default: int, minimum: int, maximum: int) -> int:
    return q_int(v, what, default=default, minimum=minimum, maximum=maximum)


def _float_param(v: str | None, what: str, default: float | None = None) -> float | None:
    return q_float(v, what, default=default)


def _bool_param(v: str | None, what: str, default: bool = False) -> bool:
    if v is None or str(v).strip() == "":
        return default
    return q_bool(v, what, default=default)


def _enum_param(v: str | None, allowed: list[str], what: str, default: str | None = None) -> str | None:
    return q_enum(v, allowed, what, default=default)


def _csv_response(rows: list[dict], filename: str, fields: list[str] | None = None) -> Response:
    """Return rows as a downloadable CSV attachment (for tabular exports)."""
    rows = [r for r in (rows or []) if isinstance(r, dict)]
    cols = list(fields or (list(rows[0].keys()) if rows else []))
    def cell(v):
        if v is None:
            return ""
        if isinstance(v, (dict, list)):
            return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
        if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
            return "'" + v
        return v

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: cell(v) for k, v in row.items() if k in cols})
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", filename).strip("-") or "export.csv"
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe}"'},
    )


def _paginate(items: list, page: int, size: int) -> dict:
    total = len(items)
    total_pages = math.ceil(total / size) if size else 0
    start = (page - 1) * size
    page_items = items[start:start + size]
    return {
        "pageIndex": page,
        "pageSize": size,
        "totalItems": total,
        "totalPages": total_pages,
        "hasPrevious": page > 1,
        "hasNext": page < total_pages,
        "count": len(page_items),
        "items": page_items,
    }


def _validate_symbols(raw: str | None, *, max_items: int = 20) -> list[str]:
    if not raw:
        return []
    parts = [p.strip().upper() for p in str(raw).split(",") if p.strip()]
    out: list[str] = []
    for p in parts:
        if not p:
            continue
        v = validate_symbol(p, "symbol")
        if v not in out:
            out.append(v)
    if len(out) > max_items:
        raise ApiError(400, "INVALID_PARAM", f"symbols is limited to {max_items} entries")
    if not out:
        raise ApiError(400, "INVALID_PARAM", "symbols is required")
    return out


# ---------------------------------------------------------------- market ----

@router.get("/market/status")
async def market_status():
    return ok(await mkt.market_status_data())


@router.get("/market/summary")
async def market_summary_route():
    return ok(await mkt.market_summary_data())


@router.get("/market/overview")
async def market_overview_route():
    return ok(await mkt.market_overview_data())


@router.get("/market/statistics")
async def market_statistics_route():
    return ok(await mkt.market_statistics_data())


@router.get("/market/indices")
async def market_indices_route():
    rows = await mkt.indices_overview()
    return ok({"count": len(rows), "indices": rows})


@router.get("/market/marcap")
async def market_marcap_route():
    return ok(await mkt.marcap_data())


@router.get("/market/marcap/history")
async def market_marcap_history_route(time: str = Query(default="1Y")):
    return ok(await mkt.marcap_history_data(time=_time(time, "1Y")))


@router.get("/market/breadth")
async def market_breadth_route():
    return ok(await mkt.breadth_data())


@router.get("/market/sector-performance")
async def market_sector_performance_route():
    return ok({"count": len(await mkt.sector_rows()), "sectors": await mkt.sector_rows()})


@router.get("/market/heatmap")
async def market_heatmap_route():
    return ok(await mkt.heatmap_data())


@router.get("/market/price-volume")
async def market_price_volume_route():
    return ok(await mkt.price_volume_data())


@router.get("/market/calendar")
async def market_calendar_route(year: int = Query(default=None)):
    year = int(year or datetime.now().year)
    return ok(await mkt.calendar_data(year))


@router.get("/market/gainers")
async def market_gainers_route(top: str = Query(default="20"), sector: str | None = Query(default=None)):
    data = await sec.ranking_rows(metric="changepercent", direction="desc", top=_top(top), sector=sector, positive_only=True)
    data["type"] = "gainers"
    data["disclaimer"] = "Computed from active equities using latest LTP changePercent; not an official ranking."
    return ok(data)


@router.get("/market/losers")
async def market_losers_route(top: str = Query(default="20"), sector: str | None = Query(default=None)):
    data = await sec.ranking_rows(metric="changepercent", direction="asc", top=_top(top), sector=sector, negative_only=True)
    data["type"] = "losers"
    data["disclaimer"] = "Computed from active equities using latest LTP changePercent; not an official ranking."
    return ok(data)


@router.get("/market/top-turnover")
async def market_top_turnover_route(top: str = Query(default="20"), sector: str | None = Query(default=None)):
    data = await sec.ranking_rows(metric="turnover", direction="desc", top=_top(top), sector=sector)
    data["type"] = "top-turnover"
    return ok(data)


@router.get("/market/top-volume")
async def market_top_volume_route(top: str = Query(default="20"), sector: str | None = Query(default=None)):
    data = await sec.ranking_rows(metric="volume", direction="desc", top=_top(top), sector=sector)
    data["type"] = "top-volume"
    return ok(data)


@router.get("/market/top-transactions")
async def market_top_transactions_route(top: str = Query(default="20"), sector: str | None = Query(default=None)):
    data = await sec.ranking_rows(metric="transactions", direction="desc", top=_top(top), sector=sector)
    data["type"] = "top-transactions"
    return ok(data)


@router.get("/market/top-traded")
async def market_top_traded_route(top: str = Query(default="20"), sector: str | None = Query(default=None), rank_by: str | None = Query(default=None)):
    data = await sec.ranking_rows(metric=("turnover" if rank_by is None else rank_by), direction="desc", top=_top(top), sector=sector)
    data["type"] = "top-traded"
    return ok(data)


@router.get("/market/most-active")
async def market_most_active_route(top: str = Query(default="20"), sector: str | None = Query(default=None), rank_by: str | None = Query(default=None)):
    data = await sec.ranking_rows(metric=("transactions" if rank_by is None else rank_by), direction="desc", top=_top(top), sector=sector)
    data["type"] = "most-active"
    return ok(data)


@router.get("/market/52-week-highs")
async def market_52w_highs_route(top: str = Query(default="50"), tolerance_percent: str | None = Query(default="0"), sector: str | None = Query(default=None)):
    return ok(await sec.high_low_ranking("high", tolerance_percent=q_float(tolerance_percent, "tolerance_percent", default=0.0) or 0.0, top=_top(top, default=50), sector=sector))


@router.get("/market/52-week-lows")
async def market_52w_lows_route(top: str = Query(default="50"), tolerance_percent: str | None = Query(default="0"), sector: str | None = Query(default=None)):
    return ok(await sec.high_low_ranking("low", tolerance_percent=q_float(tolerance_percent, "tolerance_percent", default=0.0) or 0.0, top=_top(top, default=50), sector=sector))


@router.get("/market/all-time-highs")
async def market_all_time_highs_route(top: str = Query(default="50"), tolerance_percent: str | None = Query(default="0"), sector: str | None = Query(default=None)):
    return ok(await sec.all_time_ranking("high", tolerance_percent=q_float(tolerance_percent, "tolerance_percent", default=0.0) or 0.0, top=_top(top, default=50), sector=sector))


@router.get("/market/all-time-lows")
async def market_all_time_lows_route(top: str = Query(default="50"), tolerance_percent: str | None = Query(default="0"), sector: str | None = Query(default=None)):
    return ok(await sec.all_time_ranking("low", tolerance_percent=q_float(tolerance_percent, "tolerance_percent", default=0.0) or 0.0, top=_top(top, default=50), sector=sector))


# --------------------------------------------------------------- indices ----

@router.get("/indices")
async def indices_list_route(sector: str | None = Query(default=None)):
    data = await idx_svc.index_summary_all()
    market = data["marketIndices"]
    sectors = data["sectorIndices"]
    if sector:
        target = await sec.resolve_sector_name(sector)
        sectors = [s for s in sectors if str(s.get("sector") or "").strip().lower() == str(target or "").strip().lower()]
        market = []
    return ok({"count": len(market) + len(sectors), "marketIndices": market, "sectorIndices": sectors, "total": len(market) + len(sectors)})


@router.get("/indices/nepse")
async def index_nepse_route():
    return ok(await idx_svc.index_detail("NEPSE"))


@router.get("/indices/sensitive")
async def index_sensitive_route():
    return ok(await idx_svc.index_detail("SENSITIVE"))


@router.get("/indices/float")
async def index_float_route():
    return ok(await idx_svc.index_detail("FLOAT"))


@router.get("/indices/sensitive-float")
async def index_sensitive_float_route():
    return ok(await idx_svc.index_detail("SENFLOAT"))


@router.get("/indices/sectors")
async def index_sectors_route():
    rows = await idx_svc.sector_indices()
    return ok({"count": len(rows), "sectors": rows, "note": "Sector indices as published; constituent weights are not available."})


@router.get("/indices/contributions")
async def index_contributions_route(index: str | None = Query(default="NEPSE"), date: str | None = Query(default=None)):
    d = _date(date, required=False)
    return ok(await idx_svc.index_contributions(index or "NEPSE", date=d))


@router.get("/indices/{index}")
async def index_detail_route(index: str):
    return ok(await idx_svc.index_detail(index))


@router.get("/indices/{index}/history")
async def index_history_route(index: str, time: str = Query(default="ALL"), interval: str = Query(default="daily"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None)):
    return ok(await idx_svc.index_history(index, time=_time(time, "ALL"), interval=interval, from_date=_date(from_date), to_date=_date(to_date)))


@router.get("/indices/{index}/chart")
async def index_chart_route(index: str, time: str = Query(default="1Y"), interval: str = Query(default="daily")):
    return ok(await idx_svc.index_chart(index, time=_time(time, "1Y"), interval=interval))


@router.get("/indices/{index}/constituents")
async def index_constituents_route(index: str, date: str | None = Query(default=None)):
    d = _date(date, required=False)
    return ok(await idx_svc.index_contributions(index, date=d))


@router.get("/indices/{index}/performance")
async def index_performance_route(index: str):
    return ok(await idx_svc.index_performance(index))


# -------------------------------------------------------------- stocks ----

@router.get("/stocks")
async def stocks_list_route(sector: str | None = Query(default=None), instrument_type: str | None = Query(default=None), status: str | None = Query(default=None), search: str | None = Query(default=None), top: str | None = Query(default=None)):
    rows = await sec.all_listed_stocks(sector=sector, instrument_type=instrument_type, status=status, top=_top(top, 1000) if top else None)
    if search:
        q = search.strip().lower()
        rows = [r for r in rows if q in str(r.get("symbol") or "").lower() or q in str(r.get("name") or "").lower() or q in str(r.get("sector") or "").lower()]
    return ok({"count": len(rows), "totalItems": len(rows), "stocks": rows, "note": "Latest listed-equity snapshot; use /stocks/screener for filter/sort."})


@router.get("/stocks/screener")
async def stocks_screener_route(
    sector: str | None = Query(default=None),
    symbol: str | None = Query(default=None),
    status: str | None = Query(default=None),
    instrument_type: str | None = Query(default=None),
    include_inactive: str | None = Query(default=None),
    promoter: str | None = Query(default=None),
    ltp_min: str | None = Query(default=None),
    ltp_max: str | None = Query(default=None),
    market_cap_min: str | None = Query(default=None),
    market_cap_max: str | None = Query(default=None),
    eps_min: str | None = Query(default=None),
    eps_max: str | None = Query(default=None),
    pe_min: str | None = Query(default=None),
    pe_max: str | None = Query(default=None),
    pb_min: str | None = Query(default=None),
    pb_max: str | None = Query(default=None),
    dividend_yield_min: str | None = Query(default=None),
    dividend_yield_max: str | None = Query(default=None),
    change_percent_min: str | None = Query(default=None),
    change_percent_max: str | None = Query(default=None),
    volume_min: str | None = Query(default=None),
    volume_max: str | None = Query(default=None),
    turnover_min: str | None = Query(default=None),
    turnover_max: str | None = Query(default=None),
    high_52w_min: str | None = Query(default=None),
    high_52w_max: str | None = Query(default=None),
    low_52w_min: str | None = Query(default=None),
    low_52w_max: str | None = Query(default=None),
    range_position_min: str | None = Query(default=None),
    range_position_max: str | None = Query(default=None),
    sort_by: str = Query(default="symbol"),
    order: str = Query(default="asc"),
    top: str | None = Query(default=None),
    page: str | None = Query(default=None),
    size: str | None = Query(default=None),
    format: str | None = Query(default=None),
):
    top_n = _top(top, 1000) if top else None
    data = await sec.stock_screener(
        sector=sector,
        symbol=symbol,
        status=status,
        instrument_type=instrument_type,
        include_inactive=_bool_param(include_inactive, "include_inactive", False),
        promoter=_enum_param(promoter, ["true", "false"], "promoter") and _bool_param(promoter, "promoter", False) if promoter is not None else None,
        ltp_min=_float_param(ltp_min, "ltp_min"),
        ltp_max=_float_param(ltp_max, "ltp_max"),
        market_cap_min=_float_param(market_cap_min, "market_cap_min"),
        market_cap_max=_float_param(market_cap_max, "market_cap_max"),
        eps_min=_float_param(eps_min, "eps_min"),
        eps_max=_float_param(eps_max, "eps_max"),
        pe_min=_float_param(pe_min, "pe_min"),
        pe_max=_float_param(pe_max, "pe_max"),
        pb_min=_float_param(pb_min, "pb_min"),
        pb_max=_float_param(pb_max, "pb_max"),
        dividend_yield_min=_float_param(dividend_yield_min, "dividend_yield_min"),
        dividend_yield_max=_float_param(dividend_yield_max, "dividend_yield_max"),
        change_percent_min=_float_param(change_percent_min, "change_percent_min"),
        change_percent_max=_float_param(change_percent_max, "change_percent_max"),
        volume_min=_float_param(volume_min, "volume_min"),
        volume_max=_float_param(volume_max, "volume_max"),
        turnover_min=_float_param(turnover_min, "turnover_min"),
        turnover_max=_float_param(turnover_max, "turnover_max"),
        high_52w_min=_float_param(high_52w_min, "high_52w_min"),
        high_52w_max=_float_param(high_52w_max, "high_52w_max"),
        low_52w_min=_float_param(low_52w_min, "low_52w_min"),
        low_52w_max=_float_param(low_52w_max, "low_52w_max"),
        range_position_min=_float_param(range_position_min, "range_position_min"),
        range_position_max=_float_param(range_position_max, "range_position_max"),
        sort_by=sort_by,
        order=order,
        top=top_n,
        page=_page(page),
        size=_page_size(size, 100, 1, 500) if size else None,
    )
    if _enum_param(format, ["json", "csv"], "format", "json") == "csv":
        return _csv_response(data.get("rows") or [], "nepse-stock-screener.csv")
    return ok(data)


@router.get("/stocks/most-undervalued")
async def stocks_undervalued_route(top: str = Query(default="20"), sector: str | None = Query(default=None)):
    return ok(await sec.valuation_ranking("undervalued", top=_top(top), sector=sector))


@router.get("/stocks/most-overvalued")
async def stocks_overvalued_route(top: str = Query(default="20"), sector: str | None = Query(default=None)):
    return ok(await sec.valuation_ranking("overvalued", top=_top(top), sector=sector))


@router.get("/stocks/quotes")
async def stocks_quotes_route(symbols: str | None = Query(default=None)):
    """Batch quote lookup for up to 50 symbols; per-symbol failures are reported inline."""
    syms = _validate_symbols(symbols, max_items=50)
    if not syms:
        raise ApiError(400, "INVALID_PARAM", "symbols is required (comma-separated)")

    async def one(sym: str) -> dict:
        try:
            q = await sec.stock_quote(sym)
            return {"symbol": sym, "ok": True, **q}
        except ApiError as e:
            return {"symbol": sym, "ok": False, "code": e.code, "message": e.message}
        except Exception as e:
            return {"symbol": sym, "ok": False, "code": "ERROR", "message": str(e)[:160]}

    rows = await asyncio.gather(*(one(sym) for sym in syms))
    failed = [r for r in rows if not r.get("ok")]
    return ok({
        "count": len(rows),
        "ok": len(rows) - len(failed),
        "failed": len(failed),
        "asOf": now_utc_iso(),
        "quotes": rows,
        "errors": failed,
    })


@router.get("/stocks/{symbol}")
async def stock_detail_route(symbol: str):
    data = await sec.stock_snapshot(symbol)
    try:
        fund = await fundamentals_svc.company_fundamentals(symbol)
        data["fundamentals"] = {
            "asOf": fund.get("asOf"),
            "periodCount": fund.get("periodCount"),
            "latestPeriod": fund.get("latestPeriod"),
            "metrics": fund.get("metrics"),
            "availability": fund.get("availability"),
        }
    except Exception as exc:
        data["fundamentals"] = {"available": False, "note": f"Latest fundamentals unavailable: {str(exc)[:120]}"}
    return ok(data)


@router.get("/stocks/{symbol}/quote")
async def stock_quote_route(symbol: str):
    return ok(await sec.stock_quote(symbol))


@router.get("/stocks/{symbol}/ohlc")
async def stock_ohlc_route(symbol: str):
    return ok(await sec.stock_ohlc(symbol))


@router.get("/stocks/{symbol}/history")
async def stock_history_route(symbol: str, time: str = Query(default="ALL"), interval: str = Query(default="daily"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None), format: str | None = Query(default=None)):
    data = await sec.stock_history(symbol, time=_time(time, "ALL"), interval=interval, from_date=_date(from_date), to_date=_date(to_date))
    if _enum_param(format, ["json", "csv"], "format", "json") == "csv":
        return _csv_response(data.get("rows") or [], f"{data.get('symbol', symbol)}-history-{data.get('interval', interval)}.csv")
    return ok(data)


@router.get("/stocks/{symbol}/chart")
async def stock_chart_route(symbol: str, time: str = Query(default="1Y"), interval: str = Query(default="daily")):
    return ok(await sec.stock_chart(symbol, time=_time(time, "1Y"), interval=interval))


@router.get("/stocks/{symbol}/intraday")
async def stock_intraday_route(symbol: str):
    return ok(await sec.stock_intraday(symbol))


@router.get("/stocks/{symbol}/52-week")
async def stock_52_week_route(symbol: str):
    return ok(await sec.stock_52_week(symbol))


@router.get("/stocks/{symbol}/all-time-high-low")
async def stock_all_time_route(symbol: str):
    return ok(await sec.stock_all_time(symbol))


@router.get("/stocks/{symbol}/market-depth")
async def stock_market_depth_route(symbol: str):
    return ok(await market_depth_svc.depth_for_symbol(symbol))


@router.get("/stocks/{symbol}/trades")
async def stock_trades_route(symbol: str, date: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    d = _date(date)
    data = await sec.stock_trades(symbol, date=d, page=_page(page), size=_page_size(size, 50, 1, 500))
    return ok(data)


@router.get("/stocks/{symbol}/statistics")
async def stock_statistics_route(symbol: str):
    return ok(await sec.stock_statistics(symbol))


@router.get("/stocks/{symbol}/price-volume")
async def stock_price_volume_route(symbol: str, time: str = Query(default="1Y")):
    return ok(await sec.stock_price_volume(symbol, time=_time(time, "1Y")))


@router.get("/stocks/{symbol}/performance")
async def stock_performance_route(symbol: str):
    return ok(await sec.stock_performance(symbol))


@router.get("/stocks/{symbol}/brokers")
async def stock_brokers_route(symbol: str, period: str = Query(default="1D"), top: str = Query(default="20")):
    return ok(await brokers_svc.stock_brokers(symbol, period=_period(period, "1D"), top=_top(top, 100)))


# ------------------------------------------------------------ floorsheet ----

@router.get("/floorsheet")
async def floorsheet_route(
    date: str | None = Query(default=None),
    page: str | None = Query(default=None),
    size: str | None = Query(default=None),
    last_id: str | None = Query(default=None),
    symbol: str | None = Query(default=None),
    buyer: str | None = Query(default=None),
    seller: str | None = Query(default=None),
    min_quantity: str | None = Query(default=None),
    format: str | None = Query(default=None),
):
    from ..services.floorsheet_ext import floorsheet_rows  # noqa
    data = await floorsheet_rows(_date(date), _page(page), _page_size(size, 100, 1, 500), symbol=_symbol(symbol, False), buyer=buyer, seller=seller, min_quantity=q_int(min_quantity, "min_quantity", default=None, minimum=0, maximum=100000000000))
    if _enum_param(format, ["json", "csv"], "format", "json") == "csv":
        fields = ["contractId", "symbol", "name", "buyerMemberId", "sellerMemberId", "buyerBrokerName", "sellerBrokerName", "quantity", "rate", "amount", "tradeType", "businessDate", "tradeTime"]
        return _csv_response(data.get("rows") or [], f"nepse-floorsheet-{data.get('date') or 'latest'}.csv", fields=fields)
    return ok(data)


@router.get("/floorsheet/statistics")
async def floorsheet_statistics_route(date: str | None = Query(default=None), top: str = Query(default="20")):
    from ..services import floorsheet_ext
    return ok(await floorsheet_ext.floorsheet_statistics(_date(date), _top(top, 100)))


@router.get("/floorsheet/large-trades")
async def floorsheet_large_trades_route(
    date: str | None = Query(default=None),
    min_quantity: str | None = Query(default="10000"),
    symbol: str | None = Query(default=None),
    page: str | None = Query(default=None),
    size: str | None = Query(default=None),
):
    from ..services import floorsheet_ext
    return ok(await floorsheet_ext.bulk_transactions(_date(date), _symbol(symbol, False), q_int(min_quantity, "min_quantity", default=10000, minimum=1, maximum=100000000000), _page(page), _page_size(size, 50, 1, 500)))


@router.get("/floorsheet/bulk")
async def floorsheet_bulk_route(
    date: str | None = Query(default=None),
    symbol: str | None = Query(default=None),
    min_quantity: str | None = Query(default="5000"),
    buyer: str | None = Query(default=None),
    seller: str | None = Query(default=None),
    page: str | None = Query(default=None),
    size: str | None = Query(default=None),
):
    from ..services import floorsheet_ext
    return ok(await floorsheet_ext.bulk_transactions(_date(date), _symbol(symbol, False), q_int(min_quantity, "min_quantity", default=5000, minimum=1, maximum=100000000000), _page(page), _page_size(size, 100, 1, 500), buyer=buyer, seller=seller))


@router.get("/floorsheet/stock/{symbol}")
async def floorsheet_stock_route(symbol: str, date: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    sym = _symbol(symbol)
    from ..services import floorsheet_ext
    return ok(await floorsheet_ext.floorsheet_by_symbol(sym, date=_date(date), page=_page(page), size=_page_size(size, 50, 1, 500)))


@router.get("/floorsheet/broker/{broker_id}")
async def floorsheet_broker_route(broker_id: str, date: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    from ..services import floorsheet_ext
    return ok(await floorsheet_ext.floorsheet_by_broker(broker_id, date=_date(date), page=_page(page), size=_page_size(size, 50, 1, 500)))


@router.get("/floorsheet/date/{date}")
async def floorsheet_date_route(date: str, page: str | None = Query(default=None), size: str | None = Query(default=None)):
    d = require_date(date, "date")
    from ..services import floorsheet_ext
    return ok(await floorsheet_ext.floorsheet_rows(d, _page(page), _page_size(size, 100, 1, 500)))


@router.get("/floorsheet/{contract_id}")
async def floorsheet_contract_route(contract_id: str):
    from ..services import floorsheet_ext
    cid = q_int(contract_id, "contractId", default=None, minimum=1, maximum=100_000_000_000_000_000)
    if cid is None:
        raise ApiError(400, "INVALID_PARAM", "contractId must be an integer")
    return ok(await floorsheet_ext.find_contract(cid))


# ------------------------------------------------------------- brokers ----

@router.get("/brokers")
async def brokers_route(search: str | None = Query(default=None), status: str | None = Query(default=None), top: str | None = Query(default=None)):
    rows = await brokers_svc.all_brokers()
    if search:
        q = search.strip().lower()
        rows = [r for r in rows if q in str(r.get("name") or "").lower() or q in str(r.get("code") or "").lower() or q in str(r.get("slug") or "").lower()]
    total = len(rows)
    if top:
        rows = rows[:_top(top, 100)]
    return ok({"count": len(rows), "totalItems": total, "brokers": rows, "note": "Directory based on upstream public broker data."})


@router.get("/brokers/most-active")
async def brokers_most_active_route(period: str = Query(default="1D"), rank_by: str = Query(default="turnover"), top: str = Query(default="10")):
    return ok(await brokers_svc.broker_most_active(_period(period, "1D"), rank_by=rank_by, top=_top(top, 100)))


@router.get("/brokers/rankings")
async def brokers_rankings_route(period: str = Query(default="1D"), rank_by: str = Query(default="turnover"), top: str = Query(default="100")):
    return ok(await brokers_svc.broker_rankings(_period(period, "1D"), rank_by=rank_by, top=_top(top, 100)))


@router.get("/brokers/{broker_id}")
async def broker_detail_route(broker_id: str, period: str = Query(default="1D")):
    rec = await brokers_svc.resolve_broker(broker_id)
    data = await brokers_svc.broker_period(_period(period, "1D"), rec["code"])
    return ok({"broker": rec, "analysis": data, "calculated": True})


@router.get("/brokers/{broker_id}/branches")
async def broker_branches_route(broker_id: str):
    rec = await brokers_svc.resolve_broker(broker_id)
    return ok({
        "broker": rec,
        "totalBranches": rec.get("totalBranches"),
        "branchesAvailable": False,
        "contacts": rec.get("brokerContacts") or [],
        "note": "Upstream publishes directory information (branch count + contact numbers), not branch addresses.",
    })


@router.get("/brokers/{broker_id}/activity")
async def broker_activity_route(broker_id: str, period: str = Query(default="1D"), date: str | None = Query(default=None)):
    rec = await brokers_svc.resolve_broker(broker_id)
    return ok(await brokers_svc.broker_daily(_period(period, "1D"), rec["code"], _date(date)))


@router.get("/brokers/{broker_id}/buying")
async def broker_buying_route(broker_id: str, period: str = Query(default="1D")):
    rec = await brokers_svc.resolve_broker(broker_id)
    data = await brokers_svc.broker_period(_period(period, "1D"), rec["code"])
    t = data.get("brokerTotals") or {}
    stocks = sorted(data.get("stocks") or [], key=lambda r: r.get("buyAmount") or 0, reverse=True)
    return ok({"broker": rec["code"], "brokerName": rec.get("name"), "period": data.get("period"), "asOf": data.get("asOf"), "total": {"buyQuantity": t.get("buyQuantity"), "buyAmount": t.get("buyAmount"), "buyTransactions": t.get("buyTransactions")}, "stocks": stocks, "calculated": True})


@router.get("/brokers/{broker_id}/selling")
async def broker_selling_route(broker_id: str, period: str = Query(default="1D")):
    rec = await brokers_svc.resolve_broker(broker_id)
    data = await brokers_svc.broker_period(_period(period, "1D"), rec["code"])
    t = data.get("brokerTotals") or {}
    stocks = sorted(data.get("stocks") or [], key=lambda r: r.get("sellAmount") or 0, reverse=True)
    return ok({"broker": rec["code"], "brokerName": rec.get("name"), "period": data.get("period"), "asOf": data.get("asOf"), "total": {"sellQuantity": t.get("sellQuantity"), "sellAmount": t.get("sellAmount"), "sellTransactions": t.get("sellTransactions")}, "stocks": stocks, "calculated": True})


@router.get("/brokers/{broker_id}/net-position")
async def broker_net_route(broker_id: str, period: str = Query(default="1D")):
    rec = await brokers_svc.resolve_broker(broker_id)
    data = await brokers_svc.broker_period(_period(period, "1D"), rec["code"])
    t = data.get("brokerTotals") or {}
    total = t.get("buyAmount") or 0.0
    return ok({"broker": rec["code"], "brokerName": rec.get("name"), "period": data.get("period"), "asOf": data.get("asOf"), "netQuantity": t.get("netQuantity"), "netAmount": t.get("netAmount"), "buyAmount": t.get("buyAmount"), "sellAmount": t.get("sellAmount"), "disclaimer": "Net activity from floorsheet aggregates; not a statement of beneficial ownership.", "calculated": True})


@router.get("/brokers/{broker_id}/stocks")
async def broker_stocks_route(broker_id: str, period: str = Query(default="1D")):
    rec = await brokers_svc.resolve_broker(broker_id)
    data = await brokers_svc.broker_period(_period(period, "1D"), rec["code"])
    return ok({"broker": rec["code"], "brokerName": rec.get("name"), "period": data.get("period"), "asOf": data.get("asOf"), "totalQuantity": (data.get("brokerTotals") or {}).get("totalQuantity"), "totalAmount": (data.get("brokerTotals") or {}).get("totalAmount"), "stocks": data.get("stocks") or [], "calculated": True})


@router.get("/brokers/{broker_id}/history")
async def broker_history_route(broker_id: str, period: str = Query(default="7D")):
    rec = await brokers_svc.resolve_broker(broker_id)
    return ok(await brokers_svc.broker_history(rec["code"], _period(period, "7D")))


@router.get("/brokers/{broker_id}/favourites")
async def broker_favourites_route(broker_id: str, period: str = Query(default="1D"), rank_by: str = Query(default="amount"), top: str = Query(default="5")):
    rec = await brokers_svc.resolve_broker(broker_id)
    data = await brokers_svc.broker_period(_period(period, "1D"), rec["code"])
    key = "buyAmount" if rank_by == "buy_amount" else ("sellAmount" if rank_by == "sell_amount" else ("totalAmount" if rank_by in ("amount", "total_amount") else "totalQuantity"))
    return ok({"broker": rec["code"], "brokerName": rec.get("name"), "period": data.get("period"), "asOf": data.get("asOf"), "rankBy": key, "top": _top(top, 20), "stocks": sorted(data.get("stocks") or [], key=lambda r: r.get(key) or 0, reverse=True)[:_top(top, 20)], "calculated": True})


# ------------------------------------------------------------ companies ----

@router.get("/companies")
async def companies_route(search: str | None = Query(default=None), sector: str | None = Query(default=None), status: str | None = Query(default=None), instrument_type: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    data = await companies_svc.companies_list(search=search, sector=sector, status=status, instrument_type=instrument_type, page=_page(page), size=_page_size(size, 100, 1, 500) if size else None)
    return ok(data)


@router.get("/companies/{symbol}")
async def company_detail_route(symbol: str):
    return ok(await companies_svc.company_detail(symbol))


@router.get("/companies/{symbol}/details")
async def company_details_route(symbol: str):
    data = await companies_svc.company_detail(symbol)
    return ok({"symbol": data["symbol"], "company": data, "note": "Complete profile incl. ownership and cap information; repeat of /companies/{symbol} for clarity."})


@router.get("/companies/{symbol}/sector")
async def company_sector_route(symbol: str):
    return ok(await companies_svc.company_sector(symbol))


@router.get("/companies/{symbol}/capital")
async def company_capital_route(symbol: str):
    return ok(await companies_svc.company_capital(symbol))


@router.get("/companies/{symbol}/ownership")
async def company_ownership_route(symbol: str):
    return ok(await companies_svc.company_ownership(symbol))


@router.get("/companies/{symbol}/management")
async def company_management_route(symbol: str):
    return ok(await companies_svc.company_management(symbol))


@router.get("/companies/{symbol}/financials")
async def company_financials_route(symbol: str):
    return ok(await fundamentals_svc.financials_statements(symbol))


@router.get("/companies/{symbol}/announcements")
async def company_announcements_route(symbol: str, page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await companies_svc.company_announcements(symbol, _page(page), _page_size(size, 20, 1, 100)))


@router.get("/companies/{symbol}/actions")
async def company_actions_route(symbol: str):
    return ok(await companies_svc.company_actions(symbol))


@router.get("/companies/{symbol}/securities")
async def company_securities_route(symbol: str):
    return ok(await companies_svc.company_securities(symbol))


# ---------------------------------------------------------- fundamentals ----

@router.get("/fundamentals")
async def fundamentals_route(sector: str | None = Query(default=None), search: str | None = Query(default=None), top: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await fundamentals_svc.fundamentals_all(sector=sector, search=search, top=_top(top, 1000) if top else None, page=_page(page), size=_page_size(size, 100, 1, 500) if size else None))


@router.get("/fundamentals/{symbol}")
async def fundamentals_detail_route(symbol: str, include_industry: str | None = Query(default=None)):
    return ok(await fundamentals_svc.company_fundamentals(symbol, include_industry=_bool_param(include_industry, "include_industry", False)))


@router.get("/financials/{symbol}")
async def financials_detail_route(symbol: str, fiscal_year: str | None = Query(default=None), quarter: str | None = Query(default=None)):
    return ok(await fundamentals_svc.financials_statements(symbol, fiscal_year=fiscal_year, quarter=quarter))


@router.get("/financials/{symbol}/quarterly")
async def financials_quarterly_route(symbol: str):
    return ok(await fundamentals_svc.financials_quarterly(symbol))


@router.get("/financials/{symbol}/annual")
async def financials_annual_route(symbol: str):
    return ok(await fundamentals_svc.financials_annual(symbol))


@router.get("/financials/{symbol}/balance-sheet")
async def financials_balance_route(symbol: str, fiscal_year: str | None = Query(default=None), quarter: str | None = Query(default=None)):
    stmts = await fundamentals_svc.financials_statements(symbol, fiscal_year=fiscal_year, quarter=quarter)
    return ok({"symbol": stmts["symbol"], "period": stmts["period"], "balanceSheet": stmts["balanceSheet"], "unavailable": ["currentRatio", "quickRatio"], "note": "Upstream publishes summary bank/business metrics, not a full standardized balance sheet for every sector."})


@router.get("/financials/{symbol}/income-statement")
async def financials_income_route(symbol: str, fiscal_year: str | None = Query(default=None), quarter: str | None = Query(default=None)):
    stmts = await fundamentals_svc.financials_statements(symbol, fiscal_year=fiscal_year, quarter=quarter)
    return ok({"symbol": stmts["symbol"], "period": stmts["period"], "incomeStatement": stmts["incomeStatement"], "unavailable": ["revenue", "operatingExpenses", "profitMargin"], "note": "Revenue/operating expense lines are not published upstream."})


@router.get("/financials/{symbol}/cash-flow")
async def financials_cash_route(symbol: str, fiscal_year: str | None = Query(default=None), quarter: str | None = Query(default=None)):
    stmts = await fundamentals_svc.financials_statements(symbol, fiscal_year=fiscal_year, quarter=quarter)
    return ok({"symbol": stmts["symbol"], "period": stmts["period"], "cashFlow": stmts["cashFlow"], "unavailable": ["operatingCashFlow", "investingCashFlow", "financingCashFlow"], "note": "Upstream publishes no operating/investing/financing cash-flow statement."})


@router.get("/financials/{symbol}/ratios")
async def financials_ratios_route(symbol: str, fiscal_year: str | None = Query(default=None), quarter: str | None = Query(default=None)):
    return ok(await fundamentals_svc.financials_ratios(symbol, fiscal_year=fiscal_year, quarter=quarter))


@router.get("/financials/{symbol}/history")
async def financials_history_route(symbol: str, metrics: str | None = Query(default=None)):
    m = [p.strip() for p in str(metrics).split(",") if p.strip()] if metrics else None
    return ok(await fundamentals_svc.financials_history(symbol, m))


# ------------------------------------------------------ corporate actions ----

@router.get("/dividends")
async def dividends_route(
    symbol: str | None = Query(default=None),
    fiscal_year: str | None = Query(default=None),
    status: str | None = Query(default=None),
    stage: str | None = Query(default=None),
    from_date: str | None = Query(default=None),
    to_date: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: str | None = Query(default=None),
    size: str | None = Query(default=None),
):
    data = await corp_actions.list_dividends(_symbol(symbol, False), fiscal_year=fiscal_year, status=status, stage=stage, from_date=_date(from_date), to_date=_date(to_date), search=search, page=_page(page), size=_page_size(size, 50, 1, 500))
    return ok(data)


@router.get("/dividends/upcoming")
async def dividends_upcoming_route(days: int = Query(default=90, ge=1, le=365), limit: str | None = Query(default="50")):
    return ok(await corp_actions.upcoming_dividends(days=int(days), limit=_top(limit, 200)))


@router.get("/dividends/history")
async def dividends_history_route(symbol: str | None = Query(default=None), fiscal_year: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await corp_actions.historical_dividends(_symbol(symbol, False), fiscal_year=fiscal_year, page=_page(page), size=_page_size(size, 50, 1, 500)))


@router.get("/dividends/{symbol}")
async def dividends_company_route(symbol: str):
    return ok(await corp_actions.company_dividends(symbol))


@router.get("/corporate-actions")
async def corporate_actions_route(type: str | None = Query(default=None), symbol: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    data = await corp_actions.corporate_actions_list(type=type, symbol=_symbol(symbol, False), page=_page(page), size=_page_size(size, 50, 1, 500))
    return ok(data)


@router.get("/corporate-actions/bonus")
async def corporate_actions_bonus_route(symbol: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await corp_actions.corporate_actions_list("bonus", _symbol(symbol, False), _page(page), _page_size(size, 50, 1, 500)))


@router.get("/corporate-actions/cash")
async def corporate_actions_cash_route(symbol: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await corp_actions.corporate_actions_list("cash", _symbol(symbol, False), _page(page), _page_size(size, 50, 1, 500)))


@router.get("/corporate-actions/rights")
async def corporate_actions_rights_route(page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await corp_actions.corporate_actions_list("right", None, _page(page), _page_size(size, 50, 1, 500)))


@router.get("/corporate-actions/book-closures")
async def corporate_actions_book_closures_route(symbol: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await corp_actions.corporate_actions_list("book_closure", _symbol(symbol, False), _page(page), _page_size(size, 50, 1, 500)))


@router.get("/corporate-actions/mergers")
async def corporate_actions_mergers_route(page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await corp_actions.mergers_and_splits("mergers", _page(page), _page_size(size, 20, 1, 200)))


@router.get("/corporate-actions/splits")
async def corporate_actions_splits_route(page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await corp_actions.mergers_and_splits("splits", _page(page), _page_size(size, 20, 1, 200)))


@router.get("/corporate-actions/{symbol}")
async def corporate_actions_company_route(symbol: str):
    return ok(await corp_actions.corporate_actions_record(symbol))


# ------------------------------------------------------------ offerings ----

@router.get("/ipo")
async def ipo_route(status: str | None = Query(default=None), search: str | None = Query(default=None), symbol: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    data = await offerings_svc.list_offerings(type="Ipo", symbol=_symbol(symbol, False), search=search, status=status, page=_page(page), size=_page_size(size, 50, 1, 500))
    return ok(data)


@router.get("/ipo/upcoming")
async def ipo_upcoming_route(page: str | None = Query(default=None), size: str | None = Query(default=None)):
    data = await offerings_svc.list_offerings(type="Ipo", upcoming=True, page=_page(page), size=_page_size(size, 20, 1, 100))
    return ok(data)


@router.get("/ipo/open")
async def ipo_open_route(page: str | None = Query(default=None), size: str | None = Query(default=None)):
    data = await offerings_svc.list_offerings(type="Ipo", open_now=True, page=_page(page), size=_page_size(size, 20, 1, 100))
    return ok({"asOf": today_date().strftime("%Y-%m-%d"), "openCount": data["totalItems"], **data})


@router.get("/ipo/closed")
async def ipo_closed_route(page: str | None = Query(default=None), size: str | None = Query(default=None)):
    data = await offerings_svc.list_offerings(type="Ipo", open_now=False, page=_page(page), size=_page_size(size, 20, 1, 100))
    return ok(data)


@router.get("/ipo/results")
async def ipo_results_route(page: str | None = Query(default=None), size: str | None = Query(default=None)):
    data = await offerings_svc.ipo_results(_page(page), _page_size(size, 20, 1, 100))
    return ok({"asOf": today_date().strftime("%Y-%m-%d"), "note": "Only offerings with published resultPublishedDate are returned.", **data})


@router.get("/ipo/{id}")
async def ipo_detail_route(id: str):
    data = await offerings_svc.offering_detail(id)
    if data["offering"].get("type") != "Ipo":
        raise ApiError(404, "NOT_FOUND", f"IPO '{id}' not found")
    return ok(data)


@router.get("/fpo")
async def fpo_route(status: str | None = Query(default=None), search: str | None = Query(default=None), symbol: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await offerings_svc.list_offerings(type="Fpo", symbol=_symbol(symbol, False), search=search, status=status, page=_page(page), size=_page_size(size, 50, 1, 500)))


@router.get("/right-shares")
async def right_shares_route(status: str | None = Query(default=None), search: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await offerings_svc.list_offerings(type="Right", search=search, status=status, page=_page(page), size=_page_size(size, 50, 1, 500)))


@router.get("/auctions")
async def auctions_route(status: str | None = Query(default=None), search: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await offerings_svc.list_offerings(type="Auction", search=search, status=status, page=_page(page), size=_page_size(size, 50, 1, 500)))


@router.get("/debentures")
async def debentures_route(status: str | None = Query(default=None), search: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await offerings_svc.list_offerings(type="BondOrDebenture", search=search, status=status, page=_page(page), size=_page_size(size, 50, 1, 500)))


@router.get("/mutual-funds/issues")
async def mutual_fund_issues_route(status: str | None = Query(default=None), search: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await offerings_svc.mutual_fund_issues(_page(page), _page_size(size, 20, 1, 100)))


@router.get("/public-offerings")
async def public_offerings_route(
    type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    phase: str | None = Query(default=None),
    search: str | None = Query(default=None),
    symbol: str | None = Query(default=None),
    for_group: str | None = Query(default=None),
    page: str | None = Query(default=None),
    size: str | None = Query(default=None),
):
    return ok(await offerings_svc.list_offerings(type=type, symbol=_symbol(symbol, False), search=search, status=status, phase=phase, for_group=for_group, page=_page(page), size=_page_size(size, 50, 1, 500)))


# ---------------------------------------------------------- mutual funds ----

@router.get("/mutual-funds")
async def mutual_funds_route(
    scheme_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    sort_by: str = Query(default="symbol"),
    order: str = Query(default="asc"),
    top: str | None = Query(default=None),
    page: str | None = Query(default=None),
    size: str | None = Query(default=None),
):
    return ok(await mutual_funds_svc.list_funds(scheme_type=scheme_type, status=status, search=search, sort_by=sort_by, order=order, top=_top(top, 1000) if top else None, page=_page(page), size=_page_size(size, 50, 1, 500) if size else None))


@router.get("/mutual-funds/closed-ended")
async def mutual_funds_closed_route(search: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await mutual_funds_svc.list_funds(scheme_type="closed-ended", search=search, page=_page(page), size=_page_size(size, 50, 1, 500)))


@router.get("/mutual-funds/open-ended")
async def mutual_funds_open_route(search: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await mutual_funds_svc.list_funds(scheme_type="open-ended", search=search, page=_page(page), size=_page_size(size, 50, 1, 500)))


@router.get("/mutual-funds/compare")
async def mutual_funds_compare_route(symbols: str | None = Query(default=None), include_performance: bool = Query(default=False)):
    if not symbols:
        raise ApiError(400, "INVALID_PARAM", "symbols is required (comma-separated)")
    sym = _validate_symbols(symbols, max_items=10)
    return ok(await mutual_funds_svc.compare_funds(sym, include_performance=include_performance))


@router.get("/mutual-funds/{symbol}")
async def mutual_funds_detail_route(symbol: str):
    return ok(await mutual_funds_svc.fund_detail(symbol))


@router.get("/mutual-funds/{symbol}/nav")
async def mutual_funds_nav_route(symbol: str):
    return ok(await mutual_funds_svc.fund_nav(symbol))


@router.get("/mutual-funds/{symbol}/nav/history")
async def mutual_funds_nav_history_route(symbol: str):
    return ok(await mutual_funds_svc.fund_nav_history(symbol))


@router.get("/mutual-funds/{symbol}/holdings")
async def mutual_funds_holdings_route(symbol: str):
    return ok(await mutual_funds_svc.fund_holdings(symbol))


@router.get("/mutual-funds/{symbol}/dividends")
async def mutual_funds_dividends_route(symbol: str):
    return ok(await mutual_funds_svc.fund_dividends(symbol))


@router.get("/mutual-funds/{symbol}/performance")
async def mutual_funds_performance_route(symbol: str):
    return ok(await mutual_funds_svc.fund_performance(symbol))


# ----------------------------------------------------------- announcements ----

@router.get("/announcements")
async def announcements_route(
    symbol: str | None = Query(default=None),
    type: str | None = Query(default=None),
    category: str | None = Query(default=None),
    source: str | None = Query(default=None),
    is_event: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: str | None = Query(default=None),
    size: str | None = Query(default=None),
):
    return ok(await announcements_svc.list_announcements(
        symbol=_symbol(symbol, False),
        type=type, category=category, source=source,
        is_event=_bool_param(is_event, "is_event", False) if is_event is not None else None,
        date_from=_date(date_from), date_to=_date(date_to),
        search=search, page=_page(page), size=_page_size(size, 20, 1, 200),
    ))


@router.get("/announcements/nepse")
async def announcements_nepse_route(category: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await announcements_svc.nepse_announcements(_page(page), _page_size(size, 20, 1, 200), category=category))


@router.get("/announcements/sebon")
async def announcements_sebon_route(page: str | None = Query(default=None), size: str | None = Query(default=None)):
    data = await announcements_svc.category_announcements(["SEBON", "Securities Board"], _page(page), _page_size(size, 20, 1, 200))
    data["note"] = "SEBON notices are derived from public announcement titles/summaries. Upstream publishes no structured SEBON source."
    return ok(data)


@router.get("/announcements/agm")
async def announcements_agm_route(page: str | None = Query(default=None), size: str | None = Query(default=None)):
    data = await announcements_svc.category_announcements(["AGM", "Annual General Meeting"], _page(page), _page_size(size, 20, 1, 200))
    data["note"] = "AGM notices are derived from public announcement titles/summaries."
    return ok(data)


@router.get("/announcements/board-meetings")
async def announcements_board_route(page: str | None = Query(default=None), size: str | None = Query(default=None)):
    data = await announcements_svc.category_announcements(["Board Meeting", "board meeting", "Board of Directors", "Board meeting"], _page(page), _page_size(size, 20, 1, 200))
    return ok(data)


@router.get("/announcements/financial-results")
async def announcements_financial_results_route(page: str | None = Query(default=None), size: str | None = Query(default=None)):
    data = await announcements_svc.category_announcements(["Financial Result", "Financial Results", "Quarterly Report", "Annual Report", "Financial Statement", "Financial Statements"], _page(page), _page_size(size, 20, 1, 200))
    return ok(data)


@router.get("/announcements/dividends")
async def announcements_dividends_route(page: str | None = Query(default=None), size: str | None = Query(default=None)):
    data = await announcements_svc.category_announcements(["Dividend", "dividend", "Bonus Share", "bonus share", "cash dividend"], _page(page), _page_size(size, 20, 1, 200))
    return ok(data)


@router.get("/announcements/book-closures")
async def announcements_book_closures_route(page: str | None = Query(default=None), size: str | None = Query(default=None)):
    data = await announcements_svc.category_announcements(["Book Closure", "book closure", "Book Closing", "book closing"], _page(page), _page_size(size, 20, 1, 200))
    return ok(data)


@router.get("/announcements/mergers")
async def announcements_mergers_route(page: str | None = Query(default=None), size: str | None = Query(default=None)):
    data = await announcements_svc.category_announcements(["Merger", "merger", "Acquisition", "acquisition", "Amalgamation", "amalgamation", "Takeover", "takeover"], _page(page), _page_size(size, 20, 1, 200))
    return ok(data)


@router.get("/announcements/company/{symbol}")
async def announcements_company_route(symbol: str, page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await announcements_svc.company_announcements(symbol, _page(page), _page_size(size, 20, 1, 100)))


@router.get("/announcements/{id}")
async def announcements_detail_route(id: int):
    if not id:
        raise ApiError(400, "INVALID_PARAM", "id must be an integer")
    return ok(await announcements_svc.find_announcement(id))


# ---------------------------------------------------------------- news ----

@router.get("/news")
async def news_route(page: str | None = Query(default=None), size: str | None = Query(default=None), symbol: str | None = Query(default=None), search: str | None = Query(default=None)):
    return ok(await announcements_svc.list_news(_page(page), _page_size(size, 20, 1, 100), _symbol(symbol, False), search=search))


@router.get("/news/alerts")
async def news_alerts_route(page: str | None = Query(default=None), size: str | None = Query(default=None), symbol: str | None = Query(default=None), severity: str | None = Query(default=None), category: str | None = Query(default=None)):
    return ok(await announcements_svc.news_alerts(_page(page), _page_size(size, 20, 1, 100), _symbol(symbol, False), severity=severity, category=category))


@router.get("/news/{id}")
async def news_detail_route(id: int):
    return ok(await announcements_svc.find_news_by_id(id))


# ------------------------------------------------------------ exchange ----

@router.get("/exchange/notices")
async def exchange_notices_route(category: str | None = Query(default=None), page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await announcements_svc.exchange_notices(_page(page), _page_size(size, 20, 1, 200), category=category))


@router.get("/exchange/circulars")
async def exchange_circulars_route(page: str | None = Query(default=None), size: str | None = Query(default=None)):
    return ok(await announcements_svc.exchange_circulars(_page(page), _page_size(size, 20, 1, 200)))


# ----------------------------------------------------------- market depth ----

@router.get("/market-depth/{symbol}")
async def market_depth_route(symbol: str):
    return ok(await market_depth_svc.depth_for_symbol(symbol))


@router.get("/market-depth/{symbol}/buy")
async def market_depth_buy_route(symbol: str):
    return ok(await market_depth_svc.buy_levels(symbol))


@router.get("/market-depth/{symbol}/sell")
async def market_depth_sell_route(symbol: str):
    return ok(await market_depth_svc.sell_levels(symbol))


@router.get("/market-depth/{symbol}/imbalance")
async def market_depth_imbalance_route(symbol: str):
    return ok(await market_depth_svc.imbalance(symbol))


@router.get("/market-depth/{symbol}/summary")
async def market_depth_summary_route(symbol: str):
    return ok(await market_depth_svc.summary(symbol))


# -------------------------------------------------------------- history ----

@router.get("/history/market")
async def history_market_route(time: str = Query(default="1Y")):
    return ok(await history_svc.market_history(_time(time, "1Y")))


@router.get("/history/stocks/{symbol}")
async def history_stocks_route(symbol: str, time: str = Query(default="1Y"), interval: str = Query(default="daily"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None)):
    return ok(await history_svc.stock_history(symbol, time=_time(time, "1Y"), interval=interval, from_date=_date(from_date), to_date=_date(to_date)))


@router.get("/history/indices/{index}")
async def history_indices_route(index: str, time: str = Query(default="ALL"), interval: str = Query(default="daily"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None)):
    return ok(await idx_svc.index_history(index, time=_time(time, "ALL"), interval=interval, from_date=_date(from_date), to_date=_date(to_date)))


@router.get("/history/sector/{sector}")
async def history_sector_route(sector: str, time: str = Query(default="1Y")):
    return ok(await history_svc.sector_history(sector, _time(time, "1Y")))


@router.get("/history/turnover")
async def history_turnover_route(time: str = Query(default="1Y")):
    return ok(await history_svc.turnover_history(_time(time, "1Y")))


@router.get("/history/volume")
async def history_volume_route(time: str = Query(default="1Y")):
    return ok(await history_svc.volume_history(_time(time, "1Y")))


@router.get("/history/transactions")
async def history_transactions_route(time: str = Query(default="1Y")):
    return ok(await history_svc.transactions_history(_time(time, "1Y")))


@router.get("/history/floorsheet")
async def history_floorsheet_route(date: str | None = Query(default=None), top: str = Query(default="20")):
    return ok(await history_svc.floorsheet_history_summary(_date(date), _top(top, 100)))


# ------------------------------------------------------------ analytics ----

@router.get("/analytics/returns/{symbol}")
async def analytics_returns_route(symbol: str, time: str = Query(default="1Y"), interval: str = Query(default="daily")):
    return ok(await history_svc.returns_analysis(symbol, time=_time(time, "1Y"), interval=interval))


@router.get("/analytics/volatility/{symbol}")
async def analytics_volatility_route(symbol: str, time: str = Query(default="1Y")):
    return ok(await history_svc.volatility_analysis(symbol, time=_time(time, "1Y")))


@router.get("/analytics/correlation")
async def analytics_correlation_route(symbols: str | None = Query(default=None), time: str = Query(default="1Y")):
    if not symbols:
        raise ApiError(400, "INVALID_PARAM", "symbols is required (comma-separated)")
    sym = _validate_symbols(symbols, max_items=10)
    return ok(await history_svc.correlation_analysis(sym, time=_time(time, "1Y")))


@router.get("/analytics/drawdown/{symbol}")
async def analytics_drawdown_route(symbol: str, time: str = Query(default="ALL")):
    return ok(await history_svc.drawdown_analysis(symbol, time=_time(time, "ALL")))


@router.get("/analytics/relative-strength/{symbol}")
async def analytics_relative_strength_route(symbol: str, time: str = Query(default="1Y")):
    return ok(await history_svc.relative_strength_analysis(symbol, time=_time(time, "1Y")))


@router.get("/analytics/sector-rotation")
async def analytics_sector_rotation_route(time: str = Query(default="1Y"), top: str = Query(default="13")):
    return ok(await history_svc.sector_rotation(_time(time, "1Y"), _top(top, 30)))


@router.get("/analytics/market-breadth")
async def analytics_market_breadth_route(time: str = Query(default="1Y")):
    return ok(await history_svc.market_breadth_history(_time(time, "1Y")))


# ------------------------------------------------------------ indicators ----

@router.get("/indicators/{symbol}/sma")
async def indicators_sma_route(symbol: str, period: int = Query(default=20, ge=1, le=500), time: str = Query(default="1Y"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None)):
    return ok(await technical_svc.sma(symbol, period=period, time=_time(time, "1Y"), from_date=_date(from_date), to_date=_date(to_date)))


@router.get("/indicators/{symbol}/ema")
async def indicators_ema_route(symbol: str, period: int = Query(default=20, ge=1, le=500), time: str = Query(default="1Y"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None)):
    return ok(await technical_svc.ema(symbol, period=period, time=_time(time, "1Y"), from_date=_date(from_date), to_date=_date(to_date)))


@router.get("/indicators/{symbol}/rsi")
async def indicators_rsi_route(symbol: str, period: int = Query(default=14, ge=1, le=100), time: str = Query(default="1Y"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None)):
    return ok(await technical_svc.rsi(symbol, period=period, time=_time(time, "1Y"), from_date=_date(from_date), to_date=_date(to_date)))


@router.get("/indicators/{symbol}/macd")
async def indicators_macd_route(symbol: str, fast: int = Query(default=12, ge=1, le=100), slow: int = Query(default=26, ge=2, le=100), signal: int = Query(default=9, ge=1, le=100), time: str = Query(default="1Y"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None)):
    return ok(await technical_svc.macd(symbol, fast=fast, slow=slow, signal=signal, time=_time(time, "1Y"), from_date=_date(from_date), to_date=_date(to_date)))


@router.get("/indicators/{symbol}/bollinger-bands")
async def indicators_bollinger_route(symbol: str, period: int = Query(default=20, ge=2, le=100), std_mult: float = Query(default=2.0, ge=0.5, le=10.0), time: str = Query(default="1Y"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None)):
    return ok(await technical_svc.bollinger_bands(symbol, period=period, std_mult=std_mult, time=_time(time, "1Y"), from_date=_date(from_date), to_date=_date(to_date)))


@router.get("/indicators/{symbol}/atr")
async def indicators_atr_route(symbol: str, period: int = Query(default=14, ge=1, le=100), time: str = Query(default="1Y"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None)):
    return ok(await technical_svc.atr(symbol, period=period, time=_time(time, "1Y"), from_date=_date(from_date), to_date=_date(to_date)))


@router.get("/indicators/{symbol}/stochastic")
async def indicators_stochastic_route(symbol: str, k_period: int = Query(default=14, ge=1, le=100), d_period: int = Query(default=3, ge=1, le=50), time: str = Query(default="1Y"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None)):
    return ok(await technical_svc.stochastic(symbol, k_period=k_period, d_period=d_period, time=_time(time, "1Y"), from_date=_date(from_date), to_date=_date(to_date)))


@router.get("/indicators/{symbol}/adx")
async def indicators_adx_route(symbol: str, period: int = Query(default=14, ge=1, le=100), time: str = Query(default="1Y"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None)):
    return ok(await technical_svc.adx(symbol, period=period, time=_time(time, "1Y"), from_date=_date(from_date), to_date=_date(to_date)))


@router.get("/indicators/{symbol}/obv")
async def indicators_obv_route(symbol: str, time: str = Query(default="1Y"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None)):
    return ok(await technical_svc.obv(symbol, time=_time(time, "1Y"), from_date=_date(from_date), to_date=_date(to_date)))


@router.get("/indicators/{symbol}/vwap")
async def indicators_vwap_route(symbol: str, window: int = Query(default=20, ge=1, le=100), time: str = Query(default="1Y"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None)):
    return ok(await technical_svc.vwap(symbol, window=window, time=_time(time, "1Y"), from_date=_date(from_date), to_date=_date(to_date)))


@router.get("/indicators/{symbol}/pivot-points")
async def indicators_pivot_route(symbol: str, time: str = Query(default="1Y"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None)):
    return ok(await technical_svc.pivot_points(symbol, time=_time(time, "1Y"), from_date=_date(from_date), to_date=_date(to_date)))


@router.get("/indicators/{symbol}/support-resistance")
async def indicators_support_route(symbol: str, window: int = Query(default=20, ge=2, le=200), time: str = Query(default="1Y"), from_date: str | None = Query(default=None), to_date: str | None = Query(default=None)):
    return ok(await technical_svc.support_resistance(symbol, window=window, time=_time(time, "1Y"), from_date=_date(from_date), to_date=_date(to_date)))


# -------------------------------------------------------- Reference system ----

@router.get("/reference/sectors")
async def reference_sectors_route():
    return ok(await reference_svc.sectors_directory())


@router.get("/reference/securities")
async def reference_securities_route(instrument_type: str | None = Query(default=None), status: str | None = Query(default=None), search: str | None = Query(default=None), limit: str | None = Query(default=None)):
    return ok(await reference_svc.securities_directory(instrument_type=instrument_type, status=status, search=search, limit=_top(limit, 2000) if limit else None))


@router.get("/reference/companies")
async def reference_companies_route(sector: str | None = Query(default=None), search: str | None = Query(default=None), limit: str | None = Query(default=None)):
    return ok(await reference_svc.companies_directory(sector=sector, search=search, limit=_top(limit, 2000) if limit else None))


@router.get("/reference/brokers")
async def reference_brokers_route():
    return ok(await reference_svc.brokers_directory())


@router.get("/reference/instruments")
async def reference_instruments_route():
    return ok(await reference_svc.instruments_directory())


@router.get("/reference/holidays")
async def reference_holidays_route(year: int = Query(default=None)):
    return ok(await reference_svc.holiday_calendar(int(year or datetime.now().year)))


@router.get("/reference/trading-calendar")
async def reference_trading_calendar_route(year: int = Query(default=None)):
    return ok(await reference_svc.trading_calendar(int(year or datetime.now().year)))


@router.get("/reference/status-codes")
async def reference_status_codes_route():
    return ok(await reference_svc.status_codes())


@router.get("/reference/exchange-info")
async def reference_exchange_info_route():
    return ok(await reference_svc.exchange_info())


@router.get("/reference/data-sources")
async def reference_data_sources_route():
    return ok(await reference_svc.data_sources())


@router.get("/system/health")
async def system_health_route():
    return ok(await reference_svc.system_health())


@router.get("/system/status")
async def system_status_route():
    return ok(await reference_svc.system_status())


@router.get("/system/data-freshness")
async def system_data_freshness_route():
    return ok(await reference_svc.system_freshness())


@router.get("/system/version")
async def system_version_route():
    return ok(await reference_svc.system_version())


@router.get("/system/coverage")
async def system_coverage_route():
    return ok(await reference_svc.system_coverage())


# --------------------------------------------------------------- streaming ----

def _ws_auth_payload(websocket: WebSocket) -> bool:
    raw = (websocket.query_params.get("api_key") or "").strip()
    if not raw:
        auth = (websocket.headers.get("authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            raw = auth[7:].strip()
    if not raw:
        raw = (websocket.headers.get("x-api-key") or "").strip()
    if not raw:
        return not bool(get_settings().require_key)
    from ..services.api_keys import get_key_store
    return get_key_store().verify(raw) is not None


async def _ws_session(websocket: WebSocket, channel: str, snapshot_fn, *, interval: float = 5.0, heartbeat: float = 15.0) -> None:
    await websocket.accept()
    try:
        if not _ws_auth_payload(websocket):
            await websocket.send_json({"type": "error", "channel": channel, "code": "UNAUTHORIZED", "message": "Valid API key required."})
            await websocket.close(code=4401, reason="Unauthorized")
            return
        await websocket.send_json({
            "type": "welcome",
            "channel": channel,
            "sequence": 0,
            "timestamp": now_utc_iso(),
            "data": {
                "channels": [channel],
                "message": "Subscribe with {\"action\":\"subscribe\",\"channel\":\"<channel>\"} or {\"action\":\"subscribe\",\"channel\":\"all\"}. Heartbeats are sent on inactivity.",
                "periodicUpdates": True,
                "note": "Upstream data refreshes periodically; this is not tick-by-tick streaming.",
            },
        })
        seq = 0
        while True:
            try:
                event = await asyncio.wait_for(websocket.receive_json(), timeout=interval)
                payload = event if isinstance(event, dict) else {}
                action = str(payload.get("action") or "").lower()
                if action == "ping":
                    seq += 1
                    await websocket.send_json({"type": "pong", "channel": channel, "sequence": seq, "timestamp": now_utc_iso(), "data": None})
                elif action in ("subscribe", "unsubscribe"):
                    seq += 1
                    await websocket.send_json({"type": "subscription_ack", "channel": channel, "sequence": seq, "timestamp": now_utc_iso(), "data": {"action": action, "channel": payload.get("channel"), "status": "ok"}})
                elif action == "ping_heartbeat":
                    await websocket.send_json({"type": "heartbeat", "channel": channel, "sequence": seq + 1, "timestamp": now_utc_iso(), "data": None})
                else:
                    await websocket.send_json({"type": "error", "channel": channel, "code": "INVALID_ACTION", "message": "Unsupported action. Expected ping/subscribe/unsubscribe."})
            except asyncio.TimeoutError:
                seq += 1
                data = None
                try:
                    data = await asyncio.wait_for(snapshot_fn(), timeout=30)
                except Exception:
                    data = {"available": False, "note": "Snapshot unavailable (upstream temporarily unavailable)."}
                await websocket.send_json({"type": "snapshot", "channel": channel, "sequence": seq, "timestamp": now_utc_iso(), "data": data})
            except WebSocketDisconnect:
                return
            except Exception:
                try:
                    await websocket.send_json({"type": "heartbeat", "channel": channel, "sequence": seq + 1, "timestamp": now_utc_iso(), "data": None})
                except Exception:
                    return
        # heartbeat every heartbeat seconds when nothing else is happening
    except WebSocketDisconnect:
        return
    except Exception:
        return


async def _snapshot_market():
    data = await mkt.market_summary_data()
    return {"marketSummary": data.get("summaryRaw") or [], "totalTurnover": data.get("totalTurnover"), "totalTradedShares": data.get("totalTradedShares"), "totalTransactions": data.get("totalTransactions"), "tradedCompanies": data.get("tradedCompanies"), "indices": data.get("indices")}


async def _snapshot_indices():
    rows = await mkt.indices_overview()
    return {"indices": rows, "count": len(rows)}


async def _snapshot_stocks():
    rows = await sec.active_equities_clean()
    rows.sort(key=lambda r: num(r.get("turnover")) or 0.0, reverse=True)
    return {"count": len(rows), "topTurnover": rows[:10], "asOf": None}


async def _snapshot_floorsheet():
    rows = await sec.active_equities_clean()
    session = await mkt.latest_session_date()
    data = await mkt.price_volume_data()
    return {"date": data.get("asOf"), "previousDate": data.get("previousDate"), "rows": data.get("rows") or []}


async def _snapshot_announcements():
    data = await announcements_svc.list_announcements(page=1, size=5)
    return {"count": data.get("count"), "announcements": data.get("announcements") or []}


@router.websocket("/ws/market")
async def ws_market(websocket: WebSocket):
    await _ws_session(websocket, "market", _snapshot_market, interval=5.0, heartbeat=15.0)


@router.websocket("/ws/indices")
async def ws_indices(websocket: WebSocket):
    await _ws_session(websocket, "indices", _snapshot_indices, interval=10.0, heartbeat=15.0)


@router.websocket("/ws/stocks/{symbol}")
async def ws_stock(websocket: WebSocket, symbol: str):
    async def snap():
        snap = await sec.stock_snapshot(symbol)
        return {"symbol": snap["symbol"], "ltp": snap.get("ltp"), "change": snap.get("change"), "changePercent": snap.get("changePercent"), "volume": snap.get("volume"), "turnover": snap.get("turnover"), "volumeTurnover": snap.get("turnover"), "asOf": snap.get("lastUpdatedTime") or snap.get("businessDate")}
    await _ws_session(websocket, f"stocks/{symbol.upper()}", snap, interval=5.0, heartbeat=15.0)


@router.websocket("/ws/stocks")
async def ws_stocks(websocket: WebSocket):
    await _ws_session(websocket, "stocks", _snapshot_stocks, interval=10.0, heartbeat=15.0)


@router.websocket("/ws/floorsheet")
async def ws_floorsheet(websocket: WebSocket):
    await _ws_session(websocket, "floorsheet", _snapshot_floorsheet, interval=30.0, heartbeat=15.0)


@router.websocket("/ws/market-depth/{symbol}")
async def ws_market_depth(websocket: WebSocket, symbol: str):
    async def snap():
        d = await market_depth_svc.depth_for_symbol(symbol)
        return {"symbol": d["symbol"], "totalBuyQty": d["totalBuyQty"], "totalSellQty": d["totalSellQty"], "spread": d["spread"], "imbalanceRatio": d["imbalanceRatio"], "available": d["available"]}
    await _ws_session(websocket, f"market-depth/{symbol.upper()}", snap, interval=5.0, heartbeat=15.0)


@router.websocket("/ws/announcements")
async def ws_announcements(websocket: WebSocket):
    await _ws_session(websocket, "announcements", _snapshot_announcements, interval=10.0, heartbeat=15.0)


# ---------------------------------------------------------- auth/accounts ----

@router.post("/auth/register")
async def auth_register_route(request: Request):
    body = await request.json()
    if not isinstance(body, dict):
        raise ApiError(400, "INVALID_JSON", "Request body must be a JSON object")
    allowed = {"email", "password", "name", "company", "plan"}
    extra = [k for k in body if k not in allowed]
    if extra:
        raise ApiError(400, "INVALID_PARAM", f"Unknown field(s): {', '.join(map(str, extra))}")
    rec = accounts_svc.register(email=body.get("email") or "", password=body.get("password") or "", name=body.get("name"), company=body.get("company"), plan=body.get("plan") or "free")
    return ok(rec)


@router.post("/auth/login")
async def auth_login_route(request: Request):
    body = await request.json()
    if not isinstance(body, dict):
        raise ApiError(400, "INVALID_JSON", "Request body must be a JSON object")
    rec = accounts_svc.login(email=body.get("email") or "", password=body.get("password") or "")
    return ok(rec)


def _account_token_from_request(request: Request) -> str | None:
    header = (request.headers.get("authorization") or "").strip()
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    token = request.query_params.get("session_token") or request.query_params.get("token")
    if token:
        return token.strip()
    return request.headers.get("x-session-token")


@router.get("/account/usage")
async def account_usage_route(request: Request):
    token = _account_token_from_request(request)
    return ok(accounts_svc.account_usage(session_token=token))


@router.get("/account/limits")
async def account_limits_route(request: Request):
    token = _account_token_from_request(request)
    return ok(accounts_svc.account_limits(session_token=token))


@router.get("/account/subscription")
async def account_subscription_route(request: Request):
    token = _account_token_from_request(request)
    return ok(accounts_svc.account_subscription(session_token=token))


@router.get("/account/invoices")
async def account_invoices_route(request: Request):
    token = _account_token_from_request(request)
    return ok(accounts_svc.account_invoices(session_token=token))
