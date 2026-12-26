"""Floorsheet/transaction helpers for the V2 root API."""
from __future__ import annotations

import asyncio
import math
from datetime import datetime, timedelta
from typing import Any
from . import data as upstream
from . import brokers as broker_svc
from .common import as_int, date_str, first_not_none, num, pct_change, raw, round_or_none, safe_div, validate_symbol
from .raw_datasets import DATASET_MAP, prepare_request
from .raw_service import fetch_raw_dataset
from .collection import query_items_from_mapping

_MAX_PAGE = 2000


def normalize_contract_row(row: dict) -> dict:
    c = dict(row or {})
    sym = str(first_not_none(c.get("symbol"), c.get("stockSymbol"), "") or "").upper()
    qty = as_int(first_not_none(c.get("contractQuantity"), c.get("quantity")))
    rate = num(first_not_none(c.get("contractRate"), c.get("rate"), c.get("price")))
    amt = num(first_not_none(c.get("contractAmount"), c.get("amount")))
    if amt is None and qty and rate:
        amt = qty * rate
    business_date = date_str(first_not_none(c.get("businessDate"), c.get("date")))
    return {
        "contractId": as_int(first_not_none(c.get("contractId"), c.get("id"))),
        "symbol": sym or None,
        "name": first_not_none(c.get("securityName"), c.get("name")),
        "iconUrl": first_not_none(c.get("iconUrl"), c.get("icon_url")),
        "buyerMemberId": str(first_not_none(c.get("buyerMemberId"), c.get("buyerBrokerId"), c.get("buyerBroker"), "") or ""),
        "sellerMemberId": str(first_not_none(c.get("sellerMemberId"), c.get("sellerBrokerId"), c.get("sellerBroker"), "") or ""),
        "buyerBrokerName": first_not_none(c.get("buyerBrokerName"), c.get("buyerName")),
        "sellerBrokerName": first_not_none(c.get("sellerBrokerName"), c.get("sellerName")),
        "quantity": qty,
        "rate": rate,
        "amount": amt,
        "tradeType": c.get("tradeType") or None,
        "businessDate": business_date,
        "tradeTime": first_not_none(c.get("tradeTime"), c.get("tradedTime"), c.get("time")),
        "raw": c,
    }


async def latest_session_date(default: str | None = None) -> str:
    dates = await upstream.trading_dates(2)
    if not dates:
        return default or ""
    return dates[0]


async def _fetch_raw_floorsheet(symbol: str | None = None, page: int = 1, size: int = 100, buyer: str | None = None, seller: str | None = None) -> dict:
    spec = DATASET_MAP["floorsheet"]
    params: dict = {"Page": page, "Size": size}
    if symbol:
        params["Symbol"] = symbol
    if buyer:
        params["BuyerId"] = buyer
    if seller:
        params["SellerId"] = seller
    prepared = prepare_request(spec, query_items=query_items_from_mapping(params))
    return await fetch_raw_dataset(spec, prepared)


def _paged_meta(data: dict, fallback_total: int = 0) -> dict:
    return {
        "pageIndex": int(data.get("pageIndex") or 1),
        "pageSize": int(data.get("pageSize") or 0),
        "totalItems": int(data.get("totalItems") or data.get("totalTrades") or fallback_total),
        "totalPages": int(data.get("totalPages") or (math.ceil(int(data.get("totalItems") or 0) / max(1, int(data.get("pageSize") or 0))) if data.get("totalItems") else 0)),
        "hasPrevious": bool(data.get("hasPrevious")),
        "hasNext": bool(data.get("hasNext")),
    }


