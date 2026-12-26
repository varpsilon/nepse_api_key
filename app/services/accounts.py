"""Developer account/auth service for the V2 root API."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from . import api_keys as key_store_mod
from . import api_keys as key_store

_ACCOUNTS_VERSION = 1


def _accounts_path():
    from ..config import get_settings
    s = get_settings()
    if s.key_file:
        p = Path(s.key_file).parent / "accounts.json"
    else:
        p = Path(s.cache_dir) / "accounts.json"
    return p


def _load():
    path = _accounts_path()
    try:
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("accounts"), list):
                return raw
    except Exception:
        pass
    return {"version": _ACCOUNTS_VERSION, "accounts": []}


def _save(data):
    path = _accounts_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    try:
        import os
        os.chmod(tmp, 0o600)
    except Exception:
        pass
    import os
    os.replace(tmp, path)


def _hash_password(password: str, salt: str | None = None):
    import hashlib
    if salt is None:
        salt = secrets.token_hex(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt.encode("utf-8"), n=16384, r=8, p=1, dklen=32)
    return salt, dk.hex()


def _verify_password(password: str, salt: str, expected_hex: str):
    import hashlib
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt.encode("utf-8"), n=16384, r=8, p=1, dklen=32)
    return hmac.compare_digest(dk.hex(), expected_hex)


def _new_account_id() -> str:
    return "acct_" + secrets.token_hex(5)


def _new_session_token() -> str:
    return "nepse_sess_" + secrets.token_urlsafe(32)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def register(*, email: str, password: str, name: str | None = None, company: str | None = None, plan: str = "free") -> dict:
    email = str(email or "").strip().lower()
    if not email or len(email) < 3 or "@" not in email:
        from ..errors import ApiError
        raise ApiError(400, "INVALID_PARAM", "email is required and must look like an email")
    if not password or len(password) < 8:
        from ..errors import ApiError
        raise ApiError(400, "INVALID_PARAM", "password must be at least 8 characters")
    data = _load()
    for acct in data.get("accounts") or []:
        if (acct.get("email") or "").lower() == email:
            from ..errors import ApiError
            raise ApiError(409, "CONFLICT", "Email already registered")
    salt, hash_hex = _hash_password(password)
    acct_id = _new_account_id()
    rec = {
        "id": acct_id,
        "email": email,
        "name": (name or email.split("@")[0]).strip(),
        "company": (company or "").strip() or None,
        "plan": (plan or "free").strip().lower() or "free",
        "passwordSalt": salt,
        "passwordHash": hash_hex,
        "sessionTokenHash": None,
        "sessionTokenPrefix": None,
        "createdAt": _now_iso(),
        "lastLoginAt": None,
        "apiKeyId": None,
        "status": "active",
    }
    data["accounts"].append(rec)
    _save(data)
    # Issue a scoped API key automatically? No; account != key. Return account metadata only.
    return public_account(rec)


def login(*, email: str, password: str) -> dict:
    email = str(email or "").strip().lower()
    data = _load()
    for acct in data.get("accounts") or []:
        if (acct.get("email") or "").lower() != email:
            continue
        if not _verify_password(password, acct["passwordSalt"], acct["passwordHash"]):
            from ..errors import ApiError
            raise ApiError(401, "UNAUTHORIZED", "Invalid email or password")
        session_token = _new_session_token()
        rec = dict(acct)
        rec["sessionTokenHash"] = hashlib.sha256(session_token.encode("utf-8")).hexdigest()
        rec["sessionTokenPrefix"] = session_token[:12]
        rec["lastLoginAt"] = _now_iso()
        # replace record
        data["accounts"] = [rec if r["id"] == rec["id"] else r for r in data["accounts"]]
        _save(data)
        return {
            "account": public_account(rec),
            "sessionToken": session_token,
            "sessionExpiresAt": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat().replace("+00:00", "Z"),
            "note": "Session token identifies this account. Store it; do not share it.",
        }
    from ..errors import ApiError
    raise ApiError(401, "UNAUTHORIZED", "Invalid email or password")


def verify_session(token: str | None) -> dict | None:
    if not token:
        return None
    digest = hashlib.sha256(str(token).strip().encode("utf-8")).hexdigest()
    data = _load()
    for acct in data.get("accounts") or []:
        if hmac.compare_digest(str(acct.get("sessionTokenHash") or ""), digest):
            return {"account": public_account(acct), "sessionTokenPrefix": acct.get("sessionTokenPrefix")}
    return None


def public_account(rec: dict) -> dict:
    skip = {"passwordSalt", "passwordHash", "sessionTokenHash", "sessionTokenPrefix"}
    return {k: v for k, v in rec.items() if k not in skip}


def _find_account_by_session(token: str | None) -> dict | None:
    v = verify_session(token)
    if not v:
        return None
    data = _load()
    for acct in data.get("accounts") or []:
        if acct["id"] == v["account"]["id"]:
            return acct
    return None


def _find_account_by_key(key_id: str) -> dict | None:
    if not key_id:
        return None
    data = _load()
    for acct in data.get("accounts") or []:
        if (acct.get("apiKeyId") or "") == str(key_id) or (acct.get("id") or "") == str(key_id):
            return acct
    return None


def attach_key(account_id: str, key_id: str) -> dict:
    data = _load()
    for acct in data.get("accounts") or []:
        if acct["id"] == account_id:
            acct["apiKeyId"] = key_id
            _save(data)
            return public_account(acct)
    from ..errors import ApiError
    raise ApiError(404, "NOT_FOUND", f"Account '{account_id}' not found")


def account_usage(account_id: str | None = None, session_token: str | None = None) -> dict:
    from ..services.api_keys import get_key_store
    acct = None
    if session_token:
        acct = _find_account_by_session(session_token)
    elif account_id:
        data = _load()
        acct = next((a for a in data.get("accounts") or [] if a["id"] == account_id), None)
    if acct is None:
        from ..errors import ApiError
        raise ApiError(401, "UNAUTHORIZED", "Valid session token or account/key required")
    store = get_key_store()
    key_id = acct.get("apiKeyId")
    key_rec = store.get(key_id) if key_id else None
    return {
        "account": public_account(acct),
        "linkedKey": key_rec,
        "totalUsage": int(key_rec.get("usageCount") or 0) if key_rec else None,
        "rateLimitPerMinute": int(key_rec.get("rateLimitPerMinute") or 0) if key_rec else None,
        "plan": acct.get("plan"),
        "note": "Usage count is cumulative requests served with the linked key. Per-endpoint breakdown is not tracked.",
    }


def account_limits(account_id: str | None = None, session_token: str | None = None) -> dict:
    account = _find_account_by_session(session_token) if session_token else None
    if account is None and account_id:
        data = _load()
        account = next((a for a in data.get("accounts") or [] if a["id"] == account_id), None)
    if account is None:
        from ..errors import ApiError
        raise ApiError(401, "UNAUTHORIZED", "Valid session token or account/key required")
    plan = (account.get("plan") or "free").lower()
    limits = {
        "free": {"requestsPerMinute": 600, "dataAccess": "public datasets", "streaming": "slow"},
        "pro": {"requestsPerMinute": 5000, "dataAccess": "public datasets", "streaming": "full"},
        "enterprise": {"requestsPerMinute": None, "dataAccess": "public datasets", "streaming": "full"},
    }.get(plan, {"requestsPerMinute": 600, "dataAccess": "public datasets", "streaming": "slow"})
    return {
        "account": public_account(account),
        "plan": plan,
        "limits": limits,
        "note": "Plan limits are configured at the service level; the public upstream feed is not rate-limited by plan.",
    }


def account_subscription(account_id: str | None = None, session_token: str | None = None) -> dict:
    account = _find_account_by_session(session_token) if session_token else None
    if account is None and account_id:
        data = _load()
        account = next((a for a in data.get("accounts") or [] if a["id"] == account_id), None)
    if account is None:
        from ..errors import ApiError
        raise ApiError(401, "UNAUTHORIZED", "Valid session token required")
    plan = (account.get("plan") or "free").lower()
    plans = {
        "free": {"name": "Free", "price": "0", "features": ["public datasets", "REST access", "API keys"]},
        "pro": {"name": "Pro", "price": "not published", "features": ["public datasets", "REST access", "WebSockets", "Higher rate limits"]},
        "enterprise": {"name": "Enterprise", "price": "custom", "features": ["public datasets", "REST access", "WebSockets", "Dedicated support"]},
    }
    return {
        "account": public_account(account),
        "plan": plan,
        "subscription": {
            "plan": plan,
            "status": "active",
            "billingCycle": "none",
            "renewsAt": None,
            "features": plans.get(plan, {}).get("features", []),
            "note": "No billing provider is integrated; plan status reflects local account metadata, not a payment processor.",
        },
    }


def account_invoices(account_id: str | None = None, session_token: str | None = None) -> dict:
    account = _find_account_by_session(session_token) if session_token else None
    if account is None and account_id:
        data = _load()
        account = next((a for a in data.get("accounts") or [] if a["id"] == account_id), None)
    if account is None:
        from ..errors import ApiError
        raise ApiError(401, "UNAUTHORIZED", "Valid session token required")
    return {
        "account": public_account(account),
        "invoices": [],
        "note": "No invoicing is implemented yet; connect a billing provider before charging.",
    }
