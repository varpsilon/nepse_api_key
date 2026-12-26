# NEPSE Data API — free, self-hosted, unlimited

A drop-in local replacement for the ShareHub Nepal **NEPSE Data API v1**
(`https://sharehubnepal.com/data/api/v1/nepse-data/...`). No API key, no login,
no IP allow-list, and **no local request limit**.

It fetches ShareHub's own public website data (the same feed that powers
sharehubnepal.com), caches it aggressively in memory (and daily broker
aggregates on disk), and computes the premium endpoints (heatmap, index
contribution, price-volume, broker analysis, …) from that public data.

```
GET http://localhost:8000/data/api/v1/nepse-data/market
GET http://localhost:8000/market/status        # V2 root API (also /v2/...)
```

Every response uses the ShareHub envelope:

```json
{
  "success": true,
  "code": "SUCCESS",
  "message": "Fetched Successfully from Share Hub",
  "data": { "…": "…" },
  "mask": null
}
```

`X-Api-Key` and `Authorization` headers are accepted (and ignored). The API is
read-only, open CORS, and never rate-limits clients locally.

---

## Quick start

```bash
# 1. Python environment (the repo ships with .venv already; otherwise:)
#    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pip install -r requirements.txt   # or: uv pip install --python .venv/bin/python -r requirements.txt

# 2. Run
./run.sh                                    # -> http://0.0.0.0:8000
# or
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Docker:

```bash
docker compose up -d --build               # -> http://localhost:8000, broker cache in a volume
```

Interactive docs: <http://localhost:8000/docs> · Health/stats: <http://localhost:8000/health>
· API key website + playground: <http://localhost:8000/>
· Live dataset explorer: <http://localhost:8000/explorer>

Smoke test all endpoints against a running server:

```bash
.venv/bin/python scripts/smoke.py http://127.0.0.1:8000
```

Unit tests (no network needed):

```bash
.venv/bin/python -m pytest -q
```

---

## Endpoint reference

Base URL: `/data/api/v1/nepse-data`

### Package 1 — Essential

| Endpoint | Parameters | `data` shape |
|---|---|---|
| `GET /market` | — | `{marketStatus, asOf, marketSummary, stockSummary, indices, subIndices, topGainers, topLosers, topTurnover, topTradedShares, topTransactions, demand, supply, liveCompanyData}` |
| `GET /stock-prices` | `symbol` (optional) | List of active equities, or one object when `symbol` is given. Fields: `symbol, name, sector, sectorId, ltp, previousClose, open, high, low, change, changePercent, volume, turnover, transactions, marketCap, floatCap, eps, peRatio, bookValue, pricePerBookValue, oneYearYield, netProfit, paidUpCapital, fiftyTwoWeekHigh, fiftyTwoWeekLow, iconUrl, lastUpdatedTime, …` |
| `GET /sectors` | — | List of 13 sector indices: `symbol, indexId, sectorId, name, sector, currentValue, change, changePercent, stockCount, advances, declines, unchanged, turnover, volume, transactions, marketCap` |
| `GET /companies` | — | List of 540 companies: `id, symbol, name, sectorId, sector, nepseId, website, email, imageUrl, contactNumbers, registrationNumber, activeStatus, listedShares, paidUpCapital, faceValue, marketCap, floatCap, eps, peRatio, ltp` |

### Package 2 — Professional

| Endpoint | Parameters | `data` shape |
|---|---|---|
| `GET /index-charts/{symbol}` | `time`: `1W,1M,3M,6M,1Y,5Y,ALL` (default `1Y`) | `{symbol, name, isSubIndex, indexId, time, asOf, count, rows:[{date, open, high, low, close, volume, transactions, turnover, change, changePercent}]}` — rows oldest → newest |
| `GET /movers` | `duration`: `2d,3d,5d,7d,1w,1m,3m,4m,6m,1y` (default `1w`); `type`: `gainers,losers` (default `gainers`) | `{duration, type, date, content:[{symbol, name, iconUrl, pointChange, percentChange, lastTradedPrice, sector, lastUpdatedTime, previousUpdatedTime}]}` |
| `GET /stocks` | `sector` (name/sector/symbol, case-insensitive), `sectorId`, `sortBy` (`ltp, change, changePercent, turnover, volume, transactions, eps, pe, bookValue, pbv, netProfit, marketCap, paidUpCapital`), `order` (`asc,desc`, default `desc` with `sortBy`), `top` (1–1000) | List of active equities with `ltp, previousClose, open, high, low, change, changePercent, turnover, volume, transactions, eps, pe, bookValue, pbv, netProfit, marketCap, paidUpCapital, fiftyTwoWeekHigh, fiftyTwoWeekLow, oneYearYield, floatCap, iconUrl, lastUpdatedTime, sector, sectorId`. No `sortBy` → sorted by symbol. Nulls in the sort column always go last. |
| `GET /high-low` | — | List of stocks with `date, symbol, name, logo, fiftyTwoWeekHigh, fiftyTwoWeekLow, lastTradedPrice, previousClose, change, changePercentage` |
| `GET /high-low/{symbol}` | `symbol` | `{date, symbol, name, logo, fiftyTwoWeekHigh, fiftyTwoWeekLow, lastTradedPrice, previousClose, change, changePercentage, allTimeHigh, allTimeHighDate, allTimeLow, allTimeLowDate}` |
| `GET /companies/{symbol}` | `symbol` | Rich profile: ownership split (`listedShares, publicShares, promoterShares, localShares`), capital (`paidUpCapital, faceValue, marketCap, floatCap`), registered details (`website, email, description, registrationNumber, contactNumbers`), `listingDate`, 52-week/all-time ranges, live price, ratios, `performanceValue`, `valuation`, `sectorContext`, `dividendRightShareData`, `faqs` |
| `GET /financial-ratios` | — | List of active equities: `symbol, name, sector, sectorId, ltp, eps, pe, bookValue, pbv, oneYearYield, netProfit, marketCap, paidUpCapital, floatCap, fiscalYear, fundamentalPeriod, iconUrl` |
| `GET /financial-ratios/{symbol}` | `symbol` | Latest reported values: `eps, peRatio, bookValue, pricePerBookValue, oneYearYield, netProfit, netDpsProfit, operatingProfit, distributableProfit, roe, roa, dps, netWorth, paidUpCapital, marketCap, fiscalYear, quarter, isAnnualReport, publishedDate, reportLabel, pe, pbv, valuation, performanceValue, latestValues` |
| `GET /price-history/{symbol}` | `time`: `1W,1M,3M,6M,1Y,5Y,ALL` (default `ALL`) | `{symbol, time, asOf, count, rows:[{date, open, high, low, close, volume, transactions, turnover, change, changePercent, averageTradedPrice, fiftyTwoWeekHigh, fiftyTwoWeekLow}]}` — oldest → newest |
| `GET /announcements` | `Symbol, IsEvent, Type, Category, Source, DateFrom, DateTo, Page, Size` | Paged: `{content, pageIndex, pageSize, totalItems, totalPages, hasPrevious, hasNext}` |
| `GET /dividends` | `FiscalYear, Symbol, ListedStocksOnly, SectorId, InstrumentId, IsPromoter, Search, OrderBy, Order, Page, Size` | Paged |
| `GET /holidays` | `year` (default current year) | `{year, count, holidays:[{id, date, description, isActive}]}` |
| `GET /public-offerings` | `For, Type, Symbol, Search, OrderBy, Order, Page, Size` | Paged |
| `GET /heatmap` | — | `{date, asOf, sectors:[{symbol, indexId, sectorId, name, sector, currentValue, change, changePercent, stockCount, advances, declines, unchanged, turnover, volume, transactions, marketCap, stocks:[{symbol, name, iconUrl, ltp, change, changePercent, turnover, volume, transactions, marketCap, fiftyTwoWeekHigh, fiftyTwoWeekLow}]}], totals:{stockCount, volume, turnover, marketCap}}` |
| `GET /index-contribution` | `date` (YYYY-MM-DD, default latest), `indexId` (1–17 from `/sectors` `indexId`, default 1 = NEPSE) | `{date, symbol, name, isSector, currentValue, change, changePercent, turnover, positiveContributors:{stocks:[…], sectors:[…]}, negativeContributors:{stocks:[…], sectors:[…]}}` |
| `GET /price-volume` | — | `{asOf, previousDate, rows:[{symbol, name, sector, ltp, previousClose, change, changePercent, volume, turnover, transactions, marketCap, previousVolume, previousTurnover, previousTransactions, volumeChange, volumeChangePercent}]}` |

Boolean parameters (`IsEvent`, `ListedStocksOnly`, `IsPromoter`) accept
`true`/`false` (case-insensitive). Paged endpoints validate `Page ≥ 1`,
`Size` 1–500, `Order ∈ {asc, desc}`.

### Package 3 — Complete

| Endpoint | Parameters | `data` shape |
|---|---|---|
| `GET /floorsheet` | `lastId` (contractId of the last trade you already have), `size` 1–2000 (default 200) | `{date, content:[{contractId, symbol, name, iconUrl, contractQuantity, contractRate, contractAmount, buyerMemberId, sellerMemberId, buyerBrokerName, sellerBrokerName, businessDate, tradeTime}], pageIndex, pageSize, totalItems, totalPages, lastId, hasNext, hasPrevious, totalAmount, totalQty}` — newest first; pass `data.lastId` to get the next (older) page |
| `GET /brokers` | — | List of 92 brokers: `id, code, name, address, website, imageUrl, tmsUrl, slug, brokerContacts, totalBranches, averageRating, totalRatings, averageShareTransferDays, averageCashDepositDays, thirtyDaysTurnover, latestTurnover` |
| `GET /broker-analysis` | `period`: `1D,7D,15D,30D,1Y` (default `1D`) | `{period, asOf, tradingDays, totalTrades, totalAmount, totalQuantity, totalBrokers, brokers:[{rank, code, name, buyQuantity, sellQuantity, buyAmount, sellAmount, buyTransactions, sellTransactions, totalQuantity, totalAmount, totalTransactions, netQuantity, netAmount, averageBuyRate, averageSellRate, buyQuantityPercent, sellQuantityPercent, buyAmountPercent, sellAmountPercent}]}` |
| `GET /broker-analysis/{broker}` | `broker` = member code; `period` | `{broker, name, period, asOf, tradingDays, totalTrades, totalAmount, totalQuantity, totals:{…}, stocks:[{symbol, name, buyQuantity, sellQuantity, buyAmount, sellAmount, buyTransactions, sellTransactions, netQuantity, netAmount, averageBuyRate, averageSellRate}]}` |
| `GET /stock-broker-analysis` | `symbol`; `period` | `{symbol, name, period, asOf, totalQuantity, totalAmount, totalTrades, brokers:[{code, name, buyQuantity, sellQuantity, buyAmount, sellAmount, buyTransactions, sellTransactions, totalQuantity, totalAmount, totalTransactions, netQuantity, netAmount, averageBuyRate, averageSellRate, buyQuantityPercent, sellQuantityPercent, buyAmountPercent, sellAmountPercent}]}` |
| `GET /broker-favourites` | `period`; `rankBy`: `amount,quantity` (default `amount`); `broker` (optional member code) | `{period, asOf, rankBy, broker, brokers:[{code, name, rankBy, period, asOf, stocks:[{symbol, name, buyQuantity, sellQuantity, buyAmount, sellAmount, totalQuantity, totalAmount, rankValue}]}]}` — top 5 stocks per broker |
| `GET /active-brokers` | `period`; `rankBy`: `turnover,transactions` (default `turnover`); `top` 1–100 (default 10) | `{period, asOf, rankBy, top, brokers:[{rank, rankValue, code, name, …broker totals…}]}` |
| `GET /my-ip` | — | `{ip}` — the caller's address (from proxy headers when present) |

`GET /health` (outside the prefix) reports cache stats and a market-hours
heuristic.

---

## Field Atlas — every public dataset, live

Open the browser explorer at **`/`** (or **`/explorer`**). It lists all **43**
confirmed public ShareHub / Arthakendra datasets, builds validated requests from
their parameters, fetches live data through the cached raw layer, and shows the
complete payload as a table or syntax-highlighted JSON plus the observed field
schema. A dataset is also directly linkable, e.g. `/explorer#floorsheet`.

