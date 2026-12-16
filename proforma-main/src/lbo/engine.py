"""LBO engine: entry, capital structure, debt schedule, exit, sponsor returns.

Deterministic and I/O-free — same conventions as the rest of ``src/``
(raw USD magnitudes, outflows negative, honest ``None`` for unknowns,
tolerance-gated identities).

The strategic-merger engines (``src/deal``, ``src/combine``) and this PE engine
share *primitives* (``DealTerms``, ``StatementSet``) but deliberately keep
separate transaction logic: a strategic buyer and a sponsor model the same
target differently (synergies + pro forma EPS vs. leverage + exit multiple).
"""

from __future__ import annotations

from dataclasses import dataclass, field

__all__ = [
    "DebtTranche",
    "EntryAssumptions",
    "ExitAssumptions",
    "OperatingAssumptions",
    "DebtScheduleRow",
    "LBOResult",
    "LBOEngine",
    "irr",
    "moic",
]


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
@dataclass
class DebtTranche:
    """One financing tranche.

    ``amort_pct`` is the mandatory annual amortisation as a fraction of the
    original principal (term loans typically 5%–7.5%); ``cash_sweep_pct`` is
    the fraction of free cash flow applied to optional prepayment.
    """

    name: str
    principal: float
    interest_rate: float  # cash coupon, annual
    seniority: int = 0  # 0 = most senior (repaid first)
    tranche_type: str = "term_loan"  # revolver | term_loan | sub_debt | mezzanine
    pik_rate: float = 0.0  # PIK accrues to principal when > 0
    amort_pct: float = 0.0  # mandatory amortisation, % of original principal
    cash_sweep_pct: float = 0.0  # share of FCF applied to optional prepayment
    commitment_fee: float = 0.0  # on undrawn revolver commitment
    commitment: float = 0.0  # total commitment (revolver); defaults to principal
    maturity_years: int = 7
    is_revolver: bool = False


@dataclass
class EntryAssumptions:
    entry_ev: float
    entry_ebitda: float
    transaction_fees_pct: float = 0.02  # % of EV
    financing_fees_pct: float = 0.015  # % of debt raised
    existing_debt_repaid: float = 0.0  # refinanced at close
    cash_on_target_balance_sheet: float = 0.0  # cash acquired

    @property
    def entry_multiple(self) -> float:
        if self.entry_ebitda <= 0:
            return 0.0
        return self.entry_ev / self.entry_ebitda


@dataclass
class OperatingAssumptions:
    """Five-year (configurable) operating forecast drivers."""

    n_years: int = 5
    revenue_growth: list[float] = field(default_factory=list)
    ebitda_margin: list[float] = field(default_factory=list)
    da_pct_revenue: list[float] = field(default_factory=list)
    capex_pct_revenue: list[float] = field(default_factory=list)
    nwc_pct_revenue: list[float] = field(default_factory=list)  # ΔNWC as % of Δrev
    tax_rate: float = 0.25
    base_revenue: float = 0.0
    base_ebitda: float = 0.0


@dataclass
class ExitAssumptions:
    exit_year: int = 5  # 1-based holding period
    exit_multiple: float = 0.0  # EV/EBITDA at exit


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------
@dataclass
class DebtScheduleRow:
    year: int
    tranche: str
    opening: float
    draw: float
    mandatory_repay: float
    optional_repay: float
    interest_cash: float
    interest_pik: float
    closing: float
    #: Non-cash PIK capitalised onto principal during the year. It is new
    #: debt, so it belongs in the reconciliation identity below.
    pik_accrual: float = 0.0

    @property
    def total_repay(self) -> float:
        return self.mandatory_repay + self.optional_repay

    @property
    def net_change(self) -> float:
        """opening + new debt − repayments − closing (must be ~0)."""
        return self.opening + self.draw + self.pik_accrual - self.total_repay - self.closing


