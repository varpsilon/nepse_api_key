"""Fundamentals and financials for the V2 root API."""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any
from . import data as upstream
from . import securities as sec
from .common import as_int, date_str, first_not_none, num, pct_change, round_or_none, safe_div, validate_symbol, today_date

_PERIOD_LABELS = {"q1": "Q1", "q2": "Q2", "q3": "Q3", "q4": "Q4"}


def _period_label(fiscal_year: str, quarter: str | None) -> str:
    q = _PERIOD_LABELS.get(str(quarter or "").lower(), (quarter or "").upper() or "FY")
    return f"{q}, {fiscal_year}" if fiscal_year else None


def _normalize_period(row: dict) -> dict:
    c = dict(row or {})
    values: dict[str, Any] = {}
    for v in c.get("values") or []:
        if isinstance(v, dict):
            key = v.get("key")
            if key:
                values[str(key)] = v.get("value")
    fy = str(c.get("fiscalYear") or "").strip()
    quarter = str(c.get("quarter") or "").strip().lower()
    is_annual = bool(c.get("isAnnualReport")) or (quarter == "q4")
    label = _period_label(fy, quarter)
    return {
        "id": as_int(c.get("id")),
        "symbol": str(c.get("symbol") or "").upper() or None,
        "fiscalYear": fy or None,
        "quarter": quarter or None,
        "isAnnualReport": is_annual,
        "isAudited": bool(c.get("isAudited")) if c.get("isAudited") is not None else None,
        "label": label,
        "values": values,
        "isAnnualReportFlag": bool(c.get("isAnnualReport")) if c.get("isAnnualReport") is not None else None,
    }


def _map_metrics(values: dict) -> dict:
    v = dict(values or {})
    metrics = {
        "eps": v.get("eps"),
        "net_profit": v.get("net_profit"),
        "operating_profit": v.get("operating_profit"),
        "distributable_profit": v.get("distributable_profit"),
        "dps": v.get("dps"),
        "net_worth": v.get("net_worth"),
        "book_value_per_share": v.get("net_worth"),
        "net_worth_per_share": v.get("net_worth"),
        "roe": v.get("roe"),
        "roa": v.get("roa"),
        "roce": None,
        "total_equity": v.get("total_equity"),
        "total_assets": v.get("total_assets"),
        "total_liabilities": v.get("total_liabilities"),
        "paid_up_capital": first_not_none(num(v.get("paidup_capital")), num(v.get("paid_up_capital"))),
        "reserves": v.get("reserve"),
        "reserve_surplus": v.get("reserve_surplus"),
        "retained_earnings": v.get("retained_earning"),
        "share_premium": v.get("share_premium"),
        "deposit": v.get("deposit"),
        "loan": v.get("loan"),
        "loan_and_advance_bfi": v.get("loan_and_advance_bfi"),
        "npl": v.get("npl"),
        "capital_fund_to_rwa": v.get("capital_fund_to_rwa"),
        "cd_ratio": v.get("cd_ratio"),
        "base_rate": v.get("base_rate"),
        "cost_of_fund": v.get("cost_of_fund"),
        "interest_spread": v.get("interest_spread"),
        "net_interest_income": v.get("net_interest_income"),
        "net_fee_commission_income": v.get("net_fee_commission_income"),
        "cash": v.get("cash"),
        "price_earning_ratio": v.get("price_earning_ratio"),
        "profit_before_tax": v.get("profit_before_tax"),
        "net_profit_loss": v.get("net_profit_loss"),
        "total_comprehensive_income": v.get("total_comprehensive_income"),
        "other_comprehensive_income": v.get("other_comprehensive_income"),
        "share_capital": v.get("share_capital"),
        "profit_margin": None,
        "revenue": None,
        "operating_expenses": None,
        "current_ratio": None,
        "quick_ratio": None,
        "solvency_ratio": None,
        "premium_income": None,
        "claims_ratio": None,
        "net_interest_margin": None,
    }
    # computed
    npl = num(metrics.get("npl"))
    cd = num(metrics.get("cd_ratio"))
    total_liabilities = num(metrics.get("total_liabilities"))
    total_equity = num(metrics.get("total_equity"))
    total_assets = num(metrics.get("total_assets"))
    net_profit = num(metrics.get("net_profit"))
    eps = num(metrics.get("eps"))
    dps = num(metrics.get("dps"))
    return {
        "metrics": metrics,
        "computed": {
            "debt_to_equity": round_or_none(safe_div(total_liabilities, total_equity), 4),
            "liabilities_to_assets": round_or_none(safe_div(total_liabilities, total_assets), 4),
            "equity_to_assets": round_or_none(safe_div(total_equity, total_assets), 4),
            "cash_to_assets": round_or_none(safe_div(num(metrics.get("cash")), total_assets), 4),
            "dividend_payout_ratio": round_or_none(safe_div(dps, eps) * 100.0 if (dps is not None and eps is not None and eps > 0) else None, 3),
            "net_profit_margin": None,
            "interest_spread": round_or_none(num(metrics.get("interest_spread")), 4),
            "capital_adequacy": round_or_none(num(metrics.get("capital_fund_to_rwa")), 4),
            "loan_to_deposit": round_or_none(safe_div(num(metrics.get("loan")), num(metrics.get("deposit"))), 4),
            "net_interest_income_per_deposit": round_or_none(safe_div(num(metrics.get("net_interest_income")), num(metrics.get("deposit"))), 4),
        },
        "unavailable": [
            "roce", "current_ratio", "quick_ratio", "solvency_ratio", "premium_income",
            "claims_ratio", "net_interest_margin", "revenue", "operating_expenses", "profit_margin",
            "ROCE (requires total capital employed)",
        ],
    }


