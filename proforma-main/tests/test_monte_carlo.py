"""Tests for the Monte Carlo engine — reproducibility, distributions,
correlation, statistical sanity, and honest failure modes."""

from __future__ import annotations

import numpy as np
import pytest
from backend.app.services.monte_carlo import (
    SUPPORTED_DISTS,
    SimulationError,
    _apply_correlation,
    _sample_one,
    _summarize,
    _validate_correlation,
    run_simulation,
    tornado_sensitivity,
)


# --------------------------------------------------------------------------- #
# Reproducibility (the core guarantee)
# --------------------------------------------------------------------------- #
def _spec(dist: str, **params) -> dict:
    return {"variable": "x", "dist": dist, "params": params}


def test_same_seed_same_output():
    """Same (seed, n_sims, config) → byte-identical results."""
    config = {
        "model_kind": "merger",
        "seed": 42,
        "n_sims": 5000,
        "distributions": {
            "synergies": _spec("normal", mu=100.0, sigma=20.0),
            "revenue_growth": _spec("triangular", low=0.0, mode=0.05, high=0.12),
        },
        "correlation": None,
        "base_inputs": {
            "acquirer_net_income": 500.0,
            "target_net_income": 100.0,
            "acquirer_shares": 100.0,
            "new_shares_issued": 10.0,
            "tax_rate": 0.21,
            "synergies": 100.0,
        },
    }
    a = run_simulation(**config)
    b = run_simulation(**config)
    assert a["summary"] == b["summary"]
    assert a["samples"] == b["samples"]


def test_different_seed_different_output():
    base = {
        "model_kind": "merger",
        "n_sims": 5000,
        "distributions": {"synergies": _spec("normal", mu=100.0, sigma=20.0)},
        "correlation": None,
        "base_inputs": {
            "acquirer_net_income": 500.0,
            "target_net_income": 100.0,
            "acquirer_shares": 100.0,
            "new_shares_issued": 10.0,
            "tax_rate": 0.21,
            "synergies": 100.0,
        },
    }
    a = run_simulation(seed=1, **base)
    b = run_simulation(seed=2, **base)
    assert a["summary"]["metrics"] != b["summary"]["metrics"]


def test_simulation_count_recorded():
    out = run_simulation(
        model_kind="merger",
        seed=7,
        n_sims=1234,
        distributions={"synergies": _spec("normal", mu=0.0, sigma=1.0)},
        correlation=None,
        base_inputs={
            "acquirer_net_income": 1.0,
            "target_net_income": 1.0,
            "acquirer_shares": 1.0,
            "new_shares_issued": 0.0,
            "tax_rate": 0.0,
            "synergies": 1.0,
        },
    )
    assert out["summary"]["n_simulations"] == 1234
    assert out["summary"]["seed"] == 7


# --------------------------------------------------------------------------- #
# Distributions
# --------------------------------------------------------------------------- #
def test_supported_dists_all_sample():
    """Every documented distribution produces finite draws."""
    params = {
        "normal": {"mu": 10.0, "sigma": 2.0},
        "uniform": {"low": 0.0, "high": 1.0},
        "triangular": {"low": 0.0, "mode": 0.5, "high": 1.0},
        "lognormal": {"mu": 0.0, "sigma": 0.5},
        "pert": {"low": 0.0, "mode": 0.4, "high": 1.0},
    }
    rng = np.random.default_rng(0)
    for dist in SUPPORTED_DISTS:
        draws = _sample_one(rng, _spec(dist, **params[dist]), 5000)
        assert draws.shape == (5000,)
        assert np.all(np.isfinite(draws)), f"{dist} produced non-finite draws"


def test_uniform_respects_bounds():
    rng = np.random.default_rng(0)
    draws = _sample_one(rng, _spec("uniform", low=5.0, high=6.0), 10_000)
    assert draws.min() >= 5.0
    assert draws.max() <= 6.0


def test_triangular_mode_is_the_peak_region():
    rng = np.random.default_rng(0)
    draws = _sample_one(rng, _spec("triangular", low=0.0, mode=10.0, high=20.0), 50_000)
    # Mean of a triangular distribution = (low + mode + high) / 3 = 10.0
    assert draws.mean() == pytest.approx(10.0, abs=0.2)
    assert draws.min() >= 0.0 and draws.max() <= 20.0


