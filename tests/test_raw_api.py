"""Tests for the additive catalog / raw pass-through layer and explorer."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.cache import get_cache
from app.config import get_settings
from app.main import create_app
from app.services import raw_service
from app.services.raw_datasets import DATASET_MAP, prepare_request
from app.upstream import _host_headers


def _rsc_push(payload_obj: dict) -> str:
    payload = json.dumps(payload_obj)
    return f"self.__next_f.push([1,{json.dumps(payload)}])"


@pytest.fixture
def raw_client(monkeypatch):
    """TestClient with the raw upstream calls faked (no network)."""
    calls: list[dict] = []

    async def fake_get_json(url, params=None, *, label="upstream"):
        calls.append({"kind": "GET", "url": url, "params": params, "label": label})
        if label == "raw-broker-ratings":
            # aC's account API is slightly different: no mask field
            return {"data": [{"id": 1, "comment": "ok"}], "success": True, "code": "SUCCESS", "message": "ok"}
        return {
            "success": True,
            "code": "SUCCESS",
            "message": "ok",
            "mask": None,
            "data": {
                "pageIndex": 1,
                "pageSize": 100,
                "totalItems": 1,
                "totalPages": 1,
                "content": [{"symbol": "NABIL", "newlyAddedField": "kept", "nested": {"deep": 42}}],
                "extraTopLevel": "also kept",
            },
        }

    async def fake_post_json(url, json_body=None, params=None, *, label="upstream"):
        calls.append({"kind": "POST", "url": url, "body": json_body, "params": params, "label": label})
        return {
            "success": True,
            "code": "SUCCESS",
            "message": "ok",
            "mask": None,
            "data": {
                "rows": [{"symbol": "NABIL", "eps": 25.5, "extra": True}],
                "requestEcho": json_body,
            },
        }

    async def fake_get_text(url, params=None, *, label="upstream"):
        calls.append({"kind": "TEXT", "url": url, "params": params, "label": label})
        return _rsc_push({
            "todaysPriceData": {"ltp": 555.0, "extraQuoteField": "kept"},
            "securityData": {"id": 1, "symbol": "NABIL"},
            "generalInfo": {"symbol": "NABIL", "marketCap": 123},
            "faqs": [],
            "dividendRightShareData": {},
            "sectorContext": {"rank": 1},
            "titles": {},
            "brandNewSection": {"x": 1},
        })

    monkeypatch.setattr(raw_service, "get_json", fake_get_json)
    monkeypatch.setattr(raw_service, "post_json", fake_post_json)
    monkeypatch.setattr(raw_service, "get_text", fake_get_text)
    monkeypatch.setattr(get_settings(), "raw_disk_cache", False)
    get_cache().clear()
    app = create_app()
    with TestClient(app) as client:
        client.calls = calls  # type: ignore[attr-defined]
        yield client
    get_cache().clear()


# ------------------------------------------------------------------ catalog ---
def test_catalog_lists_every_dataset(raw_client):
    r = raw_client.get("/catalog")
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert body["mask"] is None
    d = body["data"]
    assert d["count"] == 43 == len(d["datasets"])
    assert d["explorer"] == "/explorer"
    assert sum(c["count"] for c in d["categories"]) == 43
    ids = {x["id"] for x in d["datasets"]}
    assert {"market-status", "floorsheet", "fundamental-selected-quarters", "stock-news", "broker-ratings"} <= ids
    by_id = {x["id"]: x for x in d["datasets"]}
    assert by_id["floorsheet"]["method"] == "GET"
    assert by_id["fundamental-selected-quarters"]["method"] == "POST"
    assert by_id["company-profile"]["pathStyleEndpoint"] == "/raw/company-profile/NABIL"
    assert by_id["company-profile"]["fieldCount"] > 0
    assert "eps" in by_id["mini-screener"]["fields"]
    for ds in d["datasets"]:
        assert ds["title"] and ds["category"] and ds["description"]
        assert ds["endpoint"] == f"/raw/{ds['id']}"
        assert ds["fieldCount"] > 0
        assert ds["topFields"] or ds["fields"]


def test_catalog_filters_and_detail(raw_client):
    r = raw_client.get("/catalog?category=Brokers")
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["count"] == 4 and d["totalCount"] == 43
    assert all(x["category"] == "Brokers" for x in d["datasets"])

    r = raw_client.get("/catalog?search=dividend")
    assert r.status_code == 200
    assert any(x["id"] == "dividends" for x in r.json()["data"]["datasets"])

    r = raw_client.get("/catalog/market-status")
    assert r.status_code == 200
    assert r.json()["data"]["id"] == "market-status"

    r = raw_client.get("/catalog/nope")
    assert r.status_code == 404
    assert r.json()["code"] == "NOT_FOUND"

    r = raw_client.get("/raw")
    assert r.status_code == 200
    assert r.json()["data"]["count"] == 43


def test_site_served_at_root_and_explorer_at_explorer(raw_client):
    r = raw_client.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "Create an API key" in r.text and "NEPSE Data API" in r.text and "/keys/quick" in r.text

    r = raw_client.get("/explorer")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "Field" in r.text and "Request builder" in r.text


# ------------------------------------------------------------- GET raw data ---
def test_raw_get_preserves_complete_upstream_data(raw_client):
    r = raw_client.get("/raw/holidays?year=2026&Page=1&Size=10")
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True and body["mask"] is None
    data = body["data"]
    # standard upstream envelope is unwrapped locally, but every inner field stays
    assert data["extraTopLevel"] == "also kept"
    assert data["content"][0]["newlyAddedField"] == "kept"
    assert data["content"][0]["nested"] == {"deep": 42}

    assert len(raw_client.calls) == 1
    call = raw_client.calls[0]
    assert call["url"] == "https://sharehubnepal.com/data/api/v1/holiday"
    assert dict(call["params"]) == {"year": 2026, "Page": 1, "Size": 10}
    assert call["label"] == "raw-holidays"


def test_raw_get_cache_and_aliases(raw_client):
    r1 = raw_client.get("/raw/dividends?page=2&size=5&symbol=nabil&listedStocksOnly=yes")
    assert r1.status_code == 200
    call = raw_client.calls[0]
    assert dict(call["params"]) == {
        "Page": 2,
        "Size": 5,
        "Symbol": "NABIL",
        "ListedStocksOnly": "true",
    }
    # Same request via canonical names hits the shared cache (no new upstream call).
    r2 = raw_client.get("/raw/dividends?Page=2&Size=5&Symbol=NABIL&ListedStocksOnly=true")
    assert r2.status_code == 200
    assert len(raw_client.calls) == 1
    assert r1.json()["data"] == r2.json()["data"]


def test_raw_get_default_pagination_and_news_mapping(raw_client):
    r = raw_client.get("/raw/floorsheet")
    assert r.status_code == 200
    call = raw_client.calls[0]
    assert call["url"] == "https://sharehubnepal.com/live/api/v2/floorsheet"
    assert dict(call["params"]) == {"Page": 1, "Size": 100}

    r = raw_client.get("/raw/stock-news?symbol=NABIL&search=rate&page=2&size=5")
    assert r.status_code == 200
    call = raw_client.calls[1]
    assert call["url"] == "https://arthakendra.com/api/v1/news/sharehub/stock-news"
    assert dict(call["params"]) == {"companySymbol": "NABIL", "search": "rate", "page": 2, "limit": 5}

    r = raw_client.get("/raw/floorsheet-v1?page=0&pageSize=10")
    assert r.status_code == 200
    call = raw_client.calls[2]
    assert call["url"] == "https://sharehubnepal.com/live/api/v1/floorsheet"
    assert dict(call["params"]) == {"page": 0, "pageSize": 10}

    r = raw_client.get("/raw/bulk-transactions")
    assert r.status_code == 200
    call = raw_client.calls[3]
    assert call["url"] == "https://sharehubnepal.com/live/api/v1/floorsheet/bulk-transactions"
    assert dict(call["params"]) == {"page": 1, "pageSize": 100}


def test_raw_public_offering_enum_mapping(raw_client):
    r = raw_client.get("/raw/public-offerings?for=generalpublic&Type=Ipo&Symbol=NABIL")
    assert r.status_code == 200
    call = raw_client.calls[0]
    assert call["url"] == "https://sharehubnepal.com/data/api/v1/public-offering"
    assert dict(call["params"]) == {
        "For": "GeneralPublic", "Type": "Ipo", "Symbol": "NABIL", "Page": 1, "Size": 100,
    }


def test_raw_top_gainers_requires_enum_values(raw_client):
    r = raw_client.get("/raw/top-gainers-losers")
    assert r.status_code == 200
    call = raw_client.calls[0]
    assert dict(call["params"]) == {"duration": "1W", "type": "GAINERS"}
    assert raw_client.get("/raw/top-gainers-losers?duration=9M").status_code == 400
    assert raw_client.get("/raw/top-gainers-losers?type=UP").status_code == 400
    # case-insensitive enum normalization
    r = raw_client.get("/raw/top-gainers-losers?duration=1w&type=losers")
    assert r.status_code == 200
    assert dict(raw_client.calls[-1]["params"]) == {"duration": "1W", "type": "LOSERS"}


def test_raw_path_style_and_query_style(raw_client):
    r = raw_client.get("/raw/company-profile/NABIL")
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["todaysPriceData"]["extraQuoteField"] == "kept"
    assert data["brandNewSection"] == {"x": 1}
    call = raw_client.calls[0]
    assert call["kind"] == "TEXT"
    assert call["url"] == "https://sharehubnepal.com/company/NABIL"
    assert "_" in dict(call["params"])

    # Query-style path parameter hits the same cache entry.
    r2 = raw_client.get("/raw/company-profile?symbol=nabil")
    assert r2.status_code == 200
    assert len(raw_client.calls) == 1

    r = raw_client.get("/raw/company-profile/NABIL?symbol=NABIL")
    assert r.status_code == 400
    assert r.json()["code"] == "INVALID_PARAM"

    r = raw_client.get("/raw/company-profile")
    assert r.status_code == 400


def test_raw_market_depth_numeric_path_param(raw_client):
    r = raw_client.get("/raw/market-depth/131")
    assert r.status_code == 200
    assert raw_client.calls[0]["url"] == "https://sharehubnepal.com/live/api/v1/nepselive/market-depth/131"
    assert raw_client.get("/raw/market-depth?securityId=131").status_code == 200
    assert raw_client.get("/raw/market-depth/abc").status_code == 400
    assert raw_client.get("/raw/market-depth/0").status_code == 400


def test_raw_selected_quarters_repeated_values(raw_client):
    r = raw_client.get("/raw/fundamental-selected-quarters-by-id/NABIL?quarters=7188&quarters=6079")
    assert r.status_code == 200
    call = raw_client.calls[0]
    assert call["url"] == "https://sharehubnepal.com/data/api/v1/fundamental/values/selected-quarters/NABIL"
    assert call["params"] == [("quarters", 7188), ("quarters", 6079)]

    # comma-separated input is expanded to repeated params for upstream
    r = raw_client.get("/raw/fundamental-selected-quarters-by-id/NABIL?quarters=7188,6078")
    assert r.status_code == 200
    assert raw_client.calls[1]["params"] == [("quarters", 7188), ("quarters", 6078)]

    assert raw_client.get("/raw/fundamental-selected-quarters-by-id/NABIL").status_code == 400
    assert raw_client.get("/raw/fundamental-selected-quarters-by-id/NABIL?quarters=abc").status_code == 400


def test_raw_aC_account_dataset_unwraps_flat_list(raw_client):
    r = raw_client.get("/raw/broker-ratings?brokerId=1&page=1&size=2")
    assert r.status_code == 200
    data = r.json()["data"]
    assert data == [{"id": 1, "comment": "ok"}]
    call = raw_client.calls[0]
    assert call["url"] == "https://sharehubnepal.com/account/api/v1/broker/rating/public"
    assert dict(call["params"]) == {"BrokerId": 1, "Page": 1, "Size": 2}


# ------------------------------------------------------------ POST raw data ---
def test_raw_post_fundamental_selected_quarters(raw_client):
    body = {
        "quarterFiscalYears": [
            {"symbol": "nabil", "quarter": "Q1", "fiscalYear": "083/084"},
            {"symbol": "ADBL", "quarter": "q2", "fiscalYear": "083/084"},
        ]
    }
    r = raw_client.post("/raw/fundamental-selected-quarters", json=body)
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["rows"][0]["extra"] is True
    assert data["requestEcho"]["quarterFiscalYears"][0] == {
        "symbol": "NABIL", "quarter": "q1", "fiscalYear": "083/084",
    }
    call = raw_client.calls[0]
    assert call["kind"] == "POST"
    assert call["url"] == "https://sharehubnepal.com/data/api/v1/fundamental/values/selected-quarters"
    assert call["params"] is None
    assert call["body"] == {
        "quarterFiscalYears": [
            {"symbol": "NABIL", "quarter": "q1", "fiscalYear": "083/084"},
            {"symbol": "ADBL", "quarter": "q2", "fiscalYear": "083/084"},
        ]
    }

    # validation errors are local and clear
    assert raw_client.post("/raw/fundamental-selected-quarters", json={}).status_code == 400
    assert raw_client.post("/raw/fundamental-selected-quarters", json={"quarterFiscalYears": []}).status_code == 400
    r = raw_client.post("/raw/fundamental-selected-quarters", json={
        "quarterFiscalYears": [{"symbol": "NABIL", "quarter": "q5", "fiscalYear": "083/084"}]
    })
    assert r.status_code == 400 and r.json()["code"] == "INVALID_PARAM"
    r = raw_client.post("/raw/fundamental-selected-quarters", json={
        "quarterFiscalYears": [{"symbol": "NABIL", "quarter": "q1", "fiscalYear": "83/84"}]
    })
    assert r.status_code == 400
    r = raw_client.post("/raw/fundamental-selected-quarters", json={
        "quarterFiscalYears": [{"symbol": "NABIL", "quarter": "q1", "fiscalYear": "083/084", "extra": 1}]
    })
    assert r.status_code == 400
    r = raw_client.post("/raw/fundamental-selected-quarters", content="not json", headers={"content-type": "application/json"})
    assert r.status_code == 400 and r.json()["code"] == "INVALID_JSON"


def test_raw_method_errors(raw_client):
    r = raw_client.get("/raw/fundamental-selected-quarters")
    assert r.status_code == 405
    assert r.json()["code"] == "METHOD_NOT_ALLOWED"
    assert "POST" in r.json()["message"]

    r = raw_client.post("/raw/market-status", json={})
    assert r.status_code == 405
    assert r.json()["code"] == "METHOD_NOT_ALLOWED"
    assert len(raw_client.calls) == 0


# ---------------------------------------------------------- validation/404 ---
def test_raw_validation_errors(raw_client):
    cases = [
        ("/raw/unknown-thing", 404, "NOT_FOUND"),
        ("/raw/market-status?bogus=1", 400, "INVALID_PARAM"),
        ("/raw/dividends?Page=0", 400, "INVALID_PARAM"),
        ("/raw/dividends?Size=501", 400, "INVALID_PARAM"),
        ("/raw/dividends?Size=abc", 400, "INVALID_PARAM"),
        ("/raw/dividends?ListedStocksOnly=maybe", 400, "INVALID_PARAM"),
        ("/raw/dividends?Order=up", 400, "INVALID_PARAM"),
        ("/raw/announcements?DateFrom=2026-13-99", 400, "INVALID_DATE"),
        ("/raw/stock-actions?Symbol=BAD%20SYMBOL", 400, "INVALID_SYMBOL"),
        ("/raw/rate-trade-breakdown", 400, "INVALID_PARAM"),
        ("/raw/price-history?symbol=", 400, "INVALID_PARAM"),
    ]
    for path, status, code in cases:
        r = raw_client.get(path)
        assert r.status_code == status, (path, r.status_code, r.text)
        assert r.json()["code"] == code, (path, r.json())
    assert len(raw_client.calls) == 0


def test_raw_cache_stale_fallback_and_singleflight(monkeypatch):
    """The raw layer reuses the cache's stale fallback when upstream fails."""
    calls = {"n": 0}
    cache = get_cache()
    cache.clear()
    monkeypatch.setattr(get_settings(), "raw_disk_cache", False)

    async def flaky(url, params=None, *, label="upstream"):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("upstream down")
        return {"success": True, "data": {"ok": calls["n"]}, "mask": None}

    monkeypatch.setattr(raw_service, "get_json", flaky)
    app = create_app()
    with TestClient(app) as client:
        r1 = client.get("/raw/holiday-today")
        assert r1.status_code == 200 and r1.json()["data"] == {"ok": 1}
        # force the cache entry stale so the next call attempts upstream and falls back
        entry = cache._entries[next(iter(cache._entries))]
        entry.fresh_until = 0
        r2 = client.get("/raw/holiday-today")
        assert r2.status_code == 200 and r2.json()["data"] == {"ok": 1}
        assert calls["n"] == 2
    cache.clear()


