"""Historical and analytics data for the V2 root API."""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any
from . import data as upstream
from . import securities as sec
from .common import as_int, date_str, first_not_none, num, pct_change, round_or_none, safe_div, validate_symbol, today_date
from .charts import normalize_time_window, window_cutoff, TIME_RANGES
from . import market as mkt


async def market_history(time: str = "1Y") -> dict:
    time_ = normalize_time_window(time, default="1Y")
    rows = sorted(
        [r for r in await upstream.index_history(1) if isinstance(r, dict) and num(r.get("close")) is not None],
        key=lambda r: str(r.get("date") or ""),
    )
    cutoff = window_cutoff(time_)
    filtered = [r for r in rows if not cutoff or str(r.get("date") or "")[:10] >= cutoff]
    out_rows = []
    for r in filtered:
        out_rows.append({
            "date": date_str(r.get("date")),
            "close": num(r.get("close")),
            "open": num(r.get("open")),
            "high": num(r.get("high")),
            "low": num(r.get("low")),
            "volume": num(r.get("volume")),
            "transactions": num(r.get("transactions")),
            "turnover": num(r.get("turnover")),
            "change": num(r.get("change")),
            "changePercent": num(r.get("changePercent")),
        })
    return {
        "time": time_,
        "asOf": out_rows[-1]["date"] if out_rows else None,
        "count": len(out_rows),
        "rows": out_rows,
        "source": "index-history",
        "calculated": False,
    }


async def stock_history(symbol: str, time: str = "1Y", interval: str = "daily", from_date: str | None = None, to_date: str | None = None) -> dict:
    return await sec.stock_history(symbol, time=time, from_date=from_date, to_date=to_date, interval=interval, default_time="1Y")


async def sector_history(sector: str, time: str = "1Y") -> dict:
    sector_target = await sec.resolve_sector_name(sector)
    rows = await sec.active_equities_clean()
    rows = [r for r in rows if str(r.get("sector") or "").strip().lower() == str(sector_target or "").strip().lower()]
    symbols = [str(r.get("symbol") or "").upper() for r in rows if r.get("symbol")]
    time_ = normalize_time_window(time, default="1Y")
    cutoff = window_cutoff(time_)
    from .securities import _clean_history_rows
    histories = []
    for sym in symbols[:100]:
        try:
            rows_h = await upstream.price_history(sym)
            clean = _clean_history_rows(rows_h)
            if cutoff:
                clean = [r for r in clean if r["date"] >= cutoff]
            if clean:
                histories.append((sym, clean))
        except Exception:
            continue
    dates = sorted({r["date"] for _, rs in histories for r in rs})
    out = []
    for d in dates:
        vals = []
        for sym, rs in histories:
            row = next((r for r in rs if r["date"] == d), None)
            if row:
                vals.append(row)
        if not vals:
            continue
        closes = [v["close"] for v in vals]
        avg_close = sum(closes) / len(closes)
        total_turnover = sum(v.get("turnover") or 0.0 for v in vals)
        total_volume = sum(v.get("volume") or 0.0 for v in vals)
        total_transactions = sum(v.get("transactions") or 0.0 for v in vals)
        out.append({
            "date": d,
            "stockCount": len(vals),
            "averageClose": round_or_none(avg_close, 4),
            "turnover": round_or_none(total_turnover, 2),
            "volume": round_or_none(total_volume, 2),
            "transactions": round_or_none(total_transactions, 2),
            "priceReturnPercent": None,
        })
    # price return percent computed per row vs previous row
    for i, row in enumerate(out):
        if i > 0:
            prev = out[i - 1]
            if prev.get("averageClose") and row.get("averageClose"):
                row["priceReturnPercent"] = round_or_none(pct_change(row["averageClose"], prev["averageClose"]), 4)
    return {
        "sector": sector_target,
        "time": time_,
        "asOf": out[-1]["date"] if out else None,
        "count": len(out),
        "stockCount": len(histories),
        "calculated": True,
        "note": "Sector history is computed as equal-weight averages of daily average closes; not an official sector index value. Use /indices/{sector} for the official exchange index.",
        "rows": out,
    }


async def turnover_history(time: str = "1Y") -> dict:
    time_ = normalize_time_window(time, default="1Y")
    rows = sorted(
        [r for r in await upstream.index_history(1) if isinstance(r, dict) and num(r.get("turnover")) is not None],
        key=lambda r: str(r.get("date") or ""),
    )
    cutoff = window_cutoff(time_)
    filtered = [r for r in rows if not cutoff or str(r.get("date") or "")[:10] >= cutoff]
    out = [{"date": date_str(r.get("date")), "turnover": num(r.get("turnover")), "volume": num(r.get("volume")), "transactions": num(r.get("transactions"))} for r in filtered]
    total = sum(r["turnover"] or 0 for r in out)
    return {"time": time_, "asOf": out[-1]["date"] if out else None, "count": len(out), "totalTurnover": round_or_none(total, 2), "averageDailyTurnover": round_or_none(safe_div(total, len(out)) if out else None, 2), "rows": out}


