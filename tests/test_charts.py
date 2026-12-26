import pytest
from app.services.charts import filter_window, normalize_time_window, rows_to_chart_json, window_cutoff
from app.errors import ApiError


def test_normalize_time_window():
    assert normalize_time_window("1Y") == "1Y"
    assert normalize_time_window("") == "1Y"
    assert normalize_time_window("all") == "ALL"
    with pytest.raises(ApiError):
        normalize_time_window("9Y")


def test_window_cutoff_all_returns_none():
    assert window_cutoff("ALL") is None


def test_filter_window_includes_today_when_closed():
    # rows from a recent past session should still pass a 1Y window
    rows = [{"date": "2026-12-23", "close": 100}, {"date": "2020-01-01", "close": 1}]
    out = filter_window(rows, "1Y")
    assert len(out) == 1
    assert out[0]["date"] == "2026-12-23"


def test_rows_to_chart_json():
    rows = [{"date": "2026-12-23T00:00:00", "open": 1, "high": 2, "low": 0.5, "close": 1.5, "volume": 100, "transactions": 5, "turnover": 150.0, "change": 0.5, "changePercent": 3.4, "averageTradedPrice": 7.5, "fiftyTwoWeekHigh": 99, "fiftyTwoWeekLow": 10}]
    out = rows_to_chart_json(rows)
    assert out[0]["date"] == "2026-12-23"
    assert out[0]["averageTradedPrice"] == 7.5
