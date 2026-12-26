"""Extended technical-indicator engine (calculated, not official data)."""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any
from . import data as upstream
from .common import date_str, first_not_none, num, pct_change, round_or_none, safe_div, validate_symbol
from .charts import normalize_time_window, window_cutoff, TIME_RANGES


def _clean(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        close = num(r.get("close"))
        d = date_str(r.get("date"))
        if not d or close is None:
            continue
        out.append({
            "date": d,
            "open": num(r.get("open")),
            "high": num(r.get("high")) or close,
            "low": num(r.get("low")) or close,
            "close": close,
            "volume": num(r.get("volume")) or 0.0,
            "transactions": num(r.get("transactions")),
            "turnover": num(r.get("turnover")),
        })
    out.sort(key=lambda r: r["date"])
    return out


def _sma(values: list[float], period: int) -> list[float | None]:
    n = len(values)
    out: list[float | None] = [None] * n
    if period <= 0 or n < period:
        return out
    s = 0.0
    for i, v in enumerate(values):
        s += v
        if i >= period:
            s -= values[i - period]
        if i >= period - 1:
            out[i] = s / period
    return out


def _ema(values: list[float], period: int) -> list[float | None]:
    n = len(values)
    out: list[float | None] = [None] * n
    if period <= 0 or n < period:
        return out
    k = 2.0 / (period + 1)
    seed = sum(values[:period]) / period
    out[period - 1] = seed
    prev = seed
    for i in range(period, n):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def _ema_optional(values: list[float | None], period: int) -> list[float | None]:
    n = len(values)
    out: list[float | None] = [None] * n
    valid = [(i, v) for i, v in enumerate(values) if v is not None]
    if period <= 0 or len(valid) < period:
        return out
    k = 2.0 / (period + 1)
    prev = sum(float(v) for _, v in valid[:period]) / period
    out[valid[period - 1][0]] = prev
    for idx, v in valid[period:]:
        prev = float(v) * k + prev * (1 - k)
        out[idx] = prev
    return out


def _sma_valid(values: list[float | None], period: int) -> list[float | None]:
    n = len(values)
    out: list[float | None] = [None] * n
    if period <= 0 or n < period:
        return out
    for i in range(period - 1, n):
        window = [values[j] for j in range(i - period + 1, i + 1) if values[j] is not None]
        if len(window) == period:
            out[i] = sum(window) / period
    return out


def _rsi(values: list[float], period: int) -> list[float | None]:
    n = len(values)
    out: list[float | None] = [None] * n
    if n <= period:
        return out
    gains, losses = 0.0, 0.0
    for i in range(1, period + 1):
        diff = values[i] - values[i - 1]
        gains += diff if diff > 0 else 0.0
        losses += -diff if diff < 0 else 0.0
    avg_gain = gains / period
    avg_loss = losses / period

    def calc(g, l):
        if l == 0:
            return 100.0 if g > 0 else 50.0
        if g == 0:
            return 0.0
        rs = g / l
        return 100.0 - (100.0 / (1.0 + rs))

    out[period] = calc(avg_gain, avg_loss)
    for i in range(period + 1, n):
        diff = values[i] - values[i - 1]
        gains = max(diff, 0.0)
        losses = max(-diff, 0.0)
        avg_gain = (avg_gain * (period - 1) + gains) / period
        avg_loss = (avg_loss * (period - 1) + losses) / period
        out[i] = calc(avg_gain, avg_loss)
    return out


def _macd(values: list[float], fast: int, slow: int, signal: int) -> dict:
    if fast <= 0 or slow <= 0 or signal <= 0:
        raise ValueError("macd periods must be positive")
    ema_fast = _ema(values, fast)
    ema_slow = _ema(values, slow)
    line = [(f - s) if f is not None and s is not None else None for f, s in zip(ema_fast, ema_slow)]
    sig = _ema_optional(line, signal)
    hist = [(m - s) if m is not None and s is not None else None for m, s in zip(line, sig)]
    return {"macd": line, "signal": sig, "histogram": hist}


def _bollinger(values: list[float], period: int, std_mult: float) -> dict:
    n = len(values)
    if period <= 0:
        raise ValueError("bollinger period must be positive")
    mid = _sma(values, period)
    upper: list[float | None] = [None] * n
    lower: list[float | None] = [None] * n
    for i in range(n):
        if mid[i] is None:
            continue
        window = values[i - period + 1:i + 1]
        mean = mid[i]
        variance = sum((v - mean) ** 2 for v in window) / period
        sd = math.sqrt(variance)
        upper[i] = mean + std_mult * sd
        lower[i] = mean - std_mult * sd
    return {"middle": mid, "upper": upper, "lower": lower}


def _atr(rows: list[dict], period: int) -> list[float | None]:
    n = len(rows)
    if n < 2 or period <= 0:
        return [None] * n
    tr: list[float] = []
    for i, r in enumerate(rows):
        if i == 0:
            tr.append(max(0.0, (r["high"] or r["close"]) - (r["low"] or r["close"])))
        else:
            pc = rows[i - 1]["close"]
            tr.append(max(
                (r["high"] or r["close"]) - (r["low"] or r["close"]),
                abs((r["high"] or r["close"]) - pc),
                abs((r["low"] or r["close"]) - pc),
            ))
    return _sma(tr, period)


def _stochastic(rows: list[dict], k_period: int, d_period: int) -> dict:
    n = len(rows)
    raw_k: list[float | None] = [None] * n
    if k_period <= 0:
        raise ValueError("k period must be positive")
    for i in range(n):
        if i < k_period - 1:
            continue
        window = rows[i - k_period + 1:i + 1]
        high = max(r["high"] for r in window)
        low = min(r["low"] for r in window)
        close = rows[i]["close"]
        raw_k[i] = 50.0 if high == low else (close - low) / (high - low) * 100.0
    k = _sma_valid(raw_k, k_period)
    d = _sma_valid(k, d_period)
    return {"k": k, "d": d, "rawK": raw_k}


def _adx(rows: list[dict], period: int) -> dict:
    n = len(rows)
    if period <= 0:
        raise ValueError("adx period must be positive")
    if n < period * 2 + 1:
        return {"adx": [None] * n, "plusDI": [None] * n, "minusDI": [None] * n, "dx": [None] * n}
    plus_dm = [0.0] * n
    minus_dm = [0.0] * n
    tr = [0.0] * n
    for i in range(1, n):
        up = rows[i]["high"] - rows[i - 1]["high"]
        down = rows[i - 1]["low"] - rows[i]["low"]
        plus_dm[i] = up if (up > down and up > 0) else 0.0
        minus_dm[i] = down if (down > up and down > 0) else 0.0
        tr[i] = max(rows[i]["high"] - rows[i]["low"], abs(rows[i]["high"] - rows[i - 1]["close"]), abs(rows[i]["low"] - rows[i - 1]["close"]))
    sm_plus = _sma(plus_dm, period)
    sm_minus = _sma(minus_dm, period)
    sm_tr = _sma(tr, period)
    plus_di = [(100.0 * p / t) if t and p is not None and t > 0 else None for p, t in zip(sm_plus, sm_tr)]
    minus_di = [(100.0 * m / t) if t and m is not None and t > 0 else None for m, t in zip(sm_minus, sm_tr)]
    dx = [(100.0 * abs(p - m) / (p + m)) if (p is not None and m is not None and (p + m) > 0) else None for p, m in zip(plus_di, minus_di)]
    adx = _sma_valid(dx, period)
    return {"adx": adx, "plusDI": plus_di, "minusDI": minus_di, "dx": dx}


def _obv(rows: list[dict]) -> list[float | None]:
    n = len(rows)
    out: list[float | None] = [None] * n
    if n == 0:
        return out
    v = 0.0
    out[0] = 0.0
    for i in range(1, n):
        if rows[i]["close"] > rows[i - 1]["close"]:
            v += rows[i]["volume"]
        elif rows[i]["close"] < rows[i - 1]["close"]:
            v -= rows[i]["volume"]
        out[i] = v
    return out


def _vwap(rows: list[dict], window: int) -> list[float | None]:
    n = len(rows)
    out: list[float | None] = [None] * n
    if window <= 0:
        raise ValueError("vwap window must be positive")
    for i in range(n):
        start = max(0, i - window + 1)
        pv = 0.0
        vol = 0.0
        for j in range(start, i + 1):
            typ = (rows[j]["high"] + rows[j]["low"] + rows[j]["close"]) / 3.0
            pv += rows[j]["volume"] * typ
            vol += rows[j]["volume"]
        out[i] = pv / vol if vol else None
    return out


def _pivot_points(rows: list[dict]) -> dict | None:
    if not rows:
        return None
    prev = rows[-1] if len(rows) == 1 else rows[-2]
    h, l, c = prev["high"], prev["low"], prev["close"]
    pivot = (h + l + c) / 3.0
    return {
        "pivot": pivot,
        "r1": 2 * pivot - l,
        "r2": pivot + (h - l),
        "r3": h + 2 * (pivot - l),
        "s1": 2 * pivot - h,
        "s2": pivot - (h - l),
        "s3": l - 2 * (h - pivot),
        "referenceDate": prev["date"],
        "referenceType": "previous_session_high_low_close" if len(rows) >= 2 else "last_session_high_low_close",
        "note": "Classic pivot points computed from the previous session's high/low/close.",
    }


def _support_resistance(rows: list[dict], window: int = 20) -> dict:
    if len(rows) < 2:
        return {"support": None, "resistance": None, "method": "insufficient_data", "window": len(rows)}
    recent = rows[-window:]
    lows = [r["low"] for r in recent]
    highs = [r["high"] for r in recent]
    support = min(lows)
    resistance = max(highs)
    return {
        "support": round_or_none(support, 4),
        "resistance": round_or_none(resistance, 4),
        "range": round_or_none(resistance - support, 4),
        "method": f"min low / max high over last {len(recent)} sessions",
        "window": len(recent),
        "lastClose": rows[-1]["close"],
        "inPosition": "above_resistance" if rows[-1]["close"] > resistance else ("below_support" if rows[-1]["close"] < support else "within_range"),
    }


async def rows_for(symbol: str, *, time: str | None = "1Y", from_date: str | None = None, to_date: str | None = None) -> list[dict]:
    sym = validate_symbol(symbol)
    rows = await upstream.price_history(sym)
    clean = _clean(rows)
    if not clean:
        from ..errors import ApiError
        raise ApiError(400, "INVALID_SYMBOL", f"No price history for symbol '{sym}'")
    if from_date:
        clean = [r for r in clean if r["date"] >= from_date]
    if to_date:
        clean = [r for r in clean if r["date"] <= to_date]
    time_ = normalize_time_window(time, default=None)
    if time_ and time_ != "ALL":
        cutoff = window_cutoff(time_)
        clean = [r for r in clean if (not cutoff or r["date"] >= cutoff)]
    return clean


def _make_result(name: str, symbol: str, clean: list[dict], series: list[float | None], period: int | None = None, extra: dict | None = None) -> dict:
    latest = clean[-1] if clean else None
    out = {
        "symbol": symbol,
        "indicator": name,
        "asOf": latest["date"] if latest else None,
        "count": len(clean),
        "calculated": True,
        "official": False,
        "note": "Calculated from raw unadjusted price history; not official NEPSE data and not investment advice.",
        "rows": [{"date": r["date"], "value": round_or_none(v, 4)} for r, v in zip(clean, series) if v is not None],
        "latest": round_or_none(series[-1] if series else None, 4),
    }
    if period is not None:
        out["period"] = period
    if extra:
        out.update(extra)
    return out


async def sma(symbol: str, *, period: int = 20, time: str | None = "1Y", from_date: str | None = None, to_date: str | None = None) -> dict:
    clean = await rows_for(symbol, time=time, from_date=from_date, to_date=to_date)
    series = _sma([r["close"] for r in clean], period)
    closes = [r["close"] for r in clean]
    latest = series[-1] if series else None
    return _make_result("sma", symbol.upper(), clean, series, period, {
        "period": period,
        "latest": round_or_none(latest, 4),
        "aboveLatest": (closes[-1] > latest) if (closes and latest is not None and closes[-1] is not None) else None,
    })


async def ema(symbol: str, *, period: int = 20, time: str | None = "1Y", from_date: str | None = None, to_date: str | None = None) -> dict:
    clean = await rows_for(symbol, time=time, from_date=from_date, to_date=to_date)
    series = _ema([r["close"] for r in clean], period)
    return _make_result("ema", symbol.upper(), clean, series, period)


async def rsi(symbol: str, *, period: int = 14, time: str | None = "1Y", from_date: str | None = None, to_date: str | None = None) -> dict:
    clean = await rows_for(symbol, time=time, from_date=from_date, to_date=to_date)
    series = _rsi([r["close"] for r in clean], period)
    latest = series[-1] if series else None
    return _make_result("rsi", symbol.upper(), clean, series, period, {
        "state": ("overbought" if latest is not None and latest >= 70 else ("oversold" if latest is not None and latest <= 30 else ("neutral" if latest is not None else "insufficient_data"))),
    })


async def macd(symbol: str, *, fast: int = 12, slow: int = 26, signal: int = 9, time: str | None = "1Y", from_date: str | None = None, to_date: str | None = None) -> dict:
    clean = await rows_for(symbol, time=time, from_date=from_date, to_date=to_date)
    out = _macd([r["close"] for r in clean], fast, slow, signal)
    latest_line = out["macd"][-1] if out["macd"] else None
    latest_sig = out["signal"][-1] if out["signal"] else None
    latest_hist = out["histogram"][-1] if out["histogram"] else None
    return {
        "symbol": symbol.upper(),
        "indicator": "macd",
        "period": {"fast": fast, "slow": slow, "signal": signal},
        "asOf": clean[-1]["date"] if clean else None,
        "calculated": True,
        "official": False,
        "note": "Calculated from raw unadjusted price history; not official NEPSE data and not investment advice.",
        "latest": {
            "macd": round_or_none(latest_line, 4),
            "signal": round_or_none(latest_sig, 4),
            "histogram": round_or_none(latest_hist, 4),
            "state": ("bullish" if (latest_line is not None and latest_sig is not None and latest_line > latest_sig) else ("bearish" if (latest_line is not None and latest_sig is not None and latest_line < latest_sig) else "neutral")),
        },
        "rows": [{"date": r["date"], "macd": round_or_none(m, 4), "signal": round_or_none(s, 4), "histogram": round_or_none(h, 4)} for r, m, s, h in zip(clean, out["macd"], out["signal"], out["histogram"]) if m is not None],
    }


async def bollinger_bands(symbol: str, *, period: int = 20, std_mult: float = 2.0, time: str | None = "1Y", from_date: str | None = None, to_date: str | None = None) -> dict:
    clean = await rows_for(symbol, time=time, from_date=from_date, to_date=to_date)
    out = _bollinger([r["close"] for r in clean], period, std_mult)
    latest_close = clean[-1]["close"] if clean else None
    latest_mid = out["middle"][-1] if out["middle"] else None
    latest_upper = out["upper"][-1] if out["upper"] else None
    latest_lower = out["lower"][-1] if out["lower"] else None
    band_state = None
    if latest_close is not None and latest_upper is not None and latest_lower is not None:
        band_state = "above_upper" if latest_close > latest_upper else ("below_lower" if latest_close < latest_lower else "within_band")
    return {
        "symbol": symbol.upper(), "indicator": "bollinger-bands",
        "period": period, "stdMultiplier": std_mult,
        "asOf": clean[-1]["date"] if clean else None,
        "calculated": True, "official": False,
        "note": "Calculated from raw unadjusted price history; not official NEPSE data and not investment advice.",
        "latest": {
            "middle": round_or_none(latest_mid, 4),
            "upper": round_or_none(latest_upper, 4),
            "lower": round_or_none(latest_lower, 4),
            "close": round_or_none(latest_close, 4),
            "bandState": band_state,
        },
        "rows": [{"date": r["date"], "middle": round_or_none(m, 4), "upper": round_or_none(u, 4), "lower": round_or_none(l, 4)} for r, m, u, l in zip(clean, out["middle"], out["upper"], out["lower"]) if m is not None],
    }


async def atr(symbol: str, *, period: int = 14, time: str | None = "1Y", from_date: str | None = None, to_date: str | None = None) -> dict:
    clean = await rows_for(symbol, time=time, from_date=from_date, to_date=to_date)
    series = _atr(clean, period)
    latest = series[-1] if series else None
    return _make_result("atr", symbol.upper(), clean, series, period, {
        "latest": round_or_none(latest, 4),
        "atrPercent": round_or_none(safe_div(latest, clean[-1]["close"]) * 100.0 if clean and latest is not None and clean[-1]["close"] else None, 3),
    })


async def stochastic(symbol: str, *, k_period: int = 14, d_period: int = 3, time: str | None = "1Y", from_date: str | None = None, to_date: str | None = None) -> dict:
    clean = await rows_for(symbol, time=time, from_date=from_date, to_date=to_date)
    out = _stochastic(clean, k_period, d_period)
    latest_k = out["k"][-1] if out["k"] else None
    latest_d = out["d"][-1] if out["d"] else None
    return {
        "symbol": symbol.upper(), "indicator": "stochastic",
        "kPeriod": k_period, "dPeriod": d_period,
        "asOf": clean[-1]["date"] if clean else None,
        "calculated": True, "official": False,
        "note": "Calculated from raw unadjusted price history; not official NEPSE data and not investment advice.",
        "latest": {
            "k": round_or_none(latest_k, 4),
            "d": round_or_none(latest_d, 4),
            "state": ("overbought" if latest_k is not None and latest_k >= 80 else ("oversold" if latest_k is not None and latest_k <= 20 else "neutral")),
        },
        "rows": [{"date": r["date"], "k": round_or_none(k, 4), "d": round_or_none(d, 4)} for r, k, d in zip(clean, out["k"], out["d"]) if k is not None],
    }


async def adx(symbol: str, *, period: int = 14, time: str | None = "1Y", from_date: str | None = None, to_date: str | None = None) -> dict:
    clean = await rows_for(symbol, time=time, from_date=from_date, to_date=to_date)
    out = _adx(clean, period)
    latest_adx = out["adx"][-1] if out["adx"] else None
    latest_plus = out["plusDI"][-1] if out["plusDI"] else None
    latest_minus = out["minusDI"][-1] if out["minusDI"] else None
    return {
        "symbol": symbol.upper(), "indicator": "adx",
        "period": period,
        "asOf": clean[-1]["date"] if clean else None,
        "calculated": True, "official": False,
        "note": "Calculated from raw unadjusted price history; not official NEPSE data and not investment advice.",
        "latest": {
            "adx": round_or_none(latest_adx, 4),
            "plusDI": round_or_none(latest_plus, 4),
            "minusDI": round_or_none(latest_minus, 4),
            "trend": ("strong_trend" if latest_adx is not None and latest_adx >= 25 else ("weak_trend" if latest_adx is not None else "insufficient_data")),
            "direction": ("up" if (latest_plus is not None and latest_minus is not None and latest_plus > latest_minus) else ("down" if (latest_plus is not None and latest_minus is not None) else "neutral")),
        },
        "rows": [{"date": r["date"], "adx": round_or_none(a, 4), "plusDI": round_or_none(p, 4), "minusDI": round_or_none(m, 4)} for r, a, p, m in zip(clean, out["adx"], out["plusDI"], out["minusDI"]) if a is not None],
    }


async def obv(symbol: str, *, time: str | None = "1Y", from_date: str | None = None, to_date: str | None = None) -> dict:
    clean = await rows_for(symbol, time=time, from_date=from_date, to_date=to_date)
    series = _obv(clean)
    return _make_result("obv", symbol.upper(), clean, series)


async def vwap(symbol: str, *, window: int = 20, time: str | None = "1Y", from_date: str | None = None, to_date: str | None = None) -> dict:
    clean = await rows_for(symbol, time=time, from_date=from_date, to_date=to_date)
    series = _vwap(clean, window)
    return _make_result("vwap", symbol.upper(), clean, series, window)


async def pivot_points(symbol: str, *, time: str | None = "1Y", from_date: str | None = None, to_date: str | None = None) -> dict:
    clean = await rows_for(symbol, time=time, from_date=from_date, to_date=to_date)
    return {
        "symbol": symbol.upper(), "indicator": "pivot-points",
        "asOf": clean[-1]["date"] if clean else None,
        "calculated": True, "official": False,
        "note": "Calculated from raw unadjusted price history; not official NEPSE data and not investment advice.",
        "pivot": _pivot_points(clean),
    }


async def support_resistance(symbol: str, *, window: int = 20, time: str | None = "1Y", from_date: str | None = None, to_date: str | None = None) -> dict:
    clean = await rows_for(symbol, time=time, from_date=from_date, to_date=to_date)
    out = _support_resistance(clean, window)
    return {
        "symbol": symbol.upper(), "indicator": "support-resistance",
        "window": window,
        "asOf": clean[-1]["date"] if clean else None,
        "calculated": True, "official": False,
        "note": "Calculated from raw unadjusted price history; not official NEPSE data and not investment advice.",
        **out,
    }