def test_raw_disk_cache_survives_memory_clear_and_stale_fallback(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "cache_dir", str(tmp_path))
    monkeypatch.setattr(settings, "raw_disk_cache", True)
    monkeypatch.setattr(settings, "disk_cache", True)
    monkeypatch.setattr(settings, "warm_days", 0)
    calls = {"n": 0, "fail": False}

    async def fake_json(url, params=None, *, label="upstream"):
        calls["n"] += 1
        if calls["fail"]:
            raise RuntimeError("upstream offline")
        return {"success": True, "mask": None, "data": {"ok": True, "source": "disk-test", "n": calls["n"]}}

    monkeypatch.setattr(raw_service, "get_json", fake_json)
    get_cache().clear()
    app = create_app()
    try:
        with TestClient(app) as client:
            r = client.get("/raw/holidays?year=2026")
            assert r.status_code == 200 and r.json()["data"]["source"] == "disk-test"
            assert calls["n"] == 1

            # Simulate restart: memory cache empty, disk entry still fresh -> no upstream call.
            get_cache().clear()
            calls["fail"] = True
            r = client.get("/raw/holidays?year=2026")
            assert r.status_code == 200 and r.json()["data"]["source"] == "disk-test"
            assert calls["n"] == 1

            # Make disk entry stale; upstream offline -> stale disk fallback used.
            get_cache().clear()
            files = list((tmp_path / "raw").glob("*.json"))
            assert len(files) == 1
            obj = json.loads(files[0].read_text())
            obj["expiresAt"] = 0
            files[0].write_text(json.dumps(obj))
            r = client.get("/raw/holidays?year=2026")
            assert r.status_code == 200 and r.json()["data"]["source"] == "disk-test"
            assert calls["n"] == 2
    finally:
        get_cache().clear()


