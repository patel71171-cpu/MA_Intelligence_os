"""Monte Carlo simulation engine.

Design constraints (see docs/REPOSITORY_AUDIT.md §7 and the master spec §5):

* **Reproducible.** Every run derives its random draws from a single
  ``numpy.random.Generator`` seeded with the user's seed, so the same
  (seed, n_sims, configuration) always yields identical results.
* **Correlated.** When a correlation matrix is supplied it is applied via the
  Cholesky decomposition of the matrix (with a numerical eigenvalue repair if
  the matrix is not positive definite). Independent sampling otherwise.
* **Honest.** Distributions are validated; out-of-range or malformed
  parameters raise :class:`SimulationError` rather than being silently
  coerced. Reported probabilities are labelled conditional simulation outputs.
* **No financial logic duplication.** Where a merger model is being simulated,
  the sampled drivers feed the *same* deterministic engine primitives the
  merger model uses — this module only samples and aggregates.
"""

from __future__ import annotations

from typing import Any

import numpy as np

SUPPORTED_DISTS = ("normal", "uniform", "triangular", "lognormal", "pert")


class SimulationError(ValueError):
    """Raised for invalid simulation configuration."""


# ---------------------------------------------------------------------------
# Distribution sampling
# ---------------------------------------------------------------------------
def _sample_one(rng: np.random.Generator, spec: dict[str, Any], n: int) -> np.ndarray:
    """Draw ``n`` samples from one distribution specification."""
    dist = str(spec.get("dist", "normal")).lower()
    p = spec.get("params") or {}
    if dist not in SUPPORTED_DISTS:
        raise SimulationError(
            f"Unsupported distribution {dist!r}; expected one of {SUPPORTED_DISTS}"
        )

    if dist == "normal":
        mu, sigma = _req(p, "mu", "mean"), _req(p, "sigma", "std", "stdev")
        if sigma < 0:
            raise SimulationError("normal.sigma must be >= 0")
        out = rng.normal(mu, sigma, n)

    elif dist == "uniform":
        low, high = _req(p, "low", "min"), _req(p, "high", "max")
        if high < low:
            raise SimulationError("uniform.high must be >= low")
        out = rng.uniform(low, high, n)

    elif dist == "triangular":
        low, mode, high = (
            _req(p, "low", "min"),
            _req(p, "mode"),
            _req(p, "high", "max"),
        )
        if not (low <= mode <= high):
            raise SimulationError("triangular requires low <= mode <= high")
        out = rng.triangular(low, mode, high, n)

    elif dist == "lognormal":
        mu, sigma = _req(p, "mu", "mean"), _req(p, "sigma", "std", "stdev")
        if sigma < 0:
            raise SimulationError("lognormal.sigma must be >= 0")
        out = rng.lognormal(mu, sigma, n)

    else:  # pert — beta-PERT with min/mode/max
        low, mode, high = (
            _req(p, "low", "min"),
            _req(p, "mode"),
            _req(p, "high", "max"),
        )
        if not (low <= mode <= high):
            raise SimulationError("pert requires low <= mode <= high")
        if high == low:
            out = np.full(n, low, dtype=float)
        else:
            # PERT shape constants (lambda = 4 by convention).
            mean = (low + 4.0 * mode + high) / 6.0
            spread = high - low
            if spread == 0:
                out = np.full(n, mean)
            else:
                a = 1.0 + 4.0 * (mean - low) / spread
                b = 1.0 + 4.0 * (high - mean) / spread
                out = low + rng.beta(a, b, n) * spread
    return np.asarray(out, dtype=float)


def _req(params: dict[str, Any], name: str, *aliases: str) -> float:
    """Fetch a required distribution parameter, accepting documented aliases.

    Only *true* synonyms are accepted as aliases — a missing parameter is an
    error, never a silently-substituted value.
    """
    if name in params:
        return float(params[name])
    for alias in aliases:
        if alias in params:
            return float(params[alias])
    raise SimulationError(f"distribution parameter {name!r} is required")


