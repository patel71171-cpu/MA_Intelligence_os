"""Quantitative risk: Monte Carlo simulation, correlation heatmaps, reverse stress & scenarios.

The engine is deterministic given (model_version, seed, configuration):
the same inputs reproduce byte-identical outputs. Probabilities are
conditional simulation outputs, never guaranteed forecasts.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.deals import _get_deal
from backend.app.database import get_db
from backend.app.models import Deal, Scenario, Simulation, SimulationSample, User, _utcnow
from backend.app.schemas import SimulationCreate, SimulationOut
from backend.app.security import get_current_user

router = APIRouter(prefix="/risk", tags=["risk"])


class ReverseStressRequest(BaseModel):
    deal_id: str
    model_kind: str = "merger"
    variable: str
    target_metric: str = "accretion_dilution"
    threshold: float = 0.0
    low: float
    high: float
    base_inputs: dict[str, Any] = Field(default_factory=dict)


class ScenarioCreate(BaseModel):
    deal_id: str
    name: str = Field(min_length=1, max_length=255)
    description: str = ""
    config: dict[str, Any] = Field(default_factory=dict)
    results: dict[str, Any] = Field(default_factory=dict)
    parent_id: str | None = None


class ScenarioCompareRequest(BaseModel):
    deal_id: str
    scenario_ids: list[str] = Field(min_length=2)


@router.post("/simulations", response_model=SimulationOut, status_code=201)
def create_simulation(
    payload: SimulationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_deal(db, user, payload.deal_id)

    sim = Simulation(
        deal_id=payload.deal_id,
        name=payload.name or f"Sim seed={payload.random_seed}",
        status="pending",
        random_seed=payload.random_seed,
        n_simulations=payload.n_simulations,
        model_kind=payload.model_kind,
        model_version="1",
        distributions={d.variable: d.model_dump() for d in payload.distributions},
        correlation_matrix=payload.correlation,
        base_inputs=payload.base_inputs,
        outputs={},
    )
    db.add(sim)
    db.flush()
    return sim


@router.post("/simulations/{simulation_id}/run", response_model=SimulationOut)
def run_simulation(
    simulation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Execute the simulation and persist summary + sample rows."""
    from backend.app.services.monte_carlo import SimulationError, run_simulation

    sim = _get_sim(db, user, simulation_id)
    sim.status = "running"
    db.flush()
    try:
        result = run_simulation(
            model_kind=sim.model_kind,
            seed=sim.random_seed,
            n_sims=sim.n_simulations,
            distributions=sim.distributions,
            correlation=sim.correlation_matrix,
            base_inputs=sim.base_inputs,
        )
    except SimulationError as exc:
        sim.status = "failed"
        sim.error = str(exc)
        sim.completed_at = _utcnow()
        db.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # Clear old samples if re-run
    for old in db.scalars(
        select(SimulationSample).where(SimulationSample.simulation_id == sim.id)
    ).all():
        db.delete(old)
    db.flush()

    sim.outputs = result["summary"]
    sim.status = "completed"
    sim.completed_at = _utcnow()
    sim.error = None

    for metric, values in result["samples"].items():
        db.add(SimulationSample(simulation_id=sim.id, metric=metric, values=values))
    db.flush()
    return sim