Two additive JSON APIs power the explorer and are equally usable directly:

| Endpoint | Purpose |
|---|---|
| `GET /catalog` | All 43 datasets with category, description, upstream host/path, parameter specs/defaults/enums, POST body schema, example URL, and observed `topFields` / `fields` / `nestedFields`. Supports `?category=` and `?search=` filters. |
| `GET /catalog/{dataset}` | One catalog entry. |
| `GET /raw` | Compact index of all raw dataset endpoints. |
| `GET /raw/{dataset}` | Fetch a dataset. Path parameters may be passed as `?symbol=NABIL` or path-style `/raw/{dataset}/NABIL`. |
| `GET /raw/{dataset}/{value}` | Path-style form for datasets with a path parameter (e.g. `/raw/company-profile/NABIL`, `/raw/market-depth/131`). |
| `POST /raw/fundamental-selected-quarters` | JSON body `{"quarterFiscalYears":[{"symbol":"NABIL","quarter":"q1","fiscalYear":"083/084"}]}`. |

Raw responses use the same local envelope (`success, code, message, data, mask`).
The upstream envelope is unwrapped, and the complete inner `data` is passed
through **verbatim** — every upstream field is preserved, including fields that
are not yet listed in the catalog. Unknown query parameters return `400`, unknown
datasets return `404`, wrong methods return `405`, and invalid page/size/enum/
date/bool/body values fail locally before any upstream call. All raw fetches use
the shared TTL cache, single-flight refresh, stale fallback, retries, browser
headers and bounded upstream concurrency. `GET /raw` and `/catalog` are
discovery endpoints; all actual data lives under `/raw/{dataset}`.

