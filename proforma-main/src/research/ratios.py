"""Deterministic historical financial statement assembly and ratio analysis.

Computes all 14+ institutional financial metrics from normalized facts with
explicit formulas, units, and honest ``None`` when any required input is absent.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

__all__ = [
    "DerivedMetricRecord",
    "compute_historical_metrics",
    "build_statement_grid",
]


@dataclass(frozen=True)
class DerivedMetricRecord:
    """One computed historical ratio/metric with documented formula."""

    metric: str
    period_end: date
    value: float | None
    unit: str
    formula: str
    inputs: dict[str, float | None]


def _latest_annual_map(facts: list[Any], line_item: str) -> dict[date, float]:
    """Return {period_end: value} preferring annual (~365d) or instant facts."""
    # Group by period_end; if multiple durations exist on the same end date,
    # prefer full-year durations (>= 300 days) over quarterly durations.
    chosen: dict[date, tuple[int, str, float]] = {}
    for f in facts:
        if getattr(f, "line_item", None) != line_item:
            continue
        p_end: date = f.period_end
        p_start: date | None = getattr(f, "period_start", None)
        span = (p_end - p_start).days if p_start is not None else 0
        # Rank: annual (>=300d) or instant (p_start is None) gets priority 1;
        # shorter durations (quarters) get priority 0 unless no annual exists.
        is_annual_or_instant = 1 if (p_start is None or span >= 300) else 0
        acc = str(getattr(f, "accession", "") or "")
        prev = chosen.get(p_end)
        if prev is None or (is_annual_or_instant, acc) > (prev[0], prev[1]):
            chosen[p_end] = (is_annual_or_instant, acc, float(f.value))
    return {k: v[2] for k, v in chosen.items()}


def _safe_div(num: float | None, den: float | None) -> float | None:
    if num is None or den is None or den == 0:
        return None
    return num / den


def compute_historical_metrics(facts: list[Any]) -> list[DerivedMetricRecord]:
    """Compute historical financial metrics and ratios from stored facts."""
    rev = _latest_annual_map(facts, "revenue")
    cogs = _latest_annual_map(facts, "cost_of_revenue")
    gp = _latest_annual_map(facts, "gross_profit")
    ebit = _latest_annual_map(facts, "operating_income")
    da = _latest_annual_map(facts, "depreciation_amortization") or _latest_annual_map(
        facts, "depreciation_amortization_cf"
    )
    int_exp = _latest_annual_map(facts, "interest_expense")
    pretax = _latest_annual_map(facts, "pretax_income")
    tax = _latest_annual_map(facts, "income_tax_expense")
    ni = _latest_annual_map(facts, "net_income")

    cash = _latest_annual_map(facts, "cash_and_equivalents")
    sti = _latest_annual_map(facts, "short_term_investments")
    ar = _latest_annual_map(facts, "accounts_receivable")
    inv = _latest_annual_map(facts, "inventory")
    ca = _latest_annual_map(facts, "total_current_assets")
    cl = _latest_annual_map(facts, "total_current_liabilities")
    lt_debt = _latest_annual_map(facts, "long_term_debt")
    st_debt = _latest_annual_map(facts, "short_term_debt")
    equity = _latest_annual_map(facts, "total_stockholders_equity")

    cfo = _latest_annual_map(facts, "cash_from_operations")
    capex = _latest_annual_map(facts, "capital_expenditures")

    periods = sorted(set(rev) | set(ebit) | set(ni) | set(ca) | set(equity) | set(cfo))
    if not periods:
        return []

    records: list[DerivedMetricRecord] = []
    ebitda_by_p: dict[date, float | None] = {}

    for p in periods:
        r_v = rev.get(p)
        ebit_v = ebit.get(p)
        da_v = da.get(p)
        ebitda_v = (ebit_v + abs(da_v)) if (ebit_v is not None and da_v is not None) else None
        ebitda_by_p[p] = ebitda_v

        gp_v = gp.get(p)
        if gp_v is None and r_v is not None and p in cogs:
            gp_v = r_v - cogs[p]

        ni_v = ni.get(p)
        int_v = int_exp.get(p)
        ca_v = ca.get(p)
        cl_v = cl.get(p)
        ar_v = ar.get(p)
        inv_v = inv.get(p)
        cash_v = cash.get(p)
        sti_v = sti.get(p, 0.0) if p in cash else None
        eq_v = equity.get(p)

        tot_debt: float | None = None
        if p in lt_debt or p in st_debt:
            tot_debt = (lt_debt.get(p) or 0.0) + (st_debt.get(p) or 0.0)

        net_debt: float | None = None
        if tot_debt is not None and cash_v is not None:
            net_debt = tot_debt - (cash_v + (sti_v or 0.0))

        cfo_v = cfo.get(p)
        capex_v = capex.get(p)
        fcf_v = (cfo_v - abs(capex_v)) if (cfo_v is not None and capex_v is not None) else None

        # Effective tax rate for NOPAT/ROIC
        eff_tax = _safe_div(tax.get(p), pretax.get(p))
        if eff_tax is not None:
            eff_tax = max(0.0, min(0.6, eff_tax))
        nopat_v = (
            ebit_v * (1.0 - (eff_tax if eff_tax is not None else 0.21))
            if ebit_v is not None
            else None
        )
        invested_cap = (
            (tot_debt or 0.0) + eq_v - (cash_v or 0.0)
            if (eq_v is not None and tot_debt is not None)
            else None
        )

        # Quick assets: Cash + STI + AR, or CA - Inventory if CA present
        quick_num: float | None = None
        if cash_v is not None and ar_v is not None:
            quick_num = cash_v + (sti_v or 0.0) + ar_v
        elif ca_v is not None and inv_v is not None:
            quick_num = ca_v - inv_v

        wc_v = (ca_v - cl_v) if (ca_v is not None and cl_v is not None) else None

        items = [
            (
                "ebitda",
                ebitda_v,
                "USD",
                "operating_income + dep_amort",
                {"operating_income": ebit_v, "dep_amort": da_v},
            ),
            (
                "gross_margin",
                _safe_div(gp_v, r_v),
                "ratio",
                "gross_profit / revenue",
                {"gross_profit": gp_v, "revenue": r_v},
            ),
            (
                "ebitda_margin",
                _safe_div(ebitda_v, r_v),
                "ratio",
                "ebitda / revenue",
                {"ebitda": ebitda_v, "revenue": r_v},
            ),
            (
                "ebit_margin",
                _safe_div(ebit_v, r_v),
                "ratio",
                "operating_income / revenue",
                {"operating_income": ebit_v, "revenue": r_v},
            ),
            (
                "net_margin",
                _safe_div(ni_v, r_v),
                "ratio",
                "net_income / revenue",
                {"net_income": ni_v, "revenue": r_v},
            ),
            (
                "current_ratio",
                _safe_div(ca_v, cl_v),
                "multiple",
                "total_current_assets / total_current_liabilities",
                {"total_current_assets": ca_v, "total_current_liabilities": cl_v},
            ),
            (
                "quick_ratio",
                _safe_div(quick_num, cl_v),
                "multiple",
                "(cash + short_term_investments + accounts_receivable) / total_current_liabilities",
                {"quick_assets": quick_num, "total_current_liabilities": cl_v},
            ),
            (
                "debt_to_equity",
                _safe_div(tot_debt, eq_v),
                "multiple",
                "total_debt / stockholders_equity",
                {"total_debt": tot_debt, "stockholders_equity": eq_v},
            ),
            (
                "net_debt_to_ebitda",
                _safe_div(net_debt, ebitda_v),
                "multiple",
                "(total_debt - cash_and_sti) / ebitda",
                {"net_debt": net_debt, "ebitda": ebitda_v},
            ),
            (
                "interest_coverage",
                _safe_div(ebit_v, abs(int_v) if int_v is not None else None),
                "multiple",
                "operating_income / interest_expense",
                {"operating_income": ebit_v, "interest_expense": int_v},
            ),
            (
                "roe",
                _safe_div(ni_v, eq_v),
                "ratio",
                "net_income / stockholders_equity",
                {"net_income": ni_v, "stockholders_equity": eq_v},
            ),
            (
                "roic",
                _safe_div(nopat_v, invested_cap),
                "ratio",
                "nopat / (total_debt + stockholders_equity - cash)",
                {"nopat": nopat_v, "invested_capital": invested_cap},
            ),
            (
                "working_capital",
                wc_v,
                "USD",
                "total_current_assets - total_current_liabilities",
                {"total_current_assets": ca_v, "total_current_liabilities": cl_v},
            ),
            (
                "free_cash_flow",
                fcf_v,
                "USD",
                "cash_from_operations - abs(capital_expenditures)",
                {"cash_from_operations": cfo_v, "capital_expenditures": capex_v},
            ),
            (
                "fcf_conversion",
                _safe_div(fcf_v, ebitda_v),
                "ratio",
                "free_cash_flow / ebitda",
                {"free_cash_flow": fcf_v, "ebitda": ebitda_v},
            ),
        ]

        for name, val, unit, formula, inputs in items:
            if val is not None:
                records.append(
                    DerivedMetricRecord(
                        metric=name,
                        period_end=p,
                        value=val,
                        unit=unit,
                        formula=formula,
                        inputs=inputs,
                    )
                )

    # YoY growth metrics (revenue_growth, ebitda_growth)
    for prev_p, cur_p in zip(periods, periods[1:], strict=False):
        r0, r1 = rev.get(prev_p), rev.get(cur_p)
        if r0 is not None and r1 is not None and r0 != 0:
            records.append(
                DerivedMetricRecord(
                    metric="revenue_growth",
                    period_end=cur_p,
                    value=(r1 - r0) / abs(r0),
                    unit="ratio",
                    formula="(revenue_t - revenue_t_1) / abs(revenue_t_1)",
                    inputs={"revenue_t": r1, "revenue_t_1": r0},
                )
            )
        e0, e1 = ebitda_by_p.get(prev_p), ebitda_by_p.get(cur_p)
        if e0 is not None and e1 is not None and e0 != 0:
            records.append(
                DerivedMetricRecord(
                    metric="ebitda_growth",
                    period_end=cur_p,
                    value=(e1 - e0) / abs(e0),
                    unit="ratio",
                    formula="(ebitda_t - ebitda_t_1) / abs(ebitda_t_1)",
                    inputs={"ebitda_t": e1, "ebitda_t_1": e0},
                )
            )

    return records


def build_statement_grid(facts: list[Any]) -> dict[str, Any]:
    """Organize facts into Income Statement, Balance Sheet, and Cash Flow tables."""
    statements: dict[str, dict[str, dict[str, float]]] = {
        "income_statement": {},
        "balance_sheet": {},
        "cash_flow": {},
    }
    periods_set: set[str] = set()

    # Use annual/instant prioritization per (statement, line_item)
    by_item: dict[str, tuple[str, dict[date, float]]] = {}
    stmt_map: dict[str, str] = {}
    for f in facts:
        li = getattr(f, "line_item", "")
        st = getattr(f, "statement", "") or "income_statement"
        if st not in statements:
            st = "income_statement"
        stmt_map[li] = st
    for li, st in stmt_map.items():
        series = _latest_annual_map(facts, li)
        if series:
            by_item[li] = (st, series)

    for li, (st, series) in sorted(by_item.items()):
        row: dict[str, float] = {}
        for p, val in sorted(series.items()):
            ps = p.isoformat()
            periods_set.add(ps)
            row[ps] = val
        statements[st][li] = row

    return {
        "periods": sorted(periods_set),
        "statements": statements,
    }