def test_lognormal_is_positive():
    rng = np.random.default_rng(0)
    draws = _sample_one(rng, _spec("lognormal", mu=1.0, sigma=0.3), 10_000)
    assert np.all(draws > 0)


def test_pert_stays_within_bounds_and_near_mode():
    rng = np.random.default_rng(0)
    draws = _sample_one(rng, _spec("pert", low=0.0, mode=0.5, high=1.0), 50_000)
    assert draws.min() >= 0.0
    assert draws.max() <= 1.0
    # PERT with lambda=4 has mean = (low + 4*mode + high)/6 = 0.5
    assert draws.mean() == pytest.approx(0.5, abs=0.03)


def test_degenerate_pert_constant():
    rng = np.random.default_rng(0)
    draws = _sample_one(rng, _spec("pert", low=3.0, mode=3.0, high=3.0), 100)
    assert np.all(draws == 3.0)


# --------------------------------------------------------------------------- #
# Validation / honest failure
# --------------------------------------------------------------------------- #
def test_unknown_distribution_rejected():
    with pytest.raises(SimulationError, match="Unsupported distribution"):
        _sample_one(np.random.default_rng(0), _spec("cauchy", mu=0, sigma=1), 10)


def test_missing_parameter_rejected():
    with pytest.raises(SimulationError, match="required"):
        _sample_one(np.random.default_rng(0), _spec("normal", mu=1.0), 10)


def test_negative_sigma_rejected():
    with pytest.raises(SimulationError, match="sigma"):
        _sample_one(np.random.default_rng(0), _spec("normal", mu=0, sigma=-1), 10)


def test_inverted_uniform_rejected():
    with pytest.raises(SimulationError, match="high must be >= low"):
        _sample_one(np.random.default_rng(0), _spec("uniform", low=5, high=1), 10)


def test_triangular_ordering_rejected():
    with pytest.raises(SimulationError, match="low <= mode <= high"):
        _sample_one(
            np.random.default_rng(0),
            _spec("triangular", low=0.0, mode=5.0, high=1.0),
            10,
        )


def test_no_distributions_rejected():
    with pytest.raises(SimulationError, match="at least one distribution"):
        run_simulation(
            model_kind="merger",
            seed=1,
            n_sims=100,
            distributions={},
            correlation=None,
            base_inputs={},
        )


def test_non_positive_sim_count_rejected():
    with pytest.raises(SimulationError, match="n_sims"):
        run_simulation(
            model_kind="merger",
            seed=1,
            n_sims=0,
            distributions={"x": _spec("normal", mu=0, sigma=1)},
            correlation=None,
            base_inputs={},
        )


def test_unknown_model_kind_rejected():
    with pytest.raises(SimulationError, match="Unknown model_kind"):
        run_simulation(
            model_kind="weather",
            seed=1,
            n_sims=100,
            distributions={"x": _spec("normal", mu=0, sigma=1)},
            correlation=None,
            base_inputs={},
        )


def test_zero_or_negative_discount_rate_rejected_for_npv():
    with pytest.raises(SimulationError, match="discount_rate"):
        run_simulation(
            model_kind="valuation",
            seed=1,
            n_sims=100,
            distributions={"r": _spec("normal", mu=-2.0, sigma=0.1)},
            correlation=None,
            base_inputs={"fcf_stream": [100.0, 100.0], "discount_rate": -2.0},
        )


# --------------------------------------------------------------------------- #
# Correlation
# --------------------------------------------------------------------------- #
def test_correlation_matrix_bounds_validated():
    with pytest.raises(SimulationError, match="outside"):
        _validate_correlation({"a": {"b": 2.0}}, ["a", "b"])


def test_correlation_symmetry_validated():
    with pytest.raises(SimulationError, match="symmetric"):
        _validate_correlation({"a": {"b": 0.5}, "b": {"a": 0.9}}, ["a", "b"])


def test_non_psd_correlation_rejected():
    """A matrix with eigenvalue < 0 cannot be a correlation matrix."""
    with pytest.raises(SimulationError, match="positive semi-definite"):
        _validate_correlation({"a": {"b": 0.99, "c": 0.99}, "b": {"c": -0.99}}, ["a", "b", "c"])