async def floorsheet_rows(date: str | None = None, page: int = 1, size: int = 100, *, symbol: str | None = None, buyer: str | None = None, seller: str | None = None, min_quantity: int | None = None) -> dict:
    """Fetch one page of contracts (latest session via upstream v2, historical via v1 pages)."""
    if date is None:
        session = await latest_session_date()
        data = await _fetch_raw_floorsheet(symbol, page, size, buyer, seller)
        content = data.get("content") or []
        meta = _paged_meta(data)
        rows = [normalize_contract_row(r) for r in content]
        if min_quantity is not None:
            rows = [r for r in rows if (r.get("quantity") or 0) >= min_quantity]
        return {
            "date": session,
            "totalTrades": data.get("totalTrades"),
            "totalAmount": num(data.get("totalAmount")),
            "totalQty": data.get("totalQty"),
            "rows": rows,
            **meta,
        }
    rows_raw = await upstream.floorsheet_page(date, page - 1, size)
    content = rows_raw.get("content") or []
    rows = [normalize_contract_row(r) for r in content]
    if symbol:
        rows = [r for r in rows if str(r.get("symbol") or "").upper() == symbol.upper()]
    if buyer:
        b = str(buyer).strip().lstrip("0") or "0"
        rows = [r for r in rows if str(r.get("buyerMemberId") or "").lstrip("0") == b]
    if seller:
        s = str(seller).strip().lstrip("0") or "0"
        rows = [r for r in rows if str(r.get("sellerMemberId") or "").lstrip("0") == s]
    if min_quantity is not None:
        rows = [r for r in rows if (r.get("quantity") or 0) >= min_quantity]
    total = int(rows_raw.get("totalElements") or 0)
    total_pages = int(rows_raw.get("totalPages") or (math.ceil(total / size) if size else 0))
    return {
        "date": date,
        "totalTrades": total,
        "totalAmount": num(rows_raw.get("totalAmount")),
        "totalQty": as_int(rows_raw.get("totalQty")),
        "pageIndex": page,
        "pageSize": size,
        "totalItems": total,
        "totalPages": total_pages,
        "hasPrevious": page > 1,
        "hasNext": page < total_pages,
        "rows": rows,
    }


async def find_contract(contract_id: int) -> dict:
    cid = int(contract_id)
    if cid <= 0:
        from ..errors import ApiError
        raise ApiError(400, "INVALID_PARAM", "contractId must be a positive integer")
    from ..errors import ApiError
    date_hint = None
    s = str(cid)
    if len(s) >= 8 and s[:8].isdigit():
        dd = s[:8]
        candidate = f"{dd[:4]}-{dd[4:6]}-{dd[6:8]}"
        try:
            datetime.strptime(candidate, "%Y-%m-%d")
            date_hint = candidate
        except Exception:
            date_hint = None
    candidates = []
    if date_hint:
        candidates.append(date_hint)
    latest = await latest_session_date()
    if latest and latest not in candidates:
        candidates.append(latest)

    for date in candidates:
        page0 = await upstream.floorsheet_page(date, 0, 500)
        total_pages = int(page0.get("totalPages") or 0)
        content0 = page0.get("content") or []
        if not content0:
            continue
        first_cid = int(content0[0]["contractId"])
        if first_cid < cid:
            # row is older than newest page -> search by page
            pass
        lo, hi = 0, total_pages - 1
        ans = None
        while lo <= hi:
            mid = (lo + hi) // 2
            page = await upstream.floorsheet_page(date, mid, 500)
            content = page.get("content") or []
            if not content:
                lo = mid + 1
                continue
            if int(content[-1]["contractId"]) < cid:
                ans = mid
                hi = mid - 1
            else:
                lo = mid + 1
        if ans is None:
            continue
        page = await upstream.floorsheet_page(date, ans, 500)
        content = page.get("content") or []
        for row in content:
            if int(row.get("contractId") or 0) == cid:
                return normalize_contract_row(row)
    raise ApiError(404, "NOT_FOUND", f"Contract {cid} not found for latest/date-hint session(s)")


async def floorsheet_by_symbol(symbol: str, *, date: str | None = None, page: int = 1, size: int = 100) -> dict:
    sym = validate_symbol(symbol, "symbol")
    return await floorsheet_rows(date, page, size, symbol=sym)