All parameters are optional unless marked `*`; paginated datasets default to
`Page=1, Size=100` (1–500), v1 floorsheet/bulk-transactions use `page`/`pageSize`,
and stock news uses `limit` for page size. Parameters accept either canonical or
lowercase names where applicable.

### Market & Live

| Dataset (`/raw/…`) | Method | Params |
|---|---|---|
| `market-status` | GET | — |
| `home-page-data` | GET | — |
| `todays-price` | GET | — |
| `mini-screener` | GET | — |
| `market-depth` | GET | path `{securityId}` (numeric NEPSE id) |
| `circuit-setup` | GET | — |
| `intraday-graph` | GET | path `{symbol}` |

### Stocks & Securities

| Dataset (`/raw/…`) | Method | Params |
|---|---|---|
| `technical-ratings` | GET | path `{symbol}` |
| `security-peers` | GET | path `{symbol}` |

### Price History

| Dataset (`/raw/…`) | Method | Params |
|---|---|---|
| `price-history` | GET | `Symbol*`, `Page`, `Size` |
| `price-history-change-summary` | GET | path `{symbol}` |
| `high-low-52w` | GET | — |
| `top-gainers-losers` | GET | `duration` (`2D,3D,5D,7D,1W,1M,3M,4M,6M,1Y`), `type` (`GAINERS,LOSERS`) |

### Indices

| Dataset (`/raw/…`) | Method | Params |
|---|---|---|
| `index-list` | GET | `Page`, `Size` |
| `index-datewise` | GET | `IndexId` (default `1`), `Page`, `Size` |

### Fundamentals

| Dataset (`/raw/…`) | Method | Params |
|---|---|---|
| `fundamental-keys` | GET | path `{sectorId}` |
| `fundamental-values` | GET | path `{symbol}`; `compareType` |
| `fundamental-industry-average` | GET | path `{symbol}`; `quarter`, `keys` |
| `fundamental-selected-quarters-by-id` | GET | path `{symbol}`; `quarters*` (repeat `?quarters=7188&quarters=6079`) |
| `fundamental-selected-quarters` | POST | body `quarterFiscalYears[]{symbol, quarter(q1–q4), fiscalYear}` |

### Corporate Actions & Filings

| Dataset (`/raw/…`) | Method | Params |
|---|---|---|
| `company-list` | GET | `Page`, `Size`, `Search`, `SectorId` |
| `company-profile` | GET | path `{symbol}` (complete RSC page payload) |
| `dividends` | GET | `FiscalYear`, `Symbol`, `ListedStocksOnly`, `SectorId`, `InstrumentId`, `IsPromoter`, `Search`, `OrderBy`, `Order`, `Page`, `Size` |
| `public-offerings` | GET | `For`, `Type`, `Symbol`, `Search`, `OrderBy`, `Order`, `Page`, `Size` |
| `announcements` | GET | `Symbol`, `IsEvent`, `Type`, `Category`, `Source`, `DateFrom`, `DateTo`, `Page`, `Size` |
| `stock-actions` | GET | `Symbol`, `Category`, `Severity`, `BadgeType`, `Code`, `SessionDate`, `Page`, `Size` |
| `stock-actions-summary` | GET | `date`, `symbol` |
| `stock-actions-codes` | GET | — |
| `holidays` | GET | `year`, `Page`, `Size` |
| `holiday-today` | GET | — |
| `featured-items` | GET | `Page`, `Size` |
| `margin-trade` | GET | `from`, `to`, `Symbol` |

### Floorsheet & Trades

| Dataset (`/raw/…`) | Method | Params |
|---|---|---|
| `floorsheet` | GET | `Page`, `Size`, `Symbol`, `BuyerId`, `SellerId`, `orderBy`, `order` |
| `floorsheet-v1` | GET | `page` (0-based), `pageSize`, `date` |
| `bulk-transactions` | GET | `date`, `Symbol`, `page`, `pageSize`, `MinimumQuantity`, `BuyerBroker`, `SellerBroker`, `EquityOnly` |
| `bulk-transactions-mkt` | GET | `date`, `Symbol`, `brokerId` |
| `unusual-trades` | GET | `date` |
| `rate-trade-breakdown` | GET | `Symbol*`, `date` |

### Brokers

| Dataset (`/raw/…`) | Method | Params |
|---|---|---|
| `brokers` | GET | `Page`, `Size` |
| `brokers-all` | GET | — |
| `broker-mini-analysis` | GET | — |
| `broker-ratings` | GET | `BrokerId`, `Page`, `Size` |

### News & Content

| Dataset (`/raw/…`) | Method | Params |
|---|---|---|
| `stock-news` | GET | `companySymbol` (alias `symbol`), `search`, `page`/`Page`, `limit` |

---

## V2 root API — 200+ endpoints, analytics & streaming