def test_valid_correlation_matrix_accepted():
    mat = _validate_correlation({"a": {"b": 0.6}}, ["a", "b"])
    assert mat.shape == (2, 2)
    assert mat[0, 1] == pytest.approx(0.6)
    assert mat[1, 0] == pytest.approx(0.6)
    assert mat[0, 0] == pytest.approx(1.0)


def test_correlation_is_actually_applied():
    """Imposing +0.9 correlation must raise the sample correlation sharply."""
    rng = np.random.default_rng(123)
    n = 20_000
    independent = np.vstack([rng.normal(0, 1, n), rng.normal(0, 1, n)])
    corr = np.array([[1.0, 0.9], [0.9, 1.0]])
    dependent = _apply_correlation(independent, corr)
    observed = float(np.corrcoef(dependent)[0, 1])
    assert observed > 0.85


def test_correlation_preserves_marginals():
    """The copula must not distort each variable's own distribution."""
    rng = np.random.default_rng(5)
    n = 20_000
    # Different scales to prove marginals are preserved per-variable.
    independent = np.vstack([rng.normal(100.0, 15.0, n), rng.uniform(0.0, 1.0, n)])
    corr = np.array([[1.0, 0.5], [0.5, 1.0]])
    dependent = _apply_correlation(independent, corr)
    assert dependent[0].mean() == pytest.approx(100.0, abs=1.5)
    assert dependent[0].std() == pytest.approx(15.0, rel=0.08)
    assert dependent[1].min() >= 0.0
    assert dependent[1].max() <= 1.0


def test_zero_correlation_leaves_independence():
    rng = np.random.default_rng(9)
    n = 20_000
    independent = np.vstack([rng.normal(0, 1, n), rng.normal(0, 1, n)])
    corr = np.eye(2)
    out = _apply_correlation(independent, corr)
    assert abs(float(np.corrcoef(out)[0, 1])) < 0.05


def test_single_variable_skips_correlation():
    draws = np.random.default_rng(0).normal(0, 1, 100).reshape(1, -1)
    out = _apply_correlation(draws, np.eye(1))
    assert np.array_equal(out, draws)


# --------------------------------------------------------------------------- #
# Statistical sanity
# --------------------------------------------------------------------------- #
def test_summary_statistics_hand_computed():
    """[1, 2, 3, 4] → mean 2.5, median 2.5, min 1, max 4."""
    s = _summarize(np.array([1.0, 2.0, 3.0, 4.0]))
    assert s["count"] == 4
    assert s["mean"] == pytest.approx(2.5)
    assert s["median"] == pytest.approx(2.5)
    assert s["min"] == pytest.approx(1.0)
    assert s["max"] == pytest.approx(4.0)
    assert s["prob_positive"] == pytest.approx(1.0)


def test_summary_probabilities_hand_computed():
    """[-2, -1, 1, 2] → 50% positive, 50% negative."""
    s = _summarize(np.array([-2.0, -1.0, 1.0, 2.0]))
    assert s["prob_positive"] == pytest.approx(0.5)
    assert s["prob_negative"] == pytest.approx(0.5)


def test_summary_handles_all_nan_honestly():
    s = _summarize(np.array([np.nan, np.inf]))
    assert s == {"count": 0}  # no fabricated statistics


def test_summary_mixed_nan_excludes_them():
    s = _summarize(np.array([1.0, np.nan, 3.0]))
    assert s["count"] == 2
    assert s["mean"] == pytest.approx(2.0)


def test_var_cvar_relationship():
    """CVaR (expected shortfall) must be at or below VaR at the same level."""
    values = np.linspace(1, 100, 10_000)
    s = _summarize(values)
    assert s["cvar_95"] <= s["var_95"]


def test_normal_mean_and_std_converge():
    out = run_simulation(
        model_kind="merger",
        seed=20260808,
        n_sims=100_000,
        distributions={"synergies": _spec("normal", mu=300.0, sigma=50.0)},
        correlation=None,
        base_inputs={
            "acquirer_net_income": 1000.0,
            "target_net_income": 200.0,
            "acquirer_shares": 100.0,
            "new_shares_issued": 0.0,
            "tax_rate": 0.21,
            "synergies": 300.0,
        },
    )
    # Synergies flow to PF net income after tax: mean shift = mu*(1-t).
    m = out["summary"]["metrics"]["pro_forma_net_income"]
    expected_mean = 1200.0 + 300.0 * (1 - 0.21)
    assert m["mean"] == pytest.approx(expected_mean, rel=0.01)
    assert m["count"] == 100_000