# ---------------------------------------------------------------------------
# Correlation
# ---------------------------------------------------------------------------
def _validate_correlation(corr: dict[str, dict[str, float]], names: list[str]) -> np.ndarray:
    """Build and validate a correlation matrix over ``names``.

    Detects *conflicting* declarations (a→b given as one value while b→a is
    given as another) rather than silently letting the last one win.
    """
    n = len(names)
    mat = np.eye(n)
    for i, a in enumerate(names):
        row = corr.get(a)
        if not row:
            continue
        for j, b in enumerate(names):
            if i == j or b not in row:
                continue
            v = float(row[b])
            if not -1.0 <= v <= 1.0:
                raise SimulationError(f"correlation({a},{b})={v} outside [-1, 1]")
            if i < j:
                reverse = (corr.get(b) or {}).get(a)
                if reverse is not None and float(reverse) != v:
                    raise SimulationError(
                        f"correlation matrix is not symmetric: "
                        f"correlation({a},{b})={v} but correlation({b},{a})={reverse}"
                    )
            mat[i, j] = v
            mat[j, i] = v
    if not np.allclose(mat, mat.T):
        raise SimulationError("correlation matrix is not symmetric")
    eigenvalues = np.linalg.eigvalsh(mat)
    if eigenvalues.min() < -1e-8:
        raise SimulationError(
            "correlation matrix is not positive semi-definite "
            f"(min eigenvalue {eigenvalues.min():.4g})"
        )
    return mat


def _cholesky_with_repair(mat: np.ndarray) -> np.ndarray:
    """Cholesky factor, repairing tiny negative eigenvalues from rounding."""
    try:
        return np.linalg.cholesky(mat)
    except np.linalg.LinAlgError:
        vals, vecs = np.linalg.eigh(mat)
        vals = np.clip(vals, 1e-12, None)
        repaired = vecs @ np.diag(vals) @ vecs.T
        return np.linalg.cholesky(repaired)


def _apply_correlation(independent: np.ndarray, corr: np.ndarray) -> np.ndarray:
    """Map independent standard draws through the correlation structure.

    Each row of ``independent`` is standardized, mixed by the Cholesky
    factor, then restored to the original marginal distribution by
    re-ranking — this preserves each variable's distribution exactly while
    imposing the requested dependence (a Gaussian copula).
    """
    n_vars, n = independent.shape
    if n_vars == 1:
        return independent
    # Rank-based inverse-normal transform to a common latent scale.
    ranks = np.argsort(np.argsort(independent, axis=1), axis=1)
    # Uniform positions in (0, 1).
    u = (ranks + 0.5) / n
    from scipy.stats import norm

    latent = norm.ppf(u)
    mixed = _cholesky_with_repair(corr) @ latent
    # Map back through each variable's empirical marginal (rank preserving).
    out = np.empty_like(independent)
    for i in range(n_vars):
        order = np.argsort(independent[i])
        sorted_vals = independent[i][order]
        # Rank of mixed[i] gives the position in the marginal.
        mixed_rank = np.argsort(np.argsort(mixed[i]))
        out[i] = sorted_vals[mixed_rank]
    return out


# ---------------------------------------------------------------------------
# Model evaluation
# ---------------------------------------------------------------------------
# UI/persisted configurations often name a driver after the assumption label
# (e.g. ``synergy_run_rate``) rather than the engine's canonical key
# (``synergies``). Resolve those aliases here so a saved simulation still
# produces metrics; the original variable name is preserved for the tornado.
_MODEL_DRIVER_ALIASES: dict[str, dict[str, str]] = {
    "merger": {"synergy_run_rate": "synergies", "synergy": "synergies"},
    "valuation": {
        "fcff_by_year": "fcf_stream",
        "terminal_value_gordon": "terminal_value",
        "terminal_value_exit": "terminal_value",
    },
    "lbo": {"exit_equity_value": "exit_equity", "entry_equity_value": "entry_equity"},
}