@router.get("/simulations/{simulation_id}", response_model=SimulationOut)
def get_simulation(
    simulation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_sim(db, user, simulation_id)


@router.delete("/simulations/{simulation_id}", status_code=204)
def delete_simulation(
    simulation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sim = _get_sim(db, user, simulation_id)
    db.delete(sim)
    db.flush()


@router.get("/simulations/{simulation_id}/samples")
def get_samples(
    simulation_id: str,
    metric: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_sim(db, user, simulation_id)
    stmt = select(SimulationSample).where(SimulationSample.simulation_id == simulation_id)
    if metric:
        stmt = stmt.where(SimulationSample.metric == metric)
    rows = db.scalars(stmt).all()
    return [{"metric": r.metric, "values": r.values} for r in rows]


@router.get("/simulations/{simulation_id}/tornado")
def tornado(
    simulation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """One-at-a-time sensitivity ranking (tornado chart data)."""
    from backend.app.services.monte_carlo import tornado_sensitivity

    sim = _get_sim(db, user, simulation_id)
    if not sim.outputs:
        raise HTTPException(status_code=409, detail="Simulation not run yet")
    data = tornado_sensitivity(
        model_kind=sim.model_kind,
        seed=sim.random_seed,
        distributions=sim.distributions,
        base_inputs=sim.base_inputs,
        correlation=sim.correlation_matrix,
    )
    return {"simulation_id": sim.id, "metric": data["metric"], "bars": data["bars"]}


@router.get("/simulations/{simulation_id}/heatmap")
def heatmap(
    simulation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Configured and realized correlation matrices for heatmap visualization."""
    from backend.app.services.monte_carlo import SimulationError, realized_correlation_matrix

    sim = _get_sim(db, user, simulation_id)
    try:
        mat = realized_correlation_matrix(
            seed=sim.random_seed,
            n_sims=min(sim.n_simulations, 10_000),
            distributions=sim.distributions,
            correlation=sim.correlation_matrix,
        )
    except SimulationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"simulation_id": sim.id, **mat}


@router.get("/simulations")
def list_simulations(
    deal_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if deal_id:
        _get_deal(db, user, deal_id)
        stmt = select(Simulation).where(Simulation.deal_id == deal_id)
    else:
        from backend.app.api._workspace import user_workspaces

        ws_ids = [w.id for w in user_workspaces(db, user)]
        if not ws_ids:
            return []
        stmt = (
            select(Simulation)
            .join(Deal, Deal.id == Simulation.deal_id)
            .where(Deal.workspace_id.in_(ws_ids))
        )
    rows = db.scalars(stmt.order_by(Simulation.created_at.desc()).limit(100)).all()
    return [SimulationOut.model_validate(r).model_dump(mode="json") for r in rows]


@router.post("/reverse-stress")
def run_reverse_stress(
    payload: ReverseStressRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Solve for the driver value where a target risk metric hits a threshold."""
    from backend.app.services.monte_carlo import SimulationError, reverse_stress_test

    _get_deal(db, user, payload.deal_id)
    try:
        return reverse_stress_test(
            model_kind=payload.model_kind,
            variable=payload.variable,
            target_metric=payload.target_metric,
            threshold=payload.threshold,
            low=payload.low,
            high=payload.high,
            base_inputs=payload.base_inputs,
        )
    except SimulationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Scenarios (save, duplicate, compare)
# ---------------------------------------------------------------------------
@router.get("/scenarios")
def list_scenarios(
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    _get_deal(db, user, deal_id)
    rows = db.scalars(
        select(Scenario).where(Scenario.deal_id == deal_id).order_by(Scenario.created_at.desc())
    ).all()
    return [_scenario_dict(s) for s in rows]


@router.post("/scenarios", status_code=201)
def create_scenario(
    payload: ScenarioCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _get_deal(db, user, payload.deal_id)
    existing = db.scalars(
        select(Scenario).where(Scenario.deal_id == payload.deal_id, Scenario.name == payload.name)
    ).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail=f"Scenario {payload.name!r} already exists")
    row = Scenario(
        deal_id=payload.deal_id,
        name=payload.name,
        description=payload.description,
        config=payload.config,
        results=payload.results,
        parent_id=payload.parent_id,
    )
    db.add(row)
    db.flush()
    return _scenario_dict(row)


@router.post("/scenarios/{scenario_id}/duplicate", status_code=201)
def duplicate_scenario(
    scenario_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    src = db.get(Scenario, scenario_id)
    if src is None:
        raise HTTPException(status_code=404, detail="Scenario not found")
    _get_deal(db, user, src.deal_id)
    copy_name = f"{src.name} (copy)"
    idx = 2
    while (
        db.scalars(
            select(Scenario).where(Scenario.deal_id == src.deal_id, Scenario.name == copy_name)
        ).first()
        is not None
    ):
        copy_name = f"{src.name} (copy {idx})"
        idx += 1
    copy = Scenario(
        deal_id=src.deal_id,
        name=copy_name,
        description=src.description,
        config=dict(src.config),
        results=dict(src.results),
        parent_id=src.id,
    )
    db.add(copy)
    db.flush()
    return _scenario_dict(copy)


@router.delete("/scenarios/{scenario_id}", status_code=204)
def delete_scenario(
    scenario_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(Scenario, scenario_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Scenario not found")
    _get_deal(db, user, row.deal_id)
    db.delete(row)
    db.flush()


@router.post("/scenarios/compare")
def compare_scenarios(
    payload: ScenarioCompareRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _get_deal(db, user, payload.deal_id)
    rows = list(
        db.scalars(
            select(Scenario).where(
                Scenario.deal_id == payload.deal_id, Scenario.id.in_(payload.scenario_ids)
            )
        ).all()
    )
    if len(rows) < 2:
        raise HTTPException(status_code=404, detail="At least two matching scenarios are required")
    return {"deal_id": payload.deal_id, "scenarios": [_scenario_dict(s) for s in rows]}


def _scenario_dict(s: Scenario) -> dict[str, Any]:
    return {
        "id": s.id,
        "deal_id": s.deal_id,
        "name": s.name,
        "description": s.description,
        "config": s.config,
        "results": s.results,
        "parent_id": s.parent_id,
        "created_at": s.created_at,
    }


def _get_sim(db: Session, user: User, simulation_id: str) -> Simulation:
    sim = db.get(Simulation, simulation_id)
    if sim is None:
        raise HTTPException(status_code=404, detail="Simulation not found")
    _get_deal(db, user, sim.deal_id)
    return sim
