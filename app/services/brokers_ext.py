"""Broker-level helpers for the V2 root API."""
from __future__ import annotations

from typing import Any
from . import brokers as broker_svc
from . import data as upstream
from .common import as_int, date_str, first_not_none, num, pct_change, round_or_none, safe_div
from .charts_resp import _match_index  # noqa: unused (kept import-light)

_PERIODS = ("1D", "7D", "15D", "30D", "1Y")


def normalize_code(code: Any) -> str:
    c = broker_svc.normalize_code(code)
    return str(c).lstrip("0") or "0" if c else ""


async def all_brokers() -> list[dict]:
    rows = await upstream.brokers()
    out = []
    for b in rows:
        code = normalize_code(b.get("code"))
        contacts = b.get("brokerContacts") or []
        phones = sorted({str(c.get("contactNumber") or "").strip() for c in contacts if c.get("contactNumber")})
        out.append({
            "id": b.get("id"),
            "code": code,
            "memberCode": code,
            "name": b.get("name"),
            "companyName": b.get("name"),
            "address": b.get("address"),
            "website": b.get("website"),
            "email": b.get("email"),
            "phones": phones,
            "imageUrl": b.get("imageUrl"),
            "tmsUrl": b.get("tmsUrl"),
            "slug": b.get("slug"),
            "brokerContacts": contacts,
            "totalBranches": b.get("totalBranches"),
            "averageRating": b.get("averageRating"),
            "totalRatings": b.get("totalRatings"),
            "averageShareTransferDays": b.get("averageShareTransferDays"),
            "averageCashDepositDays": b.get("averageCashDepositDays"),
            "thirtyDaysTurnover": b.get("thirtyDaysTurnover"),
            "latestTurnover": b.get("latestTurnover"),
            "status": "listed",
            "licenseInfo": {
                "available": False,
                "note": "The public upstream feed publishes directory/listing information, but not license numbers or SEBON status details.",
            },
        })
    out.sort(key=lambda r: int(r["code"] or "0") if str(r.get("code") or "0").isdigit() else 999999)
    return out


async def resolve_broker(ref: str) -> dict:
    from ..errors import ApiError

    brokers = await all_brokers()
    s = str(ref or "").strip().lower()
    if not s:
        raise ApiError(400, "INVALID_PARAM", "broker is required")
    canonical = normalize_code(ref)
    for b in brokers:
        if str(b.get("code") or "").lower() == canonical.lower():
            return b
        if str(b.get("id") or "").lower() == s:
            return b
        if str(b.get("slug") or "").lower() == s:
            return b
        if str(b.get("name") or "").lower() == s:
            return b
    raise ApiError(404, "NOT_FOUND", f"Unknown broker '{ref}'")


def period_to_days(period: str) -> int:
    return {"1D": 1, "7D": 7, "15D": 15, "30D": 30, "1Y": 365}[period]