# Preferred headline metric per model, used when the caller does not specify
# one. Falls back to the first computed metric if none of these are present.
_PREFERRED_METRIC: dict[str, tuple[str, ...]] = {
    "merger": ("accretion_dilution", "pro_forma_eps"),
    "valuation": ("enterprise_value", "implied_price"),
    "lbo": ("irr", "moic"),
}


def _evaluate(
    samples: dict[str, np.ndarray], base_inputs: dict[str, Any], model_kind: str
) -> dict[str, np.ndarray]:
    """Turn sampled drivers into output metrics.

    For ``merger`` we recompute the headline merger identities from the
    sampled drivers using the same algebra as the deterministic engine
    (documented in FINANCIAL_METHODOLOGY.md). Values the base inputs do not
    define are omitted rather than zero-filled.
    """
    aliases = _MODEL_DRIVER_ALIASES.get(model_kind, {})
    normalized = {aliases.get(name, name): values for name, values in samples.items()}
    merged = {**base_inputs, **normalized}

    def get(name: str, default: float | None = None) -> Any:
        v = merged.get(name, default)
        return v

    outputs: dict[str, np.ndarray] = {}
    n = _infer_n(samples)

    if model_kind == "merger":
        outputs.update(_merger_outputs(merged, n))
    elif model_kind == "valuation":
        outputs.update(_valuation_outputs(merged, n))
    elif model_kind == "lbo":
        outputs.update(_lbo_outputs(merged, n))
    else:
        raise SimulationError(f"Unknown model_kind {model_kind!r}")

    # Validate a supplied discount rate even when no cash-flow stream is
    # given — a nonsense rate must never be silently accepted.
    if "discount_rate" in merged:
        r_probe = np.asarray(merged["discount_rate"], dtype=float)
        if np.any(r_probe <= -1.0):
            raise SimulationError("discount_rate must be > -1")

    # NPV of the sampled cash-flow stream, if one was supplied.
    if "free_cash_flow" in merged and "discount_rate" in merged:
        fcf = np.atleast_1d(np.asarray(merged["free_cash_flow"], dtype=float))
        r = float(merged["discount_rate"])
        if r <= -1.0:
            raise SimulationError("discount_rate must be > -1")
        if fcf.ndim == 1 and fcf.size == n:
            t = np.arange(1, fcf.size + 1)
            outputs["npv"] = fcf / np.power(1.0 + r, t)
        elif fcf.ndim == 1:
            t = np.arange(1, fcf.size + 1)
            outputs["npv"] = np.full(n, float(np.sum(fcf / np.power(1.0 + r, t))))

    return outputs


def _infer_n(samples: dict[str, np.ndarray]) -> int:
    for v in samples.values():
        return int(np.asarray(v).shape[-1])
    raise SimulationError("no sampled variables supplied")


def _as_array(v: Any, n: int) -> np.ndarray:
    arr = np.asarray(v, dtype=float)
    if arr.ndim == 0:
        return np.full(n, float(arr))
    if arr.shape[-1] != n:
        raise SimulationError(
            f"base input length {arr.shape[-1]} does not match simulation count {n}"
        )
    return arr