The additive V2 API exposes a much wider data surface derived from the same
cached upstream feeds, using the same envelope and the same optional API keys.
It is served at the root (canonical, matching the existing V2 test contract)
and through two convenience aliases:

```
GET http://localhost:8000/market/status          # canonical root
GET http://localhost:8000/v2/market/status       # short alias
GET http://localhost:8000/data/api/v2/nepse-data/market/status  # ShareHub-style alias
```

`GET /system/version` lists the V2 modules; everything is documented live at
`/docs` and `/openapi.json`. No key is required unless `NEPSE_REQUIRE_KEY=1`.

| Group | Examples |
|---|---|
| Market | `GET /market/status`, `/market/summary`, `/market/overview`, `/market/statistics`, `/market/indices`, `/market/marcap`, `/market/marcap/history`, `/market/breadth`, `/market/sector-performance`, `/market/heatmap`, `/market/price-volume`, `/market/calendar` |
| Rankings | `/market/gainers`, `/market/losers`, `/market/top-turnover`, `/market/top-volume`, `/market/top-transactions`, `/market/top-traded`, `/market/most-active`, `/market/52-week-highs`, `/market/52-week-lows`, `/market/all-time-highs`, `/market/all-time-lows` |
| Indices | `/indices`, `/indices/nepse`, `/indices/sensitive`, `/indices/float`, `/indices/sensitive-float`, `/indices/sectors`, `/indices/contributions`, `/indices/{index}`, `/indices/{index}/history`, `/indices/{index}/chart`, `/indices/{index}/constituents`, `/indices/{index}/performance` |
| Stocks | `/stocks`, `/stocks/screener` (fundamental/price/volume/range filters + sort; `?format=csv` export), `/stocks/quotes?symbols=NABIL,EBL` (batch up to 50), `/stocks/most-undervalued`, `/stocks/most-overvalued`, `/stocks/{symbol}` (snapshot + profile extras + latest fundamentals + FAQs), `/stocks/{symbol}/quote`, `/stocks/{symbol}/ohlc`, `/stocks/{symbol}/history` (date range + daily/weekly/monthly interval; `?format=csv`), `/stocks/{symbol}/chart`, `/stocks/{symbol}/intraday`, `/stocks/{symbol}/52-week`, `/stocks/{symbol}/all-time-high-low`, `/stocks/{symbol}/market-depth`, `/stocks/{symbol}/trades`, `/stocks/{symbol}/statistics`, `/stocks/{symbol}/price-volume`, `/stocks/{symbol}/performance`, `/stocks/{symbol}/brokers` |
| Floorsheet | `/floorsheet` (date + symbols/broker filters; `?format=csv`), `/floorsheet/statistics`, `/floorsheet/large-trades`, `/floorsheet/bulk`, `/floorsheet/stock/{symbol}`, `/floorsheet/broker/{broker_id}`, `/floorsheet/date/{date}`, `/floorsheet/{contract_id}` |
| Brokers | `/brokers`, `/brokers/rankings`, `/brokers/most-active`, `/brokers/{broker_id}` and `/branches`, `/activity`, `/buying`, `/selling`, `/net-position`, `/stocks`, `/history`, `/favourites` |
| Companies | `/companies`, `/companies/{symbol}` and `/details`, `/sector`, `/capital`, `/ownership`, `/management`, `/financials`, `/announcements`, `/actions`, `/securities` |
| Fundamentals & financials | `/fundamentals`, `/fundamentals/{symbol}`, `/financials/{symbol}` and `/quarterly`, `/annual`, `/balance-sheet`, `/income-statement`, `/cash-flow`, `/ratios`, `/history` |
| Corporate actions & offerings | `/dividends` (`/upcoming`, `/history`, `/{symbol}`), `/corporate-actions` (`/bonus`, `/cash`, `/rights`, `/book-closures`, `/mergers`, `/splits`, `/{symbol}`), `/ipo` (`/upcoming`, `/open`, `/closed`, `/results`, `/{id}`), `/fpo`, `/right-shares`, `/auctions`, `/debentures`, `/public-offerings`, `/mutual-funds` (`/issues`, `/closed-ended`, `/open-ended`, `/compare`, `/{symbol}`, `/nav`, `/nav/history`, `/holdings`, `/dividends`, `/performance`) |
| Announcements & news | `/announcements` (`/nepse`, `/sebon`, `/agm`, `/board-meetings`, `/financial-results`, `/dividends`, `/book-closures`, `/mergers`, `/company/{symbol}`, `/{id}`), `/news`, `/news/alerts`, `/news/{id}`, `/exchange/notices`, `/exchange/circulars` |
| Market depth | `/market-depth/{symbol}`, `/market-depth/{symbol}/buy`, `/sell`, `/imbalance`, `/summary` |
| History | `/history/market`, `/history/stocks/{symbol}`, `/history/indices/{index}`, `/history/sector/{sector}`, `/history/turnover`, `/history/volume`, `/history/transactions`, `/history/floorsheet` |
| Analytics | `/analytics/returns/{symbol}`, `/analytics/volatility/{symbol}`, `/analytics/correlation?symbols=NABIL,EBL`, `/analytics/drawdown/{symbol}`, `/analytics/relative-strength/{symbol}`, `/analytics/sector-rotation`, `/analytics/market-breadth` |
| Indicators | `/indicators/{symbol}/sma`, `/ema`, `/rsi`, `/macd`, `/bollinger-bands`, `/atr`, `/stochastic`, `/adx`, `/obv`, `/vwap`, `/pivot-points`, `/support-resistance` |
| Reference & system | `/reference/sectors`, `/securities`, `/companies`, `/brokers`, `/instruments`, `/holidays`, `/trading-calendar`, `/status-codes`, `/exchange-info`, `/data-sources`; `/system/health`, `/status`, `/data-freshness`, `/version`, `/coverage` |
| Streaming (WebSocket) | `/ws/market`, `/ws/indices`, `/ws/stocks`, `/ws/stocks/{symbol}`, `/ws/floorsheet`, `/ws/market-depth/{symbol}`, `/ws/announcements` |
| Auth & accounts | `POST /auth/register`, `POST /auth/login`, `GET /account/usage`, `/account/limits`, `/account/subscription`, `/account/invoices` |

