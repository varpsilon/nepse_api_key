"""V2 root API coverage and regression tests."""
from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app.cache import get_cache
from app.config import get_settings
from app.errors import ApiError
from app.main import create_app
from app.services import data as upstream
from app.services import securities as sec
from app.services import history_analytics as hist
from app.services import companies as companies_svc
from app.services import floorsheet_ext
from app.services import offerings
from app.services import brokers as brokers_svc
from app.services import brokers_ext
from app.services.api_keys import reset_key_store


def _norm(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path)


EXPECTED_V2 = """
GET /market/status
GET /market/summary
GET /market/overview
GET /market/statistics
GET /market/indices
GET /market/marcap
GET /market/marcap/history
GET /market/breadth
GET /market/sector-performance
GET /market/heatmap
GET /market/price-volume
GET /market/calendar
GET /market/gainers
GET /market/losers
GET /market/top-turnover
GET /market/top-volume
GET /market/top-transactions
GET /market/top-traded
GET /market/most-active
GET /market/52-week-highs
GET /market/52-week-lows
GET /market/all-time-highs
GET /market/all-time-lows
GET /indices
GET /indices/nepse
GET /indices/sensitive
GET /indices/float
GET /indices/sensitive-float
GET /indices/sectors
GET /indices/contributions
GET /indices/{index}
GET /indices/{index}/history
GET /indices/{index}/chart
GET /indices/{index}/constituents
GET /indices/{index}/performance
GET /stocks
GET /stocks/screener
GET /stocks/most-undervalued
GET /stocks/most-overvalued
GET /stocks/{symbol}
GET /stocks/{symbol}/quote
GET /stocks/{symbol}/ohlc
GET /stocks/{symbol}/history
GET /stocks/{symbol}/chart
GET /stocks/{symbol}/intraday
GET /stocks/{symbol}/52-week
GET /stocks/{symbol}/all-time-high-low
GET /stocks/{symbol}/market-depth
GET /stocks/{symbol}/trades
GET /stocks/{symbol}/statistics
GET /stocks/{symbol}/price-volume
GET /stocks/{symbol}/performance
GET /stocks/{symbol}/brokers
GET /floorsheet
GET /floorsheet/statistics
GET /floorsheet/large-trades
GET /floorsheet/bulk
GET /floorsheet/stock/{symbol}
GET /floorsheet/broker/{broker_id}
GET /floorsheet/date/{date}
GET /floorsheet/{contract_id}
GET /brokers
GET /brokers/most-active
GET /brokers/rankings
GET /brokers/{id}
GET /brokers/{id}/branches
GET /brokers/{id}/activity
GET /brokers/{id}/buying
GET /brokers/{id}/selling
GET /brokers/{id}/net-position
GET /brokers/{id}/stocks
GET /brokers/{id}/history
GET /brokers/{id}/favourites
GET /companies
GET /companies/{symbol}
GET /companies/{symbol}/details
GET /companies/{symbol}/sector
GET /companies/{symbol}/capital
GET /companies/{symbol}/ownership
GET /companies/{symbol}/management
GET /companies/{symbol}/financials
GET /companies/{symbol}/announcements
GET /companies/{symbol}/actions
GET /companies/{symbol}/securities
GET /fundamentals
GET /fundamentals/{symbol}
GET /financials/{symbol}
GET /financials/{symbol}/quarterly
GET /financials/{symbol}/annual
GET /financials/{symbol}/balance-sheet
GET /financials/{symbol}/income-statement
GET /financials/{symbol}/cash-flow
GET /financials/{symbol}/ratios
GET /financials/{symbol}/history
GET /dividends
GET /dividends/upcoming
GET /dividends/history
GET /dividends/{symbol}
GET /corporate-actions
GET /corporate-actions/bonus
GET /corporate-actions/cash
GET /corporate-actions/rights
GET /corporate-actions/book-closures
GET /corporate-actions/mergers
GET /corporate-actions/splits
GET /corporate-actions/{symbol}
GET /ipo
GET /ipo/upcoming
GET /ipo/open
GET /ipo/closed
GET /ipo/results
GET /ipo/{id}
GET /fpo
GET /right-shares
GET /auctions
GET /debentures
GET /mutual-funds/issues
GET /public-offerings
GET /mutual-funds
GET /mutual-funds/closed-ended
GET /mutual-funds/open-ended
GET /mutual-funds/compare
GET /mutual-funds/{symbol}
GET /mutual-funds/{symbol}/nav
GET /mutual-funds/{symbol}/nav/history
GET /mutual-funds/{symbol}/holdings
GET /mutual-funds/{symbol}/dividends
GET /mutual-funds/{symbol}/performance
GET /announcements
GET /announcements/nepse
GET /announcements/sebon
GET /announcements/agm
GET /announcements/board-meetings
GET /announcements/financial-results
GET /announcements/dividends
GET /announcements/book-closures
GET /announcements/mergers
GET /announcements/company/{symbol}
GET /announcements/{id}
GET /news
GET /news/alerts
GET /news/{id}
GET /exchange/notices
GET /exchange/circulars
GET /market-depth/{symbol}
GET /market-depth/{symbol}/buy
GET /market-depth/{symbol}/sell
GET /market-depth/{symbol}/imbalance
GET /market-depth/{symbol}/summary
GET /history/market
GET /history/stocks/{symbol}
GET /history/indices/{index}
GET /history/sector/{sector}
GET /history/turnover
GET /history/volume
GET /history/transactions
GET /history/floorsheet
GET /analytics/returns/{symbol}
GET /analytics/volatility/{symbol}
GET /analytics/correlation
GET /analytics/drawdown/{symbol}
GET /analytics/relative-strength/{symbol}
GET /analytics/sector-rotation
GET /analytics/market-breadth
GET /indicators/{symbol}/sma
GET /indicators/{symbol}/ema
GET /indicators/{symbol}/rsi
GET /indicators/{symbol}/macd
GET /indicators/{symbol}/bollinger-bands
GET /indicators/{symbol}/atr
GET /indicators/{symbol}/stochastic
GET /indicators/{symbol}/adx
GET /indicators/{symbol}/obv
GET /indicators/{symbol}/vwap
GET /indicators/{symbol}/pivot-points
GET /indicators/{symbol}/support-resistance
GET /reference/sectors
GET /reference/securities
GET /reference/companies
GET /reference/brokers
GET /reference/instruments
GET /reference/holidays
GET /reference/trading-calendar
GET /reference/status-codes
GET /reference/exchange-info
GET /reference/data-sources
GET /system/health
GET /system/status
GET /system/data-freshness
GET /system/version
GET /system/coverage
POST /auth/register
POST /auth/login
POST /keys
GET /keys
DELETE /keys/{id}
GET /account/usage
GET /account/limits
GET /account/subscription
GET /account/invoices
GET /docs
GET /openapi.json
"""

