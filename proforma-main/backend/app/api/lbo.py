"""Private equity LBO: entry, capital structure, debt schedule, sponsor returns.

Wraps the deterministic ``src.lbo`` engine. Every input is an explicit
assumption; the response includes the sources-and-uses identity, the debt
schedule reconciliation and the convergence flag so a broken model is
visible rather than silently rendered as a chart.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.api.deals import _get_deal
from backend.app.database import get_db
from backend.app.models import ModelRun, User
from backend.app.schemas import ModelRunOut
from backend.app.security import get_current_user

router = APIRouter(prefix="/lbo", tags=["lbo"])


class TrancheIn(BaseModel):
    """One financing tranche."""

    name: str
    principal: float = Field(ge=0, description="Original principal (USD)")
    interest_rate: float = Field(ge=0, le=1, description="Cash coupon, annual")
    seniority: int = Field(default=0, description="0 = most senior, repaid first")
    tranche_type: str = "term_loan"
    pik_rate: float = Field(default=0.0, ge=0, le=1)
    amort_pct: float = Field(default=0.0, ge=0, le=1, description="Mandatory %/yr")
    cash_sweep_pct: float = Field(default=0.0, ge=0, le=1)
    commitment_fee: float = Field(default=0.0, ge=0, le=1)
    commitment: float = Field(default=0.0, ge=0, description="Revolver commitment")
    maturity_years: int = 7
    is_revolver: bool = False


class LBORequest(BaseModel):
    """Entry, financing, operating forecast and exit assumptions."""

    entry_ev: float = Field(gt=0, description="Entry enterprise value (USD)")
    entry_ebitda: float = Field(gt=0, description="Entry EBITDA (USD)")
    transaction_fees_pct: float = Field(default=0.02, ge=0, le=1)
    financing_fees_pct: float = Field(default=0.015, ge=0, le=1)
    existing_debt_repaid: float = Field(default=0.0, ge=0)
    cash_on_target_balance_sheet: float = Field(default=0.0, ge=0)

    tranches: list[TrancheIn] = Field(min_length=1)

    n_years: int = Field(default=5, ge=1, le=10)
    base_revenue: float = Field(gt=0, description="LTM revenue (USD)")
    revenue_growth: list[float]
    ebitda_margin: list[float]
    da_pct_revenue: list[float]
    capex_pct_revenue: list[float]
    nwc_pct_revenue: list[float]
    tax_rate: float = Field(default=0.25, ge=0, le=1)

    exit_year: int = Field(default=5, ge=1)
    exit_multiple: float = Field(ge=0, description="Exit EV/EBITDA")


@router.post("/run")
def run_lbo(
    payload: LBORequest,
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run the LBO engine and persist the result as a versioned model run."""
    from src.lbo import (
        DebtTranche,
        EntryAssumptions,
        ExitAssumptions,
        LBOEngine,
        OperatingAssumptions,
    )

    _get_deal(db, user, deal_id)

    tranches = [DebtTranche(**t.model_dump()) for t in payload.tranches]

    entry = EntryAssumptions(
        entry_ev=payload.entry_ev,
        entry_ebitda=payload.entry_ebitda,
        transaction_fees_pct=payload.transaction_fees_pct,
        financing_fees_pct=payload.financing_fees_pct,
        existing_debt_repaid=payload.existing_debt_repaid,
        cash_on_target_balance_sheet=payload.cash_on_target_balance_sheet,
    )
    operating = OperatingAssumptions(
        n_years=payload.n_years,
        revenue_growth=payload.revenue_growth,
        ebitda_margin=payload.ebitda_margin,
        da_pct_revenue=payload.da_pct_revenue,
        capex_pct_revenue=payload.capex_pct_revenue,
        nwc_pct_revenue=payload.nwc_pct_revenue,
        tax_rate=payload.tax_rate,
        base_revenue=payload.base_revenue,
        base_ebitda=(
            payload.base_revenue * payload.ebitda_margin[0] if payload.ebitda_margin else 0.0
        ),
    )
    exit_assumptions = ExitAssumptions(
        exit_year=payload.exit_year, exit_multiple=payload.exit_multiple
    )

    try:
        result = LBOEngine().build(entry, tranches, operating, exit_assumptions)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    outputs = _serialize(asdict(result))
    invariants = {
        "sources_equal_uses": result.sources_equal_uses(),
        "debt_reconciles": result.debt_reconciles(),
        "interest_converged": result.converged,
        "iterations": result.iterations,
    }
    run = ModelRun(
        deal_id=deal_id,
        model_kind="lbo",
        model_version="1",
        inputs=payload.model_dump(),
        outputs=outputs,
        invariants=invariants,
        passed=all(
            invariants[k] for k in ("sources_equal_uses", "debt_reconciles", "interest_converged")
        ),
    )
    db.add(run)
    db.flush()

    return {
        "result": outputs,
        "invariants": run.invariants,
        "passed": run.passed,
        "model_run": ModelRunOut.model_validate(run).model_dump(mode="json"),
    }


