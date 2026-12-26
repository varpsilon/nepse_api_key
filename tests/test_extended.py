"""Tests for flexible API keys, batch, bundles, analytics and gzip."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.cache import get_cache
from app.config import get_settings
from app.errors import UpstreamError
from app.main import create_app
from app.services import raw_service
from app.services.api_keys import get_key_store, reset_key_store
from app.services.indicators import compute_indicators


def _rsc_push(payload_obj: dict) -> str:
    payload = json.dumps(payload_obj)
    return f"self.__next_f.push([1,{json.dumps(payload)}])"


def _generic_data(label: str):
    return {
        "pageIndex": 1,
        "pageSize": 100,
        "totalItems": 1,
        "totalPages": 1,
        "hasNext": False,
        "content": [{"symbol": "NABIL", "extra": "kept", "label": label}],
        "extraTop": "kept",
    }


@pytest.fixture
def ext_client(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "cache_dir", str(tmp_path))
    monkeypatch.setattr(settings, "key_file", "")
    monkeypatch.setattr(settings, "raw_disk_cache", False)
    monkeypatch.setattr(settings, "require_key", False)
    monkeypatch.setattr(settings, "admin_key", "")
    monkeypatch.setattr(settings, "warm_days", 0)
    reset_key_store()
    calls: list[dict] = []
    state = {"fail": []}

    async def fake_get_json(url, params=None, *, label="upstream"):
        calls.append({"kind": "GET", "url": url, "params": params, "label": label})
        if any(part in url for part in state["fail"]):
            raise UpstreamError("UPSTREAM_500", f"{label}: upstream down", 503)
        if url.endswith("/security/mini-screener"):
            return {
                "success": True,
                "code": "SUCCESS",
                "message": "ok",
                "mask": None,
                "data": [
                    {"symbol": "NABIL", "name": "Nabil Bank", "ltp": 555.0, "extraQuote": "kept"},
                    {"symbol": "ADBL", "name": "Agricultural Development Bank", "ltp": 300.0},
                ],
            }
        return {
            "success": True,
            "code": "SUCCESS",
            "message": "ok",
            "mask": None,
            "data": _generic_data(label),
        }

    async def fake_post_json(url, json_body=None, params=None, *, label="upstream"):
        calls.append({"kind": "POST", "url": url, "body": json_body, "params": params, "label": label})
        if any(part in url for part in state["fail"]):
            raise UpstreamError("UPSTREAM_500", f"{label}: upstream down", 503)
        return {
            "success": True,
            "code": "SUCCESS",
            "message": "ok",
            "mask": None,
            "data": [{"symbol": "NABIL", "eps": 25.5, "echo": json_body}],
        }

    async def fake_get_text(url, params=None, *, label="upstream"):
        calls.append({"kind": "TEXT", "url": url, "params": params, "label": label})
        if any(part in url for part in state["fail"]):
            raise UpstreamError("UPSTREAM_500", f"{label}: upstream down", 503)
        return _rsc_push({
            "todaysPriceData": {"ltp": 555.0},
            "securityData": {"id": 1, "symbol": "NABIL"},
            "generalInfo": {"symbol": "NABIL", "marketCap": 123},
            "faqs": [],
            "dividendRightShareData": {},
            "sectorContext": {"rank": 1},
            "titles": {},
            "extraSection": {"kept": True},
        })

    monkeypatch.setattr(raw_service, "get_json", fake_get_json)
    monkeypatch.setattr(raw_service, "post_json", fake_post_json)
    monkeypatch.setattr(raw_service, "get_text", fake_get_text)
    get_cache().clear()
    app = create_app()
    with TestClient(app) as client:
        client.calls = calls  # type: ignore[attr-defined]
        client.fake_state = state  # type: ignore[attr-defined]
        yield client
    get_cache().clear()
    reset_key_store()


# ------------------------------------------------------------------ keys ---
def test_api_key_lifecycle_scopes_rotation_and_delete(ext_client):
    r = ext_client.post("/keys", json={})
    assert r.status_code == 200
    universal = r.json()["data"]
    assert universal["key"].startswith("nepse_")
    assert universal["name"] == "universal"
    assert universal["scopes"] == ["*"]
    assert universal["active"] is True

    listed = ext_client.get("/keys").json()["data"]
    assert listed["count"] == 1
    assert listed["keys"][0]["id"] == universal["id"]

    # X-Api-Key, Authorization Bearer and ?api_key= all identify the key.
    key = universal["key"]
    assert ext_client.get("/keys/me", headers={"X-Api-Key": key}).json()["data"]["id"] == universal["id"]
    assert ext_client.get("/keys/me", headers={"Authorization": f"Bearer {key}"}).json()["data"]["id"] == universal["id"]
    assert ext_client.get(f"/keys/me?api_key={key}").json()["data"]["id"] == universal["id"]
    assert ext_client.get("/keys/me").status_code == 401

    # Query api_key is not leaked as a dataset param.
    r = ext_client.get(f"/raw/holidays?year=2026&api_key={key}")
    assert r.status_code == 200
    call = ext_client.calls[-1]
    assert dict(call["params"]) == {"year": 2026, "Page": 1, "Size": 100}

    # Scoped key can only access allowed raw datasets; catalog stays public.
    r = ext_client.post("/keys", json={"name": "holidays-only", "scopes": ["raw:holidays"]})
    assert r.status_code == 200
    scoped = r.json()["data"]
    sk = scoped["key"]
    assert ext_client.get("/raw/holidays", headers={"X-Api-Key": sk}).status_code == 200
    r = ext_client.get("/raw/market-status", headers={"X-Api-Key": sk})
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"
    assert ext_client.get("/batch", headers={"X-Api-Key": sk}).status_code == 403
    assert ext_client.post("/batch", json={"requests": [{"dataset": "market-status"}]}, headers={"X-Api-Key": sk}).status_code == 403
    assert ext_client.get("/catalog", headers={"X-Api-Key": sk}).status_code == 200
    # No key still works because enforcement is optional by default.
    assert ext_client.get("/raw/market-status").status_code == 200

    # Patch scopes -> flexible upgrade, then rotate.
    r = ext_client.patch(f"/keys/{scoped['id']}", json={"scopes": ["*"], "name": "upgraded"})
    assert r.status_code == 200 and r.json()["data"]["name"] == "upgraded"
    assert ext_client.get("/raw/market-status", headers={"X-Api-Key": sk}).status_code == 200
    r = ext_client.post(f"/keys/{scoped['id']}/rotate")
    assert r.status_code == 200
    new_key = r.json()["data"]["key"]
    assert new_key != sk
    assert ext_client.get("/keys/me", headers={"X-Api-Key": sk}).status_code == 401
    assert ext_client.get("/keys/me", headers={"X-Api-Key": new_key}).status_code == 200

    # Delete key.
    r = ext_client.delete(f"/keys/{scoped['id']}")
    assert r.status_code == 200 and r.json()["data"]["revoked"] is True
    assert ext_client.get("/keys/me", headers={"X-Api-Key": new_key}).status_code == 401
    assert len(ext_client.get("/keys").json()["data"]["keys"]) == 1
    assert ext_client.delete("/keys/missing").status_code == 404


def test_api_key_validation_expiry_and_admin_guard(ext_client, monkeypatch):
    assert ext_client.post("/keys", json={"scopes": ["bad scope"]}).status_code == 400
    assert ext_client.post("/keys", json={"expiresInDays": 0}).status_code == 400
    assert ext_client.post("/keys", json={"bogus": 1}).status_code == 400

    r = ext_client.post("/keys", json={"name": "short", "expiresInDays": 1})
    assert r.status_code == 200
    rec = r.json()["data"]
    assert rec["expiresAt"] is not None
    assert ext_client.get("/keys/me", headers={"X-Api-Key": rec["key"]}).status_code == 200

    # Deactivate via PATCH.
    assert ext_client.patch(f"/keys/{rec['id']}", json={"active": False}).status_code == 200
    assert ext_client.get("/keys/me", headers={"X-Api-Key": rec["key"]}).status_code == 401
    assert ext_client.patch(f"/keys/{rec['id']}", json={"active": "yes"}).status_code == 400

    # Expire by editing the key store record directly (persisted file).
    store = get_key_store()
    assert store.update(rec["id"], {"active": True})["active"] is True
    store._keys[rec["id"]]["expiresAt"] = "2000-01-01T00:00:00Z"
    assert ext_client.get("/keys/me", headers={"X-Api-Key": rec["key"]}).status_code == 401

    # Optional admin guard for key management.
    settings = get_settings()
    monkeypatch.setattr(settings, "admin_key", "admin-secret")
    assert ext_client.post("/keys", json={}).status_code == 401
    assert ext_client.get("/keys").status_code == 401
    assert ext_client.post("/keys", json={}, headers={"X-Admin-Key": "wrong"}).status_code == 401
    r = ext_client.post("/keys", json={}, headers={"X-Admin-Key": "admin-secret"})
    assert r.status_code == 200


def test_require_key_enforcement_cors_and_query(ext_client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "require_key", True)
    r = ext_client.post("/keys", json={"name": "agent", "scopes": ["*"]})
    assert r.status_code == 200
    key = r.json()["data"]["key"]

    # Public discovery/health still work; data endpoints require a key.
    assert ext_client.get("/catalog").status_code == 200
    assert ext_client.get("/health").json()["apiKeyRequired"] is True
    r = ext_client.get("/raw/market-status", headers={"Origin": "https://example.com"})
    assert r.status_code == 401
    assert r.json()["code"] == "UNAUTHORIZED"
    assert r.headers.get("access-control-allow-origin") == "*"
    assert ext_client.get("/raw/market-status", headers={"X-Api-Key": "nepse_bogus"}).status_code == 401

    assert ext_client.get("/raw/market-status", headers={"X-Api-Key": key}).status_code == 200
    assert ext_client.get("/raw/market-status", headers={"Authorization": f"Bearer {key}"}).status_code == 200
    assert ext_client.get(f"/raw/market-status?api_key={key}").status_code == 200
    assert ext_client.get("/data/api/v1/nepse-data/my-ip", headers={"X-Api-Key": key}).status_code == 200
    assert ext_client.get("/data/api/v1/nepse-data/my-ip").status_code == 401

    # Scoped key works for raw:holidays but not batch under enforcement.
    r = ext_client.post("/keys", json={"name": "holidays", "scopes": ["raw:holidays"]})
    sk = r.json()["data"]["key"]
    assert ext_client.get("/raw/holidays", headers={"X-Api-Key": sk}).status_code == 200
    assert ext_client.get("/raw/market-status", headers={"X-Api-Key": sk}).status_code == 403
    assert ext_client.post("/batch", json={"requests": [{"dataset": "holidays"}]}, headers={"X-Api-Key": sk}).status_code == 403
    assert ext_client.post("/batch", json={"requests": [{"dataset": "holidays"}]}, headers={"X-Api-Key": key}).status_code == 200


def test_quick_key_setup_info_hashed_storage_and_bootstrap(ext_client, monkeypatch):
    r = ext_client.post("/keys/quick")
    assert r.status_code == 200
    d = r.json()["data"]
    key = d["key"]
    assert key.startswith("nepse_")
    assert d["scopes"] == ["*"]
    assert d["keyPrefix"] == key[:12]
    assert "testserver" in d["baseUrl"]
    assert key in d["curlExample"] and key in d["explorerUrl"] and key in d["queryExample"]
    assert d["env"] == f"NEPSE_API_KEY={key}"
    assert "Save this key now" in d["createdNote"]
    assert ext_client.post("/keys/quick", json={"bogus": 1}).status_code == 400
    assert ext_client.post("/keys/quick", content="bad", headers={"content-type": "application/json"}).status_code == 400

    # Raw key is not stored in the JSON file; list/me only expose prefix.
    key_file = Path(get_settings().cache_dir) / "api_keys.json"
    text = key_file.read_text()
    assert key not in text and '"keyHash"' in text
    listed = ext_client.get("/keys").json()["data"]["keys"][0]
    assert listed["keyPrefix"] == key[:12] and "key" not in listed and "keyHash" not in listed
    me = ext_client.get("/keys/me", headers={"X-Api-Key": key}).json()["data"]
    assert "key" not in me and "keyHash" not in me
    # The key itself still verifies from its hash.
    assert ext_client.get("/raw/market-status", headers={"X-Api-Key": key}).status_code == 200

    # Public setup metadata.
    r = ext_client.get("/setup")
    assert r.status_code == 200
    s = r.json()["data"]
    assert s["quickKey"]["url"].endswith("/keys/quick")
    assert "X-Api-Key" in s["auth"]["headers"][0]
    assert s["auth"]["envBootstrap"] == "NEPSE_BOOTSTRAP_KEY"
    assert s["keyManagement"]["scopes"]["universal"] == "*"

    # Env bootstrap seeds an idempotent ready-to-use universal key.
    boot = "nepse_bootstrap_test_1234567890"
    before = len(ext_client.get("/keys").json()["data"]["keys"])
    monkeypatch.setattr(get_settings(), "bootstrap_key", boot)
    assert ext_client.get("/keys/me", headers={"X-Api-Key": boot}).status_code == 200
    assert len(ext_client.get("/keys").json()["data"]["keys"]) == before + 1
    assert ext_client.get("/raw/market-status", headers={"X-Api-Key": boot}).status_code == 200
    assert len(ext_client.get("/keys").json()["data"]["keys"]) == before + 1  # idempotent


def test_api_key_types_catalogue_and_typed_issue(ext_client):
    # Public catalogue of key types.
    r = ext_client.get("/keys/types")
    assert r.status_code == 200
    data = r.json()["data"]
    ids = {t["type"] for t in data["types"]}
    assert {"universal", "standard", "v1", "v2", "raw", "research", "trial"} <= ids
    v2_info = next(t for t in data["types"] if t["type"] == "v2")
    assert v2_info["scopes"] == ["v2:*"]
    assert v2_info["rateLimitPerMinute"] == 120
    assert v2_info["expiresInDays"] is None
    assert ext_client.get("/keys/types/v2").json()["data"]["type"] == "v2"
    assert ext_client.get("/keys/types/sharehub").json()["data"]["type"] == "v1"
    assert ext_client.get("/keys/types/nope").status_code == 404

    # Quick issue by type: v1 key is scoped to normalized V1 endpoints.
    r = ext_client.post("/keys/quick", json={"type": "v1"})
    assert r.status_code == 200
    v1 = r.json()["data"]
    assert v1["keyType"] == "v1"
    assert v1["scopes"] == ["nepse:*"]
    assert v1["rateLimitPerMinute"] == 120
    assert "/data/api/v1/nepse-data/" in v1["curlExample"]
    h1 = {"X-Api-Key": v1["key"]}
    assert ext_client.get("/data/api/v1/nepse-data/my-ip", headers=h1).status_code == 200
    assert ext_client.get("/raw/market-status", headers=h1).status_code == 403

    # Raw key can only call raw pass-through datasets.
    r = ext_client.post("/keys/quick", json={"type": "raw", "name": "pipeline"})
    raw = r.json()["data"]
    assert raw["keyType"] == "raw" and raw["scopes"] == ["raw:*"]
    hr = {"X-Api-Key": raw["key"]}
    assert ext_client.get("/raw/market-status", headers=hr).status_code == 200
    assert ext_client.get("/data/api/v1/nepse-data/my-ip", headers=hr).status_code == 403

    # Trial/research presets include automatic expiry and limits.
    r = ext_client.post("/keys/quick", json={"type": "trial"})
    trial = r.json()["data"]
    assert trial["keyType"] == "trial"
    assert trial["rateLimitPerMinute"] == 60
    assert trial["expiresAt"] is not None
    r = ext_client.post("/keys/quick", json={"type": "research"})
    research = r.json()["data"]
    assert research["keyType"] == "research"
    assert research["rateLimitPerMinute"] == 120
    assert research["expiresAt"] is not None

    # Per-field overrides still win over the preset.
    r = ext_client.post("/keys/quick", json={
        "type": "trial", "name": "override", "rateLimitPerMinute": 5, "expiresInDays": 2,
    })
    over = r.json()["data"]
    assert over["keyType"] == "trial"
    assert over["rateLimitPerMinute"] == 5
    assert over["expiresAt"] is not None
    r = ext_client.post("/keys/quick", json={"type": "bogus"})
    assert r.status_code == 400

    # Admin create + type switch via PATCH applies the preset.
    r = ext_client.post("/keys", json={"type": "research", "name": "research-admin"})
    rec = r.json()["data"]
    assert rec["keyType"] == "research" and rec["rateLimitPerMinute"] == 120
    r = ext_client.patch(f"/keys/{rec['id']}", json={"type": "v2"})
    upd = r.json()["data"]
    assert upd["keyType"] == "v2"
    assert upd["scopes"] == ["v2:*"]
    assert upd["rateLimitPerMinute"] == 120
    assert upd["expiresAt"] is None
    # Direct field patch marks the key as custom.
    r = ext_client.patch(f"/keys/{rec['id']}", json={"rateLimitPerMinute": 0})
    assert r.json()["data"]["keyType"] == "custom"
    assert ext_client.post("/keys", json={"type": "bogus"}).status_code == 400

    # Setup metadata exposes the type catalogue and keeps legacy keys working.
    s = ext_client.get("/setup").json()["data"]
    assert s["keyManagement"]["types"] == "GET /keys/types"
    assert any(t["type"] == "v2" for t in s["keyTypes"])
    assert s["quickKey"]["body"] == {"type": "universal"}


def test_quick_key_public_with_admin_key_and_ip_limit(ext_client, monkeypatch):
    from app.routers import api_keys as keys_router
    keys_router._quick_windows.clear()
    settings = get_settings()
    monkeypatch.setattr(settings, "admin_key", "admin-secret")
    monkeypatch.setattr(settings, "quick_rate_per_hour", 2)
    # Website flow works even when admin key is set; no X-Admin-Key required.
    assert ext_client.post("/keys/quick", json={"type": "trial"}).status_code == 200
    assert ext_client.post("/keys/quick", json={"type": "trial"}).status_code == 200
    r = ext_client.post("/keys/quick", json={"type": "trial"})
    assert r.status_code == 429
    assert r.json()["code"] == "RATE_LIMITED"
    assert int(r.headers["retry-after"]) >= 1
    # Admin header bypasses the per-IP issuance cap.
    r = ext_client.post("/keys/quick", json={"type": "trial"}, headers={"X-Admin-Key": "admin-secret"})
    assert r.status_code == 200


def test_optional_per_key_rate_limit(ext_client):
    r = ext_client.post("/keys", json={"name": "limited", "scopes": ["*"], "rateLimitPerMinute": 2})
    assert r.status_code == 200
    rec = r.json()["data"]
    assert rec["rateLimitPerMinute"] == 2
    h = {"X-Api-Key": rec["key"]}
    r1 = ext_client.get("/raw/market-status", headers=h)
    assert r1.status_code == 200
    assert r1.headers["x-ratelimit-limit"] == "2"
    assert r1.headers["x-ratelimit-remaining"] == "1"
    r2 = ext_client.get("/raw/market-status", headers=h)
    assert r2.status_code == 200
    assert r2.headers["x-ratelimit-remaining"] == "0"
    r3 = ext_client.get("/raw/market-status", headers=h)
    assert r3.status_code == 429
    assert r3.json()["code"] == "RATE_LIMITED"
    assert r3.headers.get("retry-after") == "60"
    # Update limit and validate.
    assert ext_client.patch(f"/keys/{rec['id']}", json={"rateLimitPerMinute": 0}).status_code == 200
    assert ext_client.get("/raw/market-status", headers=h).status_code == 200
    assert ext_client.post("/keys", json={"rateLimitPerMinute": -1}).status_code == 400


def test_daily_key_limit_headers_and_override(ext_client):
    r = ext_client.post("/keys", json={"name": "daily", "scopes": ["*"], "dailyLimit": 2})
    assert r.status_code == 200
    rec = r.json()["data"]
    assert rec["dailyLimit"] == 2
    h = {"X-Api-Key": rec["key"]}

    r1 = ext_client.get("/raw/market-status", headers=h)
    assert r1.status_code == 200
    assert r1.headers["x-ratelimit-day-limit"] == "2"
    assert r1.headers["x-ratelimit-day-remaining"] == "1"

    r2 = ext_client.get("/raw/market-status", headers=h)
    assert r2.status_code == 200
    assert r2.headers["x-ratelimit-day-remaining"] == "0"

    r3 = ext_client.get("/raw/market-status", headers=h)
    assert r3.status_code == 429
    assert r3.json()["code"] == "RATE_LIMITED"
    assert "daily limit exceeded" in r3.json()["message"]
    assert int(r3.headers["retry-after"]) >= 1
    assert r3.headers["x-ratelimit-day-remaining"] == "0"

    # Presets expose daily caps and PATCH can clear/change them.
    types = {t["type"]: t for t in ext_client.get("/keys/types").json()["data"]["types"]}
    assert types["universal"]["dailyLimit"] == 0
    assert types["standard"]["dailyLimit"] == 50000
    assert types["trial"]["dailyLimit"] == 1000
    assert ext_client.patch(f"/keys/{rec['id']}", json={"dailyLimit": 0}).status_code == 200
    assert ext_client.get("/raw/market-status", headers=h).status_code == 200
    assert ext_client.post("/keys", json={"dailyLimit": -1}).status_code == 400
    assert ext_client.post("/keys", json={"dailyLimit": 10000001}).status_code == 400
    r = ext_client.post("/keys", json={"type": "trial"})
    assert r.json()["data"]["dailyLimit"] == 1000
    r = ext_client.post("/keys", json={"type": "trial", "dailyLimit": 5})
    assert r.json()["data"]["dailyLimit"] == 5


# ------------------------------------------------------------------ batch ---
def test_batch_fetches_concurrently_with_per_item_errors(ext_client):
    body = {
        "requests": [
            {"dataset": "market-status"},
            {"dataset": "company-profile", "path": "NABIL", "label": "profile"},
            {"dataset": "stock-news", "params": {"companySymbol": "NABIL", "limit": 2}},
            {"dataset": "dividends", "params": {"Symbol": "NABIL", "Page": 1, "Size": 2, "ListedStocksOnly": True}},
            {
                "dataset": "fundamental-selected-quarters",
                "body": {"quarterFiscalYears": [{"symbol": "NABIL", "quarter": "q1", "fiscalYear": "083/084"}]},
            },
            {"dataset": "not-a-dataset"},
            {"dataset": "dividends", "params": {"Bogus": 1}},
            {"dataset": "dividends", "params": {"Symbol": [{"bad": 1}]}},
        ]
    }
    r = ext_client.post("/batch", json=body)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["count"] == 8
    assert d["ok"] == 5 and d["failed"] == 3
    assert [x["index"] for x in d["results"]] == list(range(8))
    results = d["results"]
    assert results[0]["ok"] is True and results[0]["data"]["extraTop"] == "kept"
    assert results[1]["label"] == "profile" and results[1]["data"]["extraSection"] == {"kept": True}
    assert dict(results[2]["data"]["content"][0]) == {"symbol": "NABIL", "extra": "kept", "label": "raw-stock-news"}
    assert results[4]["ok"] is True and results[4]["data"][0]["eps"] == 25.5
    assert results[5]["ok"] is False and results[5]["code"] == "NOT_FOUND"
    assert results[6]["ok"] is False and results[6]["code"] == "INVALID_PARAM"
    assert results[7]["ok"] is False and results[7]["code"] == "INVALID_PARAM"
    # 5 successful requests hit upstream (each one once)
    assert len(ext_client.calls) == 5
    # Bool and list params are passed upstream correctly
    div_call = next(c for c in ext_client.calls if c["label"] == "raw-dividends" and c["url"].endswith("/dividend"))
    assert dict(div_call["params"]) == {"Symbol": "NABIL", "Page": 1, "Size": 2, "ListedStocksOnly": "true"}

    # Duplicate items share the cached upstream fetch (single request each).
    get_cache().clear()
    before = len(ext_client.calls)
    r = ext_client.post("/batch", json={"requests": [
        {"dataset": "market-status"},
        {"dataset": "market-status"},
        {"dataset": "stock-actions-codes"},
        {"dataset": "stock-actions-codes"},
    ]})
    d = r.json()["data"]
    assert d["ok"] == 4 and all(x["ok"] for x in d["results"])
    assert len(ext_client.calls) == before + 2

    # Request-shape validation
    assert ext_client.post("/batch", json={"requests": []}).status_code == 400
    r = ext_client.post("/batch", json={"requests": [{}]})
    assert r.status_code == 200
    assert r.json()["data"]["results"][0]["code"] == "INVALID_PARAM"
    assert ext_client.post("/batch", json={"requests": ["bad"]}).status_code == 400
    assert ext_client.post("/batch", json={"requests": [{"dataset": "market-status", "bogus": 1}]}).status_code == 400
    assert ext_client.post("/batch", json={"requests": [{"dataset": "market-status"}], "x": 1}).status_code == 400
    assert ext_client.post("/batch", json={"requests": [{"dataset": "market-status"}] * 51}).status_code == 400
    assert ext_client.post("/batch", content="not json", headers={"content-type": "application/json"}).status_code == 400


# ---------------------------------------------------------------- bundles ---
def test_stock_bundle_quotes_and_all_sections(ext_client):
    r = ext_client.get("/bundle/stock/nabil")
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["symbol"] == "NABIL"
    assert d["requested"] == 13 and d["ok"] == 13 and d["failed"] == 0
    assert d["errors"] == {}
    assert d["quote"]["symbol"] == "NABIL" and d["quote"]["extraQuote"] == "kept"
    assert d["profile"]["extraSection"] == {"kept": True}
    assert d["fundamentals"]["extraTop"] == "kept"
    assert d["news"]["content"][0]["extra"] == "kept"
    assert d["priceHistory"]["extraTop"] == "kept"
    assert "generatedAt" in d and "marketOpen" in d and "elapsedMs" in d
    # Price-history params map correctly
    hist_call = next(c for c in ext_client.calls if c["label"] == "raw-price-history")
    assert dict(hist_call["params"]) == {"Symbol": "NABIL", "Page": 1, "Size": 100}

    assert ext_client.get("/bundle/stock/BAD%20SYMBOL").status_code == 400


def test_stock_bundle_partial_failure(ext_client):
    ext_client.fake_state["fail"] = ["/technical-analysis/technical-ratings"]
    r = ext_client.get("/bundle/stock/NABIL")
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["requested"] == 13 and d["ok"] == 12 and d["failed"] == 1
    assert d["technicalRatings"] is None
    assert d["errors"]["technicalRatings"]["code"] == "UPSTREAM_500"
    assert d["profile"]["extraSection"] == {"kept": True}


def test_market_and_everything_bundles(ext_client):
    r = ext_client.get("/bundle/market?duration=1W")
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["duration"] == "1W"
    assert d["requested"] == 9 and d["ok"] == 9 and d["failed"] == 0
    for k in ("marketStatus", "homeSnapshot", "indices", "indexHistoryNepse",
              "topGainers", "topLosers", "circuitSetup", "highLow52w", "unusualTrades"):
        assert k in d and d[k] is not None
    assert ext_client.get("/bundle/market?duration=9M").status_code == 400

    r = ext_client.get("/bundle/everything")
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["requested"] == 43 and d["ok"] == 43 and d["failed"] == 0
    assert len(d["sections"]) == 43 and d["errors"] == {}
    assert d["sections"]["market-status"]["extraTop"] == "kept"
    assert d["sections"]["fundamental-selected-quarters"][0]["eps"] == 25.5

    r = ext_client.get("/bundle/everything?ids=market-status,stock-news")
    d = r.json()["data"]
    assert d["requested"] == 2 and list(d["sections"].keys()) == ["market-status", "stock-news"]
    assert ext_client.get("/bundle/everything?ids=market-status,nope").status_code == 400


# -------------------------------------------------------------- analytics ---
def _synthetic_history(n: int = 60) -> list[dict]:
    base = date.today() - timedelta(days=n - 1)
    rows = []
    for i in range(n):
        c = 100.0 + i
        rows.append({
            "date": (base + timedelta(days=i)).strftime("%Y-%m-%d"),
            "open": c - 0.5,
            "high": c + 1.0,
            "low": c - 1.0,
            "close": c,
            "volume": 1000 + i * 10,
            "transactions": 10 + i,
            "turnover": c * (1000 + i * 10),
            "change": 1.0,
            "changePercent": 0.5,
        })
    return list(reversed(rows))  # source is newest-first, engine sorts ascending


def test_compute_indicators_pure():
    out = compute_indicators(_synthetic_history(60), time="ALL")
    assert out["time"] == "ALL"
    assert out["sourceCount"] == 60 and out["count"] == 60
    assert out["asOf"] == date.today().strftime("%Y-%m-%d")
    last = out["rows"][-1]
    assert last["close"] == 159.0
    assert last["sma20"] == pytest.approx(149.5)
    assert last["sma50"] == pytest.approx(134.5)
    assert last["sma200"] is None
    assert last["rsi14"] == 100.0
    assert last["macd"] is not None and last["macdSignal"] is not None
    assert last["bollingerUpper"] > last["bollingerMiddle"] > last["bollingerLower"]
    assert last["atr14"] == pytest.approx(2.0)
    assert last["volumeSma20"] is not None
    assert out["signals"]["trend"] == "bullish"
    assert out["signals"]["rsi"] == "overbought"
    assert out["signals"]["aboveSma50"] is True
    assert out["latest"]["periodReturnPct"] is not None
    assert all(last[k] is not None for k in ("sma20", "sma50", "macd", "rsi14", "bollingerUpper", "atr14"))

    # Time window filters output rows but indicators still use full history.
    m = compute_indicators(_synthetic_history(60), time="1M")
    assert 28 <= m["count"] <= 32
    assert m["sourceCount"] == 60
    assert m["rows"][-1]["sma50"] is not None
    assert compute_indicators([], time="ALL")["rows"] == []


def test_analytics_indicators_endpoint(ext_client, monkeypatch):
    from app.routers import analytics as analytics_router

    history = _synthetic_history(60)

    async def fake_history(symbol):
        return history if symbol == "NABIL" else []

    monkeypatch.setattr(analytics_router, "price_history", fake_history)

    r = ext_client.get("/analytics/indicators/nabil?time=ALL")
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["symbol"] == "NABIL"
    assert d["sourceCount"] == 60 and len(d["rows"]) == 60
    assert "sma20" in d["rows"][-1] and d["signals"]["trend"] == "bullish"

    assert ext_client.get("/analytics/indicators/NABIL?time=1M").status_code == 200
    assert ext_client.get("/analytics/indicators/NABIL?time=9Y").status_code == 400
    assert ext_client.get("/analytics/indicators/NOPE").status_code == 400
    assert ext_client.get("/analytics/indicators/BAD%20SYMBOL").status_code == 400


# ------------------------------------------------------------ efficiency ---
def test_gzip_compression(ext_client):
    r = ext_client.get("/catalog", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200
    assert r.headers.get("content-encoding") == "gzip"
    assert r.json()["data"]["count"] == 43
    assert "extras" in r.json()["data"]