**WebSockets:** send `{"action":"ping"}` / `subscribe` / `unsubscribe`; the server
sends `welcome`, `subscription_ack`, `pong`, periodic `snapshot` messages and
heartbeats. Updates are polled snapshots from the cached upstream, not
tick-by-tick feeds. When `NEPSE_REQUIRE_KEY=1`, pass a key as `?api_key=...`,
`Authorization: Bearer ...` or `X-Api-Key` on the WebSocket handshake.

**Scopes:** V2 accepts `*`, `v2:*`, `v2:read`, section scopes such as
`v2:market`, `v2:stocks`, `v2:analytics`, as well as the existing `nepse:*`
scopes (for example `nepse:read` or `nepse:market`). `/auth/*`, `/account/*`,
`/system/health` and `/system/version` stay public when a key is required.

**CSV exports:** append `?format=csv` to `GET /stocks/screener`,
`GET /stocks/{symbol}/history`, or `GET /floorsheet` to download a CSV
attachment instead of the JSON envelope. **Batch quotes:** `GET /stocks/quotes`
accepts up to 50 comma-separated symbols and returns per-symbol successes and
errors in one call. **Daily quotas:** key types carry a `dailyLimit`; when set,
responses include `X-RateLimit-Day-Limit` and `X-RateLimit-Day-Remaining`
(reset at UTC midnight) and over-limit calls return `429 RATE_LIMITED` with a
`Retry-After` in seconds.

**Accounts:** registration/login and account endpoints are local convenience
features (password hashes via scrypt, session tokens hashed at rest, stored in
`accounts.json` beside the key store). Usage/subscription/invoice payloads are
local metadata, not an external billing system.

---

### Flexible API keys, batch, bundles & extra analytics

These are additive to the ShareHub-compatible API and the 43 raw datasets.

#### Flexible API keys

Keys are **optional by default** (no-key calls keep working). A key can carry
scopes, an expiry, an optional per-key rate limit and can be rotated/revoked.
Full universal keys default to `scopes: ["*"]`. Secrets are stored **hashed**
(SHA-256) at rest; only the key prefix is listed later.

Pass a key in any of these ways:

```bash
-H "X-Api-Key: nepse_..."
-H "Authorization: Bearer nepse_..."
?api_key=nepse_...            # stripped before raw dataset validation
```

**One-second setup:**

```bash
# HTTP — one call returns key + copy-paste curl/env/explorer snippets
curl -X POST http://127.0.0.1:8000/keys/quick

# Local CLI — works even before the server starts
.venv/bin/python scripts/setup_key.py --name research-agent

# Deployment — env bootstrap seeds a ready key on startup
NEPSE_BOOTSTRAP_KEY=nepse_...
```

The explorer also has an **API key** button (one click generates and saves a
key in the browser). `GET /setup` returns public quick-start metadata.

#### Key types (tiered keys)

Instead of hand-picking scopes, issue a key from a named preset. `GET /keys/types`
is public and lists every type; `GET /keys/types/{type}` shows one. Both are
also returned by `GET /setup`.

| Type | Scopes | Rate/min | Daily cap | Expiry | Use for |
|---|---|---:|---:|---|---|
| `universal` (default) | `*` | unlimited | unlimited | none | local apps, notebooks, internal jobs |
| `standard` | `*` | 180 | 50,000 | none | production websites/apps |
| `v1` | `nepse:*` | 120 | 20,000 | none | ShareHub-compatible V1 only |
| `v2` | `v2:*` | 120 | 20,000 | none | V2 root API, analytics, WebSockets |
| `raw` | `raw:*` | 120 | 20,000 | none | raw `/raw/{dataset}` pipelines |
| `research` | `*` | 120 | 5,000 | 30 days | temporary analyst/research access |
| `trial` | `*` | 60 | 1,000 | 7 days | demos/evaluation |

```bash
# Issue a scoped V2 key in one call
curl -X POST http://127.0.0.1:8000/keys/quick \
  -H 'Content-Type: application/json' -d '{"type":"v2","name":"dashboard"}'

# Issue a 7-day trial key with a tighter limit
curl -X POST http://127.0.0.1:8000/keys/quick \
  -H 'Content-Type: application/json' -d '{"type":"trial","rateLimitPerMinute":30}'

# List presets
curl http://127.0.0.1:8000/keys/types
```

`type` (or `keyType`) is accepted by `POST /keys` and `POST /keys/quick`;
`PATCH /keys/{id}` can switch a key to another type. Any explicit
`scopes`, `expiresInDays`, `rateLimitPerMinute` or `dailyLimit` overrides the
preset. Daily counters reset at UTC midnight and are reported with
`X-RateLimit-Day-*` headers. A key
with no type and custom scopes is recorded as `custom`. Old keys without a type
load as `universal` when they have `*` scope and no limit/expiry, otherwise
`custom`. Existing keyless behaviour is unchanged.

Management endpoints (JSON envelope; protected by `X-Admin-Key` only when
`NEPSE_ADMIN_KEY` is set):

| Endpoint | Purpose |
|---|---|
| `POST /keys/quick` | One-call key setup for any type; optional body `{type, name, scopes, expiresInDays, rateLimitPerMinute, dailyLimit}`. Returns `key`, `keyType`, `curlExample`, `env`, `explorerUrl`, `queryExample`, … |
| `GET /keys/types` | Public list of key-type presets, scopes, limits, expiry and example paths. |
| `GET /keys/types/{type}` | One key-type preset (aliases like `sharehub` → `v1` accepted). |
| `POST /keys` | Create a key from a type or custom fields. Returns the full `key` once. |
| `GET /keys` | List keys (prefix, keyType, scopes, usage, rate limit) and scope help. |
| `GET /keys/me` | Show metadata for the key supplied on this request. |
| `PATCH /keys/{id}` | Update `name`, `type`, `scopes`, `active`, `expiresInDays`, `rateLimitPerMinute` or `dailyLimit`. |
| `POST /keys/{id}/rotate` | Generate a new secret for the same key record; old secret stops working. |
| `DELETE /keys/{id}` | Revoke/delete a key. |
| `GET /setup` | Public quick-start metadata, key types and key/auth/explorer URLs. |