def _merger_outputs(m: dict[str, Any], n: int) -> dict[str, np.ndarray]:
    """EPS accretion/(dilution) and pro forma metrics from sampled drivers.

    Mirrors the deterministic bridge in ``src/combine/engine.py``:
        PF_NI = acq_NI + tgt_NI − incr_int·(1−t) − foregone·(1−t)
                − incr_DA·(1−t) + synergies·(1−t)
        PF_EPS = PF_NI / (acq_shares + new_shares)
        A/D    = PF_EPS / acq_EPS − 1
    """
    out: dict[str, np.ndarray] = {}
    required = (
        "acquirer_net_income",
        "target_net_income",
        "acquirer_shares",
        "new_shares_issued",
        "tax_rate",
    )
    if not all(k in m for k in required):
        return out

    acq_ni = _as_array(m["acquirer_net_income"], n)
    tgt_ni = _as_array(m["target_net_income"], n)
    acq_sh = _as_array(m["acquirer_shares"], n)
    new_sh = _as_array(m["new_shares_issued"], n)
    tax = _as_array(m["tax_rate"], n)

    interest = _as_array(m.get("incremental_interest", 0.0), n)
    foregone = _as_array(m.get("foregone_interest", 0.0), n)
    da = _as_array(m.get("incremental_da", 0.0), n)
    syn = _as_array(m.get("synergies", 0.0), n)

    pf_ni = (
        acq_ni
        + tgt_ni
        - interest * (1.0 - tax)
        - foregone * (1.0 - tax)
        - da * (1.0 - tax)
        + syn * (1.0 - tax)
    )
    pf_sh = acq_sh + new_sh
    with np.errstate(divide="ignore", invalid="ignore"):
        acq_eps = np.where(acq_sh > 0, acq_ni / acq_sh, np.nan)
        pf_eps = np.where(pf_sh > 0, pf_ni / pf_sh, np.nan)
        ad = np.where(np.isfinite(acq_eps) & (acq_eps != 0), pf_eps / acq_eps - 1.0, np.nan)

    out["pro_forma_net_income"] = pf_ni
    out["pro_forma_eps"] = pf_eps
    out["accretion_dilution"] = ad
    out["pro_forma_shares"] = pf_sh
    out["synergies_after_tax"] = syn * (1.0 - tax)

    # Control premium the acquirer is paying, if a reference price is given.
    if "offer_price" in m and "unaffected_price" in m:
        offer = _as_array(m["offer_price"], n)
        unaff = _as_array(m["unaffected_price"], n)
        with np.errstate(divide="ignore", invalid="ignore"):
            out["premium_pct"] = np.where(unaff != 0, offer / unaff - 1.0, np.nan)

    # Enterprise / equity value bridge from sampled EV drivers.
    if "enterprise_value" in m and "net_debt" in m:
        ev = _as_array(m["enterprise_value"], n)
        nd = _as_array(m["net_debt"], n)
        out["equity_value"] = ev - nd
        if "shares" in m:
            sh = _as_array(m["shares"], n)
            with np.errstate(divide="ignore", invalid="ignore"):
                out["implied_price"] = np.where(sh > 0, (ev - nd) / sh, np.nan)

    return out


def _valuation_outputs(m: dict[str, Any], n: int) -> dict[str, np.ndarray]:
    """DCF enterprise/equity value from sampled WACC and terminal drivers."""
    out: dict[str, np.ndarray] = {}
    if not all(k in m for k in ("fcf_stream", "wacc", "terminal_value")):
        return out

    fcf = np.atleast_2d(np.asarray(m["fcf_stream"], dtype=float))
    if fcf.shape[0] == 1 and fcf.shape[1] != n:
        # A single fixed stream broadcast across simulations.
        fcf = np.repeat(fcf, n, axis=0)
    r = _as_array(m["wacc"], n)
    if np.any(r <= -1.0):
        raise SimulationError("wacc must be > -1")

    horizon = fcf.shape[1]
    t = np.arange(1, horizon + 1)
    discount = 1.0 / np.power(1.0 + r[:, None], t[None, :])
    pv_explicit = np.sum(fcf * discount, axis=1)

    tv = _as_array(m["terminal_value"], n)
    mid_year = bool(m.get("mid_year_convention", True))
    exp = horizon - 0.5 if mid_year else float(horizon)
    pv_terminal = tv / np.power(1.0 + r, exp)

    ev = pv_explicit + pv_terminal
    out["enterprise_value"] = ev
    out["pv_explicit"] = pv_explicit
    out["pv_terminal"] = pv_terminal

    if "net_debt" in m:
        nd = _as_array(m["net_debt"], n)
        out["equity_value"] = ev - nd
        if "shares" in m:
            sh = _as_array(m["shares"], n)
            with np.errstate(divide="ignore", invalid="ignore"):
                out["implied_price"] = np.where(sh > 0, (ev - nd) / sh, np.nan)
    return out


