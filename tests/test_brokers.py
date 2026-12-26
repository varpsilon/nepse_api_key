from app.services.brokers import _fresh_agg, _merge_agg, _period_dates, _aggregate_row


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
