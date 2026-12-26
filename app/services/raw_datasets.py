"""Registry of every confirmed public ShareHub / Arthakendra dataset.

Each :class:`DatasetSpec` is a small, declarative description of one upstream
public endpoint:

* upstream base (``CJ``, ``IR``, ``vH``, ``oS``, ``aC`` or the company page),
* path template and HTTP method,
* path/query/body parameters with validation and useful defaults,
* cache TTL class,
* observed field schema (from :mod:`app.services.dataset_fields`).

The raw API endpoints pass the complete upstream payload through verbatim
(after unwrapping ShareHub's standard ``{success, ..., data}`` envelope), so
fields added upstream show up immediately even before this registry is
updated.  Validation happens here, before any upstream request is made.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlencode

from ..errors import ApiError
from ..timeutils import is_market_open
from .dataset_fields import KNOWN_FIELDS

# ---------------------------------------------------------------------------
# Spec models
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ParamSpec:
    name: str
    type: str = "string"  # string | symbol | int | bool | date | enum | multi_int
    description: str = ""
    required: bool = False
    default: Any = None
    minimum: int | None = None
    maximum: int | None = None
    choices: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    example: Any = None
    placeholder: str | None = None

    def public(self, location: str = "query") -> dict:
        d: dict[str, Any] = {
            "name": self.name,
            "in": location,
            "type": self.type,
            "description": self.description,
            "required": self.required,
            "default": self.default,
            "example": self.example,
        }
        if self.minimum is not None:
            d["minimum"] = self.minimum
        if self.maximum is not None:
            d["maximum"] = self.maximum
        if self.choices:
            d["choices"] = list(self.choices)
        if self.aliases:
            d["aliases"] = list(self.aliases)
        if self.placeholder:
            d["placeholder"] = self.placeholder
        return d


@dataclass(frozen=True, slots=True)
class DatasetSpec:
    id: str
    title: str
    category: str
    description: str
    base: str  # CJ | IR | vH | oS | aC | PAGE
    path: str
    method: str = "GET"
    params: tuple[ParamSpec, ...] = ()
    path_params: tuple[ParamSpec, ...] = ()
    ttl: str = "live"  # live | history | static
    paginated: bool = False
    extractor: str | None = None
    body_kind: str | None = None
    example_body: dict | None = None
    notes: str = ""


# ---------------------------------------------------------------------------
# Reusable parameters
# ---------------------------------------------------------------------------


def _page(
    default: int = 1,
    *,
    name: str = "Page",
    aliases: tuple[str, ...] = ("page",),
    description: str = "1-based page number.",
) -> ParamSpec:
    return ParamSpec(
        name=name,
        type="int",
        description=description,
        default=default,
        minimum=1,
        maximum=100000,
        aliases=aliases,
    )


def _size(
    default: int = 100,
    *,
    name: str = "Size",
    aliases: tuple[str, ...] = ("size",),
    description: str = "Rows per page (1–500; defaults to 100).",
) -> ParamSpec:
    return ParamSpec(
        name=name,
        type="int",
        description=description,
        default=default,
        minimum=1,
        maximum=500,
        aliases=aliases,
    )


def _symbol_param(
    name: str = "Symbol",
    *,
    required: bool = False,
    aliases: tuple[str, ...] = ("symbol",),
    example: str = "NABIL",
    description: str = "NEPSE stock symbol (case-insensitive).",
) -> ParamSpec:
    return ParamSpec(
        name=name,
        type="symbol",
        description=description,
        required=required,
        aliases=aliases,
        example=example,
    )


def _path_symbol(description: str = "NEPSE stock symbol (e.g. NABIL).") -> ParamSpec:
    return ParamSpec(name="symbol", type="symbol", description=description, required=True, example="NABIL")


def _page_params(*, page_default: int = 1, size_default: int = 100) -> tuple[ParamSpec, ParamSpec]:
    return (_page(page_default), _size(size_default))


# ---------------------------------------------------------------------------
# Dataset definitions (all 43 confirmed public datasets)
# ---------------------------------------------------------------------------

_ANN_TYPES = ("Announcement", "AnnouncementAndEvent", "Event", "NewsAndAlert")
_ANN_CATEGORIES = (
    "Nepse Circular",
    "Nepse News and Alert",
    "Financials",
    "IPO/FPO Update",
    "Right Shares",
    "Auction",
    "AGM/SGM",
    "Corporate Announcement",
    "Dividend",
    "Other",
)
_ANN_SOURCES = ("Nepse", "Company", "Registrars", "Other")
_OFFER_FOR = ("LocalPeople", "MigrantWorkers", "GeneralPublic", "EligibleInvestors")
_OFFER_TYPES = ("Ipo", "Fpo", "Right", "MutualFund", "BondOrDebenture", "PreferenceShare", "Auction")
_MOVER_DURATIONS = ("2D", "3D", "5D", "7D", "1W", "1M", "3M", "4M", "6M", "1Y")
_MOVER_TYPES = ("GAINERS", "LOSERS")
_ACTION_CATEGORIES = ("Price", "Volume", "TechnicalAnalysis")
_ACTION_SEVERITIES = ("Major", "Notable", "Info")
_ACTION_BADGES = ("Positive", "Negative", "Warning", "Neutral")
_ORDER = ("asc", "desc")

DATASETS: tuple[DatasetSpec, ...] = (
    # ------------------------------------------------------------ market/live
    DatasetSpec(
        id="market-status",
        title="Market Status",
        category="Market & Live",
        description="Current NEPSE market open/closed status from the live feed.",
        base="vH",
        path="/nepselive/market-status",
        ttl="live",
    ),
    DatasetSpec(
        id="home-page-data",
        title="Home Page Live Snapshot",
        category="Market & Live",
        description=(
            "Complete live home-page snapshot: market status/summary, stock summary, indices, "
            "sub-indices, top gainers/losers/turnover/traded shares/transactions, demand, supply "
            "and all live company rows."
        ),
        base="IR",
        path="/nepselive/home-page-data",
        ttl="live",
    ),
    DatasetSpec(
        id="todays-price",
        title="Today's Prices",
        category="Market & Live",
        description="Live session price/volume data for every listed security (full rows).",
        base="vH",
        path="/nepselive/todays-price",
        ttl="live",
    ),
    DatasetSpec(
        id="mini-screener",
        title="Mini Screener (All Securities)",
        category="Market & Live",
        description=(
            "All listed securities with live prices, ownership/capital, valuation, sector, "
            "52-week range, EPS, P/E, book value and 41 fields per row."
        ),
        base="CJ",
        path="/security/mini-screener",
        ttl="live",
    ),
    DatasetSpec(
        id="market-depth",
        title="Market Depth (Order Book)",
        category="Market & Live",
        description="Live buy/sell order-book depth for one security. Uses the numeric NEPSE securityId.",
        base="vH",
        path="/nepselive/market-depth/{securityId}",
        path_params=(
            ParamSpec(
                name="securityId",
                type="int",
                description="Numeric securityId from mini-screener/company data (e.g. 131 for NABIL).",
                required=True,
                minimum=1,
                maximum=100000000,
                example=131,
            ),
        ),
        ttl="live",
    ),
    DatasetSpec(
        id="circuit-setup",
        title="Circuit Setup",
        category="Market & Live",
        description="Positive/negative circuit levels, hits, times and witnessing brokers for all securities.",
        base="vH",
        path="/floorsheet/circuit-setup",
        ttl="live",
    ),
    DatasetSpec(
        id="intraday-graph",
        title="Intraday Trades Graph",
        category="Market & Live",
        description="Intraday tick-by-tick trade rates and quantities for one stock.",
        base="vH",
        path="/daily-graph/company/{symbol}",
        path_params=(_path_symbol(),),
        ttl="live",
    ),

    # -------------------------------------------------------- stocks & prices
    DatasetSpec(
        id="security-peers",
        title="Security Peers",
        category="Stocks & Securities",
        description="Peer securities in the same sector with price, market cap and relative differences.",
        base="CJ",
        path="/security/peers/{symbol}",
        path_params=(_path_symbol(),),
        ttl="live",
    ),
    DatasetSpec(
        id="price-history",
        title="Price History",
        category="Price History",
        description="Daily OHLCV/price history for one symbol (paged, newest first).",
        base="CJ",
        path="/price-history",
        params=(
            _symbol_param(required=True, aliases=("symbol",)),
            *_page_params(),
        ),
        ttl="history",
        paginated=True,
    ),
    DatasetSpec(
        id="price-history-change-summary",
        title="Price Change Summary",
        category="Price History",
        description="Recent price change and adjusted change summary for one symbol.",
        base="CJ",
        path="/price-history/change-summary/{symbol}",
        path_params=(_path_symbol(),),
        ttl="live",
    ),
    DatasetSpec(
        id="high-low-52w",
        title="52-Week High / Low",
        category="Price History",
        description="Latest 52-week high/low, last traded price, previous close and change for all securities.",
        base="CJ",
        path="/price-history/52w-high-low",
        ttl="live",
    ),
    DatasetSpec(
        id="top-gainers-losers",
        title="Top Gainers / Losers",
        category="Price History",
        description="Top gaining or losing securities over a chosen duration window.",
        base="CJ",
        path="/price-history/top-gainers-losers",
        params=(
            ParamSpec(
                name="duration",
                type="enum",
                description="Comparison window.",
                choices=_MOVER_DURATIONS,
                default="1W",
                example="1W",
            ),
            ParamSpec(
                name="type",
                type="enum",
                description="GAINERS or LOSERS.",
                choices=_MOVER_TYPES,
                default="GAINERS",
                example="GAINERS",
                aliases=("Type",),
            ),
        ),
        ttl="live",
    ),

    # ---------------------------------------------------------------- indices
    DatasetSpec(
        id="index-list",
        title="Index List",
        category="Indices",
        description="All NEPSE indices and sub-indices.",
        base="CJ",
        path="/index",
        params=_page_params(),
        ttl="static",
        paginated=True,
    ),
    DatasetSpec(
        id="index-datewise",
        title="Index Date-wise Data",
        category="Indices",
        description="Daily OHLC/turnover history for one index (paged).",
        base="CJ",
        path="/index/date-wise-data",
        params=(
            ParamSpec(
                name="IndexId",
                type="int",
                description="Index id (from index-list; 1 = NEPSE). Required by upstream for results.",
                default=1,
                minimum=1,
                maximum=100000,
                example=1,
            ),
            *_page_params(),
        ),
        ttl="history",
        paginated=True,
    ),

    # ----------------------------------------------------------- fundamentals
    DatasetSpec(
        id="fundamental-keys",
        title="Fundamental Keys",
        category="Fundamentals",
        description="All fundamental metric definitions/units for a sector id.",
        base="CJ",
        path="/fundamental/keys/{sectorId}",
        path_params=(
            ParamSpec(
                name="sectorId",
                type="int",
                description="Sector id (e.g. 1 = Commercial Banks, 2 = Life Insurance).",
                required=True,
                minimum=1,
                maximum=100000,
                example=1,
            ),
        ),
        ttl="static",
    ),
    DatasetSpec(
        id="fundamental-values",
        title="Fundamental Values (All Quarters)",
        category="Fundamentals",
        description="All reported quarterly/annual fundamental values for one symbol.",
        base="CJ",
        path="/fundamental/values/{symbol}",
        path_params=(_path_symbol(),),
        params=(
            ParamSpec(
                name="compareType",
                type="string",
                description="Optional upstream comparison type (e.g. quarterly, yoy).",
                example="quarterly",
            ),
        ),
        ttl="history",
    ),
    DatasetSpec(
        id="fundamental-industry-average",
        title="Fundamental Industry Average",
        category="Fundamentals",
        description=(
            "Industry average/median/min/max/rank for a company's fundamental metrics, "
            "with available quarter ids."
        ),
        base="CJ",
        path="/fundamental/values/industry-average/{symbol}",
        path_params=(_path_symbol(),),
        params=(
            ParamSpec(
                name="quarter",
                type="int",
                description="Quarter id from availableQuarters[].id (e.g. 7188).",
                minimum=1,
                maximum=100000000,
                example=7188,
            ),
            ParamSpec(
                name="keys",
                type="string",
                description="Comma-separated fundamental keys (e.g. eps,pe_ratio).",
                example="eps,pe_ratio",
            ),
        ),
        ttl="history",
    ),
    DatasetSpec(
        id="fundamental-selected-quarters-by-id",
        title="Fundamentals by Quarter IDs",
        category="Fundamentals",
        description=(
            "Fundamental values for one symbol across selected quarter ids. "
            "Send the quarters query parameter repeated: ?quarters=7188&quarters=6079."
        ),
        base="CJ",
        path="/fundamental/values/selected-quarters/{symbol}",
        path_params=(_path_symbol(),),
        params=(
            ParamSpec(
                name="quarters",
                type="multi_int",
                description=(
                    "Quarter ids from fundamental-values[].id; send repeated "
                    "(?quarters=7188&quarters=6079) or comma-separated."
                ),
                required=True,
                minimum=1,
                maximum=100000000,
                example="7188,6079",
            ),
        ),
        ttl="history",
    ),
    DatasetSpec(
        id="fundamental-selected-quarters",
        title="Fundamentals for Selected Companies/Quarters",
        category="Fundamentals",
        description=(
            "Compare fundamentals across companies for chosen quarter/fiscal-year pairs. "
            "POST a JSON body of the form {\"quarterFiscalYears\":[{\"symbol\":\"NABIL\","
            "\"quarter\":\"q1\",\"fiscalYear\":\"083/084\"}]}."
        ),
        base="CJ",
        path="/fundamental/values/selected-quarters",
        method="POST",
        ttl="history",
        body_kind="quarterFiscalYears",
        example_body={
            "quarterFiscalYears": [
                {"symbol": "NABIL", "quarter": "q1", "fiscalYear": "083/084"},
                {"symbol": "ADBL", "quarter": "q1", "fiscalYear": "083/084"},
            ]
        },
    ),

    # --------------------------------------------------------------- companies
    DatasetSpec(
        id="company-list",
        title="Company Directory",
        category="Corporate Actions & Filings",
        description="All listed companies with sector, contacts, registration data and profile fields.",
        base="CJ",
        path="/company",
        params=(
            *_page_params(),
            ParamSpec(
                name="Search",
                type="string",
                description="Search by company name/symbol.",
                aliases=("search",),
                example="NABIL",
            ),
            ParamSpec(
                name="SectorId",
                type="int",
                description="Filter by sector id.",
                minimum=1,
                maximum=100000,
                aliases=("sectorId",),
            ),
        ),
        ttl="history",
        paginated=True,
    ),
    DatasetSpec(
        id="company-profile",
        title="Company Profile (Complete RSC Payload)",
        category="Corporate Actions & Filings",
        description=(
            "Complete raw company profile payload extracted from the public company page RSC "
            "stream: todaysPriceData, securityData, generalInfo, faqs, dividendRightShareData, "
            "sectorContext and titles."
        ),
        base="PAGE",
        path="/company/{symbol}",
        path_params=(_path_symbol(),),
        ttl="live",
        extractor="company_rsc",
        notes="Extracted server-side from the public HTML page (not a JSON API endpoint).",
    ),
    DatasetSpec(
        id="dividends",
        title="Dividends",
        category="Corporate Actions & Filings",
        description="Dividend/bonus announcements with dates, fiscal year and status (paged).",
        base="CJ",
        path="/dividend",
        params=(
            ParamSpec(name="FiscalYear", type="string", description="Fiscal year, e.g. 2082.", aliases=("fiscalYear",), example="2082"),
            _symbol_param(),
            ParamSpec(name="ListedStocksOnly", type="bool", description="Only listed stocks (true/false).", aliases=("listedStocksOnly",)),
            ParamSpec(name="SectorId", type="int", description="Filter by sector id.", minimum=1, maximum=100000, aliases=("sectorId",)),
            ParamSpec(name="InstrumentId", type="int", description="Filter by instrument type id.", minimum=1, maximum=100000, aliases=("instrumentId",)),
            ParamSpec(name="IsPromoter", type="bool", description="Promoter vs public filter (true/false).", aliases=("isPromoter",)),
            ParamSpec(name="Search", type="string", description="Search text.", aliases=("search",)),
            ParamSpec(name="OrderBy", type="string", description="Sort field.", aliases=("orderBy",)),
            ParamSpec(name="Order", type="enum", description="Sort direction.", choices=_ORDER, aliases=("order",)),
            *_page_params(),
        ),
        ttl="live",
        paginated=True,
    ),
    DatasetSpec(
        id="public-offerings",
        title="Public Offerings (IPO / FPO / Right / etc.)",
        category="Corporate Actions & Filings",
        description="Public issues with price, units, dates, issue manager, rating and status (paged).",
        base="CJ",
        path="/public-offering",
        params=(
            ParamSpec(name="For", type="enum", description="Target applicant group.", choices=_OFFER_FOR, aliases=("for",)),
            ParamSpec(name="Type", type="enum", description="Offering type.", choices=_OFFER_TYPES, aliases=("type",)),
            _symbol_param(),
            ParamSpec(name="Search", type="string", description="Search text.", aliases=("search",)),
            ParamSpec(name="OrderBy", type="string", description="Sort field.", aliases=("orderBy",)),
            ParamSpec(name="Order", type="enum", description="Sort direction.", choices=_ORDER, aliases=("order",)),
            *_page_params(),
        ),
        ttl="live",
        paginated=True,
    ),
    DatasetSpec(
        id="announcements",
        title="Announcements & Events",
        category="Corporate Actions & Filings",
        description="Corporate and NEPSE announcements/events with attachments/new links (paged).",
        base="CJ",
        path="/announcement",
        params=(
            _symbol_param(),
            ParamSpec(name="IsEvent", type="bool", description="Filter events (true/false).", aliases=("isEvent",)),
            ParamSpec(name="Type", type="enum", description="Announcement type.", choices=_ANN_TYPES, aliases=("type",)),
            ParamSpec(name="Category", type="enum", description="Announcement category.", choices=_ANN_CATEGORIES, aliases=("category",)),
            ParamSpec(name="Source", type="enum", description="Announcement source.", choices=_ANN_SOURCES, aliases=("source",)),
            ParamSpec(name="DateFrom", type="date", description="Start date (YYYY-MM-DD).", aliases=("dateFrom",)),
            ParamSpec(name="DateTo", type="date", description="End date (YYYY-MM-DD).", aliases=("dateTo",)),
            *_page_params(),
        ),
        ttl="live",
        paginated=True,
    ),
    DatasetSpec(
        id="stock-actions",
        title="Stock Action Events",
        category="Corporate Actions & Filings",
        description="Full public stock-action event stream (price/volume/technical signals) with filters (paged).",
        base="CJ",
        path="/stock-action/event/public",
        params=(
            _symbol_param(),
            ParamSpec(name="Category", type="enum", description="Signal category.", choices=_ACTION_CATEGORIES, aliases=("category",)),
            ParamSpec(name="Severity", type="enum", description="Signal severity.", choices=_ACTION_SEVERITIES, aliases=("severity",)),
            ParamSpec(name="BadgeType", type="enum", description="Signal badge type.", choices=_ACTION_BADGES, aliases=("badgeType",)),
            ParamSpec(name="Code", type="string", description="Action code from stock-actions-codes.", aliases=("code",)),
            ParamSpec(name="SessionDate", type="date", description="Session date (YYYY-MM-DD).", aliases=("sessionDate",)),
            *_page_params(),
        ),
        ttl="live",
        paginated=True,
    ),
    DatasetSpec(
        id="stock-actions-summary",
        title="Stock Action Session Summary",
        category="Corporate Actions & Filings",
        description="Aggregated bullish/bearish/neutral sentiment and category/severity counts for a session.",
        base="CJ",
        path="/stock-action/event/public/summary",
        params=(
            ParamSpec(name="date", type="date", description="Session date (YYYY-MM-DD); defaults to latest session.", example="2026-12-23"),
            ParamSpec(name="symbol", type="symbol", description="Limit summary to one symbol.", aliases=("Symbol",), example="NABIL"),
        ),
        ttl="live",
    ),
    DatasetSpec(
        id="stock-actions-codes",
        title="Stock Action Codes",
        category="Corporate Actions & Filings",
        description="Dictionary of all stock-action event codes, names and categories.",
        base="CJ",
        path="/stock-action/event/public/code",
        ttl="static",
    ),
    DatasetSpec(
        id="holidays",
        title="Holiday Calendar",
        category="Corporate Actions & Filings",
        description="NEPSE holiday calendar (paged; year optional).",
        base="CJ",
        path="/holiday",
        params=(
            ParamSpec(name="year", type="int", description="Calendar year (e.g. 2026).", minimum=2000, maximum=2100, example=2026),
            *_page_params(),
        ),
        ttl="static",
        paginated=True,
    ),
    DatasetSpec(
        id="holiday-today",
        title="Today's Holiday Status",
        category="Corporate Actions & Filings",
        description="Whether today is a NEPSE holiday and its description.",
        base="CJ",
        path="/holiday/today",
        ttl="live",
    ),
    DatasetSpec(
        id="featured-items",
        title="Featured Items / Banners",
        category="Corporate Actions & Filings",
        description="Featured banner/promotional items with targeting, timers and display rules (paged).",
        base="CJ",
        path="/featured-item",
        params=_page_params(),
        ttl="live",
        paginated=True,
    ),
    DatasetSpec(
        id="margin-trade",
        title="Margin Trading Data",
        category="Corporate Actions & Filings",
        description="Margin-trade eligible securities, daily series, sectors and totals for a date range.",
        base="CJ",
        path="/margin-trade",
        params=(
            ParamSpec(name="from", type="date", description="Start date (YYYY-MM-DD).", aliases=("From",)),
            ParamSpec(name="to", type="date", description="End date (YYYY-MM-DD).", aliases=("To",)),
            _symbol_param(),
        ),
        ttl="live",
    ),

    # ------------------------------------------------------------- technicals
    DatasetSpec(
        id="technical-ratings",
        title="Technical Ratings",
        category="Stocks & Securities",
        description="Moving-average and oscillator buy/neutral/sell technical ratings for one symbol.",
        base="CJ",
        path="/technical-analysis/technical-ratings/{symbol}",
        path_params=(_path_symbol(),),
        ttl="live",
    ),

    # --------------------------------------------------- floorsheet & trades
    DatasetSpec(
        id="floorsheet",
        title="Floorsheet (v2, Full Trade Records)",
        category="Floorsheet & Trades",
        description=(
            "Latest session trades with complete broker/contract fields and session totals (paged). "
            "Supports Symbol/BuyerId/SellerId filters and ordering."
        ),
        base="IR",
        path="/floorsheet",
        params=(
            *_page_params(),
            _symbol_param(),
            ParamSpec(name="BuyerId", type="string", description="Buyer broker/member id (e.g. 49).", aliases=("buyerId",)),
            ParamSpec(name="SellerId", type="string", description="Seller broker/member id (e.g. 49).", aliases=("sellerId",)),
            ParamSpec(name="orderBy", type="string", description="Sort field (e.g. contractId).", example="contractId"),
            ParamSpec(name="order", type="enum", description="Sort direction.", choices=_ORDER),
        ),
        ttl="live",
        paginated=True,
    ),
    DatasetSpec(
        id="floorsheet-v1",
        title="Floorsheet (v1, Raw Page)",
        category="Floorsheet & Trades",
        description=(
            "Raw v1 floorsheet page with totals and the upstream floorsheets wrapper. "
            "Pages start at 0; response includes totalAmount, totalQty, totalTrades and floorsheets."
        ),
        base="vH",
        path="/floorsheet",
        params=(
            ParamSpec(name="page", type="int", description="0-based page number.", default=0, minimum=0, maximum=100000, aliases=("Page",)),
            _size(100, name="pageSize", aliases=("Size",), description="Rows per page (1–500; defaults to 100)."),
            ParamSpec(name="date", type="date", description="Session date (YYYY-MM-DD); defaults to latest.", aliases=("Date",)),
        ),
        ttl="live",
        paginated=True,
    ),
    DatasetSpec(
        id="bulk-transactions",
        title="Bulk Transactions (Stock Aggregates)",
        category="Floorsheet & Trades",
        description=(
            "Bulk transaction aggregates per stock/broker with quantity, rate, amount and parties (paged). "
            "Upstream uses lowercase page/pageSize; Page/Size are accepted as aliases."
        ),
        base="vH",
        path="/floorsheet/bulk-transactions",
        params=(
            ParamSpec(name="date", type="date", description="Session date (YYYY-MM-DD); defaults to latest.", aliases=("Date",)),
            _symbol_param(),
            ParamSpec(name="page", type="int", description="1-based page number.", default=1, minimum=1, maximum=100000, aliases=("Page",)),
            _size(100, name="pageSize", aliases=("Size",), description="Rows per page (1–500; defaults to 100)."),
            ParamSpec(name="MinimumQuantity", type="int", description="Only transactions at/above this quantity.", minimum=1, maximum=100000000000, aliases=("minimumQuantity",), example=3000),
            ParamSpec(name="BuyerBroker", type="string", description="Buyer broker code/id.", aliases=("buyerBroker",), example="49"),
            ParamSpec(name="SellerBroker", type="string", description="Seller broker code/id.", aliases=("sellerBroker",), example="49"),
            ParamSpec(name="EquityOnly", type="bool", description="Equity-only filter (true/false).", aliases=("equityOnly",)),
        ),
        ttl="live",
        paginated=True,
    ),
    DatasetSpec(
        id="bulk-transactions-mkt",
        title="Bulk Transactions by Market / Stock",
        category="Floorsheet & Trades",
        description=(
            "Market-wide bulk transaction groups by stock and broker for a session, including "
            "contract ranges, prices, quantities and change percent. Optional symbol narrows the payload."
        ),
        base="vH",
        path="/floorsheet/bulk-transactions/mkt",
        params=(
            ParamSpec(name="date", type="date", description="Session date (YYYY-MM-DD); defaults to latest.", aliases=("Date",)),
            _symbol_param(),
            ParamSpec(
                name="brokerId",
                type="string",
                description="Broker id accepted by upstream (the public payload is currently market-wide).",
                aliases=("BrokerId",),
            ),
        ),
        ttl="live",
    ),
    DatasetSpec(
        id="unusual-trades",
        title="Unusual Trades",
        category="Floorsheet & Trades",
        description="Unusual trade groups with broker parties, price range, volume and turnover for a session.",
        base="vH",
        path="/floorsheet/unusual-trades",
        params=(
            ParamSpec(name="date", type="date", description="Session date (YYYY-MM-DD); defaults to latest.", aliases=("Date",)),
        ),
        ttl="live",
    ),
    DatasetSpec(
        id="rate-trade-breakdown",
        title="Rate-wise Trade Breakdown",
        category="Floorsheet & Trades",
        description="Trade quantity/amount/transaction breakdown by price rate for one symbol.",
        base="vH",
        path="/floorsheet/rate-trade-breakdown",
        params=(
            _symbol_param(required=True, aliases=("Symbol",)),
            ParamSpec(name="date", type="date", description="Session date (YYYY-MM-DD); defaults to latest.", aliases=("Date",)),
        ),
        ttl="live",
    ),

    # ---------------------------------------------------------------- brokers
    DatasetSpec(
        id="brokers",
        title="Broker Directory (Full)",
        category="Brokers",
        description="Full broker directory with addresses, websites and nested broker contacts (paged).",
        base="CJ",
        path="/broker",
        params=_page_params(),
        ttl="static",
        paginated=True,
    ),
    DatasetSpec(
        id="brokers-all",
        title="All Brokers (Compact List)",
        category="Brokers",
        description="Compact list of all licensed brokers (id, code, slug, name, logo and TMS URL).",
        base="CJ",
        path="/broker/all",
        ttl="static",
    ),
    DatasetSpec(
        id="broker-mini-analysis",
        title="Broker Mini Analysis",
        category="Brokers",
        description="Broker analytics: 30-day/latest turnover, branches, ratings and average transfer/deposit days.",
        base="CJ",
        path="/broker/mini-analysis",
        ttl="history",
    ),
    DatasetSpec(
        id="broker-ratings",
        title="Public Broker Ratings & Reviews",
        category="Brokers",
        description="Public user reviews/ratings for brokers (flat list; filter by BrokerId).",
        base="aC",
        path="/broker/rating/public",
        params=(
            ParamSpec(name="BrokerId", type="int", description="Broker id (from broker directory).", minimum=1, maximum=100000, aliases=("brokerId",), example=1),
            _page(),
            _size(100),
        ),
        ttl="live",
        notes="The upstream currently returns a flat list; Page is passed through but may be ignored by upstream.",
    ),

    # ------------------------------------------------------------------- news
    DatasetSpec(
        id="stock-news",
        title="Stock News",
        category="News & Content",
        description="News articles with summaries, images, published dates and related stock symbols (paged).",
        base="oS",
        path="/news/sharehub/stock-news",
        params=(
            ParamSpec(
                name="companySymbol",
                type="symbol",
                description="Filter news by related stock symbol (e.g. NABIL).",
                aliases=("symbol", "Symbol"),
                example="NABIL",
            ),
            ParamSpec(name="search", type="string", description="Search news titles/summaries.", aliases=("Search",), example="rate"),
            ParamSpec(
                name="page",
                type="int",
                description="1-based page number.",
                default=1,
                minimum=1,
                maximum=100000,
                aliases=("Page",),
            ),
            ParamSpec(
                name="limit",
                type="int",
                description="Items per page (1–500; defaults to 100).",
                default=100,
                minimum=1,
                maximum=500,
                aliases=("Size", "size"),
            ),
        ),
        ttl="live",
        paginated=True,
        notes="Arthakendra's news API uses limit (not Size) for page size.",
    ),
)

DATASET_MAP: dict[str, DatasetSpec] = {d.id: d for d in DATASETS}

# Keep observed schema aligned with the registry.  dataset_fields.py was
# generated from live responses; unknown ids would silently lose documentation,
# so fail fast at import time during development.
_missing_schema = sorted(set(DATASET_MAP) - set(KNOWN_FIELDS))
if _missing_schema:  # pragma: no cover - guard for future edits
    raise RuntimeError(f"Missing field schema for raw datasets: {_missing_schema}")


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

_SYMBOL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,23}$")
_FISCAL_YEAR_RE = re.compile(r"^\d{3}/\d{3}$")
_TRUE = {"true", "1", "yes", "on"}
_FALSE = {"false", "0", "no", "off"}


def _validate_symbol(raw: Any, what: str) -> str:
    v = str(raw).strip().upper() if raw is not None else ""
    if not v:
        raise ApiError(400, "INVALID_PARAM", f"'{what}' is required")
    if not _SYMBOL_RE.match(v):
        raise ApiError(400, "INVALID_SYMBOL", f"'{what}' must be a valid NEPSE symbol")
    return v


def _validate_bool(raw: Any, what: str) -> str:
    v = str(raw).strip().lower()
    if v in _TRUE:
        return "true"
    if v in _FALSE:
        return "false"
    raise ApiError(400, "INVALID_PARAM", f"'{what}' must be true or false")


def _validate_date(raw: Any, what: str) -> str:
    # local import to keep module import lightweight and avoid cycles
    from ..validation import require_date

    return require_date(str(raw), what)


def _validate_int(raw: Any, p: ParamSpec) -> int:
    try:
        n = int(str(raw).strip())
    except Exception:
        raise ApiError(400, "INVALID_PARAM", f"'{p.name}' must be an integer")
    if p.minimum is not None and n < p.minimum:
        raise ApiError(400, "INVALID_PARAM", f"'{p.name}' must be between {p.minimum} and {p.maximum}")
    if p.maximum is not None and n > p.maximum:
        raise ApiError(400, "INVALID_PARAM", f"'{p.name}' must be between {p.minimum} and {p.maximum}")
    return n


def _validate_enum(raw: Any, p: ParamSpec) -> str:
    v = str(raw).strip()
    for choice in p.choices:
        if choice.lower() == v.lower():
            return choice
    raise ApiError(400, "INVALID_PARAM", f"'{p.name}' must be one of: {', '.join(p.choices)}")


def _validate_scalar(p: ParamSpec, raw: Any) -> Any:
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        if p.required:
            raise ApiError(400, "INVALID_PARAM", f"Missing required parameter '{p.name}'")
        return None
    if p.type == "symbol":
        return _validate_symbol(raw, p.name)
    if p.type == "int":
        return _validate_int(raw, p)
    if p.type == "bool":
        return _validate_bool(raw, p.name)
    if p.type == "date":
        return _validate_date(raw, p.name)
    if p.type == "enum":
        return _validate_enum(raw, p)
    if p.type == "string":
        v = str(raw).strip()
        if "\x00" in v:
            raise ApiError(400, "INVALID_PARAM", f"'{p.name}' contains an invalid character")
        if len(v) > 500:
            raise ApiError(400, "INVALID_PARAM", f"'{p.name}' is too long (max 500 chars)")
        return v
    if p.type == "multi_int":
        return _validate_multi_int(p, [raw])
    raise ApiError(500, "INVALID_PARAM", f"Unsupported parameter type for '{p.name}'")


def _validate_multi_int(p: ParamSpec, raws: list[Any]) -> list[int]:
    values: list[int] = []
    for raw in raws:
        if raw is None:
            continue
        for piece in str(raw).split(","):
            piece = piece.strip()
            if not piece:
                continue
            n = _validate_int(piece, p)
            if n not in values:
                values.append(n)
    if not values and p.required:
        raise ApiError(400, "INVALID_PARAM", f"Missing required parameter '{p.name}'")
    if len(values) > 100:
        raise ApiError(400, "INVALID_PARAM", f"Too many values for '{p.name}' (max 100)")
    return values


def _validate_quarter_fiscal_years(body: Any) -> dict:
    if not isinstance(body, dict):
        raise ApiError(400, "INVALID_PARAM", "Request body must be a JSON object")
    extra = [k for k in body if k != "quarterFiscalYears"]
    if extra:
        raise ApiError(400, "INVALID_PARAM", f"Unknown body field(s): {', '.join(map(str, extra))}")
    rows = body.get("quarterFiscalYears")
    if not isinstance(rows, list) or not rows:
        raise ApiError(400, "INVALID_PARAM", "quarterFiscalYears must be a non-empty array")
    if len(rows) > 100:
        raise ApiError(400, "INVALID_PARAM", "quarterFiscalYears can contain at most 100 entries")
    cleaned: list[dict] = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ApiError(400, "INVALID_PARAM", f"quarterFiscalYears[{i}] must be an object")
        allowed = {"symbol", "quarter", "fiscalYear"}
        extra_row = [k for k in row if k not in allowed]
        if extra_row:
            raise ApiError(400, "INVALID_PARAM", f"Unknown field(s) in quarterFiscalYears[{i}]: {', '.join(map(str, extra_row))}")
        symbol = _validate_symbol(row.get("symbol"), f"quarterFiscalYears[{i}].symbol")
        quarter = str(row.get("quarter") or "").strip().lower()
        if quarter not in ("q1", "q2", "q3", "q4"):
            raise ApiError(400, "INVALID_PARAM", f"quarterFiscalYears[{i}].quarter must be one of: q1, q2, q3, q4")
        fiscal_year = str(row.get("fiscalYear") or "").strip()
        if not _FISCAL_YEAR_RE.match(fiscal_year):
            raise ApiError(
                400,
                "INVALID_PARAM",
                f"quarterFiscalYears[{i}].fiscalYear must look like '083/084'",
            )
        cleaned.append({"symbol": symbol, "quarter": quarter, "fiscalYear": fiscal_year})
    return {"quarterFiscalYears": cleaned}


# ---------------------------------------------------------------------------
# Request building & catalog metadata
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class PreparedRequest:
    url: str
    params: list[tuple[str, Any]]
    body: dict | None
    cache_key: str


def _base_url(base: str) -> str:
    from ..config import get_settings

    s = get_settings()
    if base == "PAGE":
        return s.upstream_host
    return getattr(s, base)


def _param_lookup(p: ParamSpec) -> list[str]:
    names = [p.name, *p.aliases]
    return names


def prepare_request(
    spec: DatasetSpec,
    *,
    path_value: str | None = None,
    query_items: list[tuple[str, str]] | None = None,
    body: Any = None,
) -> PreparedRequest:
    """Validate client input and build the upstream URL/params/body/cache key."""
    query_items = list(query_items or [])

    # ---- path params ------------------------------------------------------
    path_values: dict[str, Any] = {}
    consumed_path_query: set[int] = set()
    if spec.path_params:
        if path_value is not None:
            if len(spec.path_params) != 1:
                raise ApiError(400, "INVALID_PARAM", f"Dataset '{spec.id}' expects multiple path parameters")
            p = spec.path_params[0]
            path_values[p.name] = _validate_scalar(p, path_value)
            # If the same path parameter is also in the query string, reject it.
            for idx, (k, _v) in enumerate(query_items):
                if k.lower() in {n.lower() for n in _param_lookup(p)}:
                    raise ApiError(
                        400,
                        "INVALID_PARAM",
                        f"Path parameter '{p.name}' was supplied in both the URL path and query string",
                    )
        else:
            for p in spec.path_params:
                names = {n.lower() for n in _param_lookup(p)}
                found: list[tuple[int, str]] = []
                for idx, (k, v) in enumerate(query_items):
                    if k.lower() in names:
                        found.append((idx, v))
                if found:
                    consumed_path_query.update(idx for idx, _ in found)
                    path_values[p.name] = _validate_scalar(p, found[-1][1])
                else:
                    raise ApiError(
                        400,
                        "INVALID_PARAM",
                        f"Missing required path parameter '{p.name}' for dataset '{spec.id}'",
                    )
    elif path_value is not None:
        raise ApiError(400, "INVALID_PARAM", f"Dataset '{spec.id}' has no path parameters")

    # ---- query params -----------------------------------------------------
    query_specs: dict[str, ParamSpec] = {}
    for p in spec.params:
        for name in _param_lookup(p):
            query_specs.setdefault(name.lower(), p)

    raw_values: dict[str, list[Any]] = {p.name: [] for p in spec.params}
    unknown: list[str] = []
    for idx, (k, v) in enumerate(query_items):
        if idx in consumed_path_query:
            continue
        p = query_specs.get(k.lower())
        if p is None:
            # A query version of a path param (when no path value was used) was
            # consumed above; anything else is unknown.
            unknown.append(k)
            continue
        raw_values[p.name].append(v)
    if unknown:
        allowed = [p.name for p in spec.params] + [p.name for p in spec.path_params]
        raise ApiError(
            400,
            "INVALID_PARAM",
            f"Unknown parameter(s) for dataset '{spec.id}': {', '.join(unknown)}. Allowed: {', '.join(allowed)}",
        )

    upstream_params: list[tuple[str, Any]] = []
    for p in spec.params:
        raws = raw_values[p.name]
        if p.type == "multi_int":
            if not raws:
                if p.default is not None:
                    raws = [p.default]
                elif p.required:
                    raise ApiError(400, "INVALID_PARAM", f"Missing required parameter '{p.name}'")
            if raws:
                values = _validate_multi_int(p, raws)
                for v in values:
                    upstream_params.append((p.name, v))
            continue
        if raws:
            value = _validate_scalar(p, raws[-1])
        elif p.default is not None:
            value = _validate_scalar(p, p.default)
        elif p.required:
            raise ApiError(400, "INVALID_PARAM", f"Missing required parameter '{p.name}'")
        else:
            value = None
        if value is not None:
            upstream_params.append((p.name, value))

    # ---- body -------------------------------------------------------------
    cleaned_body: dict | None = None
    if spec.method == "POST":
        if spec.body_kind == "quarterFiscalYears":
            cleaned_body = _validate_quarter_fiscal_years(body)
        elif body is not None:
            if not isinstance(body, dict):
                raise ApiError(400, "INVALID_PARAM", "Request body must be a JSON object")
            cleaned_body = body
        else:
            raise ApiError(400, "INVALID_PARAM", "Request body is required for this dataset")
    elif body is not None:
        raise ApiError(400, "INVALID_PARAM", f"Dataset '{spec.id}' does not accept a request body")

    # ---- URL --------------------------------------------------------------
    quoted_path = spec.path
    for p in spec.path_params:
        quoted_path = quoted_path.replace(
            "{" + p.name + "}", quote(str(path_values[p.name]), safe="")
        )
    url = _base_url(spec.base).rstrip("/") + quoted_path

    # cache key: canonical representation of the validated request
    canonical = json.dumps(
        {
            "id": spec.id,
            "path": path_values,
            "params": upstream_params,
            "body": cleaned_body,
        },
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    cache_key = f"raw:{spec.id}:{hashlib.sha1(canonical.encode()).hexdigest()}"

    return PreparedRequest(url=url, params=upstream_params, body=cleaned_body, cache_key=cache_key)


def example_request(spec: DatasetSpec) -> PreparedRequest:
    """Build the catalog's example request for a dataset (used by bundles)."""
    path_val: str | None = None
    if spec.path_params:
        vals = _example_path_values(spec)
        # All current datasets have at most one path parameter.
        path_val = str(next(iter(vals.values())))
    query_items: list[tuple[str, str]] = []
    for p in spec.params:
        if p.type == "multi_int" and p.required:
            val = p.example if p.example is not None else (p.default if p.default is not None else "")
            query_items.append((p.name, str(val)))
        elif p.default is not None and not p.required:
            query_items.append((p.name, str(p.default)))
        elif p.required:
            val = p.example if p.example is not None else ("NABIL" if p.type == "symbol" else p.default)
            query_items.append((p.name, str(val)))
    body = spec.example_body if spec.method == "POST" else None
    return prepare_request(spec, path_value=path_val, query_items=query_items, body=body)