Scope examples: `*` (everything), `raw:*` / `raw:read` / `raw:floorsheet`,
`nepse:*` / `nepse:read` / `nepse:market`, `v2:*` / `v2:read` / `v2:market` /
`v2:stocks` / `v2:analytics`, `batch`,
`bundle:*` / `bundle:stock` / `bundle:market`, `analytics:*` /
`analytics:indicators`. When a valid key is supplied, its scopes are enforced;
without a key the legacy open API remains available unless
`NEPSE_REQUIRE_KEY=1`. Optional `rateLimitPerMinute` and `dailyLimit` return
`429 RATE_LIMITED` with `Retry-After` and `X-RateLimit-*` /
`X-RateLimit-Day-*` headers; `0` means unlimited. Keys
persist in `.cache/nepse_api/api_keys.json` (override with `NEPSE_KEY_FILE`).
The explorer accepts `/explorer?api_key=<key>` and lets you generate/save a key
from its topbar.

#### Batch fetch — `POST /batch`

Fetch up to **50** validated raw dataset requests concurrently with shared
cache reuse and bounded concurrency. Each item can use `dataset`, optional
`path`, optional `params` object (arrays become repeated query params), optional
`body` (POST datasets), and optional `label`. Results preserve input order and
report per-item errors without aborting the rest.

```json
{
  "requests": [
    {"dataset": "market-status"},
    {"dataset": "company-profile", "path": "NABIL", "label": "profile"},
    {"dataset": "stock-news", "params": {"companySymbol": "NABIL", "limit": 5}},
    {"dataset": "fundamental-selected-quarters", "body": {
      "quarterFiscalYears": [{"symbol": "NABIL", "quarter": "q1", "fiscalYear": "083/084"}]
    }}
  ]
}
```

Response `data`: `{count, ok, failed, elapsedMs, results:[{index,label,dataset,ok,data|code,message,ms}]}`.

#### One-call research bundles

| Endpoint | Returns |
|---|---|
| `GET /bundle/stock/{symbol}` | Stock 360: quote row, RSC profile, all-quarter fundamentals, industry averages, technical ratings, peers, change summary, recent price history, dividends, announcements, stock actions, stock news and rate-wise trade breakdown — fetched concurrently. Partial failures are reported in `errors`. |
| `GET /bundle/market?duration=1W` | Market status, home snapshot, index list, NEPSE index history, top gainers & losers, circuit setup, 52-week range and unusual trades. |
| `GET /bundle/everything` | All 43 raw datasets concurrently in one response (sections keyed by dataset id). Use `?ids=market-status,stock-news,...` to select datasets. |

#### Local analytics — `GET /analytics/indicators/{symbol}`

`?time=1W,1M,3M,6M,1Y,5Y,ALL` (default `1Y`). Computes locally from cached
price history (no external indicator service, no numpy/pandas): SMA20/50/200,
EMA12/26, MACD + signal/histogram, RSI14, Bollinger bands, ATR14, volume SMA20,
daily/period returns and descriptive `signals`. Returns `{symbol,time,asOf,count,sourceCount,latest,signals,rows}`.

#### Efficiency & operations

- Security headers on every response (`CSP`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, HSTS on HTTPS) and `X-Request-Id` propagation.
- Prometheus metrics at `GET /metrics` (request counters/status/methods, latency sum, cache hits/misses, key count, dataset count) plus structured JSON access logs.
- GitHub Actions CI (`.github/workflows/ci.yml`) runs tests and builds the Docker image; Docker/compose include health checks.
- CSV cells beginning with `= + - @` are neutralised against spreadsheet formula injection.
- GZip compression for responses over 800 bytes.
- Two-level cache: in-memory TTL/single-flight/stale **plus persistent raw
  disk cache** under `<NEPSE_CACHE_DIR>/raw` (bounded by
  `NEPSE_RAW_DISK_MAX_FILES`, survives restarts and serves stale data when
  upstream is down).
- `POST /batch`, bundles and analytics reuse the shared raw TTL cache,
  single-flight locks and stale fallback.
- Bounded fan-out concurrency for batch/bundles (`NEPSE_FANOUT_CONCURRENCY`,
  default 10) plus upstream concurrency (`NEPSE_UPSTREAM_CONCURRENCY`, 24).
- Hashed key lookup is O(1) in memory; usage counters persist lazily.
- Query/catalog filtering and table/JSON views keep responses easy to consume.

#### Hosting

Docker already carries a persistent `/data` volume (keys + raw disk cache):
`docker compose up -d --build`; `render.yaml` is a one-click Render Blueprint
(generates bootstrap/admin keys). For internet-facing deployments set
`NEPSE_REQUIRE_KEY=1`, `NEPSE_BOOTSTRAP_KEY=<secret>`, and optionally
`NEPSE_ADMIN_KEY=<admin-secret>`; keep `NEPSE_CACHE_DIR=/data/cache`. The
explorer can be opened as `/explorer?api_key=<key>` and `/setup` documents the
base URL. For a temporary public URL from this machine, `cloudflared tunnel
--url http://127.0.0.1:8123` (or `ssh -R 80:localhost:8123 nokey@localhost.run`)
works with the same key and `/explorer?api_key=<key>` URL.

Raw upstream sources: ShareHub data API (`/data/api/v1`), live API
(`/live/api/v1`, `/live/api/v2`), account API (`/account/api/v1`),
Arthakendra news API (`arthakendra.com/api/v1`) and the public company page RSC
payload. Explore the catalog's `fields`/`nestedFields` for the complete observed
schema of each dataset.

---

## How computed endpoints work

| Endpoint(s) | Source |
|---|---|
| `/market`, `/stock-prices`, `/stocks`, `/movers`, `/announcements`, `/dividends`, `/holidays`, `/public-offerings`, `/high-low`, `/brokers`, `/financial-ratios` | ShareHub public data endpoints (cached, normalised names) |
| `/index-charts`, `/price-history`, `/companies/{symbol}`, `/high-low/{symbol}`, `/index-contribution` | ShareHub public index/price history + RSC page payloads |
| `/sectors`, `/heatmap` | Market home indices (`subIndices`) + live mini-screener equities for breadth, turnover and market cap |
| `/price-volume` | Latest session changes/volume vs. the previous trading day's floorsheet volume (aggregated per symbol) |
| `/floorsheet` | Public v1 floorsheet API (500 trades/page) with a contractId cursor; binary-searches the page for `lastId` and slices exactly `size` rows (up to 2000) |
| `/broker-analysis*`, `/stock-broker-analysis`, `/broker-favourites`, `/active-brokers` | Aggregated from every trade in the public floorsheets for the selected trading days (`1D` = latest session, `7D/15D/30D` = last N trading days, `1Y` = trading days within 365 days before the latest session). Daily aggregates and per-broker/stock breakdowns are persisted as compact JSON under `NEPSE_CACHE_DIR/broker/`. |

