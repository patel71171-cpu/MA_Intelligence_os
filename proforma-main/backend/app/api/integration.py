"""Post-merger integration: workstreams, milestones, synergies, actuals.

Tracks planned vs. delivered synergy realization — expected, revised and
realized values are separate columns so a shortfall is visible rather than
overwritten. Actuals are imported with their source, never invented.
"""

from __future__ import annotations

import csv
import io
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.deals import _get_deal
from backend.app.database import get_db
from backend.app.models import (
    ActualResult,
    IntegrationMilestone,
    IntegrationProject,
    ModelRun,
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


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = _get_project(db, user, project_id)
    db.delete(project)
    db.flush()


@router.delete("/synergies/{synergy_id}", status_code=204)
def delete_synergy(
    synergy_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(SynergyRecord, synergy_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Synergy not found")
    _get_deal(db, user, row.deal_id)
    db.delete(row)
    db.flush()


@router.post("/actuals/import")
async def import_actuals(
    deal_id: str,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Import actual financial results from a CSV or Excel (.xlsx) file.

    Expected columns: ``metric, period_end, value`` (optional: ``period_type,
    currency, source_ref``).
    """
    _get_deal(db, user, deal_id)
    raw = await file.read()
    fname = (file.filename or "upload.csv").lower()

    rows_data: list[dict[str, Any]] = []
    if fname.endswith(".xlsx") or fname.endswith(".xlsm"):
        import openpyxl

        wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
        ws = wb.active
        iter_rows = list(ws.iter_rows(values_only=True))
        if not iter_rows:
            raise HTTPException(status_code=422, detail="Workbook is empty")
        headers = [str(c or "").strip().lower() for c in iter_rows[0]]
        for r in iter_rows[1:]:
            if all(v is None for v in r):
                continue
            rows_data.append(dict(zip(headers, r, strict=False)))
        source_kind = "xlsx"
    else:
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        rows_data = [{k.strip().lower(): v for k, v in r.items() if k} for r in reader]
        source_kind = "csv"

    created = 0
    updated = 0
    for idx, r in enumerate(rows_data, start=2):
        metric = str(r.get("metric") or "").strip()
        p_raw = r.get("period_end")
        v_raw = r.get("value")
        if not metric or p_raw is None or v_raw is None or str(v_raw).strip() == "":
            raise HTTPException(
                status_code=422,
                detail=f"Row {idx} missing required metric/period_end/value",
            )
        p_end = (
            p_raw.date() if hasattr(p_raw, "date") else date.fromisoformat(str(p_raw).strip()[:10])
        )
        val = float(v_raw)
        p_type = str(r.get("period_type") or "quarter").strip()
        curr = str(r.get("currency") or "USD").strip().upper()
        s_ref = str(r.get("source_ref") or file.filename or source_kind).strip()

        existing = db.scalars(
            select(ActualResult).where(
                ActualResult.deal_id == deal_id,
                ActualResult.metric == metric,
                ActualResult.period_end == p_end,
            )
        ).first()
        if existing is not None:
            existing.value = val
            existing.period_type = p_type
            existing.currency = curr
            existing.source = source_kind
            existing.source_ref = s_ref
            updated += 1
        else:
            db.add(
                ActualResult(
                    deal_id=deal_id,
                    metric=metric,
                    period_type=p_type,
                    period_end=p_end,
                    value=val,
                    currency=curr,
                    source=source_kind,
                    source_ref=s_ref,
                )
            )
            created += 1
    db.flush()
    return {"deal_id": deal_id, "source": source_kind, "created": created, "updated": updated}


@router.get("/actuals/{deal_id}/vs-plan")
def actuals_vs_plan(
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Compare imported actuals against the plan held in model runs or bundle."""
    _get_deal(db, user, deal_id)
    actuals = list(db.scalars(select(ActualResult).where(ActualResult.deal_id == deal_id)).all())

    # Assemble planned figures by (metric, year) from the latest merger or LBO model run.
    plan_by_key: dict[tuple[str, int], float] = {}
    latest_merger = db.scalars(
        select(ModelRun)
        .where(ModelRun.deal_id == deal_id, ModelRun.model_kind == "merger")
        .order_by(ModelRun.created_at.desc())
    ).first()
    if latest_merger and isinstance(latest_merger.outputs, dict):
        o = latest_merger.outputs
        pf_periods = o.get("pf_periods", [])
        pf_is = o.get("pro_forma_is", {})
        pf_cf = o.get("pro_forma_cf", {})
        for idx, p_str in enumerate(pf_periods):
            yr = int(str(p_str)[:4])
            for m_key, src in (
                ("revenue", pf_is.get("revenue", [])),
                ("ebit", pf_is.get("operating_income", [])),
                ("net_income", pf_is.get("net_income", [])),
                ("eps", pf_is.get("eps_diluted", [])),
                ("free_cash_flow", pf_cf.get("free_cash_flow", [])),
            ):
                if idx < len(src) and src[idx] is not None:
                    plan_by_key[(m_key, yr)] = float(src[idx])

    rows = []
    for a in actuals:
        plan_val = plan_by_key.get((a.metric.lower(), a.period_end.year))
        variance = (a.value - plan_val) if plan_val is not None else None
        rows.append(
            {
                "metric": a.metric,
                "period_end": a.period_end,
                "period_type": a.period_type,
                "actual": a.value,
                "currency": a.currency,
                "source": a.source,
                "source_ref": a.source_ref,
                "plan": plan_val,
                "variance": variance,
                "tracked": plan_val is not None,
            }
        )
    return {
        "deal_id": deal_id,
        "rows": rows,
        "note": (
            "Plan values match the latest pro forma merger model by metric and fiscal year; "
            "untracked rows are shown explicitly rather than as zero variance."
        ),
    }


@router.get("/{deal_id}/attribution")
def value_creation_attribution(
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Post-merger value creation attribution separating realized vs expected."""
    _get_deal(db, user, deal_id)
    synergies = list(
        db.scalars(select(SynergyRecord).where(SynergyRecord.deal_id == deal_id)).all()
    )
    projects = list(
        db.scalars(select(IntegrationProject).where(IntegrationProject.deal_id == deal_id)).all()
    )

    cost_exp = sum(
        s.expected_value
        for s in synergies
        if s.synergy_type in ("cost", "procurement", "technology", "operational")
    )
    cost_real = sum(
        s.realized_value
        for s in synergies
        if s.synergy_type in ("cost", "procurement", "technology", "operational")
    )
    rev_exp = sum(s.expected_value for s in synergies if s.synergy_type == "revenue")
    rev_real = sum(s.realized_value for s in synergies if s.synergy_type == "revenue")
    fin_exp = sum(s.expected_value for s in synergies if s.synergy_type == "financing")
    fin_real = sum(s.realized_value for s in synergies if s.synergy_type == "financing")

    impl_cost_est = sum(p.budget for p in projects) + sum(s.implementation_cost for s in synergies)
    impl_cost_act = sum(p.actual_cost for p in projects) + sum(
        s.implementation_cost for s in synergies
    )

    # Pull LBO debt paydown & EBITDA growth attribution if an LBO run exists
    latest_lbo = db.scalars(
        select(ModelRun)
        .where(ModelRun.deal_id == deal_id, ModelRun.model_kind == "lbo")
        .order_by(ModelRun.created_at.desc())
    ).first()
    lbo_attr = (
        latest_lbo.outputs.get("attribution")
        if (latest_lbo and isinstance(latest_lbo.outputs, dict))
        else None
    )

    components = [
        {
            "driver": "Cost & operational synergies",
            "expected": cost_exp,
            "realized": cost_real,
            "kind": "synergy",
        },
        {
            "driver": "Revenue synergies",
            "expected": rev_exp,
            "realized": rev_real,
            "kind": "synergy",
        },
        {
            "driver": "Financing / tax synergies",
            "expected": fin_exp,
            "realized": fin_real,
            "kind": "synergy",
        },
        {
            "driver": "Integration & implementation cost",
            "expected": -impl_cost_est,
            "realized": -impl_cost_act,
            "kind": "cost",
        },
    ]
    return {
        "deal_id": deal_id,
        "components": components,
        "total_expected_net_value": (cost_exp + rev_exp + fin_exp) - impl_cost_est,
        "total_realized_net_value": (cost_real + rev_real + fin_real) - impl_cost_act,
        "lbo_attribution": lbo_attr,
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
