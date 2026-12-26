"""Local technical-indicator engine computed from cached price history.

Pure Python (no numpy/pandas dependency) so the extra analytics are fast,
lightweight and available offline from the server's cached history.
"""
from __future__ import annotations

import math
from typing import Any

from .charts import normalize_time_window, window_cutoff


def _num(v: Any) -> float | None:
    try:
        x = float(v)
    except Exception:
        return None
    return x if math.isfinite(x) else None


def _round(v: float | None, nd: int = 6) -> float | None:
    if v is None or not math.isfinite(v):
        return None
    return round(v, nd)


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
    """EMA seeded with the SMA of the first ``period`` values."""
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
    """EMA over a series that may start with None values."""
    n = len(values)
    out: list[float | None] = [None] * n
    valid = [(i, v) for i, v in enumerate(values) if v is not None]
    if period <= 0 or len(valid) < period:
        return out
    k = 2.0 / (period + 1)
    seed_idx = valid[period - 1][0]
    prev = sum(float(valid[j][1]) for j in range(period)) / period
    out[seed_idx] = prev
    for j in range(period, len(valid)):
        i, v = valid[j]
        prev = float(v) * k + prev * (1 - k)
        out[i] = prev
    return out


def _rolling_std(values: list[float], period: int) -> list[float | None]:
    n = len(values)
    out: list[float | None] = [None] * n
    if period <= 0 or n < period:
        return out
    s = 0.0
    sq = 0.0
    for i, v in enumerate(values):
        s += v
        sq += v * v
        if i >= period:
            old = values[i - period]
            s -= old
            sq -= old * old
        if i >= period - 1:
            mean = s / period
            var = max(0.0, sq / period - mean * mean)
            out[i] = math.sqrt(var)
    return out


def _rsi(values: list[float], period: int = 14) -> list[float | None]:
    n = len(values)
    out: list[float | None] = [None] * n
    if n <= period:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        diff = values[i] - values[i - 1]
        if diff >= 0:
            gains += diff
        else:
            losses -= diff
    avg_gain = gains / period
    avg_loss = losses / period

    def calc(g: float, l: float) -> float:
        if l == 0:
            return 100.0 if g > 0 else 50.0
        if g == 0:
            return 0.0
        rs = g / l
        return 100.0 - (100.0 / (1.0 + rs))

    out[period] = calc(avg_gain, avg_loss)
    for i in range(period + 1, n):
        diff = values[i] - values[i - 1]
        gain = max(diff, 0.0)
        loss = max(-diff, 0.0)
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        out[i] = calc(avg_gain, avg_loss)
    return out


