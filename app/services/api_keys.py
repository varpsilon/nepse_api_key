"""Production-ready flexible API key store.

* Keys are stored **hashed** (SHA-256) with a short visible prefix; the secret
  is returned only on create / rotate.
* Optional scopes, expiry, per-key optional rate limits and rotation.
* Keys persist as JSON under the cache dir (or ``NEPSE_KEY_FILE``) so generated
  keys survive restarts.
* ``NEPSE_BOOTSTRAP_KEY`` seeds a ready-to-use universal key on startup: set one
  env var and the key works immediately.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ..config import get_settings
from ..envelope import now_utc_iso
from ..errors import ApiError

_SCOPE_RE = re.compile(r"^[A-Za-z0-9_.*:-]{1,80}$")
_KEY_PREFIX = "nepse_"
_PUBLIC_FIELDS_SKIP = {"keyHash", "key"}

# Named key presets. A type bundles scopes + optional per-minute limit + optional
# expiry so clients can request a ready-made key with one field. Individual
# fields still override the preset, keeping the key system fully flexible.
KEY_TYPES: dict[str, dict] = {
    "universal": {
        "type": "universal",
        "label": "Universal",
        "description": "All endpoints (V1, V2, raw, batch, bundles, analytics) with no per-key minute or daily cap.",
        "scopes": ["*"],
        "rateLimitPerMinute": 0,
        "dailyLimit": 0,
        "expiresInDays": None,
        "bestFor": "Local apps, notebooks, trusted internal jobs.",
        "examplePath": "/raw/market-status",
    },
    "standard": {
        "type": "standard",
        "label": "Standard",
        "description": "All endpoints with fair-use caps: 180 requests/minute and 50,000/day.",
        "scopes": ["*"],
        "rateLimitPerMinute": 180,
        "dailyLimit": 50000,
        "expiresInDays": None,
        "bestFor": "Websites and production apps with shared traffic.",
        "examplePath": "/raw/market-status",
    },
    "v1": {
        "type": "v1",
        "label": "ShareHub V1 compatible",
        "description": "ShareHub-compatible normalized API under /data/api/v1/nepse-data only; 120/minute and 20,000/day.",
        "scopes": ["nepse:*"],
        "rateLimitPerMinute": 120,
        "dailyLimit": 20000,
        "expiresInDays": None,
        "bestFor": "Drop-in ShareHub V1 replacements or migrations.",
        "examplePath": "/data/api/v1/nepse-data/market",
    },
    "v2": {
        "type": "v2",
        "label": "V2 analytics & streaming",
        "description": "V2 root API: market, stocks, indices, brokers, floorsheet, screener, indicators, analytics and WebSockets; 120/minute and 20,000/day.",
        "scopes": ["v2:*"],
        "rateLimitPerMinute": 120,
        "dailyLimit": 20000,
        "expiresInDays": None,
        "bestFor": "Dashboards, screening tools, technical analysis and WS clients.",
        "examplePath": "/market/status",
    },
    "raw": {
        "type": "raw",
        "label": "Raw datasets",
        "description": "Raw pass-through datasets under /raw/{dataset} only; 120/minute and 20,000/day.",
        "scopes": ["raw:*"],
        "rateLimitPerMinute": 120,
        "dailyLimit": 20000,
        "expiresInDays": None,
        "bestFor": "Data pipelines and field-level dataset explorers.",
        "examplePath": "/raw/market-status",
    },
    "research": {
        "type": "research",
        "label": "Research (30 days)",
        "description": "All endpoints with 120/minute, 5,000/day and automatic 30-day expiry.",
        "scopes": ["*"],
        "rateLimitPerMinute": 120,
        "dailyLimit": 5000,
        "expiresInDays": 30,
        "bestFor": "Temporary analyst or research-agent access.",
        "examplePath": "/raw/market-status",
    },
    "trial": {
        "type": "trial",
        "label": "Trial (7 days)",
        "description": "All endpoints with 60/minute, 1,000/day and automatic 7-day expiry.",
        "scopes": ["*"],
        "rateLimitPerMinute": 60,
        "dailyLimit": 1000,
        "expiresInDays": 7,
        "bestFor": "Evaluations, demos and onboarding.",
        "examplePath": "/raw/market-status",
    },
}
_KEY_TYPE_ALIASES = {
    "all": "universal",
    "default": "universal",
    "sharehub": "v1",
    "nepse": "v1",
    "nepse-v1": "v1",
    "v1-compatible": "v1",
    "v2-api": "v2",
    "raw-data": "raw",
    "analyst": "research",
    "analysis": "research",
    "trial-key": "trial",
    "free": "trial",
}


def normalize_key_type(value: Any) -> str | None:
    """Validate/normalize a key-type name. ``None`` means unspecified."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ApiError(400, "INVALID_PARAM", "type must be a string")
    s = value.strip().lower().replace("_", "-").replace(" ", "-")
    if not s:
        return None
    s = _KEY_TYPE_ALIASES.get(s, s)
    if s not in KEY_TYPES:
        opts = ", ".join(KEY_TYPES)
        raise ApiError(400, "INVALID_PARAM", f"type must be one of: {opts}")
    return s


