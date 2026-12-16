"""Valuation workspace: DCF, comparable companies, precedents, football field.

All figures come from the deterministic engine in ``src/``. Assumptions are
user-editable; nothing is hard-coded into a chart.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.api.deals import _get_deal
from backend.app.database import get_db
from backend.app.models import ModelRun, User
from backend.app.schemas import ModelRunOut, ValuationRequest
from backend.app.security import get_current_user

router = APIRouter(prefix="/valuation", tags=["valuation"])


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

    _get_deal(db, user, deal_id)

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

    statements = _target_statements(db, deal_id)

    try:
        engine = DCFValuationEngine()
        engine.wacc(
            WACCInputs(
                risk_free_rate=float(payload.risk_free_rate),
                beta=float(payload.beta),
                equity_risk_premium=float(payload.equity_risk_premium),
                pretax_cost_of_debt=float(payload.pretax_cost_of_debt),
                tax_rate=float(payload.tax_rate),
                market_cap=float(payload.market_cap),
                total_debt=float(payload.total_debt),
            )
        )
        result = engine.dcf(
            statements,
            WACCInputs(
                risk_free_rate=float(payload.risk_free_rate),
                beta=float(payload.beta),
                equity_risk_premium=float(payload.equity_risk_premium),
                pretax_cost_of_debt=float(payload.pretax_cost_of_debt),
                tax_rate=float(payload.tax_rate),
                market_cap=float(payload.market_cap),
                total_debt=float(payload.total_debt),
            ),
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
    run = _persist(db, deal_id, "valuation", payload, outputs)
    return {
        "method": "dcf",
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

    Returns ranges only where the underlying engine produced them — absent
    methods are reported as unavailable rather than zero-filled.
    """
    from backend.app.engine_bridge import (
        EngineUnavailable,
        build_historical_bundle,
        summarize_bundle,
    )

    deal = _get_deal(db, user, deal_id)
    if deal.mode != "historical":
        raise HTTPException(
            status_code=400,
            detail="Football field requires a historical deal with engine data",
        )
    try:
        bundle = build_historical_bundle(precedents_csv="data/curated/precedents_software.csv")
    except EngineUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    summary = summarize_bundle(bundle)
    ranges: list[dict[str, Any]] = []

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
    return {
        "deal_id": deal.id,
        "currency": "USD per share",
        "offer_price": offered,
        "ranges": ranges,
        "unavailable": [
            "Comparable-company implied price (requires peer market data)",
            "Precedent-transaction implied price (requires target metrics)",
        ],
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
                "source": r.source,
            }
            for r in rows
        ],
        "stats": summary_stats(rows),
        "note": "EV columns are as published by the source (USD millions).",
    }


def _target_statements(db: Session, deal_id: str):
    """Load the target's projected statements from the engine bundle."""
    from backend.app.engine_bridge import EngineUnavailable, build_historical_bundle

    try:
        bundle = build_historical_bundle(precedents_csv="data/curated/precedents_software.csv")
    except EngineUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return bundle.target_statements


def _persist(
    db: Session, deal_id: str, kind: str, payload: ValuationRequest, outputs: dict
) -> ModelRun:
    run = ModelRun(
        deal_id=deal_id,
        model_kind=kind,
        model_version="1",
        inputs=payload.model_dump(),
        outputs=outputs,
        passed=True,
    )
    db.add(run)
    db.flush()
    return run
