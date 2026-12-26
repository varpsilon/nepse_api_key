"""Floorsheet cursor pagination (contractId cursor over the public v1 floorsheet API)."""
from __future__ import annotations

from .data import floorsheet_page, equity_by_symbol, trading_dates

_MAX_PAGE = 500
_PAGE_SIZE = 500


async def latest_session_date(default: str | None = None) -> str:
    dates = await trading_dates(2)
    if not dates:
        return default or ""
    return dates[0]


async def fetch_floorsheet(date: str, last_id: int | None, size: int) -> dict:
    page0 = await floorsheet_page(date, 0, _PAGE_SIZE)
    total_pages = int(page0.get("totalPages") or 0)
    total_elements = int(page0.get("totalElements") or 0)
    total_amount = page0.get("totalAmount")
    total_qty = page0.get("totalQty")
    content0 = page0.get("content") or []
    if total_pages == 0 or not content0:
        return {"date": date, "totalTrades": total_elements, "totalAmount": total_amount or 0.0, "totalQty": total_qty or 0, "hasMore": False, "lastId": None, "rows": []}

    first_cid = int(content0[0]["contractId"])

    start_page = 0
    start_offset = 0
    if last_id is not None and last_id > 0 and last_id <= first_cid:
        # binary search the first page (smallest index) containing trades older than the cursor
        lo, hi = 0, total_pages - 1
        ans = None
        while lo <= hi:
            mid = (lo + hi) // 2
            page = await floorsheet_page(date, mid, _PAGE_SIZE)
            content = page.get("content") or []
            if not content:
                lo = mid + 1
                continue
            if int(content[-1]["contractId"]) < last_id:
                ans = mid
                hi = mid - 1
            else:
                lo = mid + 1
        if ans is None:
            # every trade is newer than the cursor → nothing to return
            return {"date": date, "totalTrades": total_elements, "totalAmount": total_amount or 0.0, "totalQty": total_qty or 0, "hasMore": False, "lastId": None, "rows": []}
        start_page = ans
        page = await floorsheet_page(date, start_page, _PAGE_SIZE)
        content = page.get("content") or []
        start_offset = len(content)
        for i, row in enumerate(content):
            if int(row["contractId"]) < last_id:
                start_offset = i
                break

    rows: list[dict] = []
    current_page_idx = start_page
    offset = start_offset
    for pi in range(start_page, total_pages):
        page = await floorsheet_page(date, pi, _PAGE_SIZE)
        content = page.get("content") or []
        for i, row in enumerate(content):
            if pi == start_page and i < offset:
                continue
            rows.append(row)
            if len(rows) >= size:
                break
        if len(rows) >= size:
            current_page_idx = pi
            break

    has_more = False
    if len(rows) >= size and rows:
        last_row = rows[-1]
        page = await floorsheet_page(date, current_page_idx, _PAGE_SIZE)
        content = page.get("content") or []
        try:
            idx = next(i for i, r in enumerate(content) if int(r["contractId"]) == int(last_row["contractId"]))
        except StopIteration:
            idx = -1
        if current_page_idx < total_pages - 1 or (idx >= 0 and idx < len(content) - 1):
            has_more = True

    last_id_resp = int(rows[-1]["contractId"]) if rows else None
    return {
        "date": date,
        "totalTrades": total_elements,
        "totalAmount": total_amount or 0.0,
        "totalQty": total_qty or 0,
        "lastId": last_id_resp,
        "hasMore": has_more,
        "rows": rows,
    }


async def fetch_floorsheet_normalized(date: str, last_id: int | None, size: int) -> dict:
    result = await fetch_floorsheet(date, last_id, size)
    icons = {s: r.get("iconUrl") for s, r in (await equity_by_symbol()).items()}

    rows = []
    for row in result["rows"]:
        symbol = str(row.get("stockSymbol") or row.get("symbol") or "").upper()
        rows.append({
            "contractId": int(row.get("contractId") or 0),
            "symbol": symbol,
            "name": row.get("securityName") or row.get("name"),
            "iconUrl": icons.get(symbol),
            "contractQuantity": row.get("contractQuantity"),
            "contractRate": row.get("contractRate"),
            "contractAmount": row.get("contractAmount"),
            "buyerMemberId": str(row.get("buyerMemberId") or row.get("buyerBrokerId") or ""),
            "sellerMemberId": str(row.get("sellerMemberId") or row.get("sellerBrokerId") or ""),
            "buyerBrokerName": row.get("buyerBrokerName"),
            "sellerBrokerName": row.get("sellerBrokerName"),
            "businessDate": (row.get("businessDate") or "")[:10],
            "tradeTime": row.get("tradeTime"),
        })
    result["rows"] = rows
    return result
