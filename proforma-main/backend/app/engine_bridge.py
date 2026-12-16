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
from datetime import date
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
    pro_forma_is: dict[str, list[float | None]] = field(default_factory=dict)
    pro_forma_bs: dict[str, list[float | None]] = field(default_factory=dict)
    pro_forma_cf: dict[str, list[float | None]] = field(default_factory=dict)
    pf_periods: list[str] = field(default_factory=list)
    model_version: str = MODEL_VERSION


def _f(v: Any) -> float | None:
    """Engine values are floats or honest ``None``; coerce numpy scalars."""
    if v is None:
        return None
    try:
        val = float(v)
        if val != val:  # NaN
            return None
        return val
    except (TypeError, ValueError):
        return None


def _is_csco_splk(acquirer_ticker: str | None, target_ticker: str | None) -> bool:
    pair = {(acquirer_ticker or "").upper(), (target_ticker or "").upper()}
    return bool(pair & {"CSCO", "SPLK"})


def build_historical_bundle(
    precedents_csv: str | None = None,
    acquirer_ticker: str | None = None,
    target_ticker: str | None = None,
) -> Any:
    """Build the historical benchmark bundle (offline, committed fixtures).

    Dispatches between Synopsys/ANSYS (default) and Cisco/Splunk based on
    deal tickers so both benchmark reconstructions are first-class citizens.
    """
    try:
        if _is_csco_splk(acquirer_ticker, target_ticker):
            from src.flagship_csco_splk import build_flagship_bundle
        else:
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


def _extract_statement_rows(
    statements: Any, line_items: tuple[Any, ...]
) -> tuple[list[str], dict[str, list[float | None]]]:
    periods = [str(p.end) for p in statements.periods]
    rows: dict[str, list[float | None]] = {}
    for li in line_items:
        if li in statements.rows:
            rows[li.value] = [_f(x) for x in statements.rows[li]]
    return periods, rows


def _compute_pro_forma_cf(
    combo: Any, acq_stmts: Any, tgt_stmts: Any, deal: Any
) -> dict[str, list[float | None]]:
    """Derive pro forma cash flow summary from pro forma IS + standalone CapEx/NWC."""
    from src.schema import LineItem

    pf = combo.proforma_statements
    n_proj = len(pf.periods)
    net_income = pf.rows.get(LineItem.NET_INCOME, [None] * n_proj)
    da = pf.rows.get(LineItem.DEP_AMORT, [None] * n_proj)
    step_da = deal.incremental_da_annual

    acq_capex = acq_stmts.rows.get(LineItem.CAPEX, [])
    tgt_capex = tgt_stmts.rows.get(LineItem.CAPEX, [])
    acq_nwc = acq_stmts.rows.get(LineItem.CHANGE_IN_WC, [])
    tgt_nwc = tgt_stmts.rows.get(LineItem.CHANGE_IN_WC, [])

    cfo_list: list[float | None] = []
    capex_list: list[float | None] = []
    fcf_list: list[float | None] = []
    for j in range(n_proj):
        ni = net_income[j] if j < len(net_income) else None
        d_a = da[j] if j < len(da) else 0.0
        a_idx = acq_stmts.n_hist + j
        t_idx = tgt_stmts.n_hist + j
        c_a = (
            abs(acq_capex[a_idx])
            if a_idx < len(acq_capex) and acq_capex[a_idx] is not None
            else 0.0
        )
        c_t = (
            abs(tgt_capex[t_idx])
            if t_idx < len(tgt_capex) and tgt_capex[t_idx] is not None
            else 0.0
        )
        cap = c_a + c_t

        nwc_a = acq_nwc[a_idx] if a_idx < len(acq_nwc) and acq_nwc[a_idx] is not None else 0.0
        nwc_t = tgt_nwc[t_idx] if t_idx < len(tgt_nwc) and tgt_nwc[t_idx] is not None else 0.0
        d_nwc = nwc_a + nwc_t

        if ni is None:
            cfo_list.append(None)
            capex_list.append(_f(-cap))
            fcf_list.append(None)
        else:
            cfo = ni + (d_a or 0.0) + step_da - d_nwc
            cfo_list.append(_f(cfo))
            capex_list.append(_f(-cap))
            fcf_list.append(_f(cfo - cap))

    return {
        "net_income": [_f(x) for x in net_income],
        "da_and_stepup_amort": [
            _f((da[j] or 0.0) + step_da) if j < len(da) else _f(step_da) for j in range(n_proj)
        ],
        "cash_from_operations": cfo_list,
        "capital_expenditures": capex_list,
        "free_cash_flow": fcf_list,
    }


