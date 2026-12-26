#!/usr/bin/env python3
"""Live smoke test against a running local server.

Usage:
    .venv/bin/python scripts/smoke.py [base_url]

Hits every documented endpoint, checks the ShareHub envelope and prints latencies.
Requires network access to the upstream ShareHub public endpoints.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
PREFIX = "/data/api/v1/nepse-data"


def call(path: str, expect: int = 200, timeout: int = 900, *, method: str = "GET", json_body=None):
    url = (
        BASE + path
        if path.startswith(("/health", "/data/", "/catalog", "/raw", "/explorer", "/keys", "/batch", "/bundle", "/analytics", "/setup", "/v2", "/auth", "/account"))
        else BASE + PREFIX + path
    )
    t = time.time()
    data = None
    headers = {}
    if json_body is not None:
        data = json.dumps(json_body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status = r.status
            raw = r.read()
    except urllib.error.HTTPError as e:
        status = e.code
        raw = e.read()
    dt = time.time() - t
    try:
        body = json.loads(raw)
    except Exception:
        body = {"_raw": raw[:200].decode(errors="ignore")}
    ok = status == expect
    note = ""
    if path == "/health":
        ok = ok and isinstance(body, dict) and body.get("status") == "ok"
        note = f"status={body.get('status')}" if isinstance(body, dict) else ""
    elif path.startswith("/explorer"):
        ok = ok and b"Request builder" in raw and b"Field" in raw
        note = f"html[{len(raw)} bytes]"
    elif isinstance(body, dict):
        if status == 200:
            ok = ok and body.get("success") is True and "mask" in body
            d = body.get("data")
            if isinstance(d, list):
                note = f"list[{len(d)}]"
            elif isinstance(d, dict):
                ks = list(d.keys())[:8]
                note = f"dict keys={ks}"
        else:
            ok = ok and body.get("success") is False
            note = f"code={body.get('code')} msg={str(body.get('message'))[:60]}"
    print(f"{'OK ' if ok else 'FAIL'} {status:>3} {dt:7.2f}s {path[:80]:80s} {note}")
    return ok, body, dt


def main():
    results = []
    # health / explorer / catalog
    results.append(call("/health")[0])
    results.append(call("/explorer")[0])
    results.append(call("/catalog")[0])
    results.append(call("/setup")[0])
    results.append(call("/raw")[0])
    # P1
    results.append(call("/market")[0])
    results.append(call("/stock-prices")[0])
    results.append(call("/stock-prices?symbol=NABIL")[0])
    results.append(call("/sectors")[0])
    results.append(call("/companies")[0])
    # P2
    results.append(call("/index-charts/NEPSE?time=1Y")[0])
    results.append(call("/index-charts/BANKING?time=1M")[0])
    results.append(call("/movers?duration=1w&type=gainers")[0])
    results.append(call("/movers?duration=1m&type=losers")[0])
    results.append(call("/stocks?sector=Commercial%20Banks&sortBy=turnover&order=desc&top=5")[0])
    results.append(call("/high-low")[0])
    results.append(call("/high-low/NABIL")[0])
    results.append(call("/companies/NABIL")[0])
    results.append(call("/financial-ratios")[0])
    results.append(call("/financial-ratios/NABIL")[0])
    results.append(call("/price-history/NABIL?time=6M")[0])
    results.append(call("/announcements?Size=5&Type=Announcement")[0])
    results.append(call("/dividends?Size=5&FiscalYear=2082")[0])
    results.append(call("/holidays?year=2026")[0])
    results.append(call("/public-offerings?Size=5&Type=Ipo")[0])
    results.append(call("/heatmap")[0])
    results.append(call("/index-contribution")[0])
    results.append(call("/index-contribution?indexId=2")[0])
    results.append(call("/price-volume")[0])
    # P3
    ok, body, _ = call("/floorsheet?size=5")
    results.append(ok)
    if isinstance(body, dict) and body.get("data", {}).get("lastId"):
        cursor = body["data"]["lastId"]
        results.append(call(f"/floorsheet?size=10&lastId={cursor}")[0])
    results.append(call("/brokers")[0])
    ok, body, _ = call("/broker-analysis?period=1D")
    results.append(ok)
    results.append(call("/broker-analysis/49?period=1D")[0])
    results.append(call("/stock-broker-analysis?symbol=NABIL&period=1D")[0])
    results.append(call("/broker-favourites?period=1D&rankBy=amount&broker=49")[0])
    results.append(call("/active-brokers?period=1D&rankBy=turnover&top=5")[0])
    # custom period (first cold call may take a while for 30D / 1Y)
    for p in ("7D", "15D", "30D"):
        results.append(call(f"/broker-analysis?period={p}")[0])
    # raw full-field pass-through datasets
    results.append(call("/raw/market-status")[0])
    results.append(call("/raw/stock-news?limit=2")[0])
    results.append(call("/raw/broker-ratings?Page=1&Size=2")[0])
    results.append(call("/raw/top-gainers-losers?duration=1W&type=GAINERS")[0])
    results.append(call("/raw/dividends?Page=1&Size=2")[0])
    results.append(call("/raw/company-profile/NABIL")[0])
    results.append(call("/raw/fundamental-values/NABIL")[0])
    results.append(call("/raw/floorsheet?Page=1&Size=2")[0])
    results.append(call("/raw/fundamental-selected-quarters-by-id/NABIL?quarters=7188&quarters=6079")[0])
    results.append(call(
        "/raw/fundamental-selected-quarters",
        method="POST",
        json_body={"quarterFiscalYears": [{"symbol": "NABIL", "quarter": "q1", "fiscalYear": "083/084"}]},
    )[0])
    # flexible keys, batch, bundles, extra analytics
    ok, kb, _ = call("/keys/quick", method="POST", json_body={"name": "smoke", "scopes": ["*"]})
    results.append(ok)
    if ok:
        key = kb["data"]["key"]
        kid = kb["data"]["id"]
        results.append(call(f"/keys/me?api_key={key}")[0])
        results.append(call(f"/raw/market-status?api_key={key}")[0])
        results.append(call(f"/keys/{kid}", method="DELETE")[0])
    # typed key quick issue (V1-compatible scope), then revoke
    ok, tb, _ = call("/keys/quick", method="POST", json_body={"type": "v1", "name": "smoke-v1"})
    results.append(ok)
    if ok:
        results.append(call(f"/keys/me?api_key={tb['data']['key']}")[0])
        results.append(call(f"/keys/{tb['data']['id']}", method="DELETE")[0])
    results.append(call("/batch", method="POST", json_body={"requests": [
        {"dataset": "market-status"},
        {"dataset": "stock-news", "params": {"companySymbol": "NABIL", "limit": 2}},
        {"dataset": "not-a-dataset"},
    ]})[0])
    results.append(call("/bundle/market")[0])
    results.append(call("/bundle/stock/NABIL")[0])
    results.append(call("/bundle/everything?ids=market-status,stock-news")[0])
    results.append(call("/analytics/indicators/NABIL?time=1M")[0])
    # V2 root API (served at /, /v2 and /data/api/v2/nepse-data)
    results.append(call("/keys/types")[0])
    results.append(call("/v2/system/version")[0])
    results.append(call("/v2/system/health")[0])
    results.append(call("/v2/reference/status-codes")[0])
    results.append(call("/v2/market/status")[0])
    results.append(call("/v2/market/summary")[0])
    results.append(call("/v2/indices")[0])
    results.append(call("/v2/indices/NEPSE/history?time=1M")[0])
    results.append(call("/v2/stocks?sector=Commercial%20Banks&top=5")[0])
    results.append(call("/v2/stocks/screener?ltp_min=100&size=5")[0])
    results.append(call("/v2/stocks/NABIL/quote")[0])
    results.append(call("/v2/stocks/NABIL/history?time=1M")[0])
    results.append(call("/v2/stocks/NABIL/brokers?period=1D&top=5")[0])
    results.append(call("/v2/stocks/quotes?symbols=NABIL,EBL")[0])
    results.append(call("/v2/floorsheet?size=5")[0])
    results.append(call("/v2/brokers?top=5")[0])
    results.append(call("/v2/brokers/49?period=1D")[0])
    results.append(call("/v2/companies/NABIL")[0])
    results.append(call("/v2/dividends?size=5")[0])
    results.append(call("/v2/ipo?size=5")[0])
    results.append(call("/v2/mutual-funds?size=5")[0])
    results.append(call("/v2/news?size=5")[0])
    results.append(call("/v2/indicators/NABIL/rsi?time=1M")[0])
    results.append(call("/v2/reference/trading-calendar")[0])
    results.append(call("/v2/system/coverage")[0])
    results.append(call("/v2/floorsheet/abc", expect=400)[0])
    # error contracts
    results.append(call("/index-charts/NEPSE?time=9Y", expect=400)[0])
    results.append(call("/high-low/UNKNOWN_SYMBOL", expect=400)[0])
    results.append(call("/stocks?sortBy=bogus", expect=400)[0])
    results.append(call("/floorsheet?size=5000", expect=400)[0])
    results.append(call("/raw/not-a-dataset", expect=404)[0])
    results.append(call("/raw/dividends?Page=0", expect=400)[0])
    results.append(call("/my-ip")[0])

    passed = sum(1 for r in results if r)
    print(f"\n{passed}/{len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