EXPECTED_WS = [
    "/ws/market",
    "/ws/indices",
    "/ws/stocks/{symbol}",
    "/ws/stocks",
    "/ws/floorsheet",
    "/ws/market-depth/{symbol}",
    "/ws/announcements",
]


def test_v2_route_coverage():
    app = create_app()
    spec = app.openapi()
    actual = set()
    for path, methods in spec["paths"].items():
        for method in methods:
            if method.lower() in ("get", "post", "put", "patch", "delete"):
                actual.add((method.upper(), _norm(path)))
    # FastAPI serves docs/openapi outside the OpenAPI paths map.
    actual |= {("GET", "/docs"), ("GET", "/openapi.json")}
    for line in EXPECTED_V2.strip().splitlines():
        method, path = line.split(" ", 1)
        assert (method, _norm(path)) in actual, line

    from app.routers.v2 import router as v2_router

    ws = {_norm(r.path) for r in v2_router.routes if r.__class__.__name__ == "APIWebSocketRoute"}
    assert {_norm(p) for p in EXPECTED_WS} <= ws


@pytest.fixture
def v2_client(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "cache_dir", str(tmp_path))
    monkeypatch.setattr(settings, "key_file", "")
    monkeypatch.setattr(settings, "raw_disk_cache", False)
    monkeypatch.setattr(settings, "require_key", False)
    monkeypatch.setattr(settings, "warm_days", 0)
    reset_key_store()
    get_cache().clear()
    app = create_app()
    with TestClient(app) as client:
        yield client
    get_cache().clear()
    reset_key_store()