async def periods_for(symbol: str) -> list[dict]:
    sym = validate_symbol(symbol)
    rows = await upstream.fundamental_values(sym)
    out = []
    for r in rows or []:
        if isinstance(r, dict) and r.get("values"):
            out.append(_normalize_period(r))
    out.sort(key=lambda r: (r.get("fiscalYear") or "", r.get("quarter") or ""), reverse=True)
    return out


def _select_period(rows: list[dict], fiscal_year: str | None, quarter: str | None) -> dict | None:
    if not rows:
        return None
    if fiscal_year or quarter:
        for r in rows:
            if fiscal_year and r.get("fiscalYear") == str(fiscal_year) and (not quarter or r.get("quarter") == str(quarter).lower()):
                return r
        return None
    return rows[0]


async def company_fundamentals(symbol: str, *, include_industry: bool = False) -> dict:
    sym = validate_symbol(symbol)
    periods = await periods_for(sym)
    latest = periods[0] if periods else None
    mini = (await sec.security_map()).get(sym) or {}
    out = {
        "symbol": sym,
        "name": mini.get("name"),
        "sector": mini.get("sector"),
        "sectorId": mini.get("sectorId"),
        "asOf": latest.get("label") if latest else None,
        "latestPeriod": latest,
        "periodCount": len(periods),
        "metrics": _map_metrics((latest or {}).get("values", {})) if latest else {"metrics": None, "computed": None, "unavailable": []},
        "performanceValue": None,
        "valuation": None,
        "price": {
            "ltp": round_or_none(mini.get("ltp"), 4),
            "change": round_or_none(mini.get("change"), 4),
            "changePercent": round_or_none(mini.get("changePercent"), 4),
            "marketCap": mini.get("marketCap"),
            "peRatio": round_or_none(mini.get("peRatio"), 4),
            "pbv": round_or_none(mini.get("pricePerBookValue"), 4),
            "eps": round_or_none(mini.get("eps"), 4),
            "oneYearYield": round_or_none(mini.get("oneYearYield"), 4),
        },
        "availability": {
            "fullBalanceSheet": {"available": False, "note": "Upstream publishes summary bank/business metrics, not a full standardized balance sheet for every sector."},
            "cashFlowStatement": {"available": False, "note": "Upstream publishes no operating/investing/financing cash-flow statement."},
            "industryComparison": {"available": include_industry, "note": "Pass includeIndustry=true to fetch the upstream sector average."},
        },
    }
    if include_industry:
        try:
            from .common import raw
            ind = await raw("fundamental-industry-average", path=sym)
            out["industryAverage"] = ind
        except Exception:
            out["industryAverage"] = None
    return out


