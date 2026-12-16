"""Bridge between the HTTP layer and the deterministic financial engine in ``src/``.

Rules enforced here (see docs/REPOSITORY_AUDIT.md §7):
* This module **never** re-implements a financial calculation. It adapts
  persisted assumptions into the engine's frozen contracts
  (``DealTerms``/``DealAssumptions``/``ProjectionAssumptions``) and returns
  engine output verbatim.
* Every number that leaves this module is an engine output, tagged
  ``value_kind = model_output`` by the caller.
* Import of ``src.*`` is lazy so the API can start without fixtures.
"""

from __future__ import annotations

import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

# Repo root on sys.path so `import src.*` works regardless of cwd.
_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

MODEL_VERSION = "1"


class EngineUnavailable(RuntimeError):
    """Raised when a required fixture or engine dependency is missing."""


@dataclass
class EngineBundleSummary:
    """A JSON-safe projection of ``MergerModelBundle`` for the API/UI."""

    acquirer: dict[str, Any]
    target: dict[str, Any]
    consideration: dict[str, Any]
    sources_and_uses: dict[str, Any]
    ppa: dict[str, Any]
    accretion: list[dict[str, Any]] = field(default_factory=list)
    synergy_cases: list[dict[str, Any]] = field(default_factory=list)
    sensitivity: dict[str, Any] = field(default_factory=dict)
    standalone_dcf: dict[str, Any] | None = None
    precedents: list[dict[str, Any]] = field(default_factory=list)
    fairness: dict[str, Any] | None = None
    invariants: dict[str, Any] = field(default_factory=dict)
    periods: list[str] = field(default_factory=list)
    model_version: str = MODEL_VERSION


def _f(v: Any) -> float | None:
    """Engine values are floats or honest ``None``; coerce numpy scalars."""
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def build_historical_bundle(precedents_csv: str | None = None) -> Any:
    """Build the flagship Synopsys/ANSYS bundle (offline, committed fixtures)."""
    try:
        from src.primary import build_flagship_bundle
    except Exception as exc:  # pragma: no cover - import-time environment issue
        raise EngineUnavailable(f"financial engine unavailable: {exc}") from exc
    try:
        return build_flagship_bundle(precedents_csv=precedents_csv)
    except FileNotFoundError as exc:
        raise EngineUnavailable(
            f"SEC fixture missing (run scripts/pull_edgar_fixtures.py or use "
            f"PROFORMA_OFFLINE=1 with committed fixtures): {exc}"
        ) from exc