def test_v2_system_and_reference_endpoints(v2_client):
    for path in ("/system/version", "/system/status", "/reference/status-codes", "/reference/data-sources"):
        r = v2_client.get(path)
        assert r.status_code == 200, path
        assert r.json()["success"] is True


def test_v2_auth_and_account_flow(v2_client):
    r = v2_client.post("/auth/register", json={"email": "dev@example.com", "password": "password123", "name": "Dev"})
    assert r.status_code == 200
    assert r.json()["data"]["email"] == "dev@example.com"
    r = v2_client.post("/auth/login", json={"email": "dev@example.com", "password": "password123"})
    assert r.status_code == 200
    token = r.json()["data"]["sessionToken"]
    for path in ("/account/usage", "/account/limits", "/account/subscription", "/account/invoices"):
        r = v2_client.get(path, headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200, path
        assert r.json()["success"] is True


def test_auth_endpoints_stay_public_when_key_required(monkeypatch, tmp_path, v2_client):
    settings = get_settings()
    monkeypatch.setattr(settings, "require_key", True)
    r = v2_client.post("/auth/register", json={"email": "public@example.com", "password": "password123"})
    assert r.status_code == 200


def test_v2_stock_snapshot_uses_sync_today_map(monkeypatch):
    async def fake_screener():
        return [{"symbol": "TEST", "nepseSecurityId": 7, "name": "Test Corp", "sector": "Commercial Banks", "sectorId": 1, "activeStatus": "A", "instrumentType": "Equity", "ltp": 100.0, "previousClose": 99.0}]

    async def fake_today():
        return [{"symbol": "TEST", "closePrice": 100.0, "lastUpdatedPrice": 100.0, "totalTradedQuantity": 10, "totalTradedValue": 1000.0, "totalTrades": 2}]

    async def fake_profile(symbol):
        return {"generalInfo": {"name": "Test Corp", "marketCap": 10000}, "securityData": {"slug": "test"}, "todaysPriceData": {"time": "2026-12-23T14:59:59"}}

    monkeypatch.setattr(upstream, "mini_screener", fake_screener)
    monkeypatch.setattr(upstream, "today_prices", fake_today)
    monkeypatch.setattr(upstream, "company_profile", fake_profile)
    get_cache().clear()
    data = __import__("asyncio").run(sec.stock_snapshot("TEST"))
    assert data["symbol"] == "TEST"
    assert data["ltp"] == 100.0
    assert data["securityId"] == 7


def test_v2_history_analytics_fixed_await(monkeypatch):
    async def fake_history(symbol):
        return [
            {"date": "2026-12-20", "close": 100.0, "open": 100.0, "high": 101.0, "low": 99.0, "volume": 10, "turnover": 1000.0, "transactions": 1},
            {"date": "2026-12-21", "close": 102.0, "open": 100.0, "high": 103.0, "low": 100.0, "volume": 10, "turnover": 1020.0, "transactions": 1},
            {"date": "2026-12-22", "close": 99.0, "open": 102.0, "high": 102.0, "low": 98.0, "volume": 10, "turnover": 990.0, "transactions": 1},
        ]

    async def fake_index(index_id):
        return [{"date": "2026-12-20", "close": 2000.0}, {"date": "2026-12-21", "close": 2020.0}, {"date": "2026-12-22", "close": 2010.0}]

    monkeypatch.setattr(upstream, "price_history", fake_history)
    monkeypatch.setattr(upstream, "index_history", fake_index)
    import asyncio

    vol = asyncio.run(hist.volatility_analysis("TEST"))
    assert vol["observations"] == 2
    dd = asyncio.run(hist.drawdown_analysis("TEST"))
    assert dd["maxDrawdownPercent"] is not None
    rs = asyncio.run(hist.relative_strength_analysis("TEST"))
    assert rs["symbol"] == "TEST"


def test_v2_company_ownership_handles_missing_parts(monkeypatch):
    async def fake_detail(symbol):
        return {"symbol": "TEST", "name": "Test", "listedShares": 1000, "publicShares": None, "promoterShares": None}

    monkeypatch.setattr(companies_svc, "company_detail", fake_detail)
    import asyncio
    out = asyncio.run(companies_svc.company_ownership("TEST"))
    assert out["publicSharePercent"] is None
    assert out["promoterSharePercent"] is None


def test_v2_corporate_actions_imports_offerings(monkeypatch):
    async def fake_offerings():
        return []

    monkeypatch.setattr(offerings, "all_offerings", fake_offerings)
    from app.services import corporate_actions
    import asyncio
    rows = asyncio.run(corporate_actions._all_offerings_for_symbols())
    assert rows == []


def test_v2_stock_trades_uses_floorsheet_ext(monkeypatch):
    async def fake_by_symbol(symbol, *, date=None, page=1, size=100):
        return {"symbol": symbol, "rows": [{"contractId": 1}], "count": 1}

    monkeypatch.setattr(floorsheet_ext, "floorsheet_by_symbol", fake_by_symbol)
    import asyncio
    out = asyncio.run(sec.stock_trades("TEST"))
    assert out["symbol"] == "TEST"
    assert out["count"] == 1


def test_stock_detail_includes_profile_extras_and_fundamentals(v2_client, monkeypatch):
    from app.services import fundamentals as fundamentals_svc

    async def fake_snapshot(symbol):
        return {
            "symbol": symbol,
            "name": "Test Corp",
            "ltp": 120.0,
            "fiftyTwoWeekHigh": 150.0,
            "fiftyTwoWeekLow": 100.0,
            "rangePositionPercent": 40.0,
            "performanceValue": {"score": 1},
            "faqs": [{"question": "q", "answer": "a"}],
        }

    async def fake_fundamentals(symbol, **kwargs):
        return {
            "asOf": "Q1, 083/084",
            "periodCount": 4,
            "latestPeriod": {"label": "Q1, 083/084", "values": {"eps": 12.3}},
            "metrics": {"metrics": {"eps": 12.3, "roe": 11.0}},
            "availability": {},
        }

    monkeypatch.setattr(sec, "stock_snapshot", fake_snapshot)
    monkeypatch.setattr(fundamentals_svc, "company_fundamentals", fake_fundamentals)
    r = v2_client.get("/stocks/TEST")
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["performanceValue"] == {"score": 1}
    assert d["faqs"]
    assert d["fundamentals"]["asOf"] == "Q1, 083/084"
    assert d["fundamentals"]["metrics"]["metrics"]["roe"] == 11.0

    async def broken_fundamentals(symbol, **kwargs):
        raise RuntimeError("upstream down")

    monkeypatch.setattr(fundamentals_svc, "company_fundamentals", broken_fundamentals)
    r = v2_client.get("/stocks/TEST")
    assert r.status_code == 200
    assert r.json()["data"]["fundamentals"]["available"] is False


def test_v2_batch_quotes_and_csv_exports(v2_client, monkeypatch):
    async def fake_quote(symbol):
        if symbol == "BAD":
            raise ApiError(400, "INVALID_SYMBOL", "Unknown symbol 'BAD'")
        return {"symbol": symbol, "name": "Test Corp", "ltp": 123.5}

    monkeypatch.setattr(sec, "stock_quote", fake_quote)
    r = v2_client.get("/stocks/quotes?symbols=TEST,BAD")
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["count"] == 2 and data["ok"] == 1 and data["failed"] == 1
    assert data["quotes"][0]["ltp"] == 123.5
    assert data["quotes"][1]["code"] == "INVALID_SYMBOL"
    assert v2_client.get("/stocks/quotes").status_code == 400

    async def fake_screener(**kwargs):
        return {"rows": [{"symbol": "TEST", "ltp": 123.5, "name": "=SUM(1,2)", "meta": {"a": 1}}]}

    monkeypatch.setattr(sec, "stock_screener", fake_screener)
    r = v2_client.get("/stocks/screener?format=csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment; filename=" in r.headers["content-disposition"]
    text = r.text
    assert "symbol,ltp,name,meta" in text
    assert "'=SUM(1,2)" in text
    assert '"{""a"":1}"' in text
    assert v2_client.get("/stocks/screener?format=xml").status_code == 400

    async def fake_history(symbol, **kwargs):
        return {"symbol": symbol, "interval": "daily", "rows": [{"date": "2026-12-23", "close": 123.5}]}

    monkeypatch.setattr(sec, "stock_history", fake_history)
    r = v2_client.get("/stocks/TEST/history?format=csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "date,close" in r.text and "2026-12-23,123.5" in r.text

    async def fake_rows(*args, **kwargs):
        return {"date": "2026-12-23", "rows": [{"contractId": 1234567890123456, "symbol": "TEST", "name": "Test Corp", "buyerMemberId": "49", "sellerMemberId": "48", "buyerBrokerName": "A", "sellerBrokerName": "B", "quantity": 10, "rate": 100.0, "amount": 1000.0, "tradeType": "trade", "businessDate": "2026-12-23", "tradeTime": "11:00:00", "raw": {"x": 1}}]}

    monkeypatch.setattr(floorsheet_ext, "floorsheet_rows", fake_rows)
    r = v2_client.get("/floorsheet?format=csv&size=5")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.text.splitlines()[0].startswith("contractId,symbol,name,")
    assert "1234567890123456,TEST" in r.text
    assert "raw" not in r.text.splitlines()[0]


def test_v2_stock_brokers_totals_regression(v2_client, monkeypatch):
    async def fake_security(symbol):
        return {"symbol": symbol, "name": "Test Corp"}

    async def fake_period(period="1D"):
        return {
            "period": period,
            "asOf": "2026-12-24",
            "bySymbol": {
                "TEST": {
                    "49": {"buyQty": 10, "sellQty": 5, "buyAmount": 100.0, "sellAmount": 50.0, "buyTx": 2, "sellTx": 1},
                    "50": {"buyQty": 4, "sellQty": 0, "buyAmount": 40.0, "sellAmount": 0.0, "buyTx": 1, "sellTx": 0},
                }
            },
            "brokers": {},
            "byBroker": {},
        }

    async def fake_brokers():
        return [{"code": "49", "name": "Broker 49"}, {"code": "50", "name": "Broker 50"}]

    monkeypatch.setattr(sec, "get_security", fake_security)
    monkeypatch.setattr(brokers_svc, "compute_period", fake_period)
    monkeypatch.setattr(brokers_ext, "all_brokers", fake_brokers)
    r = v2_client.get("/stocks/TEST/brokers?top=1")
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["totalBrokers"] == 2
    assert len(data["brokers"]) == 1
    assert data["totalQuantity"] == 19
    assert data["totalAmount"] == 190.0


def test_v2_contract_id_accepts_real_width(v2_client, monkeypatch):
    seen = {}

    async def fake_find(cid):
        seen["cid"] = cid
        return {"contractId": cid}

    monkeypatch.setattr(floorsheet_ext, "find_contract", fake_find)
    cid = 2026122303010382
    r = v2_client.get(f"/floorsheet/{cid}")
    assert r.status_code == 200, r.text
    assert seen["cid"] == cid


def test_v2_aliases_and_auth_scopes(v2_client):
    from app.auth import required_scopes, scope_allowed

    for path in ("/system/version", "/v2/system/version", "/data/api/v2/nepse-data/system/version"):
        r = v2_client.get(path)
        assert r.status_code == 200, path
        assert r.json()["data"]["apiVersion"] == "2.0.0"

    cands = required_scopes("/market/status")
    assert "v2:market" in cands and "nepse:read" in cands
    assert scope_allowed(["v2:market"], cands)
    assert scope_allowed(["nepse"], cands)
    assert not scope_allowed(["raw:read"], cands)
    assert "v2:market" in required_scopes("/v2/market/status")


def test_v2_optional_key_requirement_and_scope_enforcement(v2_client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "require_key", True)
    assert v2_client.get("/system/version").status_code == 200
    assert v2_client.get("/v2/system/health").status_code == 200
    r = v2_client.get("/reference/status-codes")
    assert r.status_code == 401

    r = v2_client.post("/keys/quick", json={"name": "v2-scoped", "scopes": ["v2:reference"]})
    assert r.status_code == 200
    key = r.json()["data"]["key"]
    assert v2_client.get("/reference/status-codes", headers={"X-Api-Key": key}).status_code == 200

    r = v2_client.post("/keys/quick", json={"name": "raw-only", "scopes": ["raw:read"]})
    raw_key = r.json()["data"]["key"]
    assert v2_client.get("/reference/status-codes", headers={"X-Api-Key": raw_key}).status_code == 403
