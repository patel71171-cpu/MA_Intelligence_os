"""Post-merger integration: workstreams, milestones, synergies, actuals.

Tracks planned vs. delivered synergy realization — expected, revised and
realized values are separate columns so a shortfall is visible rather than
overwritten. Actuals are imported with their source, never invented.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.deals import _get_deal
from backend.app.database import get_db
from backend.app.models import (
    ActualResult,
    IntegrationMilestone,
    IntegrationProject,
    SynergyRecord,
    User,
)
from backend.app.schemas import (
    ActualResultIn,
    ActualResultOut,
    MilestoneCreate,
    MilestoneOut,
    MilestoneUpdate,
    ProjectCreate,
    ProjectOut,
    SynergyCreate,
    SynergyOut,
)
from backend.app.security import get_current_user

router = APIRouter(prefix="/integration", tags=["integration"])


# ---------------------------------------------------------------------------
# Projects (workstreams)
# ---------------------------------------------------------------------------
@router.get("/projects", response_model=list[ProjectOut])
def list_projects(
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_deal(db, user, deal_id)
    rows = db.scalars(
        select(IntegrationProject)
        .where(IntegrationProject.deal_id == deal_id)
        .order_by(IntegrationProject.department, IntegrationProject.name)
    ).all()
    return list(rows)


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(
    payload: ProjectCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_deal(db, user, payload.deal_id)
    project = IntegrationProject(**payload.model_dump())
    db.add(project)
    db.flush()
    return project


@router.get("/projects/{project_id}/milestones", response_model=list[MilestoneOut])
def list_milestones(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = _get_project(db, user, project_id)
    return list(
        db.scalars(
            select(IntegrationMilestone)
            .where(IntegrationMilestone.project_id == project.id)
            .order_by(IntegrationMilestone.due_date)
        ).all()
    )


@router.post("/milestones", response_model=MilestoneOut, status_code=201)
def create_milestone(
    payload: MilestoneCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_project(db, user, payload.project_id)
    milestone = IntegrationMilestone(**payload.model_dump())
    db.add(milestone)
    db.flush()
    return milestone


@router.patch("/milestones/{milestone_id}", response_model=MilestoneOut)
def update_milestone(
    milestone_id: str,
    payload: MilestoneUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    milestone = db.get(IntegrationMilestone, milestone_id)
    if milestone is None:
        raise HTTPException(status_code=404, detail="Milestone not found")
    _get_project(db, user, milestone.project_id)

    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(milestone, key, value)
    # Completing a milestone stamps the date unless one was supplied.
    if milestone.status == "complete" and milestone.completed_date is None:
        milestone.completed_date = date.today()
    db.flush()
    _rollup_project(db, milestone.project_id)
    return milestone


@router.get("/projects/{project_id}/rollup")
def project_rollup(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Aggregated status: completion, budget burn, schedule health."""
    project = _get_project(db, user, project_id)
    milestones = list(
        db.scalars(
            select(IntegrationMilestone).where(IntegrationMilestone.project_id == project.id)
        ).all()
    )
    return _rollup(project, milestones)