async def floorsheet_by_broker(broker: str, *, date: str | None = None, page: int = 1, size: int = 100) -> dict:
    from .brokers_ext import resolve_broker
    rec = await resolve_broker(broker)
    code = str(rec.get("code") or "").lstrip("0") or "0"
    if date is None:
        # Latest session: fetch buyer+seller filtered pages in parallel, merge.
        buyer_data = await _fetch_raw_floorsheet(None, page, size, code, None)
        seller_data = await _fetch_raw_floorsheet(None, page, size, None, code)
        rows = [normalize_contract_row(r) for r in (buyer_data.get("content") or [])]
        rows += [normalize_contract_row(r) for r in (seller_data.get("content") or [])]
        seen = set()
        dedup = []
        for r in rows:
            cid = r.get("contractId")
            if cid in seen:
                continue
            seen.add(cid)
            dedup.append(r)
        dedup.sort(key=lambda r: int(r.get("contractId") or 0), reverse=True)
        return {
            "date": await latest_session_date(),
            "broker": code,
            "brokerName": rec.get("name"),
            "totalTrades": None,
            "rows": dedup,
            "count": len(dedup),
            "pageIndex": page,
            "pageSize": size,
            "totalItems": len(dedup),
            "hasPrevious": page > 1,
            "hasNext": False,
            "note": "Buyer and seller filtered queries are merged over the same page window; pagination is approximate.",
        }
    rows = await floorsheet_rows(date, page, size, buyer=code)
    rows2 = await floorsheet_rows(date, page, size, seller=code)
    combined = [normalize_contract_row(r) for r in (rows.get("rows") or [])]
    combined += [normalize_contract_row(r) for r in (rows2.get("rows") or [])]
    seen = set()
    out = []
    for r in combined:
        cid = r.get("contractId")
        if cid in seen:
            continue
        seen.add(cid)
        out.append(r)
    return {
        "date": date,
        "broker": code,
        "brokerName": rec.get("name"),
        "rows": out,
        "count": len(out),
        "totalTrades": None,
    }


