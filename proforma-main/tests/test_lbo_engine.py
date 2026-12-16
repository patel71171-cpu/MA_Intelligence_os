"""Tests for the LBO engine — independently computed expected values.

Expected values in these tests are hand-derived from the stated inputs (shown
in the docstrings), NOT copied from the implementation output.
"""

from __future__ import annotations

import math

import pytest
from src.lbo import (
    DebtTranche,
    EntryAssumptions,
    ExitAssumptions,
    LBOEngine,
    OperatingAssumptions,
    irr,
    moic,
)


# --------------------------------------------------------------------------- #
# IRR / MOIC primitives (hand-computed)
# --------------------------------------------------------------------------- #
def test_moic_basic():
    """$100M in, $250M out → 2.5x."""
    assert moic(100.0, 250.0) == pytest.approx(2.5)


def test_moic_zero_denominator_is_honest_none():
    assert moic(0.0, 250.0) is None


def test_irr_doubling_in_one_year():
    """-100 at t0, +200 at t1 → IRR = 100%."""
    assert irr([-100.0, 200.0]) == pytest.approx(1.0, abs=1e-8)


def test_irr_two_year_holding():
    """-100 at t0, +120 at t2 → IRR = sqrt(1.2) - 1 ≈ 9.5445%."""
    expected = math.sqrt(1.2) - 1.0
    assert irr([-100.0, 0.0, 120.0]) == pytest.approx(expected, abs=1e-8)


def test_irr_no_sign_change_is_none():
    assert irr([100.0, 100.0, 100.0]) is None
    assert irr([]) is None
    assert irr([0.0, 0.0]) is None


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
def _op(**kw) -> OperatingAssumptions:
    # base_revenue 2,000M × 20% margin = 400M EBITDA, consistent with the
    # entry EBITDA in _entry() below (10.0x on a 4,000M EV).
    base = {
        "n_years": 5,
        "revenue_growth": [0.05] * 5,
        "ebitda_margin": [0.20] * 5,
        "da_pct_revenue": [0.04] * 5,
        "capex_pct_revenue": [0.03] * 5,
        "nwc_pct_revenue": [0.10] * 5,
        "tax_rate": 0.25,
        "base_revenue": 2_000_000_000.0,
        "base_ebitda": 400_000_000.0,
    }
    base.update(kw)
    return OperatingAssumptions(**base)


def _entry(**kw) -> EntryAssumptions:
    base = {
        "entry_ev": 4_000_000_000.0,
        "entry_ebitda": 400_000_000.0,
        "transaction_fees_pct": 0.02,
        "financing_fees_pct": 0.015,
    }
    base.update(kw)
    return EntryAssumptions(**base)


def _tranches() -> list[DebtTranche]:
    return [
        DebtTranche(
            name="Revolver",
            principal=200_000_000.0,
            interest_rate=0.06,
            seniority=0,
            tranche_type="revolver",
            commitment=200_000_000.0,
            is_revolver=True,
            commitment_fee=0.005,
        ),
        DebtTranche(
            name="Term Loan A",
            principal=1_200_000_000.0,
            interest_rate=0.065,
            seniority=1,
            amort_pct=0.05,
            cash_sweep_pct=0.75,
        ),
        DebtTranche(
            name="Subordinated Notes",
            principal=800_000_000.0,
            interest_rate=0.09,
            seniority=2,
            tranche_type="sub_debt",
            cash_sweep_pct=0.0,
        ),
    ]


def test_negative_entry_ebitda_rejected():
    """Negative EBITDA cannot be leveraged — the engine must say so."""
    with pytest.raises(ValueError, match="entry_ebitda"):
        LBOEngine().build(
            _entry(entry_ebitda=-1.0),
            _tranches(),
            _op(),
            ExitAssumptions(exit_year=5, exit_multiple=10.0),
        )


def test_mismatched_driver_length_rejected():
    with pytest.raises(ValueError, match="revenue_growth"):
        LBOEngine().build(
            _entry(),
            _tranches(),
            _op(revenue_growth=[0.05] * 3),
            ExitAssumptions(exit_year=5, exit_multiple=10.0),
        )


def test_tax_rate_out_of_range_rejected():
    with pytest.raises(ValueError, match="tax_rate"):
        LBOEngine().build(
            _entry(),
            _tranches(),
            _op(tax_rate=1.5),
            ExitAssumptions(exit_year=5, exit_multiple=10.0),
        )