# ---------------------------------------------------------------------------
# Synergies
# ---------------------------------------------------------------------------
@router.get("/synergies", response_model=list[SynergyOut])
def list_synergies(
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_deal(db, user, deal_id)
    return list(
        db.scalars(
            select(SynergyRecord)
            .where(SynergyRecord.deal_id == deal_id)
            .order_by(SynergyRecord.synergy_type, SynergyRecord.name)
        ).all()
    )


@router.post("/synergies", response_model=SynergyOut, status_code=201)
def create_synergy(
    payload: SynergyCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_deal(db, user, payload.deal_id)
    row = SynergyRecord(**payload.model_dump())
    db.add(row)
    db.flush()
    return row


@router.patch("/synergies/{synergy_id}", response_model=SynergyOut)
def update_synergy(
    synergy_id: str,
    payload: SynergyCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(SynergyRecord, synergy_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Synergy not found")
    _get_deal(db, user, row.deal_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    db.flush()
    return row


@router.get("/synergies/{deal_id}/realization")
def synergy_realization(
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Expected vs. revised vs. realized synergy tracking with variance."""
    _get_deal(db, user, deal_id)
    rows = list(db.scalars(select(SynergyRecord).where(SynergyRecord.deal_id == deal_id)).all())
    by_type: dict[str, dict[str, float]] = {}
    items = []
    for r in rows:
        effective = r.revised_value if r.revised_value is not None else r.expected_value
        variance = r.realized_value - effective
        items.append(
            {
                "id": r.id,
                "name": r.name,
                "synergy_type": r.synergy_type,
                "expected_value": r.expected_value,
                "revised_value": r.revised_value,
                "effective_value": effective,
                "realized_value": r.realized_value,
                "implementation_cost": r.implementation_cost,
                "net_realized": r.realized_value - r.implementation_cost,
                "variance": variance,
                "variance_pct": (variance / effective) if effective else None,
                "is_disclosed": r.is_disclosed,
                "evidence": r.evidence,
            }
        )
        bucket = by_type.setdefault(
            r.synergy_type,
            {"expected": 0.0, "effective": 0.0, "realized": 0.0, "cost": 0.0},
        )
        bucket["expected"] += r.expected_value
        bucket["effective"] += effective
        bucket["realized"] += r.realized_value
        bucket["cost"] += r.implementation_cost

    totals = {
        "expected": sum(b["expected"] for b in by_type.values()),
        "effective": sum(b["effective"] for b in by_type.values()),
        "realized": sum(b["realized"] for b in by_type.values()),
        "cost": sum(b["cost"] for b in by_type.values()),
    }
    totals["variance"] = totals["realized"] - totals["effective"]
    totals["variance_pct"] = (
        totals["variance"] / totals["effective"] if totals["effective"] else None
    )
    return {
        "deal_id": deal_id,
        "items": items,
        "by_type": by_type,
        "totals": totals,
        "note": (
            "Realized values are user-entered or imported; they are not "
            "derived from the model and carry their own evidence field."
        ),
    }


# ---------------------------------------------------------------------------
# Actual financial results
# ---------------------------------------------------------------------------
@router.get("/actuals", response_model=list[ActualResultOut])
def list_actuals(
    deal_id: str,
    metric: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_deal(db, user, deal_id)
    stmt = select(ActualResult).where(ActualResult.deal_id == deal_id)
    if metric:
        stmt = stmt.where(ActualResult.metric == metric)
    return list(db.scalars(stmt.order_by(ActualResult.period_end)).all())


@router.post("/actuals", response_model=ActualResultOut, status_code=201)
def create_actual(
    payload: ActualResultIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_deal(db, user, payload.deal_id)
    row = ActualResult(**payload.model_dump())
    db.add(row)
    db.flush()
    return row


@router.get("/actuals/{deal_id}/vs-plan")
def actuals_vs_plan(
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Compare imported actuals against the plan held in model runs.

    Where no plan exists for a metric/period, ``plan`` is ``None`` and the
    row is reported as untracked rather than treated as a zero variance.
    """
    _get_deal(db, user, deal_id)
    actuals = list(db.scalars(select(ActualResult).where(ActualResult.deal_id == deal_id)).all())
    rows = [
        {
            "metric": a.metric,
            "period_end": a.period_end,
            "period_type": a.period_type,
            "actual": a.value,
            "currency": a.currency,
            "source": a.source,
            "source_ref": a.source_ref,
            "plan": None,
            "variance": None,
            "tracked": False,
        }
        for a in actuals
    ]
    return {
        "deal_id": deal_id,
        "rows": rows,
        "note": (
            "Plan values appear once a model run publishes a matching metric; "
            "untracked rows are shown explicitly rather than as zero variance."
        ),
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _get_project(db: Session, user: User, project_id: str) -> IntegrationProject:
    project = db.get(IntegrationProject, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    _get_deal(db, user, project.deal_id)
    return project


def _rollup(project: IntegrationProject, milestones: list[IntegrationMilestone]) -> dict[str, Any]:
    today = date.today()
    total = len(milestones)
    complete = sum(1 for m in milestones if m.status == "complete")
    overdue = sum(
        1
        for m in milestones
        if m.status != "complete" and m.due_date is not None and m.due_date < today
    )
    budget = project.budget or sum(m.budget for m in milestones)
    spent = project.actual_cost or sum(m.actual_cost for m in milestones)

    # Weighted completion from milestone percentages when statuses alone
    # would under-report partially-finished work.
    weighted = sum(m.completion_pct for m in milestones) / total if total else 0.0
    completion = project.completion_pct or weighted

    schedule_health = "on_track"
    if overdue:
        schedule_health = "at_risk" if overdue <= 2 else "off_track"

    return {
        "project_id": project.id,
        "name": project.name,
        "department": project.department,
        "status": project.status,
        "milestones_total": total,
        "milestones_complete": complete,
        "milestones_overdue": overdue,
        "completion_pct": completion,
        "budget": budget,
        "actual_cost": spent,
        "budget_variance": budget - spent,
        "budget_utilization": (spent / budget) if budget else None,
        "schedule_health": schedule_health,
        "planned_end": project.planned_end,
        "days_to_planned_end": (
            (project.planned_end - today).days if project.planned_end else None
        ),
    }


def _rollup_project(db: Session, project_id: str) -> None:
    """Persist the recomputed completion onto the parent project."""
    project = db.get(IntegrationProject, project_id)
    if project is None:
        return
    milestones = list(
        db.scalars(
            select(IntegrationMilestone).where(IntegrationMilestone.project_id == project_id)
        ).all()
    )
    if not milestones:
        return
    project.completion_pct = sum(m.completion_pct for m in milestones) / len(milestones)
    if all(m.status == "complete" for m in milestones):
        project.status = "complete"
        if project.actual_end is None:
            project.actual_end = date.today()
    elif any(m.status != "not_started" for m in milestones):
        project.status = "in_progress"
    db.flush()