def _clean_rows(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        date = str(r.get("date") or "")[:10]
        close = _num(r.get("close"))
        if not date or close is None:
            continue
        out.append(
            {
                "date": date,
                "open": _num(r.get("open")),
                "high": _num(r.get("high")),
                "low": _num(r.get("low")),
                "close": close,
                "volume": _num(r.get("volume")),
                "transactions": _num(r.get("transactions")),
                "turnover": _num(r.get("turnover")),
                "change": _num(r.get("change")),
                "changePercent": _num(r.get("changePercent")),
            }
        )
    out.sort(key=lambda r: r["date"])
    return out


def compute_indicators(rows: list[dict], *, time: str | None = "1Y") -> dict:
    time_ = normalize_time_window(time, default="1Y")
    clean = _clean_rows(rows)
    if not clean:
        return {"time": time_, "asOf": None, "count": 0, "sourceCount": 0, "rows": [], "latest": None, "signals": {}}

    closes = [r["close"] for r in clean]
    highs = [r["high"] if r["high"] is not None else r["close"] for r in clean]
    lows = [r["low"] if r["low"] is not None else r["close"] for r in clean]
    volumes = [r["volume"] if r["volume"] is not None else 0.0 for r in clean]

    sma20 = _sma(closes, 20)
    sma50 = _sma(closes, 50)
    sma200 = _sma(closes, 200)
    ema12 = _ema(closes, 12)
    ema26 = _ema(closes, 26)
    macd: list[float | None] = [
        (a - b) if a is not None and b is not None else None for a, b in zip(ema12, ema26)
    ]
    macd_signal = _ema_optional(macd, 9)
    macd_hist: list[float | None] = [
        (m - s) if m is not None and s is not None else None for m, s in zip(macd, macd_signal)
    ]
    rsi14 = _rsi(closes, 14)
    bb_period = 20
    bb_mid = sma20
    bb_std = _rolling_std(closes, bb_period)
    bb_upper = [
        (m + 2 * sd) if m is not None and sd is not None else None for m, sd in zip(bb_mid, bb_std)
    ]
    bb_lower = [
        (m - 2 * sd) if m is not None and sd is not None else None for m, sd in zip(bb_mid, bb_std)
    ]
    tr: list[float] = []
    for i, (h, l, c) in enumerate(zip(highs, lows, closes)):
        if i == 0:
            tr.append(max(0.0, h - l))
        else:
            pc = closes[i - 1]
            tr.append(max(h - l, abs(h - pc), abs(l - pc)))
    atr14 = _sma(tr, 14)
    volume_sma20 = _sma(volumes, 20)

    computed: list[dict] = []
    for i, r in enumerate(clean):
        prev_close = closes[i - 1] if i > 0 else None
        ret = ((closes[i] / prev_close - 1.0) * 100.0) if prev_close not in (None, 0) else None
        computed.append(
            {
                "date": r["date"],
                "open": _round(r["open"], 4),
                "high": _round(r["high"], 4),
                "low": _round(r["low"], 4),
                "close": _round(r["close"], 4),
                "volume": _round(r["volume"], 2),
                "transactions": _round(r["transactions"], 2),
                "turnover": _round(r["turnover"], 4),
                "change": _round(r["change"], 4),
                "changePercent": _round(r["changePercent"], 4),
                "returnPct": _round(ret, 4),
                "sma20": _round(sma20[i], 4),
                "sma50": _round(sma50[i], 4),
                "sma200": _round(sma200[i], 4),
                "ema12": _round(ema12[i], 4),
                "ema26": _round(ema26[i], 4),
                "macd": _round(macd[i], 4),
                "macdSignal": _round(macd_signal[i], 4),
                "macdHistogram": _round(macd_hist[i], 4),
                "rsi14": _round(rsi14[i], 3),
                "bollingerUpper": _round(bb_upper[i], 4),
                "bollingerMiddle": _round(bb_mid[i], 4),
                "bollingerLower": _round(bb_lower[i], 4),
                "atr14": _round(atr14[i], 4),
                "volumeSma20": _round(volume_sma20[i], 2),
            }
        )

    cutoff = window_cutoff(time_)
    if cutoff is None:
        rows_out = computed
    else:
        rows_out = [r for r in computed if r["date"] >= cutoff]
    if not rows_out:
        rows_out = computed

    latest = rows_out[-1]
    first_close = rows_out[0]["close"]
    period_return = None
    if first_close not in (None, 0) and latest.get("close") is not None:
        period_return = (latest["close"] / first_close - 1.0) * 100.0

    close = latest.get("close")
    s20, s50, s200 = latest.get("sma20"), latest.get("sma50"), latest.get("sma200")
    if close is not None and s50 is not None and s200 is not None:
        trend = "bullish" if close > s50 > s200 else ("bearish" if close < s50 < s200 else "mixed")
    elif close is not None and s50 is not None:
        trend = "bullish" if close > s50 else "bearish"
    else:
        trend = "insufficient_data"

    rsi = latest.get("rsi14")
    if rsi is None:
        rsi_state = "insufficient_data"
    elif rsi >= 70:
        rsi_state = "overbought"
    elif rsi <= 30:
        rsi_state = "oversold"
    else:
        rsi_state = "neutral"

    macd_v, sig_v = latest.get("macd"), latest.get("macdSignal")
    if macd_v is None or sig_v is None:
        macd_state = "insufficient_data"
    elif macd_v > sig_v:
        macd_state = "bullish"
    elif macd_v < sig_v:
        macd_state = "bearish"
    else:
        macd_state = "neutral"

    signals = {
        "trend": trend,
        "rsi": rsi_state,
        "macd": macd_state,
        "aboveSma20": (close > s20) if close is not None and s20 is not None else None,
        "aboveSma50": (close > s50) if close is not None and s50 is not None else None,
        "aboveSma200": (close > s200) if close is not None and s200 is not None else None,
    }
    latest_summary = dict(latest)
    latest_summary["periodReturnPct"] = _round(period_return, 4)
    return {
        "time": time_,
        "asOf": latest["date"],
        "count": len(rows_out),
        "sourceCount": len(computed),
        "latest": latest_summary,
        "signals": signals,
        "rows": rows_out,
    }


def compute_symbol_indicators(symbol: str, rows: list[dict], *, time: str | None = "1Y") -> dict:
    result = compute_indicators(rows, time=time)
    return {"symbol": symbol, **result}