# --------------------------------------------------------------------------- #
# Merger model outputs
# --------------------------------------------------------------------------- #
def _merger_base(**over):
    base = {
        "acquirer_net_income": 500.0,
        "target_net_income": 150.0,
        "acquirer_shares": 100.0,
        "new_shares_issued": 10.0,
        "tax_rate": 0.21,
        "incremental_interest": 0.0,
        "foregone_interest": 0.0,
        "incremental_da": 0.0,
        "synergies": 0.0,
    }
    base.update(over)
    return base


def test_merger_eps_hand_computed():
    """PF NI = 500 + 150 = 650; PF shares = 110; EPS = 5.909090...
    standalone EPS = 5.00 → accretion = 5.90909/5.00 − 1 = 18.18%."""
    out = run_simulation(
        model_kind="merger",
        seed=3,
        n_sims=200,
        distributions={"s": _spec("normal", mu=0.0, sigma=0.0)},
        correlation=None,
        base_inputs=_merger_base(),
    )
    m = out["summary"]["metrics"]
    assert m["pro_forma_net_income"]["mean"] == pytest.approx(650.0, rel=1e-9)
    assert m["pro_forma_eps"]["mean"] == pytest.approx(650.0 / 110.0, rel=1e-9)
    assert m["accretion_dilution"]["mean"] == pytest.approx((650.0 / 110.0) / 5.0 - 1.0, rel=1e-9)


def test_merger_negative_synergies_dilute():
    accretive = run_simulation(
        model_kind="merger",
        seed=4,
        n_sims=300,
        distributions={"s": _spec("normal", mu=0.0, sigma=1.0)},
        correlation=None,
        base_inputs=_merger_base(synergies=500.0),
    )
    dilutive = run_simulation(
        model_kind="merger",
        seed=4,
        n_sims=300,
        distributions={"s": _spec("normal", mu=0.0, sigma=1.0)},
        correlation=None,
        base_inputs=_merger_base(synergies=-500.0),
    )
    assert (
        accretive["summary"]["metrics"]["accretion_dilution"]["mean"]
        > dilutive["summary"]["metrics"]["accretion_dilution"]["mean"]
    )


def test_probability_of_accretion_reported():
    """With a profitable target and no new shares, accretion probability = 1."""
    out = run_simulation(
        model_kind="merger",
        seed=5,
        n_sims=500,
        distributions={"s": _spec("normal", mu=100.0, sigma=10.0)},
        correlation=None,
        base_inputs=_merger_base(synergies=100.0),
    )
    m = out["summary"]["metrics"]["accretion_dilution"]
    assert m["prob_positive"] == pytest.approx(1.0)
    assert m["prob_negative"] == pytest.approx(0.0)


def test_premium_computed_when_reference_prices_given():
    out = run_simulation(
        model_kind="merger",
        seed=6,
        n_sims=300,
        distributions={"o": _spec("normal", mu=100.0, sigma=0.0)},
        correlation=None,
        base_inputs=_merger_base(offer_price=100.0, unaffected_price=80.0),
    )
    # 100/80 − 1 = 25%
    assert out["summary"]["metrics"]["premium_pct"]["mean"] == pytest.approx(0.25, rel=1e-9)


def test_missing_required_merger_inputs_yields_no_eps_metric():
    """Honest omission rather than zero-filled garbage."""
    out = run_simulation(
        model_kind="merger",
        seed=8,
        n_sims=100,
        distributions={"s": _spec("normal", mu=0.0, sigma=1.0)},
        correlation=None,
        base_inputs={},  # no merger drivers at all
    )
    assert "pro_forma_eps" not in out["summary"]["metrics"]


# --------------------------------------------------------------------------- #
# Valuation + LBO model outputs
# --------------------------------------------------------------------------- #
def test_valuation_dcf_hand_computed():
    """FCF 100 in each of 2 years, r=10%, no mid-year:
    PV = 100/1.1 + 100/1.21 = 90.909 + 82.645 = 173.554."""
    out = run_simulation(
        model_kind="valuation",
        seed=11,
        n_sims=100,
        distributions={"w": _spec("normal", mu=0.10, sigma=0.0)},
        correlation=None,
        base_inputs={
            "fcf_stream": [100.0, 100.0],
            "wacc": 0.10,
            "terminal_value": 0.0,
            "mid_year_convention": False,
        },
    )
    assert out["summary"]["metrics"]["enterprise_value"]["mean"] == pytest.approx(
        173.553719, rel=1e-6
    )