### Broker-analysis warm-up and first-call latency

Broker analysis is the only expensive part: one trading day is ~76 floorsheet
pages (~42 000 trades). On startup the server warms the latest
`NEPSE_WARM_DAYS` (default 30) trading days in the background (takes roughly a
minute the first time, then reuses cached files). After warm-up:

* `1D`, `7D`, `15D`, `30D` respond from cache in milliseconds–seconds;
* the first `1Y` call fetches ~200 more days (~15 000 small requests, ~4 GB of
  JSON) and can take 5–15 minutes on a completely cold cache depending on
  upstream speed; subsequent calls are served from the period cache instantly
  (after a restart, the first 1Y call rebuilds the merged view from the
  on-disk daily aggregates in ~20 s for 230 trading days).
  While it runs, 1D–30D requests continue to be served from cache. Memory stays
  bounded: historical floorsheet pages bypass the shared cache and are folded
  into each day's aggregate as they arrive, only the 45 most recent daily
  aggregates stay in RAM, and the in-memory cache evicts least-recently-used
  entries beyond `NEPSE_CACHE_MAX_ENTRIES` (a full 230-day 1Y load peaked at
  ~0.4 GB RSS in testing, with warm 1Y calls served in milliseconds).

The on-disk cache survives restarts. Delete `.cache/nepse_api/broker/` to
rebuild (or lower `NEPSE_WARM_DAYS` / set it to `0` to disable warm-up).
`GET /health` reports cache entries/hits.

---

## Caching & efficiency

* **Fresh TTL**: 20 s during NEPSE trading hours (Sun–Thu 11:00–15:00 NPT),
  300 s when closed. Historical data uses a longer TTL (`NEPSE_HISTORY_TTL`).
* **Single-flight**: concurrent requests for the same key share one upstream
  fetch (per-key async lock).
* **Stale fallback**: if the upstream fails, the last cached value is returned
  instead of an error.
* **Shared snapshot**: `/stock-prices`, `/stocks`, `/sectors`, `/financial-ratios`,
  `/heatmap`, `/price-volume` all reuse the same cached mini-screener snapshot;
  `/market`, `/sectors`, `/heatmap` share the home snapshot; `/index-charts`,
  `/price-history` reuse per-index / per-symbol histories.
* **Bounded upstream concurrency** (`NEPSE_UPSTREAM_CONCURRENCY`, default 24)
  with retries/backoff on 429/5xx and browser headers (Cloudflare-friendly).

Even though clients are not rate-limited locally, upstream is a free public
service: polling faster than the fresh TTL returns the same cached data.
Please be considerate.

---

## Configuration (`.env` or environment)

| Variable | Default | Meaning |
|---|---|---|
| `NEPSE_UPSTREAM_HOST` | `https://sharehubnepal.com` | Upstream base host |
| `NEPSE_ARTHAKENDRA_HOST` | `https://arthakendra.com` | Host for Arthakendra's public stock-news API |
| `NEPSE_UPSTREAM_UA` | Chrome UA | User-Agent sent upstream (ShareHub is behind Cloudflare; a browser UA is required) |
| `NEPSE_UPSTREAM_TIMEOUT` | `40` | Per-request timeout (s) |
| `NEPSE_UPSTREAM_RETRIES` | `3` | Attempts per upstream request |
| `NEPSE_UPSTREAM_CONCURRENCY` | `24` | Max concurrent upstream requests |
| `NEPSE_FANOUT_CONCURRENCY` | `10` | Per-day page fan-out limit |
| `NEPSE_FRESH_TTL_OPEN` / `NEPSE_FRESH_TTL_CLOSED` | `20` / `300` | Live-data TTL (s) |
| `NEPSE_HISTORY_TTL` | `600` | Historical/snapshot TTL (s) |
| `NEPSE_CACHE_MAX_ENTRIES` | `4096` | In-memory cache entry cap (least-recently-used entries evicted first) |
| `NEPSE_DISK_CACHE` / `NEPSE_CACHE_DIR` | `1` / `.cache/nepse_api` | Broker aggregate + key persistence directory |
| `NEPSE_RAW_DISK_CACHE` / `NEPSE_RAW_DISK_MAX_FILES` | `1` / `512` | Persistent raw response cache under `<cache>/raw` |
| `NEPSE_WARM_DAYS` | `30` | Recent trading days warmed at startup (`0` disables) |
| `NEPSE_CORS_ALLOW_ORIGINS` | `*` | Allowed origins (comma separated) |
| `NEPSE_REQUIRE_KEY` | `0` | Set `1` to require a valid API key on data endpoints |
| `NEPSE_ADMIN_KEY` | empty | Optional `X-Admin-Key` secret protecting `/keys` management |
| `NEPSE_BOOTSTRAP_KEY` | empty | Seeds an idempotent universal key on startup (ready-to-use env key) |
| `NEPSE_PUBLIC_URL` | inferred | Optional public base URL override used in `/setup` and `/keys/quick` snippets (e.g. `https://api.example.com`) |
| `NEPSE_QUICK_RATE_PER_HOUR` | `20` | Public `POST /keys/quick` issuance cap per IP per hour (`0` disables; valid `X-Admin-Key` bypasses) |
| `NEPSE_LOG_REQUESTS` | `1` | Structured JSON access logs (`0` disables) |
| `NEPSE_KEY_FILE` | `<cache>/api_keys.json` | Optional persistent API-key store path |
| `NEPSE_HOST` / `NEPSE_PORT` | `0.0.0.0` / `8000` | Bind address for `run.sh` |

---

## Error codes

Same envelope with `success: false`, HTTP status and `code`:

* `400 INVALID_TIME` — bad `time`/`duration`/`period` value
* `400 INVALID_SORT` — bad `sortBy`, `order`, `rankBy`, `Order`
* `400 INVALID_SYMBOL` — unknown symbol / index / broker code / indexId
* `400 INVALID_DATE` — bad date or no data for the requested date
* `400 INVALID_PARAM` — other invalid query params (boolean, page, size, top …), invalid key fields or batch items
* `400 INVALID_JSON` — malformed JSON body (`/batch`, `/keys`)
* `401 UNAUTHORIZED` — missing/invalid API key (when required) or `/keys/me` without key; optional admin guard
* `403 FORBIDDEN` — valid API key lacks the required scope
* `404 NOT_FOUND` — missing resource / unknown dataset or key
* `405 METHOD_NOT_ALLOWED` — wrong method (e.g. GET on a POST raw dataset)
* `503 UPSTREAM_*` — upstream unavailable and nothing cached (e.g. `UPSTREAM_CONNECT`, `UPSTREAM_500`)

---

## Notes, choices and limitations

* **Unofficial upstream.** The paid API documents endpoints and parameters, but
  not response schemas. Shapes above are designed from the documented
  descriptions and ShareHub's own public fields. Method/parameter names follow
  the documentation; list/chart payloads use self-describing objects (`rows`,
  `content`, `{…}`) as listed above.
* **Universe for stock endpoints.** `/stock-prices`, `/stocks` and
  `/financial-ratios` operate on *active equities* (mini-screener rows with
  `activeStatus == "A"` and `instrumentType == "Equity"`, 469 stocks at the
  time of writing). `/companies` and `/brokers` include all listed companies /
  all licensed brokers. `/floorsheet` covers the latest trading session only
  (as documented) and requires no date parameter.
* **Row order.** Chart histories (`/index-charts`, `/price-history`) return
  rows oldest → newest. `/floorsheet` returns newest → oldest (matching cursor
  `lastId`). Histories are filtered against the current date for `1W…5Y`;
  note "current date" can be a closed day/weekend and still includes the last
  session.
* **Broker codes.** `/broker-analysis/{broker}` and `/broker-favourites?broker=`
  accept zero-padded codes (`049` resolves to `49`); responses use the
  canonical code from `/brokers`.
* **Broker totals.** For each broker/member, `buyQuantity/buyAmount/buyTransactions`
  and `sellQuantity/sellAmount/sellTransactions` are independent sums;
  `totalAmount` is `buyAmount + sellAmount` ("buy + sell amount" as the docs
  describe the ranking), and `net*` = buy − sell. A broker trading with itself
  appears on both sides. `totalAmount` for a period in `broker-analysis` is the
  market's traded value (each trade counted once).
* **`sector` filter** accepts the sector name ("Commercial Banks"), the sector
  index name ("Banking") or the index symbol ("BANKING"), case-insensitively.
* **`/floorsheet` cursor.** Trades are ordered by descending `contractId`.
  Passing `lastId` returns trades with a smaller `contractId`; the response's
  `lastId` is the cursor for the next call (or `null` when the page is empty).
* **`/price-volume`** compares the latest session with the previous trading
  day's floorsheet-derived volume. It does not require a paid endpoint.
* **Field Atlas / raw pass-through.** The 43 raw datasets under `/raw/{dataset}`
  are confirmed public ShareHub/Arthakendra endpoints (private logged-in routes
  that require auth are excluded). Their observed fields are documented in the
  catalog and `app/services/dataset_fields.py`; because the payload itself is
  passed through untouched, newly added upstream fields appear immediately.
  ShareHub's public APIs are undocumented and can change without notice; if a
  dataset moves or changes parameters, update `app/services/raw_datasets.py`.
* **Dependencies on ShareHub's public endpoints.** They are undocumented and can
  change without notice; if something moves, update `app/services/data.py`.
  This project is not affiliated with ShareHub Nepal.

---

## Project layout

```
app/
  main.py               FastAPI app, lifespan warm-up, error handlers, /health
  config.py             env settings
  cache.py              async TTL cache: single-flight + stale fallback
  upstream.py           httpx client (browser headers, retries, concurrency cap)
  rsc.py                React Server Component payload extraction
  envelope.py, errors.py, timeutils.py, validation.py
  auth.py               optional flexible API-key middleware + scope matching
  routers/nepse.py      all /data/api/v1/nepse-data endpoints
  routers/v2.py         V2 root API (market, stocks, indices, brokers, analytics, ws, accounts)
  routers/catalog.py    /catalog, /catalog/{dataset}, /raw/{dataset}
  routers/api_keys.py   /keys management (create/list/update/rotate/revoke/me)
  routers/batch.py      POST /batch concurrent multi-dataset fetch
  routers/bundles.py    /bundle/stock, /bundle/market, /bundle/everything
  routers/analytics.py  /analytics/indicators/{symbol}
  routers/_helpers.py   pagination helpers
  static/site.html       public API website: key forge, key types, live playground, quickstart
  static/explorer.html  Field Atlas browser UI served at /explorer
  services/
    data.py             cached upstream fetchers
    raw_datasets.py     43-dataset registry, typed validation, catalog metadata
    raw_service.py      cached raw pass-through fetcher (TTL/single-flight/stale)
    api_keys.py         persistent hashed/scoped API-key store + rate windows
    collection.py       concurrent batch/bundle fan-out + cache reuse
    bundles.py          stock/market/everything bundle builders
    indicators.py       pure-Python technical indicator engine
    dataset_fields.py   observed field schemas for all 43 datasets
    brokers.py          floorsheet -> daily & period broker aggregates (disk cache)
    floorsheet_service.py contractId cursor pagination
    profile.py          company profile merger (RSC + mini screener + company list)
    charts.py / charts_resp.py  time windows & chart payloads
    endpoints.py        small shaping helpers
    common.py           shared V2 shaping/validation/pagination helpers
    market.py, indices_service.py, securities.py, brokers_ext.py  V2 market/stock/broker views
    companies.py, fundamentals.py, corporate_actions.py, offerings.py, mutual_funds.py
    announcements.py, market_depth.py, history_analytics.py, technical.py, reference.py
    accounts.py         local V2 accounts/sessions (scrypt hashes, JSON store)
scripts/smoke.py        live end-to-end smoke test
scripts/setup_key.py    CLI one-command API key creation (hashed at rest)
tests/                  unit + API tests (no network)
Dockerfile, docker-compose.yml, run.sh, requirements.txt, .env.example
```