async def floorsheet_statistics(date: str | None = None, top: int = 20) -> dict:
    from ..cache import get_cache

    session = date or await latest_session_date()
    key = f"floorsheet-stats:{session}"

    async def build():
        page0 = await upstream.floorsheet_page(session, 0, 500)
        content0 = page0.get("content") or []
        total_pages = int(page0.get("totalPages") or 0)
        total_elements = int(page0.get("totalElements") or 0)
        total_amount = float(page0.get("totalAmount") or 0.0)
        total_qty = int(page0.get("totalQty") or 0)
        total_trades = int(page0.get("totalTrades") or total_elements)
        by_stock = {}
        by_buyer = {}
        by_seller = {}
        large_trades = []
        symbols = set()
        buyers = set()
        sellers = set()
        amount_by_stock = {}
        qty_by_stock = {}
        price_min = {}
        price_max = {}

        def process(page):
            for row in page.get("content") or []:
                sym = str(row.get("stockSymbol") or row.get("symbol") or "").upper()
                qty = int(row.get("contractQuantity") or 0)
                rate = float(row.get("contractRate") or 0.0)
                amt = float(row.get("contractAmount") or 0.0)
                buyer = str(row.get("buyerMemberId") or row.get("buyerBrokerId") or "").strip().lstrip("0")
                seller = str(row.get("sellerMemberId") or row.get("sellerBrokerId") or "").strip().lstrip("0")
                if not sym:
                    continue
                symbols.add(sym)
                if buyer:
                    buyers.add(buyer)
                    ba = by_buyer.setdefault(buyer, {"trades": 0, "quantity": 0, "amount": 0.0})
                    ba["trades"] += 1
                    ba["quantity"] += qty
                    ba["amount"] += amt
                if seller:
                    sellers.add(seller)
                    sa = by_seller.setdefault(seller, {"trades": 0, "quantity": 0, "amount": 0.0})
                    sa["trades"] += 1
                    sa["quantity"] += qty
                    sa["amount"] += amt
                b = by_stock.setdefault(sym, {"symbol": sym, "trades": 0, "quantity": 0, "amount": 0.0, "rateMin": rate if rate else None, "rateMax": rate if rate else None})
                b["trades"] += 1
                b["quantity"] += qty
                b["amount"] += amt
                if rate:
                    b["rateMin"] = rate if b["rateMin"] is None else min(b["rateMin"], rate)
                    b["rateMax"] = rate if b["rateMax"] is None else max(b["rateMax"], rate)
                large_trades.append({
                    "contractId": row.get("contractId"),
                    "symbol": sym,
                    "name": row.get("securityName") or row.get("name"),
                    "quantity": qty,
                    "rate": rate,
                    "amount": amt,
                    "buyerMemberId": buyer,
                    "sellerMemberId": seller,
                    "tradeTime": row.get("tradeTime"),
                })

        process(page0)
        if total_pages > 1:
            next_idx = 1
            queue = asyncio.Queue()
            for i in range(1, total_pages):
                queue.put_nowait(i)

            async def worker():
                while True:
                    try:
                        i = queue.get_nowait()
                    except asyncio.QueueEmpty:
                        return
                    p = await upstream.floorsheet_page(session, i, 500)
                    process(p)
            tasks = [asyncio.create_task(worker()) for _ in range(6)]
            await asyncio.gather(*tasks)

        large_trades.sort(key=lambda r: r["amount"], reverse=True)
        largest = large_trades[0] if large_trades else None
        top_stocks = sorted(by_stock.values(), key=lambda r: r["amount"], reverse=True)[:top]
        top_buyers = sorted([{"brokerCode": k, **v} for k, v in by_buyer.items()], key=lambda r: r["amount"], reverse=True)[:top]
        top_sellers = sorted([{"brokerCode": k, **v} for k, v in by_seller.items()], key=lambda r: r["amount"], reverse=True)[:top]
        for s in top_stocks:
            s["marketSharePercent"] = round_or_none(safe_div(s["amount"], total_amount) * 100.0 if total_amount else None, 3)
        return {
            "date": session,
            "totalTrades": total_trades,
            "totalAmount": total_amount,
            "totalQuantity": total_qty,
            "averageTradeQuantity": round_or_none(safe_div(total_qty, total_trades), 2),
            "averageTradeValue": round_or_none(safe_div(total_amount, total_trades), 2),
            "averageTradeRate": round_or_none(safe_div(total_amount, total_qty), 4),
            "uniqueSymbols": len(symbols),
            "uniqueBuyers": len(buyers),
            "uniqueSellers": len(sellers),
            "largestTrade": largest,
            "topLargeTrades": large_trades[:10],
            "topStocksByTurnover": top_stocks,
            "topBuyersByTurnover": top_buyers,
            "topSellersByTurnover": top_sellers,
            "note": "Aggregated locally from the public floorsheet; broker net activity is not proof of position.",
        }

    latest_dt = (await upstream.trading_dates(1))
    ttl = 30 if (latest_dt and session == latest_dt[0]) else 3600
    return await get_cache().get(key, build, ttl)


async def bulk_transactions(date: str | None = None, symbol: str | None = None, min_quantity: int = 5000, page: int = 1, size: int = 100, buyer: str | None = None, seller: str | None = None) -> dict:
    spec = DATASET_MAP["bulk-transactions"]
    params: dict = {"page": page, "pageSize": size, "MinimumQuantity": min_quantity}
    if date:
        params["date"] = date
    if symbol:
        params["Symbol"] = symbol
    if buyer:
        params["BuyerBroker"] = buyer
    if seller:
        params["SellerBroker"] = seller
    prepared = prepare_request(spec, query_items=query_items_from_mapping(params))
    data = await fetch_raw_dataset(spec, prepared)
    content = data.get("content") or []
    rows = [normalize_contract_row(r) for r in content]
    return {
        "date": date,
        "symbol": symbol,
        "minQuantity": min_quantity,
        "pageIndex": int(data.get("pageIndex") or page),
        "pageSize": int(data.get("pageSize") or size),
        "totalItems": int(data.get("totalItems") or 0),
        "totalPages": int(data.get("totalPages") or 0),
        "hasPrevious": bool(data.get("hasPrevious")),
        "hasNext": bool(data.get("hasNext")),
        "rows": rows,
    }