def test_lbo_returns_hand_computed():
    """Equity 100 in, 200 out over 4 years → MOIC 2.0x, IRR ≈ 18.92%."""
    out = run_simulation(
        model_kind="lbo",
        seed=12,
        n_sims=100,
        distributions={"e": _spec("normal", mu=0.0, sigma=0.0)},
        correlation=None,
        base_inputs={"entry_equity": 100.0, "exit_equity": 200.0, "holding_years": 4.0},
    )
    m = out["summary"]["metrics"]
    assert m["moic"]["mean"] == pytest.approx(2.0, rel=1e-9)
    assert m["irr"]["mean"] == pytest.approx(2.0**0.25 - 1.0, rel=1e-9)


def test_lbo_nonpositive_entry_equity_rejected():
    with pytest.raises(SimulationError, match="entry_equity"):
        run_simulation(
            model_kind="lbo",
            seed=13,
            n_sims=100,
            distributions={"e": _spec("normal", mu=0.0, sigma=1.0)},
            correlation=None,
            base_inputs={"entry_equity": 0.0, "exit_equity": 200.0},
        )


def test_npv_hand_computed():
    """FCF [100, 100, 100] at r=5% → 95.238 + 90.703 + 86.384 = 272.325."""
    out = run_simulation(
        model_kind="valuation",
        seed=14,
        n_sims=50,
        distributions={"w": _spec("normal", mu=0.0, sigma=0.0)},
        correlation=None,
        base_inputs={
            "fcf_stream": [100.0, 100.0, 100.0],
            "wacc": 0.05,
            "terminal_value": 0.0,
            "discount_rate": 0.05,
            "free_cash_flow": [100.0, 100.0, 100.0],
            "mid_year_convention": False,
        },
    )
    assert out["summary"]["metrics"]["npv"]["mean"] == pytest.approx(272.324808, rel=1e-6)


# --------------------------------------------------------------------------- #
# Sample persistence bounds
# --------------------------------------------------------------------------- #
def test_samples_are_downsampled_for_transport():
    out = run_simulation(
        model_kind="merger",
        seed=21,
        n_sims=50_000,
        distributions={"s": _spec("normal", mu=0.0, sigma=1.0)},
        correlation=None,
        base_inputs=_merger_base(),
    )
    for metric, values in out["samples"].items():
        assert len(values) <= 2000, f"{metric} not downsampled"


# --------------------------------------------------------------------------- #
# Tornado
# --------------------------------------------------------------------------- #
def test_tornado_orders_by_swing():
    data = tornado_sensitivity(
        model_kind="merger",
        seed=99,
        distributions={
            "synergies": _spec("normal", mu=100.0, sigma=50.0),
            "acquirer_net_income": _spec("normal", mu=500.0, sigma=5.0),
        },
        base_inputs=_merger_base(),
    )
    assert data["bars"], "tornado must produce bars"
    swings = [b["swing"] for b in data["bars"]]
    assert swings == sorted(swings, reverse=True)
    # The wide synergy driver should dominate the tight net-income driver.
    assert data["bars"][0]["variable"] == "synergies"


def test_tornado_is_deterministic():
    kwargs = {
        "model_kind": "merger",
        "seed": 99,
        "distributions": {"synergies": _spec("normal", mu=100.0, sigma=50.0)},
        "base_inputs": _merger_base(),
    }
    assert tornado_sensitivity(**kwargs) == tornado_sensitivity(**kwargs)


def test_tornado_requires_configured_variables():
    with pytest.raises(SimulationError, match="at least one distribution"):
        tornado_sensitivity(model_kind="merger", seed=1, distributions={}, base_inputs={})


def test_tornado_unknown_metric_rejected():
    with pytest.raises(SimulationError, match="no output metrics"):
        tornado_sensitivity(
            model_kind="merger",
            seed=1,
            distributions={"x": _spec("normal", mu=0, sigma=1)},
            base_inputs={},  # nothing to evaluate
        )