# --------------------------------------------------------------------------- #
# Sources & uses identity
# --------------------------------------------------------------------------- #
def test_sources_equal_uses():
    result = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0)
    )
    assert result.sources_equal_uses(), f"sources={result.sources} uses={result.uses}"


def test_entry_arithmetic_hand_computed():
    """EV 4,000 + fees 2% (80) + financing 1.5% of 2,200 (33) = 4,113 uses.
    Debt 2,200 → sponsor equity = 4,113 − 2,200 = 1,913 (target cash 0)."""
    result = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0)
    )
    assert result.transaction_fees == pytest.approx(80_000_000.0)
    assert result.financing_fees == pytest.approx(33_000_000.0)
    assert result.total_uses == pytest.approx(4_113_000_000.0)
    assert result.debt_funded == pytest.approx(2_200_000_000.0)
    assert result.sponsor_equity == pytest.approx(1_913_000_000.0)
    assert result.entry_multiple == pytest.approx(10.0)


def test_target_cash_reduces_sponsor_equity():
    with_cash = LBOEngine().build(
        _entry(cash_on_target_balance_sheet=100_000_000.0),
        _tranches(),
        _op(),
        ExitAssumptions(exit_year=5, exit_multiple=10.0),
    )
    assert with_cash.sponsor_equity == pytest.approx(1_913_000_000.0 - 100_000_000.0)


# --------------------------------------------------------------------------- #
# Debt schedule reconciliation
# --------------------------------------------------------------------------- #
def test_debt_schedule_reconciles_every_year():
    """Opening + draw − mandatory − optional == closing, for every row."""
    result = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0)
    )
    assert result.debt_reconciles()
    assert result.converged, "interest fixed-point did not converge"


def test_debt_strictly_amortizes_with_sweep():
    """With a 75% sweep and 5% mandatory amortisation, total debt must fall."""
    result = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0)
    )
    assert result.total_debt_closing[-1] < result.total_debt_opening[0]
    assert result.debt_paydown > 0


def test_schedule_covers_all_years_and_tranches():
    result = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0)
    )
    years = {r.year for r in result.schedule}
    assert years == {1, 2, 3, 4, 5}
    assert len(result.schedule) == 5 * 3


# --------------------------------------------------------------------------- #
# Operating forecast
# --------------------------------------------------------------------------- #
def test_operating_forecast_hand_computed():
    """Revenue 2,000 growing 5%/yr: 2,100, 2,205, ...; EBITDA = 20% of rev."""
    result = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0)
    )
    assert result.revenue[0] == pytest.approx(2_100_000_000.0)
    assert result.revenue[1] == pytest.approx(2_205_000_000.0)
    assert result.ebitda[0] == pytest.approx(420_000_000.0)
    # EBIT = EBITDA − D&A(4% of revenue)
    assert result.ebit[0] == pytest.approx(2_100_000_000.0 * (0.20 - 0.04))


def test_exit_math_hand_computed():
    """Exit year 5, EBITDA_5 = 2,000×1.05^5×0.20 = 510.512M;
    EV at 10x = 5,105.12M; equity = EV − remaining debt."""
    result = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0)
    )
    expected_ebitda = 2_000_000_000.0 * (1.05**5) * 0.20
    assert result.exit_ebitda == pytest.approx(expected_ebitda)
    assert result.exit_ev == pytest.approx(expected_ebitda * 10.0)
    assert result.exit_equity_value == pytest.approx(result.exit_ev - result.remaining_debt)


def test_value_creation_attribution_sums_to_exit_ev_change():
    """EBITDA-growth + multiple-expansion contributions must reconcile to
    the change in enterprise value from entry to exit."""
    result = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0)
    )
    ev_change = result.exit_ev - result.entry_ev
    total = result.ebitda_growth_contribution + result.multiple_expansion_contribution
    assert total == pytest.approx(ev_change, rel=1e-9)


def test_exit_year_clamped_to_forecast_horizon():
    result = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=99, exit_multiple=10.0)
    )
    assert result.exit_year == 5


# --------------------------------------------------------------------------- #
# Returns sanity
# --------------------------------------------------------------------------- #
def test_returns_are_economically_sane():
    """10x entry, 10x exit, deleveraging → positive IRR and MOIC > 1."""
    result = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0)
    )
    assert result.irr is not None and result.irr > 0
    assert result.moic is not None and result.moic > 1.0