async def financials_statements(symbol: str, fiscal_year: str | None = None, quarter: str | None = None) -> dict:
    sym = validate_symbol(symbol)
    periods = await periods_for(sym)
    sel = _select_period(periods, fiscal_year, quarter)
    if sel is None and (fiscal_year or quarter):
        from ..errors import ApiError
        raise ApiError(404, "NOT_FOUND", f"No reported period {fiscal_year or ''}{' ' + quarter if quarter else ''} for '{sym}'")
    mapped = _map_metrics((sel or {}).get("values", {})) if sel else None
    return {
        "symbol": sym,
        "name": (await sec.security_map()).get(sym, {}).get("name"),
        "period": {
            "id": (sel or {}).get("id"),
            "fiscalYear": (sel or {}).get("fiscalYear"),
            "quarter": (sel or {}).get("quarter"),
            "label": (sel or {}).get("label"),
            "isAnnualReport": (sel or {}).get("isAnnualReport"),
            "isAudited": (sel or {}).get("isAudited"),
        } if sel else None,
        "balanceSheet": {
            "totalAssets": mapped["metrics"].get("total_assets") if mapped else None,
            "totalLiabilities": mapped["metrics"].get("total_liabilities") if mapped else None,
            "totalEquity": mapped["metrics"].get("total_equity") if mapped else None,
            "paidUpCapital": mapped["metrics"].get("paid_up_capital") if mapped else None,
            "reserves": mapped["metrics"].get("reserves") if mapped else None,
            "reserveSurplus": mapped["metrics"].get("reserve_surplus") if mapped else None,
            "retainedEarnings": mapped["metrics"].get("retained_earnings") if mapped else None,
            "sharePremium": mapped["metrics"].get("share_premium") if mapped else None,
            "cash": mapped["metrics"].get("cash") if mapped else None,
            "deposit": mapped["metrics"].get("deposit") if mapped else None,
            "loan": mapped["metrics"].get("loan") if mapped else None,
            "loanAndAdvanceBfi": mapped["metrics"].get("loan_and_advance_bfi") if mapped else None,
        },
        "incomeStatement": {
            "netProfit": mapped["metrics"].get("net_profit") if mapped else None,
            "operatingProfit": mapped["metrics"].get("operating_profit") if mapped else None,
            "distributableProfit": mapped["metrics"].get("distributable_profit") if mapped else None,
            "profitBeforeTax": mapped["metrics"].get("profit_before_tax") if mapped else None,
            "netProfitLoss": mapped["metrics"].get("net_profit_loss") if mapped else None,
            "totalComprehensiveIncome": mapped["metrics"].get("total_comprehensive_income") if mapped else None,
            "netInterestIncome": mapped["metrics"].get("net_interest_income") if mapped else None,
            "netFeeCommissionIncome": mapped["metrics"].get("net_fee_commission_income") if mapped else None,
            "revenue": None,
            "operatingExpenses": None,
        },
        "cashFlow": {
            "available": False,
            "note": "Upstream publishes no operating/investing/financing cash-flow statement. Cash balance (not cash flow) is listed above.",
            "cash": mapped["metrics"].get("cash") if mapped else None,
        },
        "ratios": {
            **(mapped["computed"] if mapped else {}),
            "roe": mapped["metrics"].get("roe") if mapped else None,
            "roa": mapped["metrics"].get("roa") if mapped else None,
            "eps": mapped["metrics"].get("eps") if mapped else None,
            "dps": mapped["metrics"].get("dps") if mapped else None,
            "netWorth": mapped["metrics"].get("net_worth") if mapped else None,
            "npl": mapped["metrics"].get("npl") if mapped else None,
            "capitalFundToRwa": mapped["metrics"].get("capital_fund_to_rwa") if mapped else None,
            "cdRatio": mapped["metrics"].get("cd_ratio") if mapped else None,
            "baseRate": mapped["metrics"].get("base_rate") if mapped else None,
            "costOfFund": mapped["metrics"].get("cost_of_fund") if mapped else None,
            "interestSpread": mapped["metrics"].get("interest_spread") if mapped else None,
            "priceEarningRatio": mapped["metrics"].get("price_earning_ratio") if mapped else None,
        },
        "unavailable": mapped["unavailable"] if mapped else [],
        "periodCount": len(periods),
        "calculated": True,
    }


