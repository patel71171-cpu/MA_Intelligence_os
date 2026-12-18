"""Valuation workspace: DCF, comparable companies, precedents, reverse DCF, football field.

All figures come from the deterministic engine in ``src/``. Assumptions are
user-editable; nothing is hard-coded into a chart.
"""

from __future__ import annotations

from statistics import mean, median
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.deals import _get_deal
from backend.app.database import get_db
from backend.app.models import Deal, ModelRun, User
from backend.app.schemas import ModelRunOut, ValuationRequest
from backend.app.security import get_current_user

router = APIRouter(prefix="/valuation", tags=["valuation"])


class PeerInput(BaseModel):
    ticker: str = Field(min_length=1, max_length=16)
    name: str = ""
    share_price: float = Field(gt=0)
    shares_diluted: float = Field(gt=0)
    total_debt: float = Field(default=0.0, ge=0)
    cash: float = Field(default=0.0, ge=0)
    revenue_ltm: float = Field(gt=0)
    ebitda_ltm: float | None = None
    net_income_ltm: float | None = None


class CompsRequest(BaseModel):
    target_revenue_ltm: float = Field(gt=0)
    target_ebitda_ltm: float | None = None
    target_net_income_ltm: float | None = None
    target_net_debt: float = 0.0
    target_shares_diluted: float = Field(gt=0)
    peers: list[PeerInput] = Field(min_length=1)


class ReverseDCFRequest(BaseModel):
    target_share_price: float = Field(gt=0)
    base_revenue: float = Field(gt=0)
    ebit_margin: float = Field(gt=0, lt=1)
    tax_rate: float = Field(default=0.24, ge=0, le=0.6)
    da_pct_revenue: float = Field(default=0.04, ge=0, le=0.5)
    capex_pct_revenue: float = Field(default=0.04, ge=0, le=0.5)
    nwc_pct_revenue: float = Field(default=0.01, ge=-0.2, le=0.5)
    wacc: float = Field(gt=0.01, lt=0.5)
    terminal_growth: float = Field(default=0.025, ge=-0.02, le=0.1)
    n_years: int = Field(default=5, ge=3, le=10)
    net_debt: float = 0.0
    shares_diluted: float = Field(gt=0)
    mid_year_convention: bool = True
    annual_synergies_pretax: float = Field(default=0.0, ge=0)
    integration_cost_pv: float = Field(default=0.0, ge=0)


