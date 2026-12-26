# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Developers, analysts, students and finance-tool builders in Nepal and abroad who need NEPSE market data without a paid ShareHub licence. They arrive in a browser wanting a working API key and a first successful request in under a minute.

## Product Purpose

NEPSE Data API is a free, self-hosted alternative to the ShareHub NEPSE Data API. The website is the public front door and API console: choose a key type, create a scoped API key in one click, copy it, test live endpoints, and understand the data/endpoint surface. Success is a visitor producing a valid key and making a successful request without leaving the site.

## Positioning

One free API with ShareHub-compatible V1 routes, 43 raw datasets, 200+ V2 routes, analytics, batch/bundles, WebSockets and tiered keys from universal to 7-day trial. No signup or payment is needed for keyless access or quick key creation.

## Operating Context

Served by FastAPI; the site is static HTML/CSS/JS delivered from `app/static/`. It talks to the local API origin (`/keys/types`, `/keys/quick`, `/keys/me`, `/health`, `/system/status`, `/catalog`, `/docs`, `/explorer`). Keys persist in the browser localStorage, status must be read live from the API, and nothing requires an external CDN.

## Capabilities and Constraints

- Key types come live from `GET /keys/types`: universal, standard, v1, v2, raw, research, trial.
- One-call issue via `POST /keys/quick` with `{"type": "..."}`, optional overrides and copy-ready env/curl snippets.
- Existing `/explorer`, `/docs`, V1, V2 and raw routes stay operational; the new site lives at `/`.
- Keys remain optional by default; typed scopes and per-minute limits are enforced by the API.
- No fabricated customer logos, testimonials, pricing claims, uptime numbers or benchmarks. Display only verified product facts and live API responses.

## Brand Commitments

Product name: NEPSE Data API. Voice: confident, technical, concise, useful. No invented brand marks beyond the shipped wordmark.

## Evidence on Hand

- `app/static/explorer.html` — existing Field Atlas explorer
- `README.md` — endpoint and key-type reference
- Live endpoints: `GET /keys/types`, `GET /setup`, `GET /health`, `GET /system/status`, `GET /catalog`, `GET /docs`, `GET /explorer`

## Product Principles

1. Make the first API call obvious, copyable and fast.
2. Show real live system data; never decorate with fake numbers.
3. Scope access clearly: users choose the key type that fits their job.
4. Keep existing API surfaces and keys working.
5. Craft a distinctive NEPSE developer identity without sacrificing legibility or accessibility.

## Accessibility & Inclusion

Keyboard-operable controls, visible focus rings, readable contrast, tabular numerals for data, reduced-motion support.
