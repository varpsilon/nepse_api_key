import pytest

from app.services.brokers import _fresh_agg, _merge_agg, _period_dates, _aggregate_row, normalize_code


def test_merge_agg_sums():
    a = {"buyQty": 10, "sellQty": 5, "buyAmount": 100.0, "sellAmount": 50.0, "buyTx": 2, "sellTx": 1}
    b = {"buyQty": 3, "sellQty": 4, "buyAmount": 30.0, "sellAmount": 40.0, "buyTx": 1, "sellTx": 2}
    out = _merge_agg(_fresh_agg(), a)
    out = _merge_agg(out, b)
    assert out["buyQty"] == 13
    assert out["sellQty"] == 9
    assert out["buyAmount"] == 130.0
    assert out["sellAmount"] == 90.0
    assert out["buyTx"] == 3
    assert out["sellTx"] == 3


def test_period_dates_1d_1y():
    dates = ["2026-12-23", "2026-12-22", "2026-12-21", "2026-12-19", "2026-12-18"]
    assert _period_dates("1D", dates) == ["2026-12-23"]
    assert _period_dates("7D", dates) == dates
    # 1Y keeps dates within 365 days
    dates_long = ["2026-12-23"] + ["2026-" + f"{m:02d}" + "-15" for m in range(1, 13)] + ["2025-12-20"]
    out = _period_dates("1Y", dates_long)
    assert out[0] == "2026-12-23"


def test_aggregate_row_buys_and_sells():
    agg = {"brokers": {}, "brokerStocks": {}, "totalTrades": 0, "totalAmount": 0.0, "totalQty": 0}
    row = {
        "stockSymbol": "NABIL",
        "buyerMemberId": "49",
        "sellerMemberId": "48",
        "contractQuantity": 10,
        "contractAmount": 1100.0,
    }
    _aggregate_row(agg, row)
    assert agg["totalTrades"] == 1
    assert agg["totalAmount"] == 1100.0
    buyers = agg["brokers"]["49"]
    sellers = agg["brokers"]["48"]
    assert buyers["buyQty"] == 10 and sellers["sellQty"] == 10
    assert buyers["buyAmount"] == 1100.0 and sellers["sellAmount"] == 1100.0
    assert agg["brokerStocks"]["49"]["NABIL"]["buyQty"] == 10
    assert agg["brokerStocks"]["48"]["NABIL"]["sellQty"] == 10


def test_normalize_code_is_canonical():
    assert normalize_code(5) == "5"
    assert normalize_code("05") == "5"
    assert normalize_code(" 49 ") == "49"
    assert normalize_code(None) == ""
    assert normalize_code("ABC") == "ABC"


def test_aggregate_row_merges_int_and_padded_codes():
    agg = {"brokers": {}, "brokerStocks": {}, "totalTrades": 0, "totalAmount": 0.0, "totalQty": 0}
    row = {
        "stockSymbol": "NABIL",
        "buyerMemberId": 5,          # int form
        "sellerMemberId": "005",     # zero-padded form (same broker, self-trade)
        "contractQuantity": 10,
        "contractAmount": 1100.0,
    }
    _aggregate_row(agg, row)
    assert list(agg["brokers"].keys()) == ["5"]
    b = agg["brokers"]["5"]
    assert b["buyQty"] == 10 and b["sellQty"] == 10
    assert b["buyTx"] == 1 and b["sellTx"] == 1