@router.get("/schedules/{model_run_id}")
def debt_schedule(
    model_run_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Per-year, per-tranche debt schedule for the debt paydown chart."""
    run = db.get(ModelRun, model_run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Model run not found")
    _get_deal(db, user, run.deal_id)
    if run.model_kind != "lbo":
        raise HTTPException(status_code=400, detail="Model run is not an LBO")
    return {
        "model_run_id": run.id,
        "schedule": run.outputs.get("schedule", []),
        "years": run.outputs.get("years", []),
        "leverage_ratio": run.outputs.get("leverage_ratio", []),
        "interest_coverage": run.outputs.get("interest_coverage", []),
    }


class LBOSensitivityRequest(LBORequest):
    """LBO sensitivity axes: entry vs exit multiple, growth vs IRR, rate vs IRR."""

    entry_multiples: list[float] = Field(default_factory=lambda: [8.0, 9.0, 10.0, 11.0, 12.0])
    exit_multiples: list[float] = Field(default_factory=lambda: [8.0, 9.0, 10.0, 11.0, 12.0])
    mgmt_promote_pct: float = Field(default=0.0, ge=0.0, le=0.5)
    hurdle_irr: float = Field(default=0.08, ge=0.0, le=0.5)


@router.post("/sensitivities")
def lbo_sensitivities(
    payload: LBOSensitivityRequest,
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Compute Entry × Exit multiple IRR/MOIC matrices and Growth/Rate sensitivities."""
    from src.lbo import (
        DebtTranche,
        EntryAssumptions,
        ExitAssumptions,
        LBOEngine,
        OperatingAssumptions,
    )

    _get_deal(db, user, deal_id)
    engine = LBOEngine()
    tranches = [DebtTranche(**t.model_dump()) for t in payload.tranches]
    operating = OperatingAssumptions(
        n_years=payload.n_years,
        revenue_growth=payload.revenue_growth,
        ebitda_margin=payload.ebitda_margin,
        da_pct_revenue=payload.da_pct_revenue,
        capex_pct_revenue=payload.capex_pct_revenue,
        nwc_pct_revenue=payload.nwc_pct_revenue,
        tax_rate=payload.tax_rate,
        base_revenue=payload.base_revenue,
        base_ebitda=(
            payload.base_revenue * payload.ebitda_margin[0] if payload.ebitda_margin else 0.0
        ),
    )

    irr_grid: list[list[float | None]] = []
    moic_grid: list[list[float | None]] = []
    for em in payload.entry_multiples:
        irr_row: list[float | None] = []
        moic_row: list[float | None] = []
        entry = EntryAssumptions(
            entry_ev=em * payload.entry_ebitda,
            entry_ebitda=payload.entry_ebitda,
            transaction_fees_pct=payload.transaction_fees_pct,
            financing_fees_pct=payload.financing_fees_pct,
            existing_debt_repaid=payload.existing_debt_repaid,
            cash_on_target_balance_sheet=payload.cash_on_target_balance_sheet,
        )
        for xm in payload.exit_multiples:
            try:
                res = engine.build(
                    entry,
                    tranches,
                    operating,
                    ExitAssumptions(exit_year=payload.exit_year, exit_multiple=xm),
                )
                irr_val = res.irr
                moic_val = res.moic
                if (
                    payload.mgmt_promote_pct > 0
                    and irr_val is not None
                    and irr_val > payload.hurdle_irr
                    and res.exit_equity_value > res.sponsor_equity
                ):
                    gain = res.exit_equity_value - res.sponsor_equity
                    net_exit = res.exit_equity_value - gain * payload.mgmt_promote_pct
                    moic_val = net_exit / res.sponsor_equity
                    irr_val = (
                        (moic_val ** (1.0 / payload.exit_year)) - 1.0 if moic_val > 0 else None
                    )
                irr_row.append(_serialize(irr_val))
                moic_row.append(_serialize(moic_val))
            except ValueError:
                irr_row.append(None)
                moic_row.append(None)
        irr_grid.append(irr_row)
        moic_grid.append(moic_row)

    # Holding period vs MOIC/IRR
    hold_rows: list[dict[str, Any]] = []
    base_entry = EntryAssumptions(
        entry_ev=payload.entry_ev,
        entry_ebitda=payload.entry_ebitda,
        transaction_fees_pct=payload.transaction_fees_pct,
        financing_fees_pct=payload.financing_fees_pct,
        existing_debt_repaid=payload.existing_debt_repaid,
        cash_on_target_balance_sheet=payload.cash_on_target_balance_sheet,
    )
    for yr in range(1, payload.n_years + 1):
        try:
            r = engine.build(
                base_entry,
                tranches,
                operating,
                ExitAssumptions(exit_year=yr, exit_multiple=payload.exit_multiple),
            )
            hold_rows.append(
                {"exit_year": yr, "irr": _serialize(r.irr), "moic": _serialize(r.moic)}
            )
        except ValueError:
            hold_rows.append({"exit_year": yr, "irr": None, "moic": None})

    return {
        "deal_id": deal_id,
        "entry_multiples": payload.entry_multiples,
        "exit_multiples": payload.exit_multiples,
        "irr_grid": irr_grid,
        "moic_grid": moic_grid,
        "holding_period_sensitivity": hold_rows,
        "mgmt_promote_pct": payload.mgmt_promote_pct,
    }


def _serialize(value: Any) -> Any:
    """JSON-safe projection: recurse, and never let NaN/Inf reach the wire."""
    if isinstance(value, dict):
        return {k: _serialize(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_serialize(v) for v in value]
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return None  # honest unknown rather than invalid JSON
        return value
    return value