async def broker_period(period: str = "1D", broker: str | None = None) -> dict:
    p = str(period or "1D").upper()
    if p not in _PERIODS:
        from ..errors import ApiError
        raise ApiError(400, "INVALID_PERIOD", "period must be one of: 1D, 7D, 15D, 30D, 1Y")
    data = await broker_svc.compute_period(p)
    brokers = await all_brokers()
    names = {str(b.get("code") or "").lstrip("0"): b for b in brokers}
    rows = []
    for code, agg in data.get("brokers", {}).items():
        rec = names.get(str(code).lstrip("0")) or {"code": str(code).lstrip("0"), "name": None}
        buy_qty = int(agg.get("buyQty") or 0)
        sell_qty = int(agg.get("sellQty") or 0)
        buy_amt = float(agg.get("buyAmount") or 0.0)
        sell_amt = float(agg.get("sellAmount") or 0.0)
        buy_tx = int(agg.get("buyTx") or 0)
        sell_tx = int(agg.get("sellTx") or 0)
        total_qty = buy_qty + sell_qty
        total_amt = buy_amt + sell_amt
        rows.append({
            "code": str(code).lstrip("0"),
            "name": rec.get("name"),
            "buyQuantity": buy_qty,
            "sellQuantity": sell_qty,
            "buyAmount": buy_amt,
            "sellAmount": sell_amt,
            "buyTransactions": buy_tx,
            "sellTransactions": sell_tx,
            "totalQuantity": total_qty,
            "totalAmount": total_amt,
            "totalTransactions": buy_tx + sell_tx,
            "netQuantity": buy_qty - sell_qty,
            "netAmount": buy_amt - sell_amt,
            "averageBuyRate": round_or_none(safe_div(buy_amt, buy_qty), 4),
            "averageSellRate": round_or_none(safe_div(sell_amt, sell_qty), 4),
            "buyQuantityPercent": round_or_none(safe_div(buy_qty, total_qty) * 100.0 if total_qty else None, 3),
            "sellQuantityPercent": round_or_none(safe_div(sell_qty, total_qty) * 100.0 if total_qty else None, 3),
            "buyAmountPercent": round_or_none(safe_div(buy_amt, total_amt) * 100.0 if total_amt else None, 3),
            "sellAmountPercent": round_or_none(safe_div(sell_amt, total_amt) * 100.0 if total_amt else None, 3),
        })
    rows.sort(key=lambda r: r["totalAmount"], reverse=True)
    result = {
        "period": data.get("period"),
        "asOf": data.get("asOf"),
        "tradingDays": data.get("tradingDays"),
        "dates": data.get("dates"),
        "totalTrades": data.get("totalTrades"),
        "totalAmount": data.get("totalAmount"),
        "totalQuantity": data.get("totalQty"),
        "brokers": rows,
        "byBroker": data.get("byBroker") or {},
        "bySymbol": data.get("bySymbol") or {},
        "disclaimer": "Computed from public floorsheet aggregates; not official NEPSE data and not a statement of beneficial ownership.",
        "calculated": True,
    }
    if broker:
        rec = await resolve_broker(broker)
        code = rec["code"]
        result["broker"] = code
        result["brokerName"] = rec.get("name")
        row = next((r for r in rows if r["code"] == code), None)
        result["brokerTotals"] = row
        stock_agg = (data.get("byBroker") or {}).get(code) or {}
        stocks = []
        for sym, s_agg in stock_agg.items():
            qty = int(s_agg.get("buyQty") or 0) + int(s_agg.get("sellQty") or 0)
            amt = float(s_agg.get("buyAmount") or 0.0) + float(s_agg.get("sellAmount") or 0.0)
            stocks.append({
                "symbol": sym,
                "buyQuantity": int(s_agg.get("buyQty") or 0),
                "sellQuantity": int(s_agg.get("sellQty") or 0),
                "buyAmount": float(s_agg.get("buyAmount") or 0.0),
                "sellAmount": float(s_agg.get("sellAmount") or 0.0),
                "buyTransactions": int(s_agg.get("buyTx") or 0),
                "sellTransactions": int(s_agg.get("sellTx") or 0),
                "totalQuantity": qty,
                "totalAmount": amt,
                "netQuantity": int(s_agg.get("buyQty") or 0) - int(s_agg.get("sellQty") or 0),
                "netAmount": float(s_agg.get("buyAmount") or 0.0) - float(s_agg.get("sellAmount") or 0.0),
                "averageBuyRate": round_or_none(safe_div(float(s_agg.get("buyAmount") or 0.0), int(s_agg.get("buyQty") or 0) or 1), 4) if s_agg.get("buyQty") else None,
                "averageSellRate": round_or_none(safe_div(float(s_agg.get("sellAmount") or 0.0), int(s_agg.get("sellQty") or 0) or 1), 4) if s_agg.get("sellQty") else None,
            })
        stocks.sort(key=lambda r: r["totalAmount"], reverse=True)
        result["stocks"] = stocks
        result["brokerTotalsAllTime"] = row
    return result