# ------------------------------------------------------------ host headers ---
def test_host_aware_browser_headers():
    sharehub = _host_headers("https://sharehubnepal.com/data/api/v1/company")
    assert sharehub["Referer"] == "https://sharehubnepal.com/"
    assert sharehub["Origin"] == "https://sharehubnepal.com"
    artha = _host_headers("https://arthakendra.com/api/v1/news/sharehub/stock-news")
    assert artha["Referer"] == "https://arthakendra.com/"
    assert artha["Origin"] == "https://arthakendra.com"
    assert artha["User-Agent"] == sharehub["User-Agent"]


def test_prepare_request_builds_upstream_urls_without_network():
    news = prepare_request(DATASET_MAP["stock-news"], query_items=[("Symbol", "NABIL"), ("limit", "10")])
    assert news.url == "https://arthakendra.com/api/v1/news/sharehub/stock-news"
    assert news.params == [("companySymbol", "NABIL"), ("page", 1), ("limit", 10)]

    post = prepare_request(
        DATASET_MAP["fundamental-selected-quarters"],
        body={"quarterFiscalYears": [{"symbol": "nabl", "quarter": "q4", "fiscalYear": "082/083"}]},
    )
    assert post.url.endswith("/fundamental/values/selected-quarters")
    assert post.body["quarterFiscalYears"][0]["quarter"] == "q4"

    mc = prepare_request(DATASET_MAP["fundamental-selected-quarters"], body={"quarterFiscalYears": [{"symbol": "NABIL", "quarter": "q1", "fiscalYear": "083/084"}]})
    assert mc.cache_key.startswith("raw:fundamental-selected-quarters:")