async def volume_history(time: str = "1Y") -> dict:
    time_ = normalize_time_window(time, default="1Y")
    rows = sorted(
        [r for r in await upstream.index_history(1) if isinstance(r, dict) and num(r.get("volume")) is not None],
        key=lambda r: str(r.get("date") or ""),
    )
    cutoff = window_cutoff(time_)
    filtered = [r for r in rows if not cutoff or str(r.get("date") or "")[:10] >= cutoff]
    out = [{"date": date_str(r.get("date")), "volume": num(r.get("volume")), "turnover": num(r.get("turnover")), "transactions": num(r.get("transactions"))} for r in filtered]
    total = sum(r["volume"] or 0 for r in out)
    return {"time": time_, "asOf": out[-1]["date"] if out else None, "count": len(out), "totalVolume": round_or_none(total, 0), "averageDailyVolume": round_or_none(safe_div(total, len(out)) if out else None, 2), "rows": out}


async def transactions_history(time: str = "1Y") -> dict:
    time_ = normalize_time_window(time, default="1Y")
    rows = sorted(
        [r for r in await upstream.index_history(1) if isinstance(r, dict) and num(r.get("transactions")) is not None],
        key=lambda r: str(r.get("date") or ""),
    )
    cutoff = window_cutoff(time_)
    filtered = [r for r in rows if not cutoff or str(r.get("date") or "")[:10] >= cutoff]
    out = [{"date": date_str(r.get("date")), "transactions": num(r.get("transactions")), "turnover": num(r.get("turnover")), "volume": num(r.get("volume"))} for r in filtered]
    total = sum(r["transactions"] or 0 for r in out)
    return {"time": time_, "asOf": out[-1]["date"] if out else None, "count": len(out), "totalTransactions": int(total), "averageDailyTransactions": round_or_none(safe_div(total, len(out)) if out else None, 2), "rows": out}


async def floorsheet_history_summary(date: str | None = None, top: int = 20) -> dict:
    from . import floorsheet_ext
    session = date or await floorsheet_ext.latest_session_date()
    stats = await floorsheet_ext.floorsheet_statistics(session, top)
    return {
        "date": stats.get("date"),
        "source": "floorsheet",
        "totalTrades": stats.get("totalTrades"),
        "totalAmount": stats.get("totalAmount"),
        "totalQuantity": stats.get("totalQuantity"),
        "averageTradeValue": stats.get("averageTradeValue"),
        "uniqueSymbols": stats.get("uniqueSymbols"),
        "uniqueBuyers": stats.get("uniqueBuyers"),
        "uniqueSellers": stats.get("uniqueSellers"),
    }


async def returns_analysis(symbol: str, time: str = "1Y", interval: str = "daily") -> dict:
    rows_history = await sec.stock_history(symbol, time=time, interval=interval, default_time="1Y")
    rows = rows_history.get("rows") or []
    out_rows = []
    for i, r in enumerate(rows):
        prev = rows[i - 1] if i > 0 else None
        change = None
        change_percent = None
        if prev and prev.get("close") and r.get("close"):
            change = r["close"] - prev["close"]
            change_percent = pct_change(r["close"], prev["close"])
        out_rows.append({**r, "change": round_or_none(change, 4), "changePercent": round_or_none(change_percent, 4)})
    total_return = None
    if rows and rows[0].get("close") and rows[-1].get("close"):
        total_return = pct_change(rows[-1]["close"], rows[0]["close"])
    return {
        "symbol": symbol.upper(),
        "time": rows_history.get("time"),
        "interval": rows_history.get("interval") if rows_history.get("interval") in ("daily", "weekly", "monthly") else "daily",
        "asOf": rows_history.get("asOf"),
        "count": len(out_rows),
        "totalReturnPercent": round_or_none(total_return, 4),
        "latestClose": rows_history.get("rows")[-1]["close"] if rows_history.get("rows") else None,
        "calculated": True,
        "official": False,
        "note": "Returns computed from raw unadjusted price history.",
        "rows": out_rows,
    }


