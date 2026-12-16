"""Quantitative risk: Monte Carlo simulation engine.

The engine is deterministic given (model_version, seed, configuration):
the same inputs reproduce byte-identical outputs. Probabilities are
conditional simulation outputs, never guaranteed forecasts.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.deals import _get_deal
from backend.app.database import get_db
from backend.app.models import Simulation, SimulationSample, User, _utcnow
from backend.app.schemas import SimulationCreate, SimulationOut
from backend.app.security import get_current_user

router = APIRouter(prefix="/risk", tags=["risk"])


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
        # Persist the failure before raising: the request-scoped session rolls
        # back when an exception escapes the endpoint, so an explicit commit
        # is what keeps the error visible to the user afterwards.
        sim.status = "failed"
        sim.error = str(exc)
        sim.completed_at = _utcnow()
        db.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc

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
        stmt = select(Simulation)
    rows = db.scalars(stmt.order_by(Simulation.created_at.desc()).limit(100)).all()
    return [SimulationOut.model_validate(r).model_dump(mode="json") for r in rows]


def _get_sim(db: Session, user: User, simulation_id: str) -> Simulation:
    sim = db.get(Simulation, simulation_id)
    if sim is None:
        raise HTTPException(status_code=404, detail="Simulation not found")
    _get_deal(db, user, sim.deal_id)
    return sim