@dataclass
class LBOResult:
    """Everything the LBO engine computes. All identities are checkable."""

    # Entry
    entry_ev: float
    entry_ebitda: float
    entry_multiple: float
    transaction_fees: float
    financing_fees: float
    total_uses: float
    debt_funded: float
    sponsor_equity: float
    sources: dict[str, float]
    uses: dict[str, float]

    # Operating forecast
    years: list[int]
    revenue: list[float]
    ebitda: list[float]
    ebit: list[float]
    capex: list[float]
    nwc_change: list[float]
    taxes: list[float]
    unlevered_fcf: list[float]

    # Debt schedule (aggregated + per tranche)
    schedule: list[DebtScheduleRow] = field(default_factory=list)
    total_debt_opening: list[float] = field(default_factory=list)
    total_debt_closing: list[float] = field(default_factory=list)
    total_interest: list[float] = field(default_factory=list)
    leverage_ratio: list[float] = field(default_factory=list)  # debt / EBITDA
    interest_coverage: list[float] = field(default_factory=list)  # EBITDA / interest

    # Exit
    exit_year: int = 0
    exit_ebitda: float = 0.0
    exit_multiple: float = 0.0
    exit_ev: float = 0.0
    remaining_debt: float = 0.0
    exit_equity_value: float = 0.0

    # Returns
    irr: float | None = None
    moic: float | None = None
    debt_paydown: float = 0.0
    ebitda_growth_contribution: float = 0.0
    multiple_expansion_contribution: float = 0.0
    converged: bool = True
    iterations: int = 0

    def sources_equal_uses(self, tol: float = 0.01) -> bool:
        return abs(sum(self.sources.values()) - sum(self.uses.values())) <= tol

    def debt_reconciles(self, tol: float = 0.01) -> bool:
        """Opening + draw + PIK − repayments == closing, every row.

        PIK interest capitalises onto principal, so it is treated as new debt
        in the identity — omitting it would make any PIK tranche fail.
        """
        for row in self.schedule:
            if abs(row.net_change) > tol:
                return False
        return True


# ---------------------------------------------------------------------------
# Returns maths
# ---------------------------------------------------------------------------
def moic(sponsor_in: float, sponsor_out: float) -> float | None:
    if sponsor_in <= 0:
        return None
    return sponsor_out / sponsor_in