async def volatility_analysis(symbol: str, time: str = "1Y") -> dict:
    rows = sec._clean_history_rows(await upstream.price_history(symbol))
    cutoff = window_cutoff(normalize_time_window(time, default="1Y"))
    if cutoff:
        rows = [r for r in rows if r["date"] >= cutoff]
    closes = [r["close"] for r in rows if r.get("close") is not None]
    returns = []
    for i in range(1, len(rows)):
        p = rows[i - 1].get("close")
        c = rows[i].get("close")
        if p and c:
            returns.append((c / p - 1.0) * 100.0)
    mean = sum(returns) / len(returns) if returns else None
    variance = sum((r - mean) ** 2 for r in returns) / (len(returns) - 1) if len(returns) > 1 else None
    std = math.sqrt(variance) if variance is not None else None
    annualized = std * math.sqrt(252) if std else None
    return {
        "symbol": symbol.upper(),
        "time": time,
        "asOf": rows[-1]["date"] if rows else None,
        "observations": len(returns),
        "meanReturnPercent": round_or_none(mean, 4),
        "stdDeviationPercent": round_or_none(std, 4),
        "annualizedVolatilityPercent": round_or_none(annualized, 4),
        "calculated": True,
        "official": False,
        "note": "Annualized using the 252 trading-day convention; not a measured volatility product.",
    }


async def correlation_analysis(symbols: list[str], time: str = "1Y") -> dict:
    time_ = normalize_time_window(time, default="1Y")
    cutoff = window_cutoff(time_)
    hists = {}
    for sym in symbols:
        sym = str(sym or "").strip().upper()
        if not sym:
            continue
        try:
            rows = await upstream.price_history(sym)
            clean = sec._clean_history_rows(rows)
            if cutoff:
                clean = [r for r in clean if r["date"] >= cutoff]
            if len(clean) >= 3:
                hists[sym] = {r["date"]: r["close"] for r in clean}
        except Exception:
            continue
    dates = sorted(set.intersection(*(set(v.keys()) for v in hists.values()))) if hists else []
    if len(dates) < 3:
        return {"symbols": symbols, "time": time_, "asOf": None, "matrix": {}, "note": "Not enough overlapping history to compute correlation.", "calculated": True}
    series = {sym: [hists[sym][d] for d in dates] for sym in hists}
    returns = {}
    for sym, closes in series.items():
        rets = []
        for i in range(1, len(closes)):
            if closes[i - 1] is None or closes[i - 1] == 0:
                rets.append(None)
                continue
            rets.append((closes[i] / closes[i - 1] - 1.0) * 100.0)
        series[sym] = closes
        returns[sym] = [r for r in rets if r is not None]
    mat = {}
    ordered = list(series.keys())
    for i, a in enumerate(ordered):
        for j, b in enumerate(ordered):
            if i == j:
                mat[f"{a}|{b}"] = 1.0
                continue
            ra = returns[a]
            rb = returns[b]
            n = min(len(ra), len(rb))
            if n < 3:
                mat[f"{a}|{b}"] = None
                continue
            ra = ra[:n]
            rb = rb[:n]
            ma = sum(ra) / n
            mb = sum(rb) / n
            num_ = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
            den = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
            mat[f"{a}|{b}"] = round_or_none(num_ / den if den else None, 4)
    return {
        "symbols": ordered,
        "time": time_,
        "asOf": dates[-1] if dates else None,
        "observations": len(dates),
        "matrix": mat,
        "calculated": True,
        "note": "Correlation of daily total-return series; computed from raw unadjusted price history.",
    }


async def drawdown_analysis(symbol: str, time: str = "ALL") -> dict:
    rows = sec._clean_history_rows(await upstream.price_history(symbol))
    time_ = normalize_time_window(time, default="ALL")
    if time_ != "ALL":
        cutoff = window_cutoff(time_)
        rows = [r for r in rows if not cutoff or r["date"] >= cutoff]
    if not rows:
        return {"symbol": symbol.upper(), "available": False, "note": "No price history for this symbol."}
    peak = None
    peak_date = None
    max_dd = 0.0
    current_dd = 0.0
    max_dd_date = None
    for r in rows:
        c = r["close"]
        if peak is None or c > peak:
            peak = c
            peak_date = r["date"]
            current_dd = 0.0
        else:
            current_dd = (c / peak - 1.0) * 100.0
            if current_dd < max_dd:
                max_dd = current_dd
                max_dd_date = r["date"]
    return {
        "symbol": symbol.upper(),
        "asOf": rows[-1]["date"],
        "time": time_,
        "observations": len(rows),
        "latestClose": rows[-1]["close"],
        "peak": peak,
        "peakDate": peak_date,
        "currentDrawdownPercent": round_or_none(current_dd, 4),
        "maxDrawdownPercent": round_or_none(max_dd, 4),
        "maxDrawdownDate": max_dd_date,
        "calculated": True,
        "official": False,
        "note": "Maximum drawdown measured from the highest close; an interpretation, not a forecast.",
    }