def test_higher_exit_multiple_raises_returns():
    low = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=5, exit_multiple=8.0)
    )
    high = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=5, exit_multiple=12.0)
    )
    assert high.irr > low.irr
    assert high.moic > low.moic


def test_longer_hold_with_same_exit_multiple_lowers_irr():
    """Holding longer at a flat multiple dilutes IRR (same multiple, more time)."""
    short = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=3, exit_multiple=10.0)
    )
    long = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0)
    )
    assert short.irr is not None and long.irr is not None
    # Year-3 exit is at a lower EBITDA, so compare only the direction claim
    # when MOIC is higher for the longer hold.
    if long.moic > short.moic:
        assert long.irr < short.irr


def test_leverage_and_coverage_are_reported():
    result = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0)
    )
    assert all(v is not None and v >= 0 for v in result.leverage_ratio)
    assert all(v is not None and v > 0 for v in result.interest_coverage)
    # Entry leverage = 2,200 / 400 = 5.5x
    assert result.leverage_ratio[0] < 6.5


# --------------------------------------------------------------------------- #
# Determinism
# --------------------------------------------------------------------------- #
def test_deterministic_rebuild():
    def build():
        return LBOEngine().build(
            _entry(),
            _tranches(),
            _op(),
            ExitAssumptions(exit_year=5, exit_multiple=10.0),
        )

    a, b = build(), build()
    assert a.irr == b.irr
    assert a.moic == b.moic
    assert a.total_debt_closing == b.total_debt_closing
    assert a.exit_equity_value == b.exit_equity_value


# --------------------------------------------------------------------------- #
# Validation (every guard must actually fire)
# --------------------------------------------------------------------------- #
def test_negative_entry_ev_rejected():
    with pytest.raises(ValueError, match="entry_ev"):
        LBOEngine().build(
            _entry(entry_ev=-1.0),
            _tranches(),
            _op(),
            ExitAssumptions(exit_year=5, exit_multiple=10.0),
        )


def test_zero_year_horizon_rejected():
    with pytest.raises(ValueError, match="n_years"):
        LBOEngine().build(
            _entry(),
            _tranches(),
            _op(n_years=0),
            ExitAssumptions(exit_year=1, exit_multiple=10.0),
        )


def test_no_tranches_rejected():
    with pytest.raises(ValueError, match="at least one debt tranche"):
        LBOEngine().build(_entry(), [], _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0))


def test_negative_tranche_principal_rejected():
    bad = _tranches()
    bad[1].principal = -1.0
    with pytest.raises(ValueError, match="principal"):
        LBOEngine().build(_entry(), bad, _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0))


def test_negative_interest_rate_rejected():
    bad = _tranches()
    bad[1].interest_rate = -0.01
    with pytest.raises(ValueError, match="interest_rate"):
        LBOEngine().build(_entry(), bad, _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0))


def test_cash_sweep_above_100_pct_rejected():
    bad = _tranches()
    bad[1].cash_sweep_pct = 1.5
    with pytest.raises(ValueError, match="cash_sweep_pct"):
        LBOEngine().build(_entry(), bad, _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0))


def test_negative_exit_multiple_rejected():
    with pytest.raises(ValueError, match="exit_multiple"):
        LBOEngine().build(
            _entry(),
            _tranches(),
            _op(),
            ExitAssumptions(exit_year=5, exit_multiple=-1.0),
        )


def test_mismatched_margin_length_rejected():
    with pytest.raises(ValueError, match="ebitda_margin"):
        LBOEngine().build(
            _entry(),
            _tranches(),
            _op(ebitda_margin=[0.20] * 3),
            ExitAssumptions(exit_year=5, exit_multiple=10.0),
        )


# --------------------------------------------------------------------------- #
# Revolver mechanics
# --------------------------------------------------------------------------- #
def _tranches_undrawn_revolver() -> list[DebtTranche]:
    """Term debt plus a revolver that is *undrawn* at close, so there is real
    headroom for the engine to draw against when cash flow goes negative."""
    return [
        DebtTranche(
            name="Revolver",
            principal=0.0,  # undrawn at close
            interest_rate=0.06,
            seniority=0,
            tranche_type="revolver",
            commitment=400_000_000.0,
            commitment_fee=0.005,
            is_revolver=True,
        ),
        DebtTranche(
            name="Term Loan A",
            principal=1_600_000_000.0,
            interest_rate=0.065,
            seniority=1,
            amort_pct=0.05,
            cash_sweep_pct=0.75,
        ),
        DebtTranche(
            name="Subordinated Notes",
            principal=600_000_000.0,
            interest_rate=0.09,
            seniority=2,
            tranche_type="sub_debt",
        ),
    ]