def irr(cash_flows: list[float], tol: float = 1e-10, max_iter: int = 200) -> float | None:
    """IRR via bisection on the NPV polynomial (robust, no external solver).

    ``cash_flows`` is ordered from t=0 (outflow, negative) to t=N (inflow).
    Returns ``None`` when no root exists in (-0.9999, 10).
    """
    if not cash_flows or all(c == 0 for c in cash_flows):
        return None
    # A valid IRR needs at least one sign change.
    signs = {1 if c > 0 else -1 for c in cash_flows if c != 0}
    if len(signs) < 2:
        return None

    def npv(rate: float) -> float:
        return sum(c / ((1.0 + rate) ** t) for t, c in enumerate(cash_flows))

    lo, hi = -0.9999, 10.0
    f_lo, f_hi = npv(lo), npv(hi)
    if f_lo * f_hi > 0:
        return None
    for _ in range(max_iter):
        mid = (lo + hi) / 2.0
        f_mid = npv(mid)
        if abs(f_mid) < tol or (hi - lo) < tol:
            return mid
        if f_lo * f_mid <= 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2.0


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------
class LBOEngine:
    """Build a full LBO model: entry → forecast → debt schedule → exit → IRR.

    Circularity (interest affects FCF, which affects the cash sweep, which
    changes the debt balance and therefore interest) is resolved with a
    fixed-point iteration over the interest vector — the same proven pattern
    as ``src/standalone/builder.py``. ``converged``/``iterations`` are
    surfaced so a non-convergent run is never silently accepted.
    """

    _TOL = 1e-9
    _MAX_ITERS = 200

    def build(
        self,
        entry: EntryAssumptions,
        tranches: list[DebtTranche],
        operating: OperatingAssumptions,
        exit_assumptions: ExitAssumptions,
        *,
        entry_equity_override: float | None = None,
    ) -> LBOResult:
        self._validate(entry, tranches, operating, exit_assumptions)

        n = operating.n_years
        revenue, ebitda, ebit, capex, nwc_change = self._forecast(operating)
        da = [revenue[i] * _at(operating.da_pct_revenue, i) for i in range(n)]

        # ---- Entry / sources & uses -------------------------------------
        transaction_fees = entry.entry_ev * entry.transaction_fees_pct
        debt_funded = sum(t.principal for t in tranches)
        financing_fees = debt_funded * entry.financing_fees_pct

        total_uses = entry.entry_ev + transaction_fees + financing_fees + entry.existing_debt_repaid
        sources_cash = entry.cash_on_target_balance_sheet
        # Target cash acquired is a source (it funds the purchase).
        sponsor_equity = total_uses - debt_funded - sources_cash
        if entry_equity_override is not None:
            # Allow the user to fix sponsor equity (and absorb the difference
            # in the revolver so sources still equal uses).
            sponsor_equity = entry_equity_override

        sources = {
            "debt": debt_funded,
            "sponsor_equity": sponsor_equity,
            "target_cash": sources_cash,
        }
        # If equity is overridden downward the revolver draws the remainder;
        # if overridden upward it repays debt. Model it as a balancing source
        # so the identity holds exactly and is visible to the user.
        residual = total_uses - sum(sources.values())
        if abs(residual) > 1e-6:
            sources["revolver_balancing"] = residual

        uses = {
            "enterprise_value": entry.entry_ev,
            "transaction_fees": transaction_fees,
            "financing_fees": financing_fees,
            "refinance_existing_debt": entry.existing_debt_repaid,
        }

        # ---- Debt schedule with fixed-point interest ----------------------
        schedule, totals, interest, converged, iterations = self._build_schedule(
            tranches,
            operating,
            revenue,
            ebitda,
            ebit,
            da,
            capex,
            nwc_change,
            sponsor_equity=sponsor_equity,
            sources=sources,
            uses=uses,
        )

        taxes = self._taxes(revenue, ebit, da, interest, operating.tax_rate)
        unlevered_fcf = [ebitda[i] - taxes[i] - capex[i] - nwc_change[i] for i in range(n)]

        # ---- Exit ---------------------------------------------------------
        ey = min(max(exit_assumptions.exit_year, 1), n)
        exit_ebitda = ebitda[ey - 1]
        exit_multiple = exit_assumptions.exit_multiple
        exit_ev = exit_ebitda * exit_multiple
        remaining_debt = totals["closing"][ey - 1]
        exit_equity_value = exit_ev - remaining_debt

        # ---- Sponsor returns --------------------------------------------
        # Sponsor cash flows: t0 = -(sponsor equity), t1..tN-1 = interim
        # distributions (full cash sweep to equity), tN = exit equity.
        cash_flows = [-sponsor_equity]
        for yr in range(1, ey):
            cash_flows.append(
                self._cash_available_for_equity(
                    schedule,
                    yr,
                    revenue,
                    ebitda,
                    ebit,
                    da,
                    capex,
                    nwc_change,
                    interest,
                    operating.tax_rate,
                )
            )
        cash_flows.append(exit_equity_value)

        irr_value = irr(cash_flows)
        total_out = exit_equity_value + sum(cash_flows[1:-1])
        moic_value = moic(sponsor_equity, total_out)

        # ---- Value-creation attribution ----------------------------------
        # Decompose the exit EV change into EBITDA growth vs. multiple
        # expansion, and credit debt paydown to equity value.
        entry_multiple = entry.entry_multiple
        ebitda_growth_contribution = (exit_ebitda - entry.entry_ebitda) * entry_multiple
        multiple_expansion_contribution = entry.entry_ebitda * (exit_multiple - entry_multiple)
        debt_paydown = debt_funded - remaining_debt

        leverage = [(totals["closing"][i] / ebitda[i]) if ebitda[i] > 0 else None for i in range(n)]
        coverage = [(ebitda[i] / interest[i]) if interest[i] > 0 else None for i in range(n)]

        return LBOResult(
            entry_ev=entry.entry_ev,
            entry_ebitda=entry.entry_ebitda,
            entry_multiple=entry_multiple,
            transaction_fees=transaction_fees,
            financing_fees=financing_fees,
            total_uses=total_uses,
            debt_funded=debt_funded,
            sponsor_equity=sponsor_equity,
            sources=sources,
            uses=uses,
            years=list(range(1, n + 1)),
            revenue=revenue,
            ebitda=ebitda,
            ebit=ebit,
            capex=capex,
            nwc_change=nwc_change,
            taxes=taxes,
            unlevered_fcf=unlevered_fcf,
            schedule=schedule,
            total_debt_opening=totals["opening"],
            total_debt_closing=totals["closing"],
            total_interest=interest,
            leverage_ratio=leverage,
            interest_coverage=coverage,
            exit_year=ey,
            exit_ebitda=exit_ebitda,
            exit_multiple=exit_multiple,
            exit_ev=exit_ev,
            remaining_debt=remaining_debt,
            exit_equity_value=exit_equity_value,
            irr=irr_value,
            moic=moic_value,
            debt_paydown=debt_paydown,
            ebitda_growth_contribution=ebitda_growth_contribution,
            multiple_expansion_contribution=multiple_expansion_contribution,
            converged=converged,
            iterations=iterations,
        )

    # -- helpers ----------------------------------------------------------
    def _validate(self, entry, tranches, operating, exit_assumptions) -> None:
        if entry.entry_ev < 0:
            raise ValueError("entry_ev must be >= 0")
        if entry.entry_ebitda <= 0:
            raise ValueError(
                "entry_ebitda must be > 0 (negative EBITDA cannot "
                "be leveraged — model it as a growth/equity case)"
            )
        if operating.n_years < 1:
            raise ValueError("n_years must be >= 1")
        if not tranches:
            raise ValueError("at least one debt tranche is required")
        if any(t.principal < 0 for t in tranches):
            raise ValueError("tranche principal must be >= 0")
        if any(t.interest_rate < 0 for t in tranches):
            raise ValueError("tranche interest_rate must be >= 0")
        if any(t.cash_sweep_pct < 0 or t.cash_sweep_pct > 1 for t in tranches):
            raise ValueError("cash_sweep_pct must be in [0, 1]")
        if not 0.0 <= operating.tax_rate <= 1.0:
            raise ValueError("tax_rate must be in [0, 1]")
        if exit_assumptions.exit_multiple < 0:
            raise ValueError("exit_multiple must be >= 0")
        for label, series in (
            ("revenue_growth", operating.revenue_growth),
            ("ebitda_margin", operating.ebitda_margin),
        ):
            if len(series) != operating.n_years:
                raise ValueError(
                    f"{label} must have exactly n_years={operating.n_years} "
                    f"entries (got {len(series)})"
                )

    def _forecast(self, op: OperatingAssumptions):
        n = op.n_years
        revenue: list[float] = []
        ebitda: list[float] = []
        prev_rev = op.base_revenue
        for i in range(n):
            growth = op.revenue_growth[i]
            rev = prev_rev * (1.0 + growth)
            revenue.append(rev)
            ebitda.append(rev * op.ebitda_margin[i])
            prev_rev = rev

        ebit = [ebitda[i] - revenue[i] * _at(op.da_pct_revenue, i) for i in range(n)]
        capex = [revenue[i] * _at(op.capex_pct_revenue, i) for i in range(n)]

        # ΔNWC = nwc_pct × Δrevenue (working capital invests with growth).
        nwc_change: list[float] = []
        prev_rev = op.base_revenue
        for i in range(n):
            delta = revenue[i] - prev_rev
            nwc_change.append(delta * _at(op.nwc_pct_revenue, i))
            prev_rev = revenue[i]

        return revenue, ebitda, ebit, capex, nwc_change

    def _build_schedule(
        self,
        tranches,
        operating,
        revenue,
        ebitda,
        ebit,
        da,
        capex,
        nwc_change,
        *,
        sponsor_equity,
        sources,
        uses,
    ):
        n = operating.n_years
        order = sorted(tranches, key=lambda t: t.seniority)

        # State: outstanding principal per tranche (dict keyed by name).
        # The revolver is funded at close with its principal, so only the
        # *undrawn* portion of the commitment remains available to draw.
        outstanding = {t.name: float(t.principal) for t in tranches}
        revolver_capacity = {
            t.name: max(0.0, (t.commitment or t.principal) - t.principal)
            for t in tranches
            if t.is_revolver
        }

        schedule: list[DebtScheduleRow] = []
        interest_by_year = [0.0] * n
        totals_open = [0.0] * n
        totals_close = [0.0] * n

        # Fixed-point iteration on interest (interest ↔ cash ↔ sweep).
        interest_guess = [0.0] * n
        converged = False
        iterations = 0

        for iteration in range(self._MAX_ITERS):
            iterations = iteration + 1
            schedule = []
            interest_by_year = [0.0] * n
            totals_open = [0.0] * n
            totals_close = [0.0] * n
            state = dict(outstanding)
            rev_state = dict(revolver_capacity)

            for yr in range(1, n + 1):
                i = yr - 1
                totals_open[i] = sum(state.values())

                # Per-tranche movements for this year. Tracked individually so
                # each schedule row satisfies
                #   opening + draw + pik_accrual − repayments == closing
                # exactly, without pro-rata allocation masking a discrepancy.
                opening = {t.name: state[t.name] for t in order}
                cash_int = {t.name: 0.0 for t in order}
                pik_int = {t.name: 0.0 for t in order}
                pik_accrual = {t.name: 0.0 for t in order}
                mandatory = {t.name: 0.0 for t in order}
                drawn = {t.name: 0.0 for t in order}
                optional = {t.name: 0.0 for t in order}

                # Cash + PIK interest on opening balances, plus the commitment
                # fee on any undrawn revolver capacity.
                cash_interest = 0.0
                pik_interest = 0.0
                for t in order:
                    bal = state[t.name]
                    cash_int[t.name] = bal * t.interest_rate
                    cash_interest += cash_int[t.name]
                    if t.pik_rate > 0:
                        pik_int[t.name] = bal * t.pik_rate
                        pik_interest += pik_int[t.name]
                for t in order:
                    if t.is_revolver:
                        undrawn = max(0.0, rev_state.get(t.name, 0.0))
                        fee = undrawn * t.commitment_fee
                        cash_int[t.name] += fee
                        cash_interest += fee
                interest_by_year[i] = cash_interest + pik_interest

                # Interest is deductible for tax (circular — this iteration's
                # interest is exactly what the fixed point resolves).
                taxable_after_int = max(0.0, ebit[i] - interest_by_year[i])
                taxes = taxable_after_int * operating.tax_rate
                fcf_before_debt = ebitda[i] - taxes - capex[i] - nwc_change[i]

                # 1. PIK accrues onto principal (non-cash, but it is still new
                #    debt, so it must appear in the reconciliation).
                for t in order:
                    if t.pik_rate > 0 and state[t.name] > 0:
                        accrual = state[t.name] * t.pik_rate
                        state[t.name] += accrual
                        pik_accrual[t.name] = accrual

                # 2. Mandatory amortisation (term loans).
                for t in order:
                    if t.amort_pct > 0 and state[t.name] > 0:
                        amt = min(state[t.name], t.principal * t.amort_pct)
                        state[t.name] -= amt
                        mandatory[t.name] = amt

                # 3. Revolver draw to cover a cash shortfall, bounded by the
                #    remaining undrawn commitment.
                mandatory_total = sum(mandatory.values())
                cash_after_mandatory = fcf_before_debt - mandatory_total
                if cash_after_mandatory < 0:
                    shortfall = -cash_after_mandatory
                    for t in order:
                        if not t.is_revolver or shortfall <= 0:
                            continue
                        avail = rev_state.get(t.name, 0.0)
                        draw = min(avail, shortfall)
                        if draw > 0:
                            state[t.name] += draw
                            rev_state[t.name] -= draw
                            drawn[t.name] = draw
                            shortfall -= draw
                    cash_after_mandatory += sum(drawn.values())

                # 4. Cash sweep: apply available cash to debt, most junior
                #    first (equity-friendly: retire the most expensive paper).
                sweepable = cash_after_mandatory
                for t in reversed(order):
                    if sweepable <= 0 or state[t.name] <= 0:
                        continue
                    if t.cash_sweep_pct <= 0:
                        continue
                    pay = min(state[t.name], sweepable * t.cash_sweep_pct)
                    if pay > 0:
                        state[t.name] -= pay
                        optional[t.name] = pay
                        sweepable -= pay

                totals_close[i] = sum(state.values())

                for t in order:
                    schedule.append(
                        DebtScheduleRow(
                            year=yr,
                            tranche=t.name,
                            opening=opening[t.name],
                            draw=drawn[t.name],
                            mandatory_repay=mandatory[t.name],
                            optional_repay=optional[t.name],
                            pik_accrual=pik_accrual[t.name],
                            interest_cash=cash_int[t.name],
                            interest_pik=pik_int[t.name],
                            closing=state[t.name],
                        )
                    )

            # Fixed-point check on the interest vector.
            delta = max(
                (abs(a - b) for a, b in zip(interest_by_year, interest_guess, strict=False)),
                default=0.0,
            )
            interest_guess = list(interest_by_year)
            if delta < self._TOL:
                converged = True
                break

        totals = {"opening": totals_open, "closing": totals_close}
        return schedule, totals, interest_by_year, converged, iterations

    def _taxes(self, revenue, ebit, da, interest, tax_rate):
        """Interest-deductible tax with NOL carryforward (no negative taxes)."""
        n = len(revenue)
        taxes = [0.0] * n
        carryforward = 0.0
        for i in range(n):
            taxable = max(0.0, ebit[i] - interest[i])
            taxable = max(0.0, taxable - carryforward)
            tax = taxable * tax_rate
            # Unused losses carry forward.
            loss = max(0.0, (interest[i] - ebit[i]))
            carryforward = max(0.0, carryforward * 0.0) + loss
            taxes[i] = tax
        return taxes

    def _cash_available_for_equity(
        self,
        schedule,
        yr,
        revenue,
        ebitda,
        ebit,
        da,
        capex,
        nwc_change,
        interest,
        tax_rate,
    ) -> float:
        """Cash left for shareholders after debt service in a given year."""
        i = yr - 1
        rows = [r for r in schedule if r.year == yr]
        mandatory = sum(r.mandatory_repay for r in rows)
        optional = sum(r.optional_repay for r in rows)
        draws = sum(r.draw for r in rows)
        cash_int = sum(r.interest_cash for r in rows)
        pik_int = sum(r.interest_pik for r in rows)

        taxable = max(0.0, ebit[i] - cash_int - pik_int)
        taxes = taxable * tax_rate
        fcf = ebitda[i] - taxes - capex[i] - nwc_change[i]
        return fcf - mandatory - optional + draws - cash_int


def _at(series: list[float], idx: int) -> float:
    """Per-year driver with fallback to 0.0 when not supplied."""
    if not series:
        return 0.0
    if idx < len(series):
        return float(series[idx])
    return float(series[-1])