@pytest.mark.asyncio
async def test_ensure_day_aggregate_does_not_cache_historical_pages(monkeypatch):
    from app.cache import get_cache
    from app.services import brokers

    date = "2020-01-01"
    pages = {
        0: {"content": [{"stockSymbol": "NABIL", "buyerMemberId": "49", "sellerMemberId": "48", "contractQuantity": 10, "contractAmount": 1000.0}], "totalPages": 2, "totalElements": 2},
        1: {"content": [{"stockSymbol": "NABIL", "buyerMemberId": "48", "sellerMemberId": "49", "contractQuantity": 5, "contractAmount": 500.0}], "totalPages": 2, "totalElements": 2},
    }
    cache = get_cache()
    cache.clear()

    calls = []

    async def fake_floorsheet_page(d, page, page_size=500, *, use_cache=True):
        calls.append((d, page, use_cache))
        return pages[page]

    monkeypatch.setattr(brokers, "floorsheet_page", fake_floorsheet_page)
    monkeypatch.setattr(brokers, "_mem", {})
    monkeypatch.setattr(brokers, "_locks", {})
    settings = brokers.get_settings()
    monkeypatch.setattr(settings, "disk_cache", False)

    agg = await brokers.ensure_day_aggregate(date)
    assert agg["totalTrades"] == 2
    assert agg["totalAmount"] == 1500.0
    assert agg["brokers"]["49"]["buyQty"] == 10
    assert agg["brokers"]["49"]["sellQty"] == 5
    # historical days bypass the shared page cache entirely (memory stays bounded)
    assert sorted(calls) == [(date, 0, False), (date, 1, False)]
    assert cache.get_stale(f"floor:{date}:0:500") is None
    assert cache.get_stale(f"floor:{date}:1:500") is None


@pytest.mark.asyncio
async def test_compute_period_merges_and_caches(monkeypatch):
    from app.cache import get_cache
    from app.services import brokers

    calls = {"n": 0}

    async def fake_dates(n=500):
        return ["2026-12-23", "2026-12-22"]

    async def fake_day(date):
        calls["n"] += 1
        base = 100.0 if date == "2026-12-23" else 50.0
        return {
            "date": date, "totalTrades": 1, "totalAmount": base, "totalQty": 10,
            "brokers": {"49": {"buyQty": 10, "sellQty": 0, "buyAmount": base, "sellAmount": 0.0, "buyTx": 1, "sellTx": 0}},
            "brokerStocks": {"49": {"NABIL": {"buyQty": 10, "sellQty": 0, "buyAmount": base, "sellAmount": 0.0, "buyTx": 1, "sellTx": 0}}},
        }

    cache = get_cache()
    cache.clear()
    monkeypatch.setattr(brokers, "trading_dates", fake_dates)
    monkeypatch.setattr(brokers, "ensure_day_aggregate", fake_day)
    try:
        out = await brokers.compute_period("7D")
        assert out["tradingDays"] == 2
        assert out["totalTrades"] == 2
        assert out["totalAmount"] == 150.0
        assert out["totalQty"] == 20
        assert out["brokers"]["49"]["buyQty"] == 20
        assert out["brokers"]["49"]["buyAmount"] == 150.0
        assert out["byBroker"]["49"]["NABIL"]["buyAmount"] == 150.0
        assert out["bySymbol"]["NABIL"]["49"]["buyAmount"] == 150.0
        # second call is served from the period cache (no extra day fetches)
        again = await brokers.compute_period("7D")
        assert again is out
        assert calls["n"] == 2
    finally:
        cache.clear()


def test_mem_lru_evicts_oldest_days():
    from app.services import brokers

    kept = dict(brokers._mem)
    try:
        brokers._mem.clear()
        for i in range(brokers._MEM_MAX_DAYS + 5):
            brokers._mem_put(f"2026-01-{i:02d}", {"date": f"d{i}"})
        assert len(brokers._mem) == brokers._MEM_MAX_DAYS
        # the 5 oldest days were evicted; the newest 45 remain
        assert brokers._mem_get("2026-01-00") is None
        assert brokers._mem_get("2026-01-04") is None
        assert brokers._mem_get("2026-01-05") is not None
        # touching a day makes it most recently used, so the next put evicts another
        brokers._mem_put("2026-02-01", {"date": "new"})
        assert brokers._mem_get("2026-01-06") is None
        assert brokers._mem_get("2026-01-05") is not None
    finally:
        brokers._mem.clear()
        brokers._mem.update(kept)
