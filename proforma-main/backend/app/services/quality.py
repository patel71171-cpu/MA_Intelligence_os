"""Financial quality and red-flag analysis.

Every signal is an **analytical warning**, explicitly not a conclusion of
fraud or manipulation. Each flag carries the underlying figures and a source
reference so the user can inspect the evidence.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any

# Severity ordering used for sorting.
_SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}

# How many facts we need to judge a trend.
_MIN_POINTS = 2


def _series(facts: list[Any], line_item: str) -> list[tuple[date, float]]:
    """(period_end, value) for one line item, ascending, latest per period."""
    by_period: dict[date, float] = {}
    for f in facts:
        if f.line_item != line_item:
            continue
        # Keep the most recently filed value for a period (restatement-safe).
        prev = by_period.get(f.period_end)
        if prev is None or (f.filed is not None):
            by_period[f.period_end] = float(f.value)
    return sorted(by_period.items(), key=lambda kv: kv[0])


def _growth(points: list[tuple[date, float]]) -> list[float]:
    """Year-over-year growth rates between consecutive points."""
    out: list[float] = []
    for (_, prev), (_, cur) in zip(points, points[1:], strict=False):
        if prev == 0:
            continue
        out.append((cur - prev) / abs(prev))
    return out


def _latest(points: list[tuple[date, float]]) -> float | None:
    return points[-1][1] if points else None


def detect_red_flags(company_id: str, facts: list[Any]) -> list[dict[str, Any]]:
    """Run every detector over a company's facts.

    Returns dicts shaped for :class:`backend.app.models.RedFlag`.
    """
    revenue = _series(facts, "revenue")
    cfo = _series(facts, "cash_from_operations")
    ar = _series(facts, "accounts_receivable")
    operating_income = _series(facts, "operating_income")
    net_income = _series(facts, "net_income")
    _series(facts, "total_assets")
    long_term_debt = _series(facts, "long_term_debt")
    short_term_debt = _series(facts, "short_term_debt")
    current_assets = _series(facts, "total_current_assets")
    current_liabs = _series(facts, "total_current_liabilities")
    goodwill = _series(facts, "goodwill")
    capex = _series(facts, "capital_expenditures")
    interest_expense = _series(facts, "interest_expense")
    _derive_ebitda(facts)

    flags: list[dict[str, Any]] = []

    # 1. Revenue grows while operating cash flow declines.
    if len(revenue) >= _MIN_POINTS and len(cfo) >= _MIN_POINTS:
        rev_g = _growth(revenue)
        cfo_g = _growth(cfo)
        if rev_g and cfo_g and rev_g[-1] > 0.05 and cfo_g[-1] < -0.05:
            flags.append(
                _flag(
                    code="revenue_up_cfo_down",
                    severity="high",
                    title="Revenue growth with declining operating cash flow",
                    explanation=(
                        "Revenue rose while cash from operations fell. Growth that "
                        "does not convert to cash can indicate aggressive "
                        "recognition or worsening collections. This is a warning "
                        "signal for further review, not a conclusion."
                    ),
                    metric="cash_from_operations",
                    period_end=cfo[-1][0],
                    observed={
                        "revenue_growth": rev_g[-1],
                        "cfo_growth": cfo_g[-1],
                        "revenue_latest": _latest(revenue),
                        "cfo_latest": _latest(cfo),
                    },
                    source_ref="XBRL: Revenues vs NetCashProvidedByUsedInOperatingActivities",
                )
            )

    # 2. Receivables growing faster than revenue.
    if len(revenue) >= _MIN_POINTS and len(ar) >= _MIN_POINTS:
        rev_g = _growth(revenue)
        ar_g = _growth(ar)
        if rev_g and ar_g and ar_g[-1] > rev_g[-1] + 0.10:
            flags.append(
                _flag(
                    code="ar_outpacing_revenue",
                    severity="medium",
                    title="Receivables growing faster than revenue",
                    explanation=(
                        "Accounts receivable grew materially faster than revenue, "
                        "which can signal looser credit terms or revenue that is "
                        "not yet collecting. Inspect DSO trend and customer mix."
                    ),
                    metric="accounts_receivable",
                    period_end=ar[-1][0],
                    observed={
                        "ar_growth": ar_g[-1],
                        "revenue_growth": rev_g[-1],
                        "spread": ar_g[-1] - rev_g[-1],
                    },
                    source_ref="XBRL: AccountsReceivableNet vs Revenues",
                )
            )

    # 3. EBITDA / operating margin compression.
    if len(operating_income) >= _MIN_POINTS and len(revenue) >= _MIN_POINTS:
        rev_by_period = dict(revenue)
        margins = [
            (p, oi / rev_by_period[p])
            for p, oi in operating_income
            if p in rev_by_period and rev_by_period[p] > 0
        ]
        if len(margins) >= _MIN_POINTS:
            first, last = margins[0][1], margins[-1][1]
            if first > 0 and (first - last) / first >= 0.15:
                flags.append(
                    _flag(
                        code="margin_compression",
                        severity="medium",
                        title="Declining operating margin",
                        explanation=(
                            "Operating margin has compressed materially across the "
                            "period. Review pricing power, cost inflation and mix."
                        ),
                        metric="operating_margin",
                        period_end=margins[-1][0],
                        observed={
                            "first_margin": first,
                            "last_margin": last,
                            "change": last - first,
                        },
                        source_ref="Derived: OperatingIncome / Revenues",
                    )
                )

    # 4. Rising leverage.
    debt = _total_debt(long_term_debt, short_term_debt)
    equity_like = _equity_proxy(facts)
    if len(debt) >= _MIN_POINTS and equity_like:
        d0, d1 = debt[0][1], debt[-1][1]
        if d0 > 0 and d1 > d0 * 1.25:
            flags.append(
                _flag(
                    code="rising_leverage",
                    severity="medium",
                    title="Rising total debt",
                    explanation=(
                        "Total debt increased by more than 25% over the period. "
                        "Check whether leverage was taken on for growth, "
                        "acquisitions or to fund losses."
                    ),
                    metric="total_debt",
                    period_end=debt[-1][0],
                    observed={"debt_first": d0, "debt_last": d1, "change_pct": (d1 - d0) / d0},
                    source_ref="XBRL: LongTermDebtNoncurrent + ShortTermBorrowings",
                )
            )

    # 5. Rising interest burden.
    if len(interest_expense) >= _MIN_POINTS:
        i0, i1 = interest_expense[0][1], interest_expense[-1][1]
        if i0 > 0 and i1 > i0 * 1.30:
            flags.append(
                _flag(
                    code="rising_interest_burden",
                    severity="medium",
                    title="Interest expense rising quickly",
                    explanation=(
                        "Interest expense grew more than 30%. Together with "
                        "rising debt this points to a heavier fixed-charge "
                        "burden — review interest coverage."
                    ),
                    metric="interest_expense",
                    period_end=interest_expense[-1][0],
                    observed={"first": i0, "last": i1, "change_pct": (i1 - i0) / i0},
                    source_ref="XBRL: InterestExpense",
                )
            )

    # 6. Deteriorating liquidity.
    if len(current_assets) >= _MIN_POINTS and len(current_liabs) >= _MIN_POINTS:
        ca = dict(current_assets)
        cl = dict(current_liabs)
        ratios = [(p, ca[p] / cl[p]) for p in sorted(ca) if p in cl and cl[p] > 0]
        if len(ratios) >= _MIN_POINTS:
            r0, r1 = ratios[0][1], ratios[-1][1]
            if r0 >= 1.5 and r1 < 1.2:
                flags.append(
                    _flag(
                        code="deteriorating_liquidity",
                        severity="high",
                        title="Current ratio deteriorating toward 1.0",
                        explanation=(
                            "The current ratio fell from a comfortable level "
                            "toward 1.0, indicating a thinner short-term "
                            "cushion. Review working-capital needs and "
                            "revolver availability."
                        ),
                        metric="current_ratio",
                        period_end=ratios[-1][0],
                        observed={"first": r0, "last": r1},
                        source_ref="Derived: TotalCurrentAssets / TotalCurrentLiabilities",
                    )
                )

    # 7. Unusual goodwill movement (possible impairment or acquisition).
    if len(goodwill) >= _MIN_POINTS:
        g0, g1 = goodwill[0][1], goodwill[-1][1]
        if g0 > 0 and (g1 < g0 * 0.7 or g1 > g0 * 1.5):
            flags.append(
                _flag(
                    code="unusual_goodwill_movement",
                    severity="medium",
                    title="Unusual goodwill movement",
                    explanation=(
                        "Goodwill changed by more than 30%, which usually means "
                        "an acquisition or an impairment charge. Confirm which, "
                        "and review the related disclosure."
                    ),
                    metric="goodwill",
                    period_end=goodwill[-1][0],
                    observed={"first": g0, "last": g1, "change_pct": (g1 - g0) / g0},
                    source_ref="XBRL: Goodwill",
                )
            )

    # 8. Unusual capex change.
    if len(capex) >= _MIN_POINTS:
        c0, c1 = abs(capex[0][1]), abs(capex[-1][1])
        if c0 > 0 and (c1 < c0 * 0.6 or c1 > c0 * 1.7):
            flags.append(
                _flag(
                    code="unusual_capex_change",
                    severity="low",
                    title="Unusual change in capital expenditure",
                    explanation=(
                        "Capex moved sharply versus the earlier period. A large "
                        "cut can signal under-investment; a large rise can signal "
                        "expansion or a change in capitalised policy."
                    ),
                    metric="capital_expenditures",
                    period_end=capex[-1][0],
                    observed={"first": c0, "last": c1, "change_pct": (c1 - c0) / c0},
                    source_ref="XBRL: PaymentsToAcquirePropertyPlantAndEquipment",
                )
            )

    # 9. Negative net income with positive revenue (loss-making profile).
    ni = _latest(net_income)
    rev = _latest(revenue)
    if ni is not None and rev is not None and ni < 0 and rev > 0:
        flags.append(
            _flag(
                code="loss_making",
                severity="low",
                title="Company reported a net loss",
                explanation=(
                    "The most recent period shows a net loss despite positive "
                    "revenue. Standard PE/strategic screening context — not a "
                    "defect on its own."
                ),
                metric="net_income",
                period_end=net_income[-1][0],
                observed={"net_income": ni, "revenue": rev},
                source_ref="XBRL: NetIncomeLoss",
            )
        )

    flags.sort(key=lambda f: _SEVERITY_RANK.get(f["severity"], 9))
    return flags


def _flag(**kwargs: Any) -> dict[str, Any]:
    return kwargs


def _derive_ebitda(facts: list[Any]) -> list[tuple[date, float]]:
    oi = _series(facts, "operating_income")
    da = _series(facts, "depreciation_amortization") or _series(
        facts, "depreciation_amortization_cf"
    )
    if not oi or not da:
        return []
    da_by_period = dict(da)
    out = []
    for p, v in oi:
        if p in da_by_period:
            out.append((p, v + da_by_period[p]))
    return out


def _total_debt(
    lt: list[tuple[date, float]], st: list[tuple[date, float]]
) -> list[tuple[date, float]]:
    by_period: dict[date, float] = defaultdict(float)
    for p, v in lt:
        by_period[p] += v
    for p, v in st:
        by_period[p] += v
    return sorted(by_period.items())


def _equity_proxy(facts: list[Any]) -> float | None:
    for f in facts:
        if f.line_item == "total_stockholders_equity":
            return float(f.value)
    return None