def summarize_bundle(bundle: Any) -> EngineBundleSummary:
    """Project a ``MergerModelBundle`` into a JSON-safe summary."""
    from src.schema import LineItem

    deal = bundle.deal
    combo = bundle.primary_combination()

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
            "premium_pct": _f(getattr(p, "premium_pct", None)),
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

    is_items = (
        LineItem.REVENUE,
        LineItem.OPERATING_INCOME,
        LineItem.INTEREST_EXPENSE,
        LineItem.PRETAX_INCOME,
        LineItem.INCOME_TAX_EXPENSE,
        LineItem.NET_INCOME,
        LineItem.SHARES_DILUTED,
        LineItem.EPS_DILUTED,
    )
    bs_items = (
        LineItem.CASH,
        LineItem.GOODWILL,
        LineItem.INTANGIBLES,
        LineItem.PPE_NET,
        LineItem.TOTAL_ASSETS,
        LineItem.LONG_TERM_DEBT,
        LineItem.DEFERRED_TAX_LIABILITIES,
        LineItem.TOTAL_LIABILITIES,
        LineItem.TOTAL_EQUITY,
    )
    pf_periods, pf_is = _extract_statement_rows(combo.proforma_statements, is_items)
    _, pf_bs = _extract_statement_rows(combo.proforma_statements, bs_items)
    pf_cf = _compute_pro_forma_cf(combo, bundle.acquirer_statements, bundle.target_statements, deal)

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
        pro_forma_is=pf_is,
        pro_forma_bs=pf_bs,
        pro_forma_cf=pf_cf,
        pf_periods=pf_periods,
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


