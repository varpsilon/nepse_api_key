import pytest
from fastapi.testclient import TestClient
from app.main import create_app

FAKE_ROWS = [{
    "symbol": "TEST", "name": "Test Corp", "sector": "Commercial Banks", "sectorId": 1,
    "ltp": 100.0, "change": 1.0, "changePercent": 1.0, "turnover": 1000.0, "volume": 100,
    "transactions": 10, "marketCap": 100000, "peRatio": 20.0, "bookValue": 50.0,
    "pricePerBookValue": 2.0, "eps": 5.0, "netProfit": 1000, "paidUpCapital": 5000,
    "fiftyTwoWeekHigh": 200, "fiftyTwoWeekLow": 50, "activeStatus": "A", "instrumentType": "Equity",
    "iconUrl": "x", "lastUpdatedTime": "2026-12-23T14:59:59",
}, {
    "symbol": "LIFE", "name": "Life Corp", "sector": "Life Insurance", "sectorId": 2,
    "ltp": 200.0, "change": -1.0, "changePercent": -0.5, "turnover": 500.0, "volume": 50,
    "transactions": 5, "marketCap": 50000, "peRatio": 10.0, "bookValue": 100.0,
    "pricePerBookValue": 2.0, "eps": 8.0, "netProfit": 500, "paidUpCapital": 2500,
    "fiftyTwoWeekHigh": 300, "fiftyTwoWeekLow": 80, "activeStatus": "A", "instrumentType": "Equity",
    "iconUrl": "y", "lastUpdatedTime": "2026-12-23T14:59:59",
}]

FAKE_MOVERS = {
    "duration": "1W", "type": "GAINERS", "date": "2026-12-23",
    "content": [{"symbol": "TEST", "name": "Test Corp", "pointChange": 2.0, "percentChange": 1.0, "lastTradedPrice": 100.0}],
}

FAKE_PERIOD = {
    "period": "1D", "asOf": "2026-12-23", "tradingDays": 1, "totalTrades": 1,
    "totalAmount": 100.0, "totalQty": 10,
    "brokers": {"49": {"buyQty": 10, "sellQty": 5, "buyAmount": 100.0, "sellAmount": 50.0, "buyTx": 1, "sellTx": 1}},
    "byBroker": {"49": {"TEST": {"buyQty": 10, "sellQty": 5, "buyAmount": 100.0, "sellAmount": 50.0, "buyTx": 1, "sellTx": 1}}},
    "bySymbol": {"TEST": {"49": {"buyQty": 10, "sellQty": 5, "buyAmount": 100.0, "sellAmount": 50.0, "buyTx": 1, "sellTx": 1}}},
}


@pytest.fixture
def client(monkeypatch):
    app = create_app()
    from app.routers import nepse

    async def fake_home():
        return {
            "marketStatus": {"status": "CLOSE", "time": "2026-12-23T15:00:00Z"},
            "marketSummary": [], "stockSummary": {"advanced": 1, "declined": 2, "unchanged": 3},
            "indices": [],
            "subIndices": [
                {"symbol": "BANKING", "name": "Banking", "sector": "Commercial Banks"},
                {"symbol": "LIFEINSU", "name": "Life Insurance", "sector": "Life Insurance"},
            ],
            "topGainers": [], "topLosers": [], "topTurnover": [], "topTradedShares": [], "topTransactions": [],
            "demand": [], "supply": [], "liveCompanyData": [],
        }

    async def fake_equities():
        return [dict(r) for r in FAKE_ROWS]

    async def fake_by_symbol():
        return {r["symbol"]: r for r in FAKE_ROWS}

    async def fake_index_list():
        return [{"id": 1, "symbol": "NEPSE", "name": "NEPSE Index", "isSubIndex": False}]

    async def fake_movers(duration, mtype):
        return dict(FAKE_MOVERS, duration=duration, type=mtype.upper())

    async def fake_period(period):
        return dict(FAKE_PERIOD, period=period)

    async def fake_brokers():
        return [{"id": 1, "code": "49", "name": "Test Broker", "address": "x", "website": "y", "email": None, "imageUrl": "z", "tmsUrl": "t", "slug": "s", "brokerContacts": [], "totalBranches": 1, "averageRating": 4.0, "totalRatings": 10, "averageShareTransferDays": 2.0, "averageCashDepositDays": 3.0, "thirtyDaysTurnover": 1000.0, "latestTurnover": 100.0}]

    async def fake_floorsheet_results(date, last_id, size):
        return {
            "date": date, "totalTrades": 1, "totalAmount": 100.0, "totalQty": 10,
            "hasMore": False, "lastId": 2026122304008516,
            "rows": [{"contractId": 2026122304008516, "symbol": "TEST", "name": "Test Corp", "iconUrl": "x", "contractQuantity": 10, "contractRate": 10.0, "contractAmount": 100.0, "buyerMemberId": "49", "sellerMemberId": "48", "buyerBrokerName": "A", "sellerBrokerName": "B", "businessDate": "2026-12-23", "tradeTime": "t"}],
        }

    async def fake_latest_session_date(default=None):
        return "2026-12-23"

    monkeypatch.setattr(nepse, "market_home", fake_home)
    monkeypatch.setattr(nepse, "active_equities", fake_equities)
    monkeypatch.setattr(nepse, "equity_by_symbol", fake_by_symbol)
    monkeypatch.setattr(nepse, "index_list", fake_index_list)
    monkeypatch.setattr(nepse, "movers", fake_movers)
    monkeypatch.setattr(nepse, "compute_period", fake_period)
    monkeypatch.setattr(nepse, "brokers_fetch", fake_brokers)
    monkeypatch.setattr(nepse, "fetch_floorsheet_normalized", fake_floorsheet_results)
    monkeypatch.setattr(nepse, "latest_session_date", fake_latest_session_date)

    with TestClient(app) as c:
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_security_headers_request_id_and_metrics(client):
    r = client.get("/health", headers={"X-Request-ID": "req-test-123"})
    assert r.status_code == 200
    assert r.headers["x-request-id"] == "req-test-123"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "content-security-policy" in r.headers
    assert "default-src 'self'" in r.headers["content-security-policy"]
    r = client.get("/explorer")
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    m = client.get("/metrics")
    assert m.status_code == 200
    assert m.headers["content-type"].startswith("text/plain")
    assert "nepse_http_requests_total" in m.text
    assert "nepse_cache_entries" in m.text
    assert "nepse_api_keys" in m.text