async def relative_strength_analysis(symbol: str, time: str = "1Y") -> dict:
    sym = validate_symbol(symbol)
    time_ = normalize_time_window(time, default="1Y")
    rows = sec._clean_history_rows(await upstream.price_history(sym))
    cutoff = window_cutoff(time_)
    if cutoff:
        rows = [r for r in rows if r["date"] >= cutoff]
    if not rows:
        return {"symbol": sym, "available": False, "note": "No price history."}
    bench_rows = sorted(
        [r for r in await upstream.index_history(1) if isinstance(r, dict) and num(r.get("close")) is not None],
        key=lambda r: str(r.get("date") or ""),
    )
    bench_by_date = {date_str(r.get("date")): num(r.get("close")) for r in bench_rows}
    stock_close_by_date = {r["date"]: r["close"] for r in rows}
    dates = sorted(set(stock_close_by_date) & set(bench_by_date))
    if len(dates) < 2:
        return {"symbol": sym, "available": False, "note": "No overlapping history with NEPSE index."}
    first = dates[0]
    last = dates[-1]
    stock_return = pct_change(stock_close_by_date[last], stock_close_by_date[first])
    bench_return = pct_change(bench_by_date[last], bench_by_date[first])
    excess = None
    if stock_return is not None and bench_return is not None:
        excess = stock_return - bench_return
    beta = None
    if len(dates) >= 3:
        stock_rets = []
        bench_rets = []
        for i in range(1, len(dates)):
            d0, d1 = dates[i - 1], dates[i]
            y0, y1 = bench_by_date[d0], bench_by_date[d1]
            r0, r1 = stock_close_by_date[d0], stock_close_by_date[d1]
            if y0 and r0:
                stock_rets.append((r1 / r0 - 1.0) * 100.0)
                bench_rets.append((y1 / y0 - 1.0) * 100.0)
        n = min(len(stock_rets), len(bench_rets))
        stock_rets = stock_rets[:n]
        bench_rets = bench_rets[:n]
        if n >= 3:
            mean_s = sum(stock_rets) / n
            mean_b = sum(bench_rets) / n
            var_b = sum((v - mean_b) ** 2 for v in bench_rets) / n
            cov = sum((s - mean_s) * (b - mean_b) for s, b in zip(stock_rets, bench_rets)) / n
            beta = round_or_none(cov / var_b if var_b else None, 4)
    return {
        "symbol": sym,
        "benchmark": "NEPSE",
        "time": time_,
        "asOf": last,
        "observations": len(dates),
        "stockReturnPercent": round_or_none(stock_return, 4),
        "benchmarkReturnPercent": round_or_none(bench_return, 4),
        "excessReturnPercent": round_or_none(excess, 4),
        "beta": beta,
        "calculated": True,
        "official": False,
        "note": "Relative strength and beta computed against the NEPSE index from raw unadjusted daily prices.",
    }


async def sector_rotation(time: str = "1Y", top: int = 13) -> dict:
    home = await upstream.market_home()
    sub = home.get("subIndices") or []
    sector_names = [str(s.get("sector") or "").strip() for s in sub if s.get("sector")]
    rows = []
    for sector in sector_names:
        try:
            h = await sector_history(sector, time)
            rows.append({
                "sector": sector,
                "time": h.get("time"),
                "count": h.get("count"),
                "asOf": h.get("asOf"),
                "averageClose": h.get("rows")[-1].get("averageClose") if h.get("rows") else None,
                "priceReturnPercent": h.get("rows")[-1].get("priceReturnPercent") if h.get("rows") else None,
            })
        except Exception:
            continue
    rows.sort(key=lambda r: r.get("priceReturnPercent") or -999999, reverse=True)
    return {
        "time": time,
        "asOf": max([r["asOf"] for r in rows]) if rows else None,
        "count": len(rows),
        "top": top,
        "sectors": rows[:top],
        "calculated": True,
        "note": "Sector performance computed from equal-weight average daily closes. Not official sector index values.",
    }


async def market_breadth_history(time: str = "1Y") -> dict:
    time_ = normalize_time_window(time, default="1Y")
    home = await upstream.market_home()
    stock_summary = home.get("stockSummary") or {}
    cutoff = window_cutoff(time_)
    from .charts import TIME_RANGES
    from . import history_analytics as _self
    rows = []
    # approximate by scanning N latest index rows: not available; use current breadth as reference
    latest = {
        "asOf": date_str((home.get("marketStatus") or {}).get("time")),
        "advancing": as_int(stock_summary.get("advanced")),
        "declining": as_int(stock_summary.get("declined")),
        "unchanged": as_int(stock_summary.get("unchanged")),
        "advanceDeclineRatio": round_or_none(safe_div(stock_summary.get("advanced"), stock_summary.get("declined")), 4),
    }
    rows.append(latest)
    return {
        "time": time_,
        "asOf": latest["asOf"],
        "count": 1,
        "note": "Upstream publishes only the latest session breadth, not a full daily breadth time series; historical breadth is not available. Use latest breadth as the current reference.",
        "rows": rows,
    }