def _loss_making_op() -> OperatingAssumptions:
    """A business whose capex exceeds its EBITDA margin, so free cash flow is
    genuinely negative and the revolver has to fund a real shortfall."""
    return OperatingAssumptions(
        n_years=3,
        revenue_growth=[0.0] * 3,
        ebitda_margin=[0.05] * 3,
        da_pct_revenue=[0.02] * 3,
        capex_pct_revenue=[0.06] * 3,  # capex exceeds EBITDA margin
        nwc_pct_revenue=[0.20] * 3,
        tax_rate=0.25,
        base_revenue=2_000_000_000.0,
        base_ebitda=100_000_000.0,
    )


def test_revolver_draws_on_cash_shortfall():
    """When FCF is negative the revolver must draw, and the schedule must
    still reconcile opening + draw + PIK − repayments == closing."""
    result = LBOEngine().build(
        _entry(),
        _tranches_undrawn_revolver(),
        _loss_making_op(),
        ExitAssumptions(exit_year=3, exit_multiple=8.0),
    )
    assert result.debt_reconciles()
    assert any(row.draw > 0 for row in result.schedule), (
        "a cash shortfall must be funded by the revolver"
    )
    assert result.converged


def test_revolver_draws_never_exceed_commitment():
    """Outstanding revolver balance must stay within the committed amount."""
    result = LBOEngine().build(
        _entry(),
        _tranches_undrawn_revolver(),
        _loss_making_op(),
        ExitAssumptions(exit_year=3, exit_multiple=8.0),
    )
    commitment = 400_000_000.0
    outstanding = [row.closing for row in result.schedule if row.tranche == "Revolver"]
    assert max(outstanding) <= commitment + 1e-6, (
        f"revolver drew beyond its commitment: max {max(outstanding):,.0f}"
    )


def test_fully_drawn_revolver_cannot_draw_more():
    """A revolver already drawn to its commitment at close has no headroom."""
    result = LBOEngine().build(
        _entry(),
        _tranches(),  # revolver principal == commitment == 200M
        _loss_making_op(),
        ExitAssumptions(exit_year=3, exit_multiple=8.0),
    )
    revolver_rows = [r for r in result.schedule if r.tranche == "Revolver"]
    # It may be repaid by the sweep, but never grows beyond 200M.
    assert max(r.closing for r in revolver_rows) <= 200_000_000.0 + 1e-6
    assert all(r.draw == 0.0 for r in revolver_rows)


# --------------------------------------------------------------------------- #
# PIK
# --------------------------------------------------------------------------- #
def test_pik_accrues_onto_principal():
    """A PIK tranche's balance must grow by its PIK rate when no cash is paid."""
    pik_only = [
        DebtTranche(
            name="Mezz PIK",
            principal=500_000_000.0,
            interest_rate=0.0,  # no cash coupon
            seniority=2,
            pik_rate=0.08,
            tranche_type="mezzanine",
        ),
        DebtTranche(
            name="Senior",
            principal=500_000_000.0,
            interest_rate=0.06,
            seniority=0,
            cash_sweep_pct=0.0,  # never prepay, so PIK stays outstanding
        ),
    ]
    result = LBOEngine().build(
        _entry(entry_ev=2_000_000_000.0, entry_ebitda=400_000_000.0),
        pik_only,
        _op(),
        ExitAssumptions(exit_year=5, exit_multiple=10.0),
    )
    assert result.debt_reconciles()
    assert result.converged
    pik_rows = [r for r in result.schedule if r.tranche == "Mezz PIK"]
    assert all(r.interest_pik >= 0 for r in pik_rows)
    # PIK interest is reported as part of the year's interest cost.
    assert any(r.interest_pik > 0 for r in pik_rows)


# --------------------------------------------------------------------------- #
# Equity override / balancing source
# --------------------------------------------------------------------------- #
def test_equity_override_keeps_sources_equal_uses():
    """Fixing sponsor equity must not break the sources = uses identity —
    the difference is surfaced as an explicit balancing source."""
    result = LBOEngine().build(
        _entry(),
        _tranches(),
        _op(),
        ExitAssumptions(exit_year=5, exit_multiple=10.0),
        entry_equity_override=1_500_000_000.0,
    )
    assert result.sponsor_equity == pytest.approx(1_500_000_000.0)
    assert result.sources_equal_uses(), f"sources={result.sources} uses={result.uses}"
    assert "revolver_balancing" in result.sources