async def broker_daily(period: str, broker: str, date: str | None = None) -> dict:
    if date:
        code = (await resolve_broker(broker))["code"]
        agg = await broker_svc.ensure_day_aggregate(date)
        broker_map = agg.get("brokers", {})
        raw_agg = broker_map.get(code) or broker_map.get(str(int(code)) if str(code).isdigit() else code) or {}
        buy_qty = int(raw_agg.get("buyQty") or 0)
        sell_qty = int(raw_agg.get("sellQty") or 0)
        buy_amt = float(raw_agg.get("buyAmount") or 0.0)
        sell_amt = float(raw_agg.get("sellAmount") or 0.0)
        return {
            "broker": code,
            "brokerName": (await resolve_broker(broker)).get("name"),
            "date": date,
            "buyQuantity": buy_qty,
            "sellQuantity": sell_qty,
            "buyAmount": buy_amt,
            "sellAmount": sell_amt,
            "buyTransactions": int(raw_agg.get("buyTx") or 0),
            "sellTransactions": int(raw_agg.get("sellTx") or 0),
            "totalQuantity": buy_qty + sell_qty,
            "totalAmount": buy_amt + sell_amt,
            "totalTransactions": int(raw_agg.get("buyTx") or 0) + int(raw_agg.get("sellTx") or 0),
            "netQuantity": buy_qty - sell_qty,
            "netAmount": buy_amt - sell_amt,
        }
    data = await broker_period(period, broker)
    return {
        "broker": data.get("broker"),
        "brokerName": data.get("brokerName"),
        "date": data.get("asOf"),
        "period": data.get("period"),
        "totalQuantity": (data.get("brokerTotals") or {}).get("totalQuantity"),
        "totalAmount": (data.get("brokerTotals") or {}).get("totalAmount"),
        "totalTransactions": (data.get("brokerTotals") or {}).get("totalTransactions"),
        "buyQuantity": (data.get("brokerTotals") or {}).get("buyQuantity"),
        "sellQuantity": (data.get("brokerTotals") or {}).get("sellQuantity"),
        "buyAmount": (data.get("brokerTotals") or {}).get("buyAmount"),
        "sellAmount": (data.get("brokerTotals") or {}).get("sellAmount"),
        "netQuantity": (data.get("brokerTotals") or {}).get("netQuantity"),
        "netAmount": (data.get("brokerTotals") or {}).get("netAmount"),
    }


async def broker_history(broker: str, period: str = "7D") -> dict:
    rec = await resolve_broker(broker)
    code = rec["code"]
    data = await broker_svc.compute_period(period)
    dates = data.get("dates") or []
    series = []
    for d in dates:
        agg = await broker_svc.ensure_day_aggregate(d)
        broker_map = agg.get("brokers", {})
        raw_agg = broker_map.get(code) or broker_map.get(str(int(code)) if str(code).isdigit() else code) or {}
        buy_qty = int(raw_agg.get("buyQty") or 0)
        sell_qty = int(raw_agg.get("sellQty") or 0)
        buy_amt = float(raw_agg.get("buyAmount") or 0.0)
        sell_amt = float(raw_agg.get("sellAmount") or 0.0)
        series.append({
            "date": d,
            "buyQuantity": buy_qty,
            "sellQuantity": sell_qty,
            "buyAmount": buy_amt,
            "sellAmount": sell_amt,
            "netQuantity": buy_qty - sell_qty,
            "netAmount": buy_amt - sell_amt,
            "buyTransactions": int(raw_agg.get("buyTx") or 0),
            "sellTransactions": int(raw_agg.get("sellTx") or 0),
        })
    series.sort(key=lambda r: r["date"])
    return {"broker": code, "brokerName": rec.get("name"), "period": period, "series": series, "count": len(series)}