def _lbo_outputs(m: dict[str, Any], n: int) -> dict[str, np.ndarray]:
    """Sponsor IRR / MOIC from sampled entry, exit and debt-paydown drivers."""
    out: dict[str, np.ndarray] = {}
    if not all(k in m for k in ("entry_equity", "exit_equity")):
        return out

    entry = _as_array(m["entry_equity"], n)
    exit_eq = _as_array(m["exit_equity"], n)
    years = _as_array(m.get("holding_years", 5.0), n)
    if np.any(entry <= 0):
        raise SimulationError("entry_equity must be > 0 for IRR")

    with np.errstate(divide="ignore", invalid="ignore"):
        moic = np.where(entry > 0, exit_eq / entry, np.nan)
        irr = np.where(
            (entry > 0) & (exit_eq > 0) & (years > 0),
            np.power(np.maximum(exit_eq / entry, 0.0), 1.0 / np.maximum(years, 1e-9)) - 1.0,
            np.nan,
        )

    # Interim cash distributions, if supplied, add to proceeds.
    if "annual_distributions" in m:
        dists = np.atleast_2d(np.asarray(m["annual_distributions"], dtype=float))
        if dists.shape[0] == 1:
            dists = np.broadcast_to(dists, (n, dists.shape[1]))
        total_dist = np.sum(dists, axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            moic = np.where(entry > 0, (exit_eq + total_dist) / entry, np.nan)

    out["irr"] = irr
    out["moic"] = moic
    out["equity_multiple_gain"] = exit_eq - entry
    return out


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def run_simulation(
    *,
    model_kind: str,
    seed: int,
    n_sims: int,
    distributions: dict[str, Any],
    correlation: dict[str, dict[str, float]] | None,
    base_inputs: dict[str, Any],
) -> dict[str, Any]:
    """Run a reproducible Monte Carlo simulation.

    Returns ``{"summary": {...}, "samples": {metric: [...]}}``.
    """
    if not distributions:
        raise SimulationError("at least one distribution must be configured")
    if n_sims < 1:
        raise SimulationError("n_sims must be >= 1")

    names = list(distributions.keys())
    rng = np.random.default_rng(int(seed))

    draws = np.vstack([_sample_one(rng, distributions[name], n_sims) for name in names])

    if correlation:
        corr = _validate_correlation(correlation, names)
        draws = _apply_correlation(draws, corr)

    sampled = {name: draws[i] for i, name in enumerate(names)}
    outputs = _evaluate(sampled, base_inputs, model_kind)

    summary: dict[str, Any] = {
        "seed": int(seed),
        "n_simulations": int(n_sims),
        "model_kind": model_kind,
        "variables": names,
        "metrics": {},
    }
    for metric, values in outputs.items():
        summary["metrics"][metric] = _summarize(values)

    # Persist a bounded sample per metric for histogram rendering.
    max_points = 2000
    samples = {
        metric: [float(v) for v in _downsample(values, max_points)]
        for metric, values in outputs.items()
    }
    return {"summary": summary, "samples": samples}


def _downsample(values: np.ndarray, max_points: int) -> np.ndarray:
    if values.size <= max_points:
        return values
    idx = np.linspace(0, values.size - 1, max_points).astype(int)
    return values[idx]


def _summarize(values: np.ndarray) -> dict[str, Any]:
    """Statistical summary of one output metric (NaN-tolerant)."""
    arr = np.asarray(values, dtype=float)
    valid = arr[np.isfinite(arr)]
    if valid.size == 0:
        return {"count": 0}

    result: dict[str, Any] = {
        "count": int(valid.size),
        "mean": float(np.mean(valid)),
        "std": float(np.std(valid)),
        "min": float(np.min(valid)),
        "max": float(np.max(valid)),
        "p5": float(np.percentile(valid, 5)),
        "p25": float(np.percentile(valid, 25)),
        "median": float(np.percentile(valid, 50)),
        "p75": float(np.percentile(valid, 75)),
        "p95": float(np.percentile(valid, 95)),
    }
    # Probability statements (conditional on the configured distributions).
    result["prob_positive"] = float(np.mean(valid > 0))
    result["prob_negative"] = float(np.mean(valid < 0))
    # Value at Risk / Conditional VaR at 95% (left tail).
    var95 = float(np.percentile(valid, 5))
    tail = valid[valid <= var95]
    result["var_95"] = var95
    result["cvar_95"] = float(np.mean(tail)) if tail.size else var95
    return result


def tornado_sensitivity(
    *,
    model_kind: str,
    seed: int,
    distributions: dict[str, Any],
    base_inputs: dict[str, Any],
    correlation: dict[str, dict[str, float]] | None = None,
    metric: str | None = None,
) -> dict[str, Any]:
    """One-at-a-time sensitivity: swing each input to its 10th/90th percentile
    while holding the others at their median, and record the metric swing.

    This is a deterministic re-evaluation of the model — no extra randomness
    beyond a fixed seed — so the tornado is reproducible.
    """
    if not distributions:
        raise SimulationError("at least one distribution must be configured")

    # Reference run at the median of every input.
    medians = {name: float(_median_of(spec)) for name, spec in distributions.items()}
    reference = _evaluate({k: np.array([v]) for k, v in medians.items()}, base_inputs, model_kind)
    target_metric = metric
    if target_metric is None:
        target_metric = next(
            (m for m in _PREFERRED_METRIC.get(model_kind, ()) if m in reference), None
        )
    if target_metric is None:
        target_metric = next(iter(reference), None)
    if target_metric is None:
        raise SimulationError(
            "model produced no output metrics to sensitise; base_inputs must contain the "
            "drivers required by the selected model_kind"
        )

    base_value = float(np.asarray(reference[target_metric]).ravel()[0])

    bars: list[dict[str, Any]] = []
    for name, spec in distributions.items():
        low = float(_percentile_of(spec, 0.10))
        high = float(_percentile_of(spec, 0.90))
        lo_pivot = {k: np.array([v]) for k, v in medians.items()}
        lo_pivot[name] = np.array([low])
        hi_pivot = {k: np.array([v]) for k, v in medians.items()}
        hi_pivot[name] = np.array([high])
        lo_run = _evaluate(lo_pivot, base_inputs, model_kind)
        hi_run = _evaluate(hi_pivot, base_inputs, model_kind)
        lo = float(np.asarray(lo_run[target_metric]).ravel()[0])
        hi = float(np.asarray(hi_run[target_metric]).ravel()[0])
        bars.append(
            {
                "variable": name,
                "low_value": low,
                "high_value": high,
                "metric_at_low": lo,
                "metric_at_high": hi,
                "base": base_value,
                "swing": abs(hi - lo),
            }
        )

    bars.sort(key=lambda b: b["swing"], reverse=True)
    return {"metric": target_metric, "base_value": base_value, "bars": bars}


def _median_of(spec: dict[str, Any]) -> float:
    return _percentile_of(spec, 0.5)


def _percentile_of(spec: dict[str, Any], q: float) -> float:
    """Analytic quantile of a configured distribution (for tornado pivots)."""
    from scipy import stats

    dist = str(spec.get("dist", "normal")).lower()
    p = spec.get("params") or {}
    if dist == "normal":
        return float(stats.norm.ppf(q, _req(p, "mu", "mean"), _req(p, "sigma", "std")))
    if dist == "uniform":
        low, high = _req(p, "low", "min"), _req(p, "high", "max")
        return float(low + q * (high - low))
    if dist == "triangular":
        low, mode, high = (_req(p, "low", "min"), _req(p, "mode"), _req(p, "high", "max"))
        if high == low:
            return float(low)
        # scipy's triangular law is parameterised by shape
        # c = (mode - low) / (high - low) plus loc/scale.
        c = (mode - low) / (high - low)
        return float(stats.triang.ppf(q, c, loc=low, scale=high - low))
    if dist == "lognormal":
        # scipy's lognorm takes s = sigma with scale = exp(mu).
        return float(
            stats.lognorm.ppf(
                q, _req(p, "sigma", "std"), scale=float(np.exp(_req(p, "mu", "mean")))
            )
        )
    # PERT via its beta construction.
    low, mode, high = (_req(p, "low", "min"), _req(p, "mode"), _req(p, "high", "max"))
    if high == low:
        return float(low)
    mean = (low + 4.0 * mode + high) / 6.0
    spread = high - low
    a = 1.0 + 4.0 * (mean - low) / spread
    b = 1.0 + 4.0 * (high - mean) / spread
    return float(low + stats.beta.ppf(q, a, b) * spread)


def realized_correlation_matrix(
    *,
    seed: int,
    n_sims: int,
    distributions: dict[str, Any],
    correlation: dict[str, dict[str, float]] | None,
) -> dict[str, Any]:
    """Return variable names, configured correlation matrix, and realized sample correlation."""
    if not distributions:
        raise SimulationError("at least one distribution must be configured")
    names = list(distributions.keys())
    rng = np.random.default_rng(int(seed))
    draws = np.vstack([_sample_one(rng, distributions[name], n_sims) for name in names])
    configured = _validate_correlation(correlation, names) if correlation else np.eye(len(names))
    if correlation:
        draws = _apply_correlation(draws, configured)
    if len(names) == 1:
        realized = np.array([[1.0]])
    else:
        realized = np.corrcoef(draws)
        realized = np.nan_to_num(realized, nan=0.0)
    return {
        "variables": names,
        "configured_matrix": [[float(x) for x in row] for row in configured],
        "realized_matrix": [[float(x) for x in row] for row in realized],
    }


def reverse_stress_test(
    *,
    model_kind: str,
    variable: str,
    target_metric: str,
    threshold: float,
    low: float,
    high: float,
    base_inputs: dict[str, Any],
) -> dict[str, Any]:
    """Solve deterministically via bisection for the value of ``variable`` in
    ``[low, high]`` where ``target_metric`` equals ``threshold``.
    """
    if low >= high:
        raise SimulationError("reverse stress requires low < high")

    def _eval_at(x: float) -> float:
        out = _evaluate({variable: np.array([x])}, base_inputs, model_kind)
        if target_metric not in out:
            raise SimulationError(
                f"Metric {target_metric!r} was not produced by model_kind={model_kind!r}"
            )
        val = float(np.asarray(out[target_metric]).ravel()[0])
        if not np.isfinite(val):
            raise SimulationError(
                f"Metric {target_metric!r} evaluated to non-finite at {variable}={x}"
            )
        return val

    y_lo = _eval_at(low) - threshold
    y_hi = _eval_at(high) - threshold
    bracketed = (y_lo == 0.0) or (y_hi == 0.0) or (y_lo * y_hi < 0.0)

    solved_x: float | None = None
    solved_y: float | None = None
    if bracketed:
        a, b = low, high
        fa = y_lo
        for _ in range(80):
            mid = 0.5 * (a + b)
            fm = _eval_at(mid) - threshold
            if abs(fm) < 1e-9 or (b - a) < 1e-9:
                solved_x = mid
                solved_y = fm + threshold
                break
            if fa * fm <= 0.0:
                b = mid
            else:
                a, fa = mid, fm
        if solved_x is None:
            solved_x = 0.5 * (a + b)
            solved_y = _eval_at(solved_x)

    return {
        "variable": variable,
        "target_metric": target_metric,
        "threshold": threshold,
        "low": low,
        "high": high,
        "metric_at_low": y_lo + threshold,
        "metric_at_high": y_hi + threshold,
        "bracketed": bracketed,
        "breakeven_value": solved_x,
        "metric_at_breakeven": solved_y,
    }