def _example_path_values(spec: DatasetSpec) -> dict[str, Any]:
    vals: dict[str, Any] = {}
    for p in spec.path_params:
        if p.example is not None:
            vals[p.name] = p.example
        elif p.type == "int":
            vals[p.name] = p.minimum if p.minimum is not None else 1
        elif p.type == "symbol":
            vals[p.name] = "NABIL"
        else:
            vals[p.name] = "example"
    return vals


def dataset_public(spec: DatasetSpec) -> dict:
    """JSON-serialisable catalog entry for one dataset."""
    fields = KNOWN_FIELDS.get(spec.id, {})
    path_examples = _example_path_values(spec)
    endpoint = f"/raw/{spec.id}"
    path_style_endpoint = f"/raw/{spec.id}/{quote(str(next(iter(path_examples.values()))), safe='')}" if spec.path_params else None

    # Build a useful example URL including path and default/required example values.
    example_query: list[tuple[str, Any]] = []
    for p in spec.params:
        if p.default is not None and not p.required:
            example_query.append((p.name, p.default))
        elif p.required:
            example_query.append((p.name, p.example if p.example is not None else ("NABIL" if p.type == "symbol" else p.default)))
    example_url = path_style_endpoint or endpoint
    if example_query:
        example_url += "?" + urlencode(example_query)

    base_url = _base_url(spec.base)
    public = {
        "id": spec.id,
        "title": spec.title,
        "category": spec.category,
        "description": spec.description,
        "method": spec.method,
        "endpoint": endpoint,
        "pathStyleEndpoint": path_style_endpoint,
        "exampleUrl": example_url,
        "upstream": {
            "base": spec.base,
            "host": base_url,
            "path": spec.path,
            "method": spec.method,
            "urlTemplate": base_url.rstrip("/") + spec.path,
        },
        "ttl": spec.ttl,
        "paginated": spec.paginated,
        "pathParameters": [p.public("path") for p in spec.path_params],
        "parameters": [p.public("query") for p in spec.params],
        "body": (
            {
                "kind": spec.body_kind,
                "description": (
                    "JSON object with a quarterFiscalYears array of "
                    "{symbol, quarter (q1–q4), fiscalYear (e.g. 083/084)} objects."
                ),
                "example": spec.example_body,
            }
            if spec.method == "POST"
            else None
        ),
        "fields": fields.get("fields", []),
        "topFields": fields.get("topFields", []),
        "nestedFields": fields.get("nestedFields", []),
        "fieldCount": len(fields.get("fields", [])),
        "nestedFieldCount": len(fields.get("nestedFields", [])),
        "notes": spec.notes,
    }
    return public


