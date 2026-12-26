#!/usr/bin/env python3
"""Create a flexible API key in one command.

By default this calls the running server's ``POST /keys/quick`` endpoint, so the
key works immediately. If the server is not reachable it falls back to creating
the key directly in the persistent store (useful before first start).

Usage:
    .venv/bin/python scripts/setup_key.py
    .venv/bin/python scripts/setup_key.py --name research-agent --scopes "raw:*,batch,bundle:*"
    .venv/bin/python scripts/setup_key.py --api-url http://127.0.0.1:8123
    .venv/bin/python scripts/setup_key.py --days 30 --rate-limit 120 --json
    .venv/bin/python scripts/setup_key.py --direct --base-url http://127.0.0.1:8000

The key is stored hashed; copy the printed ``nepse_...`` secret now.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _via_http(api_url: str, payload: dict, admin_key: str) -> dict:
    url = api_url.rstrip("/") + "/keys/quick"
    headers = {"Content-Type": "application/json"}
    if admin_key:
        headers["X-Admin-Key"] = admin_key
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=15) as r:
        body = json.loads(r.read())
    if not body.get("success"):
        raise RuntimeError(body.get("message") or "Key creation failed")
    return body["data"]


def _via_store(payload: dict, base_url: str) -> dict:
    from app.services.api_keys import get_key_store  # local import so CLI stays fast
    rec = get_key_store().create(
        name=payload.get("name"),
        scopes=payload.get("scopes"),
        expires_in_days=payload.get("expiresInDays"),
        rate_limit_per_minute=payload.get("rateLimitPerMinute"),
    )
    key = rec["key"]
    base = base_url.rstrip("/")
    return {
        **rec,
        "baseUrl": base,
        "header": "X-Api-Key",
        "env": f"NEPSE_API_KEY={key}",
        "curlExample": f"curl -H 'X-Api-Key: {key}' '{base}/raw/market-status'",
        "queryExample": f"{base}/raw/market-status?api_key={key}",
        "explorerUrl": f"{base}/explorer?api_key={key}",
        "catalogUrl": f"{base}/catalog",
        "createdNote": "Save this key now — the store keeps only a hash.",
    }


def main() -> int:
    default_port = os.getenv("NEPSE_PORT", "8000")
    default_api = os.getenv("NEPSE_API_URL") or f"http://127.0.0.1:{default_port}"
    p = argparse.ArgumentParser(description="Create a NEPSE Data API key (hashed at rest).")
    p.add_argument("--name", default="universal", help="Key label (default: universal)")
    p.add_argument("--scopes", default="*", help='Comma-separated scopes (default: "*")')
    p.add_argument("--days", type=int, default=None, help="Optional expiry in days (1-3650)")
    p.add_argument("--rate-limit", type=int, default=0, help="Optional requests/minute limit (0 = unlimited)")
    p.add_argument("--api-url", default=default_api, help="Running server base URL for immediate setup")
    p.add_argument("--admin-key", default=os.getenv("NEPSE_ADMIN_KEY", ""), help="X-Admin-Key if configured")
    p.add_argument("--direct", action="store_true", help="Write directly to the key store (no server call)")
    p.add_argument("--base-url", default=os.getenv("NEPSE_PUBLIC_URL") or default_api, help="Base URL used in printed snippets")
    p.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    args = p.parse_args()

    payload = {
        "name": args.name,
        "scopes": args.scopes,
        "expiresInDays": args.days,
        "rateLimitPerMinute": args.rate_limit,
    }
    mode = "direct-store"
    setup: dict
    if args.direct:
        setup = _via_store(payload, args.base_url)
    else:
        try:
            setup = _via_http(args.api_url, payload, args.admin_key)
            mode = "http"
            if args.base_url and args.base_url.rstrip("/") != str(setup.get("baseUrl", "")).rstrip("/"):
                key = setup["key"]
                base = args.base_url.rstrip("/")
                setup.update({
                    "baseUrl": base,
                    "env": f"NEPSE_API_KEY={key}",
                    "curlExample": f"curl -H 'X-Api-Key: {key}' '{base}/raw/market-status'",
                    "queryExample": f"{base}/raw/market-status?api_key={key}",
                    "explorerUrl": f"{base}/explorer?api_key={key}",
                    "catalogUrl": f"{base}/catalog",
                })
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read()).get("message") or str(e)
            except Exception:
                msg = str(e)
            print(f"Server rejected key creation ({e.code}): {msg}", file=sys.stderr)
            if e.code == 401:
                print("Pass --admin-key or set NEPSE_ADMIN_KEY if NEPSE_ADMIN_KEY is configured.", file=sys.stderr)
            return 1
        except Exception:
            # Server not running yet: write directly to persistent store.
            setup = _via_store(payload, args.base_url)

    key = setup["key"]
    if args.json:
        print(json.dumps({**setup, "mode": mode}, indent=2))
        return 0

    print(f"API key created ({mode})")
    print(f"  Name:      {setup.get('name')}")
    print(f"  ID:        {setup.get('id')}")
    print(f"  Scopes:    {', '.join(setup.get('scopes') or [])}")
    if setup.get("expiresAt"):
        print(f"  Expires:   {setup['expiresAt']}")
    if setup.get("rateLimitPerMinute"):
        print(f"  Rate:      {setup['rateLimitPerMinute']} req/min")
    print(f"  Key:       {key}")
    print()
    print("Use it now:")
    print(f"  Header:    X-Api-Key: {key}")
    print(f"  Curl:      {setup['curlExample']}")
    print(f"  Query:     {setup['queryExample']}")
    print(f"  Explorer:  {setup['explorerUrl']}")
    print()
    print("Note: the key store keeps only a hash; save this key now.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