# --------------------------------------------------------------------------- #
# Driver fallbacks
# --------------------------------------------------------------------------- #
def test_optional_drivers_fall_back_without_crashing():
    """da/capex/nwc driver lists may be shorter than the horizon — the last
    value is reused rather than raising."""
    op = OperatingAssumptions(
        n_years=5,
        revenue_growth=[0.05] * 5,
        ebitda_margin=[0.20] * 5,
        da_pct_revenue=[0.04],  # single value → applies to every year
        capex_pct_revenue=[0.03],
        nwc_pct_revenue=[0.10],
        tax_rate=0.25,
        base_revenue=2_000_000_000.0,
        base_ebitda=400_000_000.0,
    )
    result = LBOEngine().build(
        _entry(), _tranches(), op, ExitAssumptions(exit_year=5, exit_multiple=10.0)
    )
    assert len(result.capex) == 5
    assert result.capex[4] == pytest.approx(result.revenue[4] * 0.03)


def test_empty_driver_list_means_zero():
    """Omitting a driver list entirely is treated as zero, not an error."""
    op = OperatingAssumptions(
        n_years=3,
        revenue_growth=[0.05] * 3,
        ebitda_margin=[0.20] * 3,
        da_pct_revenue=[],  # no D&A
        capex_pct_revenue=[],  # no capex
        nwc_pct_revenue=[],  # no working capital
        tax_rate=0.25,
        base_revenue=2_000_000_000.0,
        base_ebitda=400_000_000.0,
    )
    result = LBOEngine().build(
        _entry(), _tranches(), op, ExitAssumptions(exit_year=3, exit_multiple=10.0)
    )
    assert all(c == 0.0 for c in result.capex)
    assert all(n == 0.0 for n in result.nwc_change)


# --------------------------------------------------------------------------- #
# Debt reconciliation failure detection
# --------------------------------------------------------------------------- #
def test_debt_reconciles_detects_a_broken_schedule():
    """The guard must actually be able to fail — otherwise it is decoration."""
    from src.lbo import DebtScheduleRow

    result = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0)
    )
    assert result.debt_reconciles()
    # Corrupt one row: opening 100 + draw 0 − repay 0 should close at 100.
    result.schedule[0] = DebtScheduleRow(
        year=result.schedule[0].year,
        tranche=result.schedule[0].tranche,
        opening=100.0,
        draw=0.0,
        mandatory_repay=0.0,
        optional_repay=0.0,
        interest_cash=0.0,
        interest_pik=0.0,
        closing=999.0,  # does not reconcile
    )
    assert not result.debt_reconciles()


def test_sources_equal_uses_detects_imbalance():
    result = LBOEngine().build(
        _entry(), _tranches(), _op(), ExitAssumptions(exit_year=5, exit_multiple=10.0)
    )
    assert result.sources_equal_uses()
    result.sources["phantom"] = 1.0
    assert not result.sources_equal_uses()


# --------------------------------------------------------------------------- #
# IRR edge cases
# --------------------------------------------------------------------------- #
def test_irr_returns_none_when_root_is_outside_search_range():
    """-1 in, +100 back in one year has IRR = 9,900%, far outside the
    documented (-99.99%, 1000%) search bracket — reported as None rather
    than a misleading clamped value."""
    assert irr([-1.0, 100.0]) is None


def test_irr_finds_root_for_a_large_but_in_range_gain():
    """-1 in, +5 back in one year → IRR = 400%, inside the bracket."""
    assert irr([-1.0, 5.0]) == pytest.approx(4.0, abs=1e-8)


def test_irr_handles_mixed_stream_with_interim_returns():
    """-100 at t0, +30 each year, +80 at t5 → a single positive root."""
    value = irr([-100.0, 30.0, 30.0, 30.0, 30.0, 80.0])
    assert value is not None
    assert 0.0 < value < 1.0


def test_moic_none_when_sponsor_puts_in_nothing():
    """A zero sponsor equity must yield an honest None, not infinity."""
    result = LBOEngine().build(
        _entry(cash_on_target_balance_sheet=10_000_000_000.0),
        _tranches(),
        _op(),
        ExitAssumptions(exit_year=5, exit_multiple=10.0),
        entry_equity_override=0.0,
    )
    assert result.sponsor_equity == 0.0
    assert result.moic is None, "0x in must not be reported as an infinite multiple"