def catalog_public() -> dict:
    from ..envelope import now_utc_iso

    # preserve category discovery order
    categories: list[dict] = []
    seen: dict[str, dict] = {}
    for d in DATASETS:
        if d.category not in seen:
            entry = {"name": d.category, "count": 0}
            seen[d.category] = entry
            categories.append(entry)
        seen[d.category]["count"] += 1
    return {
        "name": "NEPSE Raw Data Catalog",
        "description": (
            "Every confirmed public ShareHub/Arthakendra dataset with full upstream fields, "
            "validated parameters, raw pass-through endpoints and a browser explorer."
        ),
        "generatedAt": now_utc_iso(),
        "marketOpen": is_market_open(),
        "count": len(DATASETS),
        "categories": categories,
        "explorer": "/explorer",
        "datasets": [dataset_public(d) for d in DATASETS],
        "extras": {
            "apiKeys": {
                "endpoints": ["/keys", "/keys/me", "/keys/{id}", "/keys/{id}/rotate"],
                "headers": ["X-Api-Key", "Authorization: Bearer <key>"],
                "query": "api_key",
                "defaultScopes": ["*"],
                "requiredByDefault": False,
            },
            "batch": {
                "endpoint": "POST /batch",
                "description": "Fetch up to 50 raw dataset requests concurrently with shared cache reuse.",
                "example": {
                    "requests": [
                        {"dataset": "market-status"},
                        {"dataset": "company-profile", "path": "NABIL"},
                        {"dataset": "stock-news", "params": {"companySymbol": "NABIL", "limit": 5}},
                    ]
                },
            },
            "bundles": [
                {"endpoint": "GET /bundle/stock/{symbol}", "description": "Stock research 360: quote, profile, fundamentals, peers, technicals, history, dividends, announcements, actions, news, rate breakdown."},
                {"endpoint": "GET /bundle/market", "description": "Market overview: status, home snapshot, indices, gainers/losers, circuit setup, 52w range, unusual trades."},
                {"endpoint": "GET /bundle/everything?ids=...", "description": "All 43 raw datasets (or selected ids) fetched concurrently in one response."},
            ],
            "analytics": [
                {"endpoint": "GET /analytics/indicators/{symbol}?time=1Y", "description": "Locally-computed SMA/EMA/MACD/RSI/Bollinger/ATR/volume averages from cached history."},
            ],
        },
    }