async def financials_quarterly(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    periods = await periods_for(sym)
    q = [p for p in periods if p.get("quarter")]
    return {"symbol": sym, "count": len(q), "periods": q, "note": "Quarterly reports as published (isAnnualReport flag is not consistently provided upstream; use quarter field)."}


async def financials_annual(symbol: str) -> dict:
    sym = validate_symbol(symbol)
    periods = await periods_for(sym)
    a = [p for p in periods if p.get("isAnnualReport") or p.get("quarter") == "q4"]
    return {"symbol": sym, "count": len(a), "periods": a, "note": "Annual statements are derived from the fiscal-year Q4 rows; upstream does not consistently flag isAnnualReport, so Q4 rows are used as annual anchors."}


async def financials_ratios(symbol: str, fiscal_year: str | None = None, quarter: str | None = None) -> dict:
    sym = validate_symbol(symbol)
    periods = await periods_for(sym)
    sel = _select_period(periods, fiscal_year, quarter)
    if sel is None:
        from ..errors import ApiError
        raise ApiError(404, "NOT_FOUND", f"No reported period found for '{sym}'")
    mapped = _map_metrics(sel.get("values", {}))
    mini = (await sec.security_map()).get(sym) or {}
    return {
        "symbol": sym,
        "name": mini.get("name"),
        "period": {"fiscalYear": sel.get("fiscalYear"), "quarter": sel.get("quarter"), "label": sel.get("label"), "isAnnualReport": sel.get("isAnnualReport")},
        "metrics": mapped["metrics"],
        "computed": mapped["computed"],
        "live": {"peRatio": round_or_none(mini.get("peRatio"), 4), "pbv": round_or_none(mini.get("pricePerBookValue"), 4), "marketCap": mini.get("marketCap"), "eps": round_or_none(mini.get("eps"), 4), "oneYearYield": round_or_none(mini.get("oneYearYield"), 4)},
        "formulas": {
            "debt_to_equity": "totalLiabilities / totalEquity",
            "liabilities_to_assets": "totalLiabilities / totalAssets",
            "equity_to_assets": "totalEquity / totalAssets",
            "cash_to_assets": "cash / totalAssets",
            "dividend_payout_ratio": "dps / eps * 100 (when eps > 0)",
            "loan_to_deposit": "loan / deposit",
            "net_interest_income_per_deposit": "netInterestIncome / deposit",
        },
        "unavailable": mapped["unavailable"],
        "calculated": True,
        "note": "Calculated metrics use published upstream values. Some required ratios (ROCE, current/quick ratio, NIM, solvency, revenue/expenses) are not published upstream and are intentionally null.",
    }


async def financials_history(symbol: str, metrics: list[str] | None = None) -> dict:
    sym = validate_symbol(symbol)
    periods = await periods_for(sym)
    wanted = set(metrics or [])
    keys_order = [
        "eps", "net_profit", "operating_profit", "distributable_profit", "dps", "net_worth",
        "roe", "roa", "total_equity", "total_assets", "total_liabilities", "paidup_capital",
        "npl", "capital_fund_to_rwa", "cd_ratio", "base_rate", "cost_of_fund", "interest_spread",
        "net_interest_income", "cash", "reserve_surplus", "share_premium",
    ]
    out_rows = []
    for p in periods:
        values = p.get("values") or {}
        row = {"fiscalYear": p.get("fiscalYear"), "quarter": p.get("quarter"), "label": p.get("label"), "isAnnualReport": p.get("isAnnualReport")}
        for k in keys_order:
            if not wanted or k in wanted:
                row[k] = values.get(k)
        out_rows.append(row)
    return {"symbol": sym, "count": len(out_rows), "metrics": sorted(wanted) if wanted else None, "periods": out_rows, "note": "Historical reported metrics; unavailable fields are null."}


async def fundamentals_all(sector: str | None = None, search: str | None = None, top: int | None = None, page: int = 1, size: int | None = None) -> dict:
    rows = await sec.active_equities_clean()
    if sector:
        sector_target = await sec.resolve_sector_name(sector)
        rows = [r for r in rows if str(r.get("sector") or "").strip().lower() == str(sector_target or "").strip().lower()]
    if search:
        q = search.strip().lower()
        rows = [r for r in rows if q in str(r.get("symbol") or "").lower() or q in str(r.get("name") or "").lower()]
    rows.sort(key=lambda r: str(r.get("symbol") or ""))
    out = []
    for r in rows:
        out.append({
            "symbol": r.get("symbol"),
            "name": r.get("name"),
            "sector": r.get("sector"),
            "sectorId": r.get("sectorId"),
            "instrumentType": r.get("instrumentType"),
            "activeStatus": r.get("activeStatus"),
            "ltp": round_or_none(r.get("ltp"), 4),
            "marketCap": r.get("marketCap"),
            "floatCap": r.get("floatCap"),
            "eps": round_or_none(r.get("eps"), 4),
            "peRatio": round_or_none(r.get("peRatio"), 4),
            "bookValue": round_or_none(r.get("bookValue"), 4),
            "pricePerBookValue": round_or_none(r.get("pricePerBookValue"), 4),
            "oneYearYield": round_or_none(r.get("oneYearYield"), 4),
            "netProfit": r.get("netProfit"),
            "paidUpCapital": r.get("paidUpCapital"),
            "fiftyTwoWeekHigh": round_or_none(r.get("fiftyTwoWeekHigh"), 4),
            "fiftyTwoWeekLow": round_or_none(r.get("fiftyTwoWeekLow"), 4),
            "fiscalYear": r.get("fiscalYear"),
            "fundamentalPeriod": r.get("fundamentalPeriod"),
            "epsSurprise": None,
            "epsGrowthPercent": None,
        })
    total = len(out)
    if top is not None:
        out = out[:top]
        page = 1
        size = len(out)
    elif size is not None:
        start = (page - 1) * size
        out = out[start:start + size]
    else:
        size = total
    import math
    total_pages = math.ceil(total / size) if size else 0
    return {
        "count": len(out),
        "totalItems": total,
        "pageIndex": page,
        "pageSize": size or total,
        "totalPages": total_pages,
        "hasPrevious": page > 1,
        "hasNext": page < total_pages,
        "note": "Latest-snapshot fundamentals from upstream mini-screener. Detailed per-period statements come from /financials/{symbol}.",
        "rows": out,
    }