def test_market_envelope(client):
    r = client.get("/data/api/v1/nepse-data/market")
    assert r.status_code == 200
    d = r.json()
    assert d["success"] is True
    assert d["code"] == "SUCCESS"
    assert d["mask"] is None
    assert d["data"]["marketStatus"]["status"] == "CLOSE"


def test_stock_prices_invalid_symbol(client):
    r = client.get("/data/api/v1/nepse-data/stock-prices?symbol=ZZZZ")
    assert r.status_code == 400
    assert r.json()["code"] == "INVALID_SYMBOL"


def test_stock_prices_single(client):
    r = client.get("/data/api/v1/nepse-data/stock-prices?symbol=TEST")
    assert r.status_code == 200
    assert r.json()["data"]["symbol"] == "TEST"


def test_stocks_sort_and_top(client):
    r = client.get("/data/api/v1/nepse-data/stocks?sortBy=ltp&order=asc&top=5")
    assert r.status_code == 200
    assert r.json()["data"][0]["symbol"] == "TEST"


def test_stocks_sector_filter_aliases(client):
    # sector name, sub-index name and sub-index symbol all work (case-insensitive)
    for q in ("Commercial%20Banks", "Banking", "BANKING", "banking"):
        r = client.get(f"/data/api/v1/nepse-data/stocks?sector={q}")
        assert r.status_code == 200
        syms = [s["symbol"] for s in r.json()["data"]]
        assert syms == ["TEST"], q
    for q in ("LIFEINSU", "Life%20Insurance", "life%20insurance", "lifeinsu", "LIFEINSURANCE"):
        r = client.get(f"/data/api/v1/nepse-data/stocks?sector={q}")
        assert r.status_code == 200
        syms = [s["symbol"] for s in r.json()["data"]]
        assert syms == ["LIFE"], q
    r = client.get("/data/api/v1/nepse-data/stocks?sector=NOPE")
    assert r.status_code == 200
    assert r.json()["data"] == []


def test_broker_code_zero_padded(client):
    r = client.get("/data/api/v1/nepse-data/broker-analysis/049?period=1D")
    assert r.status_code == 200
    assert r.json()["data"]["broker"] == "49"
    r = client.get("/data/api/v1/nepse-data/broker-favourites?period=1D&broker=049")
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["broker"] == "49"
    assert d["brokers"][0]["code"] == "49"


def test_movers_validation(client):
    r = client.get("/data/api/v1/nepse-data/movers?duration=7d")
    assert r.status_code == 200
    r = client.get("/data/api/v1/nepse-data/movers?duration=9m")
    assert r.status_code == 400


def test_brokers_shape(client):
    r = client.get("/data/api/v1/nepse-data/brokers")
    assert r.status_code == 200
    d = r.json()
    assert d["data"][0]["code"] == "49"


def test_broker_analysis_shape(client):
    r = client.get("/data/api/v1/nepse-data/broker-analysis?period=1D")
    assert r.status_code == 200
    d = r.json()
    assert d["data"]["period"] == "1D"
    assert d["data"]["brokers"][0]["code"] == "49"


def test_stock_broker_analysis_shape(client):
    r = client.get("/data/api/v1/nepse-data/stock-broker-analysis?symbol=TEST&period=1D")
    assert r.status_code == 200
    d = r.json()
    assert d["data"]["symbol"] == "TEST"


def test_active_brokers_shape(client):
    r = client.get("/data/api/v1/nepse-data/active-brokers?period=1D&top=3")
    assert r.status_code == 200
    d = r.json()
    assert d["data"]["rankBy"] == "turnover"
    assert d["data"]["brokers"][0]["rank"] == 1


def test_floorsheet_shape(client):
    r = client.get("/data/api/v1/nepse-data/floorsheet?size=3")
    assert r.status_code == 200
    d = r.json()
    assert d["data"]["content"][0]["symbol"] == "TEST"


def test_floorsheet_invalid_last_id(client):
    r = client.get("/data/api/v1/nepse-data/floorsheet?lastId=abc")
    assert r.status_code == 400


def test_index_charts_invalid_time(client):
    r = client.get("/data/api/v1/nepse-data/index-charts/UNKNOWN?time=9Y")
    assert r.status_code == 400