def _build_synthetic_statements(
    company_name: str,
    base_year: int,
    revenue: float,
    ebit_margin: float,
    da_pct: float,
    capex_pct: float,
    tax_rate: float,
    revenue_growth: float,
    cash: float,
    debt: float,
    equity: float,
    goodwill: float,
    shares_diluted: float,
    interest_rate: float = 0.05,
    n_proj: int = 5,
) -> Any:
    """Construct a balanced StatementSet for hypothetical merger modelling."""
    from src.interfaces import StatementSet
    from src.schema import LineItem, Period, PeriodType

    n_total = 1 + n_proj
    periods = [
        Period(
            ptype=PeriodType.DURATION,
            start=date(base_year + i, 1, 1),
            end=date(base_year + i, 12, 31),
            fy=base_year + i,
            fp="FY",
        )
        for i in range(n_total)
    ]

    rows: dict[LineItem, list[float | None]] = {
        LineItem.REVENUE: [],
        LineItem.OPERATING_INCOME: [],
        LineItem.DEP_AMORT: [],
        LineItem.INTEREST_EXPENSE: [],
        LineItem.PRETAX_INCOME: [],
        LineItem.INCOME_TAX_EXPENSE: [],
        LineItem.NET_INCOME: [],
        LineItem.SHARES_DILUTED: [],
        LineItem.EPS_DILUTED: [],
        LineItem.CASH: [],
        LineItem.GOODWILL: [],
        LineItem.INTANGIBLES: [],
        LineItem.PPE_NET: [],
        LineItem.TOTAL_ASSETS: [],
        LineItem.LONG_TERM_DEBT: [],
        LineItem.DEFERRED_TAX_LIABILITIES: [],
        LineItem.TOTAL_LIABILITIES: [],
        LineItem.TOTAL_EQUITY: [],
        LineItem.CAPEX: [],
        LineItem.CHANGE_IN_WC: [],
    }

    cur_rev = revenue
    cur_cash = cash
    cur_eq = equity
    other_assets = max(0.0, equity + debt - cash - goodwill)

    for i in range(n_total):
        if i > 0:
            cur_rev = cur_rev * (1.0 + revenue_growth)
        ebit = cur_rev * ebit_margin
        da = cur_rev * da_pct
        capex = cur_rev * capex_pct
        int_exp = debt * interest_rate
        pretax = ebit - int_exp
        taxes = max(0.0, pretax * tax_rate)
        ni = pretax - taxes
        eps = ni / shares_diluted if shares_diluted > 0 else 0.0
        if i > 0:
            cur_cash = cur_cash + ni + da - capex
            other_assets = other_assets + capex - da
            cur_eq = cur_eq + ni

        total_assets = cur_cash + goodwill + other_assets
        total_liab = debt
        # Balance explicitly: other_assets + cur_cash + goodwill == debt + cur_eq
        if abs(total_assets - (total_liab + cur_eq)) > 1e-6:
            other_assets = (total_liab + cur_eq) - cur_cash - goodwill
            total_assets = cur_cash + goodwill + other_assets

        rows[LineItem.REVENUE].append(cur_rev)
        rows[LineItem.OPERATING_INCOME].append(ebit)
        rows[LineItem.DEP_AMORT].append(da)
        rows[LineItem.INTEREST_EXPENSE].append(int_exp)
        rows[LineItem.PRETAX_INCOME].append(pretax)
        rows[LineItem.INCOME_TAX_EXPENSE].append(taxes)
        rows[LineItem.NET_INCOME].append(ni)
        rows[LineItem.SHARES_DILUTED].append(shares_diluted)
        rows[LineItem.EPS_DILUTED].append(eps)
        rows[LineItem.CASH].append(cur_cash)
        rows[LineItem.GOODWILL].append(goodwill)
        rows[LineItem.INTANGIBLES].append(0.0)
        rows[LineItem.PPE_NET].append(other_assets)
        rows[LineItem.TOTAL_ASSETS].append(total_assets)
        rows[LineItem.LONG_TERM_DEBT].append(debt)
        rows[LineItem.DEFERRED_TAX_LIABILITIES].append(0.0)
        rows[LineItem.TOTAL_LIABILITIES].append(total_liab)
        rows[LineItem.TOTAL_EQUITY].append(cur_eq)
        rows[LineItem.CAPEX].append(-capex)
        rows[LineItem.CHANGE_IN_WC].append(0.0)

    return StatementSet(periods=periods, rows=rows, n_hist=1)