@router.post("/dcf")
def run_dcf(
    payload: ValuationRequest,
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run the engine's FCFF DCF with user-supplied WACC/terminal assumptions."""
    from src.interfaces import TerminalAssumptions, WACCInputs
    from src.valuation import DCFValuationEngine

    deal = _get_deal(db, user, deal_id)

    missing = [
        name
        for name, val in [
            ("risk_free_rate", payload.risk_free_rate),
            ("beta", payload.beta),
            ("equity_risk_premium", payload.equity_risk_premium),
            ("pretax_cost_of_debt", payload.pretax_cost_of_debt),
            ("tax_rate", payload.tax_rate),
            ("market_cap", payload.market_cap),
            ("total_debt", payload.total_debt),
        ]
        if val is None
    ]
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Missing required DCF inputs: {', '.join(missing)}",
        )

    statements = _target_statements(deal)

    try:
        engine = DCFValuationEngine()
        wacc_in = WACCInputs(
            risk_free_rate=float(payload.risk_free_rate),
            beta=float(payload.beta),
            equity_risk_premium=float(payload.equity_risk_premium),
            pretax_cost_of_debt=float(payload.pretax_cost_of_debt),
            tax_rate=float(payload.tax_rate),
            market_cap=float(payload.market_cap),
            total_debt=float(payload.total_debt),
        )
        engine.wacc(wacc_in)
        result = engine.dcf(
            statements,
            wacc_in,
            TerminalAssumptions(
                method="both",
                terminal_growth=float(payload.terminal_growth or 0.0),
                exit_ev_ebitda=float(payload.exit_ev_ebitda or 0.0),
                mid_year_convention=payload.mid_year_convention,
            ),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    outputs = {
        "wacc": result.wacc,
        "pv_explicit_fcff": result.pv_explicit_fcff,
        "terminal_value_gordon": result.terminal_value_gordon,
        "terminal_value_exit": result.terminal_value_exit,
        "enterprise_value_gordon": result.enterprise_value_gordon,
        "enterprise_value_exit": result.enterprise_value_exit,
        "equity_value_gordon": result.equity_value_gordon,
        "equity_value_exit": result.equity_value_exit,
        "implied_price_gordon": result.implied_price_gordon,
        "implied_price_exit": result.implied_price_exit,
        "net_debt": result.net_debt,
        "shares_diluted": result.shares_diluted,
        "fcff_by_year": result.fcff_by_year,
        "discount_factors": result.discount_factors,
    }
    run = _persist(db, deal_id, "valuation", payload.model_dump(), outputs)
    return {
        "method": "dcf",
        "outputs": outputs,
        "model_run": ModelRunOut.model_validate(run).model_dump(mode="json"),
    }


@router.post("/comps")
def run_comps(
    payload: CompsRequest,
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Comparable company trading-multiples valuation."""
    _get_deal(db, user, deal_id)

    peer_rows: list[dict[str, Any]] = []
    ev_revs: list[float] = []
    ev_ebitdas: list[float] = []
    pes: list[float] = []

    for p in payload.peers:
        eq_val = p.share_price * p.shares_diluted
        ev = eq_val + p.total_debt - p.cash
        ev_rev = ev / p.revenue_ltm if p.revenue_ltm > 0 else None
        ev_ebitda = ev / p.ebitda_ltm if (p.ebitda_ltm and p.ebitda_ltm > 0) else None
        pe = eq_val / p.net_income_ltm if (p.net_income_ltm and p.net_income_ltm > 0) else None
        if ev_rev is not None:
            ev_revs.append(ev_rev)
        if ev_ebitda is not None:
            ev_ebitdas.append(ev_ebitda)
        if pe is not None:
            pes.append(pe)
        peer_rows.append(
            {
                "ticker": p.ticker.upper(),
                "name": p.name or p.ticker.upper(),
                "equity_value": eq_val,
                "enterprise_value": ev,
                "ev_revenue_ltm": ev_rev,
                "ev_ebitda_ltm": ev_ebitda,
                "pe_ltm": pe,
            }
        )

    def _stats(vals: list[float]) -> dict[str, float] | None:
        if not vals:
            return None
        return {
            "min": min(vals),
            "median": median(vals),
            "mean": mean(vals),
            "max": max(vals),
        }

    stats: dict[str, Any] = {}
    if s := _stats(ev_revs):
        stats["ev_revenue_ltm"] = s
    if s := _stats(ev_ebitdas):
        stats["ev_ebitda_ltm"] = s
    if s := _stats(pes):
        stats["pe_ltm"] = s

    implied: dict[str, Any] = {}
    if "ev_revenue_ltm" in stats:
        st = stats["ev_revenue_ltm"]
        implied["ev_revenue_low"] = (
            st["min"] * payload.target_revenue_ltm - payload.target_net_debt
        ) / payload.target_shares_diluted
        implied["ev_revenue_median"] = (
            st["median"] * payload.target_revenue_ltm - payload.target_net_debt
        ) / payload.target_shares_diluted
        implied["ev_revenue_high"] = (
            st["max"] * payload.target_revenue_ltm - payload.target_net_debt
        ) / payload.target_shares_diluted
    if "ev_ebitda_ltm" in stats and payload.target_ebitda_ltm and payload.target_ebitda_ltm > 0:
        st = stats["ev_ebitda_ltm"]
        implied["ev_ebitda_low"] = (
            st["min"] * payload.target_ebitda_ltm - payload.target_net_debt
        ) / payload.target_shares_diluted
        implied["ev_ebitda_median"] = (
            st["median"] * payload.target_ebitda_ltm - payload.target_net_debt
        ) / payload.target_shares_diluted
        implied["ev_ebitda_high"] = (
            st["max"] * payload.target_ebitda_ltm - payload.target_net_debt
        ) / payload.target_shares_diluted
    if "pe_ltm" in stats and payload.target_net_income_ltm and payload.target_net_income_ltm > 0:
        st = stats["pe_ltm"]
        implied["pe_low"] = (
            st["min"] * payload.target_net_income_ltm
        ) / payload.target_shares_diluted
        implied["pe_median"] = (
            st["median"] * payload.target_net_income_ltm
        ) / payload.target_shares_diluted
        implied["pe_high"] = (
            st["max"] * payload.target_net_income_ltm
        ) / payload.target_shares_diluted

    outputs = {"peers": peer_rows, "stats": stats, "implied_prices": implied}
    run = _persist(db, deal_id, "comps", payload.model_dump(), outputs)
    return {
        "method": "comps",
        "outputs": outputs,
        "model_run": ModelRunOut.model_validate(run).model_dump(mode="json"),
    }


@router.post("/reverse-dcf")
def run_reverse_dcf(
    payload: ReverseDCFRequest,
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Solve deterministically for implied revenue growth given a target share price,
    plus compute synergy-adjusted enterprise & equity value.
    """
    from src.interfaces import TerminalAssumptions
    from src.valuation.engine import dcf_from_ufcf

    _get_deal(db, user, deal_id)

    if payload.terminal_growth >= payload.wacc:
        raise HTTPException(
            status_code=422,
            detail="terminal_growth must be strictly less than wacc",
        )

    term = TerminalAssumptions(
        method="gordon",
        terminal_growth=payload.terminal_growth,
        mid_year_convention=payload.mid_year_convention,
    )

    def _price_for_growth(g: float) -> tuple[float, list[float], float]:
        rev = payload.base_revenue
        ufcf: list[float] = []
        for _ in range(payload.n_years):
            prev_rev = rev
            rev = rev * (1.0 + g)
            ebit = rev * payload.ebit_margin
            da = rev * payload.da_pct_revenue
            capex = rev * payload.capex_pct_revenue
            d_nwc = (rev - prev_rev) * payload.nwc_pct_revenue
            fcff = ebit * (1.0 - payload.tax_rate) + da - capex - d_nwc
            ufcf.append(fcff)
        res = dcf_from_ufcf(
            ufcf,
            discount_rate=payload.wacc,
            terminal=term,
            net_debt=payload.net_debt,
            shares=payload.shares_diluted,
        )
        return (
            float(res.implied_price_gordon or 0.0),
            ufcf,
            float(res.enterprise_value_gordon or 0.0),
        )

    # Bisection over implied annual revenue growth in [-0.20, 0.80]
    lo, hi = -0.20, 0.80
    p_lo, _, _ = _price_for_growth(lo)
    p_hi, _, _ = _price_for_growth(hi)
    bracketed = p_lo <= payload.target_share_price <= p_hi
    implied_growth: float | None = None
    if bracketed:
        for _ in range(80):
            mid = 0.5 * (lo + hi)
            p_mid, _, _ = _price_for_growth(mid)
            if p_mid < payload.target_share_price:
                lo = mid
            else:
                hi = mid
        implied_growth = 0.5 * (lo + hi)

    eval_g = implied_growth if implied_growth is not None else 0.08
    standalone_price, ufcf_at_g, standalone_ev = _price_for_growth(eval_g)

    # Synergy-adjusted value (PV of perpetual after-tax synergies - integration costs)
    after_tax_syn = payload.annual_synergies_pretax * (1.0 - payload.tax_rate)
    pv_synergies = (
        after_tax_syn / (payload.wacc - payload.terminal_growth) - payload.integration_cost_pv
    )
    synergy_adj_ev = standalone_ev + pv_synergies
    synergy_adj_eq = synergy_adj_ev - payload.net_debt
    synergy_adj_price = synergy_adj_eq / payload.shares_diluted

    outputs = {
        "target_share_price": payload.target_share_price,
        "bracketed": bracketed,
        "implied_revenue_growth": implied_growth,
        "standalone_ev_at_implied": standalone_ev,
        "standalone_price_at_implied": standalone_price,
        "ufcf_schedule": ufcf_at_g,
        "pv_net_synergies": pv_synergies,
        "synergy_adjusted_ev": synergy_adj_ev,
        "synergy_adjusted_equity_value": synergy_adj_eq,
        "synergy_adjusted_price": synergy_adj_price,
    }
    run = _persist(db, deal_id, "reverse_dcf", payload.model_dump(), outputs)
    return {
        "method": "reverse_dcf",
        "outputs": outputs,
        "model_run": ModelRunOut.model_validate(run).model_dump(mode="json"),
    }


@router.post("/football-field")
def football_field(
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Assemble valuation ranges across methods for the football-field chart.

    Historical benchmark deals use the committed engine bundle; hypothetical
    deals assemble ranges from their persisted DCF, Comps, and Reverse-DCF
    model runs. Absent methods are reported explicitly as unavailable.
    """
    from backend.app.engine_bridge import (
        EngineUnavailable,
        build_historical_bundle,
        summarize_bundle,
    )

    deal = _get_deal(db, user, deal_id)
    ranges: list[dict[str, Any]] = []
    unavailable: list[str] = []
    offered: float | None = None

    if deal.mode == "historical":
        try:
            bundle = build_historical_bundle(
                precedents_csv="data/curated/precedents_software.csv",
                acquirer_ticker=deal.acquirer_ticker,
                target_ticker=deal.target_ticker,
            )
        except EngineUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        summary = summarize_bundle(bundle)
        if summary.standalone_dcf:
            d = summary.standalone_dcf
            vals = [v for v in (d["implied_price_gordon"], d["implied_price_exit"]) if v]
            if vals:
                ranges.append(
                    {
                        "method": "DCF (standalone, ours)",
                        "low": min(vals),
                        "high": max(vals),
                        "basis": "engine: src/valuation",
                        "is_assumption": True,
                    }
                )
        if summary.fairness:
            for r in summary.fairness["reproductions"]:
                if r["our_low"] is not None and r["our_high"] is not None:
                    ranges.append(
                        {
                            "method": f"{r['method']} (reproduced — {r['advisor']})",
                            "low": r["our_low"],
                            "high": r["our_high"],
                            "basis": "engine: src/fairness",
                            "is_assumption": True,
                            "disclosed_low": r["disclosed_low"],
                            "disclosed_high": r["disclosed_high"],
                            "overlap_pct": r["overlap_pct"],
                        }
                    )
        offered = summary.consideration["total_per_share"]
    else:
        runs = list(
            db.scalars(
                select(ModelRun)
                .where(ModelRun.deal_id == deal_id)
                .order_by(ModelRun.created_at.desc())
            ).all()
        )
        latest_by_kind: dict[str, ModelRun] = {}
        for r in runs:
            if r.model_kind not in latest_by_kind:
                latest_by_kind[r.model_kind] = r

        if "valuation" in latest_by_kind:
            o = latest_by_kind["valuation"].outputs
            vals = [
                v
                for v in (o.get("implied_price_gordon"), o.get("implied_price_exit"))
                if isinstance(v, (int, float))
            ]
            if vals:
                ranges.append(
                    {
                        "method": "DCF (analyst WACC)",
                        "low": min(vals),
                        "high": max(vals),
                        "basis": "model_run: valuation",
                        "is_assumption": True,
                    }
                )
        else:
            unavailable.append("DCF (run DCF first)")

        if "comps" in latest_by_kind:
            imp = latest_by_kind["comps"].outputs.get("implied_prices", {})
            for key, label in (
                ("ev_ebitda", "Trading comps (EV/EBITDA)"),
                ("ev_revenue", "Trading comps (EV/Revenue)"),
                ("pe", "Trading comps (P/E)"),
            ):
                lo, hi = imp.get(f"{key}_low"), imp.get(f"{key}_high")
                if isinstance(lo, (int, float)) and isinstance(hi, (int, float)):
                    ranges.append(
                        {
                            "method": label,
                            "low": min(lo, hi),
                            "high": max(lo, hi),
                            "basis": "model_run: comps",
                            "is_assumption": True,
                        }
                    )
        else:
            unavailable.append("Comparable-company implied price (run Comps first)")

        if not ranges:
            raise HTTPException(
                status_code=400,
                detail="Football field requires a historical deal or at least one valuation model run (DCF, Comps, or Reverse DCF).",
            )

    return {
        "deal_id": deal.id,
        "currency": f"{deal.currency} per share",
        "offer_price": offered,
        "ranges": ranges,
        "unavailable": unavailable,
    }


@router.get("/precedents")
def list_precedents(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Curated precedent transactions with citations."""
    from src.precedents import load_precedents, summary_stats

    rows = load_precedents("data/curated/precedents_software.csv")
    return {
        "transactions": [
            {
                "date": r.date,
                "acquirer": r.acquirer,
                "target": r.target,
                "ev": r.ev,
                "ev_revenue": r.ev_revenue,
                "ev_ebitda": r.ev_ebitda,
                "premium_pct": getattr(r, "premium_pct", None),
                "source": r.source,
            }
            for r in rows
        ],
        "stats": summary_stats(rows),
        "note": "EV columns are as published by the source (USD millions); premium_pct is in percent.",
    }


def _target_statements(deal: Deal):
    """Load the target's projected statements from the engine bundle."""
    from backend.app.engine_bridge import EngineUnavailable, build_historical_bundle

    try:
        bundle = build_historical_bundle(
            precedents_csv="data/curated/precedents_software.csv",
            acquirer_ticker=deal.acquirer_ticker,
            target_ticker=deal.target_ticker,
        )
    except EngineUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return bundle.target_statements


def _persist(
    db: Session, deal_id: str, kind: str, payload: dict[str, Any], outputs: dict[str, Any]
) -> ModelRun:
    run = ModelRun(
        deal_id=deal_id,
        model_kind=kind,
        model_version="1",
        inputs=payload,
        outputs=outputs,
        passed=True,
    )
    db.add(run)
    db.flush()
    return run
