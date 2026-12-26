"""Order-book/market-depth service."""
from __future__ import annotations

from . import data as upstream
from . import securities as sec
from .common import as_int, date_str, first_not_none, num, round_or_none, safe_div, validate_symbol
from . import market as mkt


def _level(row: dict) -> dict:
    c = dict(row or {})
    price = num(first_not_none(c.get("price"), c.get("rate"), c.get("bidPrice"), c.get("askPrice"), c.get("contractRate"), c.get("level")))
    quantity = num(first_not_none(c.get("quantity"), c.get("qty"), c.get("orderQty"), c.get("totalQuantity"), c.get("buyQty"), c.get("sellQty"), c.get("contractQuantity")))
    orders = as_int(first_not_none(c.get("orders"), c.get("orderCount"), c.get("totalOrders"), c.get("count")))
    return {
        "price": price,
        "quantity": quantity,
        "orders": orders,
        "amount": round_or_none(price * quantity if (price is not None and quantity is not None) else None, 2),
    }


async def depth_for_symbol(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    row = await sec.get_security(sym)
    security_id = as_int(first_not_none(row.get("nepseSecurityId"), row.get("securityId")))
    from .common import raw
    data = await raw("market-depth", path=str(security_id))
    depth = (data or {}).get("marketDepth") or {}
    buys = [_level(r) for r in (depth.get("buyMarketDepthList") or [])]
    sells = [_level(r) for r in (depth.get("sellMarketDepthList") or [])]
    buy_qty = num(data.get("totalBuyQty")) or sum((b.get("quantity") or 0) for b in buys)
    sell_qty = num(data.get("totalSellQty")) or sum((s.get("quantity") or 0) for s in sells)
    imbalance = None
    if buy_qty or sell_qty:
        imbalance = round_or_none(safe_div(buy_qty, sell_qty), 3) if (buy_qty and sell_qty) else None
    top_bid = buys[0] if buys else None
    top_ask = sells[0] if sells else None
    spread = None
    if top_bid and top_ask and top_bid.get("price") is not None and top_ask.get("price") is not None:
        spread = round_or_none(top_ask["price"] - top_bid["price"], 4)
    return {
        "symbol": sym,
        "name": row.get("name"),
        "securityId": security_id,
        "totalBuyQty": buy_qty,
        "totalSellQty": sell_qty,
        "totalBuyOrders": sum((b.get("orders") or 0) for b in buys) if buys else None,
        "totalSellOrders": sum((s.get("orders") or 0) for s in sells) if sells else None,
        "buyLevels": buys,
        "sellLevels": sells,
        "bidPrice": top_bid.get("price") if top_bid else None,
        "bidQuantity": top_bid.get("quantity") if top_bid else None,
        "askPrice": top_ask.get("price") if top_ask else None,
        "askQuantity": top_ask.get("quantity") if top_ask else None,
        "spread": spread,
        "imbalanceRatio": imbalance,
        "buyPercent": round_or_none(safe_div(buy_qty, buy_qty + sell_qty) * 100.0 if (buy_qty or sell_qty) else None, 3),
        "sellPercent": round_or_none(safe_div(sell_qty, buy_qty + sell_qty) * 100.0 if (buy_qty or sell_qty) else None, 3),
        "asOf": None,
        "available": bool(buys or sells),
        "note": "Upstream publishes order-book depth only when the market is open. A floorsheet is not an order book; empty lists are normal outside trading hours.",
        "raw": data,
    }


async def buy_levels(symbol: str) -> dict:
    d = await depth_for_symbol(symbol)
    return {"symbol": d["symbol"], "name": d["name"], "totalBuyQty": d["totalBuyQty"], "buyLevels": d["buyLevels"], "available": d["available"], "note": d["note"]}


async def sell_levels(symbol: str) -> dict:
    d = await depth_for_symbol(symbol)
    return {"symbol": d["symbol"], "name": d["name"], "totalSellQty": d["totalSellQty"], "sellLevels": d["sellLevels"], "available": d["available"], "note": d["note"]}


async def imbalance(symbol: str) -> dict:
    d = await depth_for_symbol(symbol)
    return {
        "symbol": d["symbol"],
        "name": d["name"],
        "totalBuyQty": d["totalBuyQty"],
        "totalSellQty": d["totalSellQty"],
        "imbalanceRatio": d["imbalanceRatio"],
        "buyPercent": d["buyPercent"],
        "sellPercent": d["sellPercent"],
        "spread": d["spread"],
        "buyLevels": len(d["buyLevels"]),
        "sellLevels": len(d["sellLevels"]),
        "available": d["available"],
        "note": d["note"],
    }


async def summary(symbol: str) -> dict:
    d = await depth_for_symbol(symbol)
    return {
        "symbol": d["symbol"],
        "name": d["name"],
        "totalBuyQty": d["totalBuyQty"],
        "totalSellQty": d["totalSellQty"],
        "totalBuyOrders": d["totalBuyOrders"],
        "totalSellOrders": d["totalSellOrders"],
        "bidPrice": d["bidPrice"],
        "bidQuantity": d["bidQuantity"],
        "askPrice": d["askPrice"],
        "askQuantity": d["askQuantity"],
        "spread": d["spread"],
        "imbalanceRatio": d["imbalanceRatio"],
        "buyPercent": d["buyPercent"],
        "sellPercent": d["sellPercent"],
        "topBids": d["buyLevels"][:5],
        "topAsks": d["sellLevels"][:5],
        "available": d["available"],
        "note": d["note"],
    }