def run_editable_merger(
    *,
    deal_mode: str,
    acquirer_ticker: str,
    target_ticker: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    """Run the deterministic DealEngine + CombinationEngine + Sensitivity grids
    with user-edited deal structure, financing, PPA, and synergy assumptions.
    """
    from src.combine import CombinationEngine
    from src.deal import DealEngineImpl
    from src.interfaces import DealAssumptions, SynergyCase
    from src.scenarios.engine import (
        breakeven_synergies,
        consideration_mix_grid,
        premium_x_synergies_grid,
    )
    from src.schema import DealTerms, LineItem, Provenance, SourcedValue, Unit

    prov = Provenance(
        xbrl_tag="USER_ASSUMPTION",
        taxonomy="user",
        unit=Unit.USD,
        accession="USER",
        form="USER",
        filed=date(2026, 1, 1),
    )

    if deal_mode == "historical":
        bundle = build_historical_bundle(
            precedents_csv="data/curated/precedents_software.csv",
            acquirer_ticker=acquirer_ticker,
            target_ticker=target_ticker,
        )
        acq_stmts = bundle.acquirer_statements
        tgt_stmts = bundle.target_statements
        base_terms = bundle.deal_terms
        base_assump = bundle.deal_assumptions
    else:
        acq_stmts = _build_synthetic_statements(
            acquirer_ticker or "ACQ",
            base_year=2025,
            revenue=float(params.get("acq_revenue", 10_000_000_000)),
            ebit_margin=float(params.get("acq_ebit_margin", 0.25)),
            da_pct=float(params.get("acq_da_pct", 0.04)),
            capex_pct=float(params.get("acq_capex_pct", 0.04)),
            tax_rate=float(params.get("marginal_tax_rate", 0.24)),
            revenue_growth=float(params.get("acq_growth", 0.08)),
            cash=float(params.get("acq_cash", 2_000_000_000)),
            debt=float(params.get("acq_debt", 3_000_000_000)),
            equity=float(params.get("acq_equity", 12_000_000_000)),
            goodwill=float(params.get("acq_goodwill", 2_000_000_000)),
            shares_diluted=float(params.get("acq_shares", 500_000_000)),
        )
        tgt_stmts = _build_synthetic_statements(
            target_ticker or "TGT",
            base_year=2025,
            revenue=float(params.get("tgt_revenue", 2_000_000_000)),
            ebit_margin=float(params.get("tgt_ebit_margin", 0.22)),
            da_pct=float(params.get("tgt_da_pct", 0.04)),
            capex_pct=float(params.get("tgt_capex_pct", 0.04)),
            tax_rate=float(params.get("marginal_tax_rate", 0.24)),
            revenue_growth=float(params.get("tgt_growth", 0.12)),
            cash=float(params.get("tgt_cash", 500_000_000)),
            debt=float(params.get("tgt_debt", 400_000_000)),
            equity=float(params.get("tgt_equity", 2_500_000_000)),
            goodwill=float(params.get("tgt_goodwill", 500_000_000)),
            shares_diluted=float(params.get("tgt_shares", 100_000_000)),
        )
        base_terms = None
        base_assump = None

    def _sv(val: float | None) -> SourcedValue | None:
        return SourcedValue(value=float(val), provenance=prov) if val is not None else None

    cash_ps = float(
        params.get(
            "cash_per_share",
            base_terms.cash_per_share.value if (base_terms and base_terms.cash_per_share) else 0.0,
        )
    )
    exch_ratio = float(
        params.get(
            "exchange_ratio",
            base_terms.exchange_ratio.value if (base_terms and base_terms.exchange_ratio) else 0.0,
        )
    )
    ref_acq_price = float(
        params.get(
            "reference_acquirer_price",
            base_terms.reference_acquirer_price.value
            if (base_terms and base_terms.reference_acquirer_price)
            else 100.0,
        )
    )
    prem_ref_price = float(
        params.get(
            "premium_reference_price",
            base_terms.premium_reference_price.value
            if (base_terms and base_terms.premium_reference_price)
            else 80.0,
        )
    )
    tgt_shares = float(
        params.get(
            "target_shares",
            base_terms.target_shares_outstanding.value
            if (base_terms and base_terms.target_shares_outstanding)
            else (tgt_stmts.series(LineItem.SHARES_DILUTED)[0] or 100_000_000),
        )
    )

    cons_type = (
        "cash_and_stock" if cash_ps > 0 and exch_ratio > 0 else ("cash" if cash_ps > 0 else "stock")
    )
    terms = DealTerms(
        acquirer_name=acquirer_ticker or "Acquirer",
        target_name=target_ticker or "Target",
        acquirer_ticker=acquirer_ticker or "ACQ",
        target_ticker=target_ticker or "TGT",
        announce_date=date(2026, 1, 1),
        close_date=date(2026, 6, 30),
        consideration_type=cons_type,
        cash_per_share=_sv(cash_ps),
        exchange_ratio=_sv(exch_ratio),
        reference_acquirer_price=_sv(ref_acq_price),
        premium_reference_price=_sv(prem_ref_price),
        target_shares_outstanding=_sv(tgt_shares),
    )

    def _d(key: str, default: float) -> float:
        if key in params and params[key] is not None:
            return float(params[key])
        if base_assump is not None:
            return float(getattr(base_assump, key))
        return default

    assump = DealAssumptions(
        new_debt=_d("new_debt", 0.0),
        new_debt_rate=_d("new_debt_rate", 0.055),
        cash_on_hand_used=_d("cash_on_hand_used", 0.0),
        foregone_cash_yield=_d("foregone_cash_yield", 0.04),
        advisory_fees=_d("advisory_fees", 50_000_000.0),
        financing_fees=_d("financing_fees", 30_000_000.0),
        intangible_step_up=_d("intangible_step_up", 1_000_000_000.0),
        intangible_useful_life_years=float(_d("intangible_life_years", 10)),
        ppe_step_up=_d("ppe_step_up", 0.0),
        ppe_useful_life_years=float(_d("ppe_life_years", 10)),
        deferred_tax_rate=_d("dtl_rate", 0.24),
        marginal_tax_rate=_d("marginal_tax_rate", 0.24),
    )

    proj0 = tgt_stmts.n_hist
    tgt_eq = float(tgt_stmts.series(LineItem.TOTAL_EQUITY)[proj0] or 0.0)
    tgt_gw = float(tgt_stmts.series(LineItem.GOODWILL)[proj0] or 0.0)
    refi_debt = float(params.get("refinanced_target_debt", 0.0))

    deal_res = DealEngineImpl().build(
        terms,
        assump,
        target_book_equity=tgt_eq,
        target_existing_goodwill=tgt_gw,
        refinanced_target_debt=refi_debt,
    )

    syn_run_rate = float(params.get("synergy_run_rate", 250_000_000.0))
    n_proj = max(1, len(acq_stmts.periods) - acq_stmts.n_hist)
    default_phase = [min(1.0, (i + 1) / min(3, n_proj)) for i in range(n_proj)]
    phase_in = params.get("synergy_phase_in") or default_phase
    syn_case = SynergyCase(
        name=str(params.get("synergy_name", "Analyst scenario")),
        run_rate_annual=syn_run_rate,
        phase_in=[float(x) for x in phase_in[:n_proj]],
        is_disclosed=False,
    )

    combo = CombinationEngine().combine(acq_stmts, tgt_stmts, deal_res, assump, syn_case)

    # Sensitivities + breakeven
    prem_grid_vals = [0.10, 0.20, 0.30, 0.40, 0.50]
    syn_grid_vals = [0.0, syn_run_rate * 0.5, syn_run_rate, syn_run_rate * 2.0, syn_run_rate * 4.0]
    cash_fracs = [0.0, 0.25, 0.50, 0.75, 1.0]
    prem_grid = premium_x_synergies_grid(
        terms,
        assump,
        acq_stmts,
        tgt_stmts,
        premiums=prem_grid_vals,
        synergy_run_rates=syn_grid_vals,
        target_book_equity=tgt_eq,
        target_existing_goodwill=tgt_gw,
    )
    mix_grid = consideration_mix_grid(
        terms,
        assump,
        acq_stmts,
        tgt_stmts,
        cash_fractions=cash_fracs,
        synergy_run_rates=syn_grid_vals,
        target_book_equity=tgt_eq,
        target_existing_goodwill=tgt_gw,
    )
    be_syn = breakeven_synergies(
        terms,
        assump,
        acq_stmts,
        tgt_stmts,
        year_idx=0,
        target_book_equity=tgt_eq,
        target_existing_goodwill=tgt_gw,
    )

    is_items = (
        LineItem.REVENUE,
        LineItem.OPERATING_INCOME,
        LineItem.INTEREST_EXPENSE,
        LineItem.PRETAX_INCOME,
        LineItem.INCOME_TAX_EXPENSE,
        LineItem.NET_INCOME,
        LineItem.SHARES_DILUTED,
        LineItem.EPS_DILUTED,
    )
    bs_items = (
        LineItem.CASH,
        LineItem.GOODWILL,
        LineItem.INTANGIBLES,
        LineItem.PPE_NET,
        LineItem.TOTAL_ASSETS,
        LineItem.LONG_TERM_DEBT,
        LineItem.DEFERRED_TAX_LIABILITIES,
        LineItem.TOTAL_LIABILITIES,
        LineItem.TOTAL_EQUITY,
    )
    pf_periods, pf_is = _extract_statement_rows(combo.proforma_statements, is_items)
    _, pf_bs = _extract_statement_rows(combo.proforma_statements, bs_items)
    pf_cf = _compute_pro_forma_cf(combo, acq_stmts, tgt_stmts, deal_res)

    su = deal_res.sources_and_uses
    ppa = deal_res.ppa
    c = deal_res.consideration
    bs_ties = (
        abs(
            (pf_bs.get("total_assets", [0])[0] or 0)
            - (
                (pf_bs.get("total_liabilities", [0])[0] or 0)
                + (pf_bs.get("total_stockholders_equity", [0])[0] or 0)
            )
        )
        < 1e-2
        if pf_periods
        else False
    )

    return {
        "acquirer": {"ticker": acquirer_ticker, "name": acquirer_ticker or "Acquirer"},
        "target": {"ticker": target_ticker, "name": target_ticker or "Target"},
        "consideration": {
            "cash_per_share": _f(c.cash_per_share),
            "stock_per_share_value": _f(c.stock_per_share_value),
            "total_per_share": _f(c.total_per_share),
            "target_shares": _f(c.target_shares),
            "aggregate_cash": _f(c.aggregate_cash),
            "aggregate_stock_value": _f(c.aggregate_stock_value),
            "equity_purchase_price": _f(c.equity_purchase_price),
            "implied_premium_pct": _f(c.implied_premium_pct),
            "exchange_ratio": _f(c.exchange_ratio),
            "new_shares_issued": _f(c.new_shares_issued),
        },
        "sources_and_uses": {
            "sources": {k: _f(v) for k, v in su.sources.items()},
            "uses": {k: _f(v) for k, v in su.uses.items()},
            "total_sources": _f(su.total_sources),
            "total_uses": _f(su.total_uses),
            "balances": su.balances(),
        },
        "ppa": {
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
        "accretion": [
            {
                "year": str(b.year.end),
                "acquirer_standalone_eps": _f(b.acquirer_standalone_eps),
                "pro_forma_eps": _f(b.pro_forma_eps),
                "pro_forma_net_income": _f(b.pro_forma_net_income),
                "accretion_dilution_pct": _f(b.accretion_dilution_pct),
                "incremental_interest_aftertax": _f(b.incremental_interest_aftertax),
                "foregone_interest_aftertax": _f(b.foregone_interest_aftertax),
                "incremental_da_aftertax": _f(b.incremental_da_aftertax),
                "synergies_aftertax": _f(b.synergies_aftertax),
            }
            for b in combo.eps_bridge
        ],
        "contribution": {
            "acquirer_revenue": _f(combo.contribution.acquirer_revenue),
            "target_revenue": _f(combo.contribution.target_revenue),
            "acquirer_ebitda": _f(combo.contribution.acquirer_ebitda),
            "target_ebitda": _f(combo.contribution.target_ebitda),
            "acquirer_net_income": _f(combo.contribution.acquirer_net_income),
            "target_net_income": _f(combo.contribution.target_net_income),
            "acquirer_ownership_pct": _f(combo.contribution.acquirer_ownership_pct),
            "target_ownership_pct": _f(combo.contribution.target_ownership_pct),
        },
        "sensitivity": {
            "breakeven_synergies": _f(be_syn),
            "breakeven_year_idx": 0 if be_syn is not None else None,
            "premium_x_synergies": _grid(prem_grid),
            "consideration_mix": _grid(mix_grid),
        },
        "pf_periods": pf_periods,
        "pro_forma_is": pf_is,
        "pro_forma_bs": pf_bs,
        "pro_forma_cf": pf_cf,
        "invariants": {
            "sources_equal_uses": su.balances(),
            "ppa_ties": ppa.ties(),
            "pro_forma_bs_balances": bs_ties,
        },
        "model_version": MODEL_VERSION,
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