def summarize_bundle(bundle: Any) -> EngineBundleSummary:
    """Project a ``MergerModelBundle`` into a JSON-safe summary."""
    deal = bundle.deal
    combo = bundle.primary_combination()

    def _sv(node: Any, attr: str = "value") -> float | None:
        if node is None:
            return None
        return _f(getattr(node, attr, None))

    consideration = {
        "cash_per_share": _f(deal.consideration.cash_per_share),
        "stock_per_share_value": _f(deal.consideration.stock_per_share_value),
        "total_per_share": _f(deal.consideration.total_per_share),
        "target_shares": _f(deal.consideration.target_shares),
        "aggregate_cash": _f(deal.consideration.aggregate_cash),
        "aggregate_stock_value": _f(deal.consideration.aggregate_stock_value),
        "equity_purchase_price": _f(deal.consideration.equity_purchase_price),
        "implied_premium_pct": _f(deal.consideration.implied_premium_pct),
        "exchange_ratio": _f(deal.consideration.exchange_ratio),
        "new_shares_issued": _f(deal.consideration.new_shares_issued),
    }

    su = deal.sources_and_uses
    ppa = deal.ppa

    accretion = []
    for bridge in combo.eps_bridge:
        accretion.append(
            {
                "year": str(bridge.year.end),
                "acquirer_standalone_eps": _f(bridge.acquirer_standalone_eps),
                "pro_forma_eps": _f(bridge.pro_forma_eps),
                "pro_forma_net_income": _f(bridge.pro_forma_net_income),
                "accretion_dilution_pct": _f(bridge.accretion_dilution_pct),
            }
        )

    synergy_cases = [
        {
            "name": c.synergy_case.name,
            "run_rate_annual": _f(c.synergy_case.run_rate_annual),
            "phase_in": [_f(x) for x in c.synergy_case.phase_in],
            "is_disclosed": bool(c.synergy_case.is_disclosed),
            "accretion_by_year": [_f(x) for x in c.accretion_by_year()],
        }
        for c in bundle.combinations
    ]

    sensitivity: dict[str, Any] = {}
    if bundle.sensitivities is not None:
        s = bundle.sensitivities
        sensitivity = {
            "breakeven_synergies": _f(s.breakeven_synergies),
            "breakeven_year_idx": s.breakeven_year_idx,
            "premium_x_synergies": _grid(s.premium_x_synergies),
            "consideration_mix": _grid(s.consideration_mix),
        }

    standalone_dcf = None
    if bundle.target_dcf is not None:
        d = bundle.target_dcf
        standalone_dcf = {
            "wacc": _f(d.wacc),
            "enterprise_value_gordon": _f(d.enterprise_value_gordon),
            "enterprise_value_exit": _f(d.enterprise_value_exit),
            "equity_value_gordon": _f(d.equity_value_gordon),
            "equity_value_exit": _f(d.equity_value_exit),
            "implied_price_gordon": _f(d.implied_price_gordon),
            "implied_price_exit": _f(d.implied_price_exit),
            "net_debt": _f(d.net_debt),
            "shares_diluted": _f(d.shares_diluted),
            "fcff_by_year": [_f(x) for x in d.fcff_by_year],
            "discount_factors": [_f(x) for x in d.discount_factors],
        }

    precedents = [
        {
            "date": p.date,
            "acquirer": p.acquirer,
            "target": p.target,
            "ev": _f(p.ev),
            "ev_revenue": _f(p.ev_revenue),
            "ev_ebitda": _f(p.ev_ebitda),
            "source": p.source,
        }
        for p in bundle.precedents
    ]

    fairness = None
    if bundle.fairness_differential is not None:
        fd = bundle.fairness_differential
        fairness = {
            "mean_overlap": _f(fd.mean_overlap),
            "reproductions": [
                {
                    "advisor": r.advisor,
                    "method": r.method,
                    "disclosed_low": _f(r.disclosed_low),
                    "disclosed_high": _f(r.disclosed_high),
                    "our_low": _f(r.our_low),
                    "our_high": _f(r.our_high),
                    "overlap_pct": _f(r.overlap_pct),
                    "deviation_note": r.deviation_note,
                }
                for r in fd.reproductions
            ],
        }

    return EngineBundleSummary(
        acquirer={
            "ticker": bundle.acquirer.ticker,
            "name": bundle.acquirer.name,
            "cik": bundle.acquirer.cik,
        },
        target={
            "ticker": bundle.target.ticker,
            "name": bundle.target.name,
            "cik": bundle.target.cik,
        },
        consideration=consideration,
        sources_and_uses={
            "sources": {k: _f(v) for k, v in su.sources.items()},
            "uses": {k: _f(v) for k, v in su.uses.items()},
            "total_sources": _f(su.total_sources),
            "total_uses": _f(su.total_uses),
            "balances": su.balances(),
        },
        ppa={
            "equity_purchase_price": _f(ppa.equity_purchase_price),
            "target_book_equity": _f(ppa.target_book_equity),
            "target_existing_goodwill": _f(ppa.target_existing_goodwill),
            "identifiable_net_assets_at_book": _f(ppa.identifiable_net_assets_at_book),
            "intangible_step_up": _f(ppa.intangible_step_up),
            "ppe_step_up": _f(ppa.ppe_step_up),
            "deferred_tax_liability": _f(ppa.deferred_tax_liability),
            "net_identifiable_assets": _f(ppa.net_identifiable_assets),
            "goodwill": _f(ppa.goodwill),
            "ties": ppa.ties(),
        },
        accretion=accretion,
        synergy_cases=synergy_cases,
        sensitivity=sensitivity,
        standalone_dcf=standalone_dcf,
        precedents=precedents,
        fairness=fairness,
        periods=[str(p.end) for p in bundle.acquirer_statements.periods],
        model_version=MODEL_VERSION,
    )


def _grid(g: Any) -> dict[str, Any]:
    return {
        "year_idx": g.year_idx,
        "row_label": g.row_label,
        "col_label": g.col_label,
        "row_values": [_f(x) for x in g.row_values],
        "col_values": [_f(x) for x in g.col_values],
        "values": [[_f(c) for c in row] for row in g.values],
    }


def run_invariants(bundle: Any) -> dict[str, Any]:
    """Run the engine's financial invariants and return a JSON-safe report."""
    from src.verify.invariants import run_all

    report = run_all(bundle)
    return {
        "passed": bool(report.passed),
        "summary": report.summary(),
        "results": [
            {
                "name": r.name,
                "ok": bool(r.ok),
                "max_abs_residual": _f(r.max_abs),
                "tolerance": _f(r.tol),
            }
            for r in report.results
        ],
    }


def engine_summary_to_dict(summary: EngineBundleSummary) -> dict[str, Any]:
    return asdict(summary)