def key_type_public(key_type: str) -> dict | None:
    preset = KEY_TYPES.get(str(key_type or ""))
    if preset is None:
        return None
    return {
        "type": preset["type"],
        "label": preset["label"],
        "description": preset["description"],
        "scopes": list(preset["scopes"]),
        "rateLimitPerMinute": preset["rateLimitPerMinute"],
        "dailyLimit": preset["dailyLimit"],
        "expiresInDays": preset["expiresInDays"],
        "bestFor": preset["bestFor"],
        "examplePath": preset["examplePath"],
    }


def all_key_types() -> list[dict]:
    return [key_type_public(k) for k in KEY_TYPES]  # type: ignore[misc]


def _now_dt() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _hash_key(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _normalize_scopes(scopes: Any) -> list[str]:
    if scopes is None:
        return ["*"]
    if isinstance(scopes, str):
        raw = scopes.strip()
        if not raw:
            raise ApiError(400, "INVALID_SCOPE", "scopes cannot be empty")
        parts = [p.strip() for p in raw.split(",")]
    elif isinstance(scopes, (list, tuple)):
        parts = [str(p).strip() for p in scopes]
    else:
        raise ApiError(400, "INVALID_SCOPE", "scopes must be a string or array of strings")
    out: list[str] = []
    for p in parts:
        if not p:
            continue
        if not _SCOPE_RE.match(p):
            raise ApiError(400, "INVALID_SCOPE", f"Invalid scope '{p}'")
        if p not in out:
            out.append(p)
    if not out:
        raise ApiError(400, "INVALID_SCOPE", "scopes cannot be empty")
    return out


def _validate_name(name: Any) -> str:
    if name is None:
        return "universal"
    if not isinstance(name, str):
        raise ApiError(400, "INVALID_PARAM", "name must be a string")
    v = name.strip()
    if not v:
        raise ApiError(400, "INVALID_PARAM", "name cannot be empty")
    if len(v) > 80:
        raise ApiError(400, "INVALID_PARAM", "name is too long (max 80 chars)")
    if any(ord(c) < 32 for c in v):
        raise ApiError(400, "INVALID_PARAM", "name contains an invalid character")
    return v


def _validate_days(days: Any) -> int | None:
    if days is None:
        return None
    if isinstance(days, bool) or not isinstance(days, (int, float, str)):
        raise ApiError(400, "INVALID_PARAM", "expiresInDays must be an integer")
    try:
        n = int(days)
    except Exception:
        raise ApiError(400, "INVALID_PARAM", "expiresInDays must be an integer")
    if n < 1 or n > 3650:
        raise ApiError(400, "INVALID_PARAM", "expiresInDays must be between 1 and 3650")
    return n


def _expiry_from_days(days: int | None) -> str | None:
    if days is None:
        return None
    return _iso(_now_dt() + timedelta(days=days))


def _validate_rate(v: Any) -> int:
    if v is None:
        return 0
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        raise ApiError(400, "INVALID_PARAM", "rateLimitPerMinute must be an integer")
    try:
        n = int(v)
    except Exception:
        raise ApiError(400, "INVALID_PARAM", "rateLimitPerMinute must be an integer")
    if n < 0 or n > 1_000_000:
        raise ApiError(400, "INVALID_PARAM", "rateLimitPerMinute must be between 0 and 1000000")
    return n


def _validate_daily(v: Any) -> int:
    if v is None:
        return 0
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        raise ApiError(400, "INVALID_PARAM", "dailyLimit must be an integer")
    try:
        n = int(v)
    except Exception:
        raise ApiError(400, "INVALID_PARAM", "dailyLimit must be an integer")
    if n < 0 or n > 10_000_000:
        raise ApiError(400, "INVALID_PARAM", "dailyLimit must be between 0 and 10000000")
    return n


def public_record(rec: dict, *, key: str | None = None) -> dict:
    out = {k: v for k, v in rec.items() if k not in _PUBLIC_FIELDS_SKIP}
    out.setdefault("rateLimitPerMinute", 0)
    out.setdefault("dailyLimit", 0)
    if key is not None:
        out["key"] = key
    return out


class ApiKeyStore:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.RLock()
        self._keys: dict[str, dict] = {}
        self._lookup: dict[str, str] = {}
        self._windows: dict[str, deque[float]] = defaultdict(deque)
        self._last_usage_save = 0.0
        self._loaded = False
        self._load()

    def _load(self) -> None:
        with self._lock:
            self._keys = {}
            self._lookup = {}
            migrated = False
            if self.path.exists():
                try:
                    raw = json.loads(self.path.read_text(encoding="utf-8"))
                    rows = raw.get("keys", raw) if isinstance(raw, dict) else raw
                    if isinstance(rows, list):
                        for rec in rows:
                            if not isinstance(rec, dict) or not rec.get("id"):
                                continue
                            raw_key = rec.pop("key", None) if isinstance(rec.get("key"), str) else None
                            if raw_key and not rec.get("keyHash"):
                                rec["keyHash"] = _hash_key(raw_key)
                                rec["keyPrefix"] = raw_key[:12]
                                migrated = True
                            if not rec.get("keyHash"):
                                continue
                            rec.setdefault("keyPrefix", "")
                            rec.setdefault("scopes", ["*"])
                            rec.setdefault("active", True)
                            rec.setdefault("expiresAt", None)
                            rec.setdefault("createdAt", now_utc_iso())
                            rec.setdefault("lastUsedAt", None)
                            rec.setdefault("usageCount", 0)
                            rec.setdefault("rateLimitPerMinute", 0)
                            rec.setdefault("dailyLimit", 0)
                            rec.setdefault("dayUsageDate", None)
                            rec.setdefault("dayUsageCount", 0)
                            rec.setdefault(
                                "keyType",
                                "universal"
                                if rec.get("scopes") == ["*"]
                                and not rec.get("expiresAt")
                                and not int(rec.get("rateLimitPerMinute") or 0)
                                else "custom",
                            )
                            rec.pop("key", None)
                            self._keys[str(rec["id"])] = rec
                            self._lookup[str(rec["keyHash"])] = str(rec["id"])
                except Exception:
                    # A corrupt file should not break the API; start fresh.
                    self._keys = {}
                    self._lookup = {}
            self._loaded = True
            if migrated:
                self._save()

    def _save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(self.path.name + ".tmp")
            payload = {"version": 2, "keys": list(self._keys.values())}
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            try:
                os.chmod(tmp, 0o600)
            except Exception:
                pass
            os.replace(tmp, self.path)

    def _new_id(self) -> str:
        while True:
            key_id = "key_" + secrets.token_hex(5)
            if key_id not in self._keys:
                return key_id

    def _new_key(self) -> str:
        while True:
            key_value = _KEY_PREFIX + secrets.token_urlsafe(32)
            if _hash_key(key_value) not in self._lookup:
                return key_value

    def _insert(
        self,
        raw_key: str,
        *,
        name: str,
        scopes: list[str],
        expires_at: str | None,
        rate_limit: int,
        daily_limit: int = 0,
        key_type: str = "custom",
        key_id: str | None = None,
    ) -> dict:
        kid = key_id or self._new_id()
        digest = _hash_key(raw_key)
        rec = {
            "id": kid,
            "keyHash": digest,
            "keyPrefix": raw_key[:12],
            "name": name,
            "keyType": key_type,
            "scopes": scopes,
            "active": True,
            "createdAt": now_utc_iso(),
            "expiresAt": expires_at,
            "lastUsedAt": None,
            "usageCount": 0,
            "rateLimitPerMinute": rate_limit,
            "dailyLimit": daily_limit,
            "dayUsageDate": None,
            "dayUsageCount": 0,
        }
        self._keys[kid] = rec
        self._lookup[digest] = kid
        self._save()
        return public_record(rec, key=raw_key)

    def count(self) -> int:
        with self._lock:
            return len(self._keys)

    def list(self) -> list[dict]:
        with self._lock:
            rows = [public_record(r) for r in self._keys.values()]
        rows.sort(key=lambda r: str(r.get("createdAt") or ""), reverse=True)
        return rows

    def get(self, key_id: str) -> dict | None:
        with self._lock:
            rec = self._keys.get(key_id)
            return public_record(rec) if rec else None

    def create(
        self,
        *,
        name: Any = None,
        scopes: Any = None,
        expires_in_days: Any = None,
        rate_limit_per_minute: Any = None,
        daily_limit: Any = None,
        key_type: Any = None,
    ) -> dict:
        kt = normalize_key_type(key_type)
        if kt is None:
            kt = "custom" if scopes is not None else "universal"
        if kt == "custom":
            sc = _normalize_scopes(scopes)
            exp = _expiry_from_days(_validate_days(expires_in_days))
            rate = _validate_rate(rate_limit_per_minute)
            daily = _validate_daily(daily_limit)
        else:
            preset = KEY_TYPES[kt]
            sc = _normalize_scopes(scopes if scopes is not None else preset["scopes"])
            rate = _validate_rate(
                rate_limit_per_minute if rate_limit_per_minute is not None else preset["rateLimitPerMinute"]
            )
            daily = _validate_daily(
                daily_limit if daily_limit is not None else preset["dailyLimit"]
            )
            days = _validate_days(
                expires_in_days if expires_in_days is not None else preset["expiresInDays"]
            )
            exp = _expiry_from_days(days)
        nm = _validate_name(name if name is not None else (kt if kt != "custom" else "universal"))
        with self._lock:
            return self._insert(
                self._new_key(), name=nm, scopes=sc, expires_at=exp, rate_limit=rate,
                daily_limit=daily, key_type=kt
            )

    def ensure_value(
        self,
        raw_key: str,
        *,
        name: str = "bootstrap",
        scopes: Any = None,
        expires_in_days: Any = None,
        rate_limit_per_minute: Any = None,
        daily_limit: Any = None,
        key_type: Any = None,
    ) -> dict:
        """Idempotently seed a key from a known secret (e.g. env bootstrap)."""
        value = str(raw_key).strip()
        if not value:
            raise ApiError(400, "INVALID_PARAM", "API key value is required")
        digest = _hash_key(value)
        kt = normalize_key_type(key_type)
        if kt is None:
            kt = "custom" if scopes is not None else "universal"
        if kt == "custom":
            sc = _normalize_scopes(scopes)
            exp = _expiry_from_days(_validate_days(expires_in_days))
            rate = _validate_rate(rate_limit_per_minute)
            daily = _validate_daily(daily_limit)
        else:
            preset = KEY_TYPES[kt]
            sc = _normalize_scopes(scopes if scopes is not None else preset["scopes"])
            rate = _validate_rate(
                rate_limit_per_minute if rate_limit_per_minute is not None else preset["rateLimitPerMinute"]
            )
            daily = _validate_daily(
                daily_limit if daily_limit is not None else preset["dailyLimit"]
            )
            days = _validate_days(
                expires_in_days if expires_in_days is not None else preset["expiresInDays"]
            )
            exp = _expiry_from_days(days)
        with self._lock:
            existing_id = self._lookup.get(digest)
            if existing_id and existing_id in self._keys:
                return public_record(self._keys[existing_id], key=value)
            return self._insert(
                value,
                name=_validate_name(name),
                scopes=sc,
                expires_at=exp,
                rate_limit=rate,
                daily_limit=daily,
                key_type=kt,
            )

    def update(self, key_id: str, patch: dict) -> dict:
        if not isinstance(patch, dict):
            raise ApiError(400, "INVALID_PARAM", "Request body must be a JSON object")
        allowed = {"name", "scopes", "active", "expiresInDays", "rateLimitPerMinute", "dailyLimit", "type", "keyType"}
        extra = [k for k in patch if k not in allowed]
        if extra:
            raise ApiError(400, "INVALID_PARAM", f"Unknown field(s): {', '.join(map(str, extra))}")
        kt_req = normalize_key_type(
            patch.get("type") if patch.get("type") is not None else patch.get("keyType")
        )
        with self._lock:
            rec = self._keys.get(key_id)
            if rec is None:
                raise ApiError(404, "NOT_FOUND", f"Unknown API key '{key_id}'")
            if kt_req:
                preset = KEY_TYPES[kt_req]
                rec["keyType"] = kt_req
                rec["scopes"] = list(preset["scopes"])
                rec["rateLimitPerMinute"] = preset["rateLimitPerMinute"]
                rec["dailyLimit"] = preset["dailyLimit"]
                rec["expiresAt"] = _expiry_from_days(preset["expiresInDays"])
            if "name" in patch:
                rec["name"] = _validate_name(patch["name"])
            if "scopes" in patch:
                rec["scopes"] = _normalize_scopes(patch["scopes"])
            if "active" in patch:
                if not isinstance(patch["active"], bool):
                    raise ApiError(400, "INVALID_PARAM", "active must be true or false")
                rec["active"] = patch["active"]
            if "expiresInDays" in patch:
                v = patch["expiresInDays"]
                rec["expiresAt"] = None if v is None else _expiry_from_days(_validate_days(v))
            if "rateLimitPerMinute" in patch:
                rec["rateLimitPerMinute"] = _validate_rate(patch["rateLimitPerMinute"])
            if "dailyLimit" in patch:
                rec["dailyLimit"] = _validate_daily(patch["dailyLimit"])
            if not kt_req and any(k in patch for k in ("scopes", "expiresInDays", "rateLimitPerMinute", "dailyLimit")):
                rec["keyType"] = "custom"
            self._save()
            return public_record(rec)

    def rotate(self, key_id: str) -> dict:
        with self._lock:
            rec = self._keys.get(key_id)
            if rec is None:
                raise ApiError(404, "NOT_FOUND", f"Unknown API key '{key_id}'")
            old_hash = str(rec.get("keyHash") or "")
            new_value = self._new_key()
            new_hash = _hash_key(new_value)
            self._lookup.pop(old_hash, None)
            self._lookup[new_hash] = key_id
            rec["keyHash"] = new_hash
            rec["keyPrefix"] = new_value[:12]
            rec["rotatedAt"] = now_utc_iso()
            rec["lastUsedAt"] = None
            rec["usageCount"] = 0
            self._windows.pop(key_id, None)
            self._save()
            return public_record(rec, key=new_value)

    def delete(self, key_id: str) -> dict:
        with self._lock:
            rec = self._keys.pop(key_id, None)
            if rec is None:
                raise ApiError(404, "NOT_FOUND", f"Unknown API key '{key_id}'")
            self._lookup.pop(str(rec.get("keyHash") or ""), None)
            self._windows.pop(key_id, None)
            self._save()
            return public_record(rec)

    def verify(self, raw: str | None) -> dict | None:
        if not raw:
            return None
        value = str(raw).strip()
        if not value:
            return None
        digest = _hash_key(value)
        now = _now_dt()
        with self._lock:
            key_id = self._lookup.get(digest)
            if not key_id:
                return None
            rec = self._keys.get(key_id)
            if rec is None:
                return None
            if not hmac.compare_digest(str(rec.get("keyHash") or ""), digest):
                return None
            if not rec.get("active", True):
                return None
            exp = rec.get("expiresAt")
            if exp:
                try:
                    exp_dt = datetime.fromisoformat(str(exp).replace("Z", "+00:00"))
                    if exp_dt.tzinfo is None:
                        exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                    if exp_dt <= now:
                        return None
                except Exception:
                    return None
            rec["usageCount"] = int(rec.get("usageCount") or 0) + 1
            rec["lastUsedAt"] = now_utc_iso()
            # Persist usage counters lazily (at most every 5 seconds).
            if time.time() - self._last_usage_save >= 5.0:
                self._save()
                self._last_usage_save = time.time()
            return public_record(rec)

    def check_rate(self, key_id: str, limit: int, *, window_seconds: float = 60.0) -> tuple[bool, int]:
        """Return (allowed, remaining) for an optional per-key rate limit."""
        if limit <= 0:
            return True, 0
        now = time.monotonic()
        with self._lock:
            q = self._windows[key_id]
            cutoff = now - window_seconds
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                return False, 0
            q.append(now)
            return True, max(0, limit - len(q))

    def check_limits(self, key_id: str, minute_limit: int, daily_limit: int = 0, *, window_seconds: float = 60.0):
        """Combined minute + UTC-day limit check.

        Returns ``(allowed, minute_remaining, day_remaining, reason)`` where
        reason is ``None``, ``"minute"`` or ``"daily"``.
        """
        now = time.monotonic()
        day = _now_dt().date().isoformat()
        with self._lock:
            rec = self._keys.get(key_id)
            if rec is not None:
                if rec.get("dayUsageDate") != day:
                    rec["dayUsageDate"] = day
                    rec["dayUsageCount"] = 0
                used = int(rec.get("dayUsageCount") or 0)
            else:
                used = 0
            if daily_limit > 0 and used >= daily_limit:
                return False, 0, 0, "daily"
            q = self._windows[key_id]
            cutoff = now - window_seconds
            while q and q[0] <= cutoff:
                q.popleft()
            if minute_limit > 0 and len(q) >= minute_limit:
                minute_remaining = 0
                return False, minute_remaining, max(0, daily_limit - used) if daily_limit > 0 else 0, "minute"
            if minute_limit > 0:
                q.append(now)
            minute_remaining = max(0, minute_limit - len(q)) if minute_limit > 0 else 0
            used += 1
            if rec is not None:
                rec["dayUsageCount"] = used
                if time.time() - self._last_usage_save >= 5.0:
                    self._save()
                    self._last_usage_save = time.time()
            day_remaining = max(0, daily_limit - used) if daily_limit > 0 else 0
            return True, minute_remaining, day_remaining, None


_store: ApiKeyStore | None = None
_store_path: str | None = None
_store_lock = threading.Lock()


def key_store_path() -> Path:
    s = get_settings()
    if s.key_file:
        return Path(s.key_file)
    return Path(s.cache_dir) / "api_keys.json"


def get_key_store() -> ApiKeyStore:
    global _store, _store_path
    with _store_lock:
        path = key_store_path()
        sp = str(path)
        if _store is None or _store_path != sp:
            _store = ApiKeyStore(path)
            _store_path = sp
        settings = get_settings()
        bootstrap = (getattr(settings, "bootstrap_key", "") or "").strip()
        if bootstrap:
            _store.ensure_value(bootstrap, name="bootstrap", scopes=["*"], key_type="universal")
        return _store


def reset_key_store() -> None:
    """Testing helper: drop the cached store so a new path is loaded."""
    global _store, _store_path
    with _store_lock:
        _store = None
        _store_path = None