async def stock_brokers(symbol: str, period: str = "1D", top: int = 20) -> dict:
    from ..errors import ApiError
    from . import securities as sec

    sym = str(symbol or "").strip().upper()
    if not sym:
        raise ApiError(400, "INVALID_SYMBOL", "symbol is required")
    row = await sec.get_security(sym)
    data = await broker_svc.compute_period(period)
    stock_map = (data.get("bySymbol") or {}).get(sym) or {}
    brokers = await all_brokers()
    name_map = {str(b.get("code") or ""): b for b in brokers}
    rows = []
    for code, s_agg in stock_map.items():
        rec = name_map.get(code) or {"code": code, "name": None}
        qty = int(s_agg.get("buyQty") or 0) + int(s_agg.get("sellQty") or 0)
        amt = float(s_agg.get("buyAmount") or 0.0) + float(s_agg.get("sellAmount") or 0.0)
        rows.append({
            "code": code,
            "name": rec.get("name"),
            "buyQuantity": int(s_agg.get("buyQty") or 0),
            "sellQuantity": int(s_agg.get("sellQty") or 0),
            "buyAmount": float(s_agg.get("buyAmount") or 0.0),
            "sellAmount": float(s_agg.get("sellAmount") or 0.0),
            "buyTransactions": int(s_agg.get("buyTx") or 0),
            "sellTransactions": int(s_agg.get("sellTx") or 0),
            "totalQuantity": qty,
            "totalAmount": amt,
            "totalTransactions": int(s_agg.get("buyTx") or 0) + int(s_agg.get("sellTx") or 0),
            "netQuantity": int(s_agg.get("buyQty") or 0) - int(s_agg.get("sellQty") or 0),
            "netAmount": float(s_agg.get("buyAmount") or 0.0) - float(s_agg.get("sellAmount") or 0.0),
            "averageBuyRate": round_or_none(safe_div(float(s_agg.get("buyAmount") or 0.0), int(s_agg.get("buyQty") or 0) or 1), 4) if s_agg.get("buyQty") else None,
            "averageSellRate": round_or_none(safe_div(float(s_agg.get("sellAmount") or 0.0), int(s_agg.get("sellQty") or 0) or 1), 4) if s_agg.get("sellQty") else None,
        })
    rows.sort(key=lambda r: r["totalAmount"], reverse=True)
    total_quantity = sum(r["totalQuantity"] for r in rows)
    total_amount = sum(r["totalAmount"] for r in rows)
    total_brokers = len(rows)
    rows = rows[:top]
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    return {
        "symbol": sym,
        "name": row.get("name"),
        "period": period,
        "asOf": data.get("asOf"),
        "totalQuantity": total_quantity,
        "totalAmount": total_amount,
        "brokers": rows,
        "totalBrokers": total_brokers,
        "disclaimer": "Broker activity computed from public floorsheet trades. Not a verified statement of beneficial ownership.",
        "calculated": True,
    }


async def broker_most_active(period: str = "1D", rank_by: str = "turnover", top: int = 10) -> dict:
    p = str(period or "1D").upper()
    data = await broker_period(p)
    key = "totalAmount" if rank_by == "turnover" else ("totalTransactions" if rank_by == "transactions" else "totalQuantity")
    rows = [{
        "rank": i + 1,
        "code": r["code"],
        "name": r["name"],
        "rankValue": r[key],
        **r,
    } for i, r in enumerate(sorted(data["brokers"], key=lambda r: r[key], reverse=True)[:top])]
    return {"period": p, "asOf": data["asOf"], "rankBy": key, "top": top, "brokers": rows, "calculated": True}


async def broker_rankings(period: str = "1D", rank_by: str = "turnover", top: int = 100) -> dict:
    data = await broker_period(period)
    key_map = {
        "turnover": "totalAmount",
        "buy_amount": "buyAmount",
        "sell_amount": "sellAmount",
        "net_amount": "netAmount",
        "transactions": "totalTransactions",
        "quantity": "totalQuantity",
        "buy_quantity": "buyQuantity",
        "sell_quantity": "sellQuantity",
        "net_quantity": "netQuantity",
    }
    key = key_map.get(rank_by, "totalAmount")
    rows = sorted(data["brokers"], key=lambda r: r[key], reverse=True)[:top]
    for i, r in enumerate(rows):
        r["rank"] = i + 1
        r["rankValue"] = r[key]
    return {"period": period, "asOf": data["asOf"], "rankBy": rank_by, "top": top, "totalItems": len(data["brokers"]), "brokers": rows, "calculated": True}
