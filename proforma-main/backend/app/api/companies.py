"""Company research: profiles, historical facts, derived metrics, red flags.

Data comes from the provenance-stamped engine layer (SEC XBRL) — never
fabricated. Non-US providers are stubbed with an explicit
``NotImplementedError`` rather than inventing figures.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api._workspace import require_workspace
from backend.app.database import get_db
from backend.app.models import (
    Company,
    FinancialFact,
    FinancialMetric,
    RedFlag,
    User,
    Workspace,
)
from backend.app.schemas import (
    CompanyCreate,
    CompanyOut,
    FactOut,
    MetricOut,
    RedFlagOut,
    WorkspaceCreate,
    WorkspaceOut,
)
from backend.app.security import get_current_user

router = APIRouter(tags=["companies"])


# ---------------------------------------------------------------------------
# Workspaces
# ---------------------------------------------------------------------------
@router.get("/workspaces", response_model=list[WorkspaceOut])
def list_workspaces(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from backend.app.api._workspace import user_workspaces

    return user_workspaces(db, user)


@router.post("/workspaces", response_model=WorkspaceOut, status_code=201)
def create_workspace(
    payload: WorkspaceCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from backend.app.api._workspace import user_organizations

    orgs = user_organizations(db, user)
    if not orgs:
        raise HTTPException(status_code=400, detail="User has no organization")
    ws = Workspace(
        organization_id=orgs[0].id,
        name=payload.name,
        description=payload.description,
        currency=payload.currency,
        created_by=user.id,
    )
    db.add(ws)
    db.flush()
    return ws


# ---------------------------------------------------------------------------
# Companies
# ---------------------------------------------------------------------------
@router.get("/workspaces/{workspace_id}/companies", response_model=list[CompanyOut])
def list_companies(
    workspace_id: str,
    q: str | None = Query(None, description="ticker/name substring filter"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_workspace(db, user, workspace_id)
    stmt = select(Company).where(Company.workspace_id == workspace_id)
    if q:
        like = f"%{q.strip().upper()}%"
        stmt = stmt.where((Company.ticker.ilike(like)) | (Company.name.ilike(f"%{q.strip()}%")))
    return list(db.scalars(stmt.order_by(Company.ticker)).all())


@router.post(
    "/workspaces/{workspace_id}/companies",
    response_model=CompanyOut,
    status_code=201,
)
def create_company(
    workspace_id: str,
    payload: CompanyCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_workspace(db, user, workspace_id)
    company = Company(workspace_id=workspace_id, **payload.model_dump())
    db.add(company)
    db.flush()
    return company


@router.get("/companies/{company_id}/facts", response_model=list[FactOut])
def company_facts(
    company_id: str,
    line_item: str | None = None,
    since: date | None = None,
    limit: int = Query(500, ge=1, le=5000),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found")
    require_workspace(db, user, company.workspace_id)
    stmt = select(FinancialFact).where(FinancialFact.company_id == company_id)
    if line_item:
        stmt = stmt.where(FinancialFact.line_item == line_item)
    if since:
        stmt = stmt.where(FinancialFact.period_end >= since)
    rows = db.scalars(
        stmt.order_by(FinancialFact.line_item, FinancialFact.period_end).limit(limit)
    ).all()
    return list(rows)


@router.get("/companies/{company_id}/metrics", response_model=list[MetricOut])
def company_metrics(
    company_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found")
    require_workspace(db, user, company.workspace_id)
    rows = db.scalars(
        select(FinancialMetric)
        .where(FinancialMetric.company_id == company_id)
        .order_by(FinancialMetric.metric, FinancialMetric.period_end)
    ).all()
    return list(rows)


@router.get("/companies/{company_id}/redflags", response_model=list[RedFlagOut])
def company_redflags(
    company_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found")
    require_workspace(db, user, company.workspace_id)
    rows = db.scalars(
        select(RedFlag).where(RedFlag.company_id == company_id).order_by(RedFlag.flagged_at.desc())
    ).all()
    return list(rows)


@router.post("/companies/{company_id}/redflags/analyze", response_model=list[RedFlagOut])
def analyze_redflags(
    company_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Run the deterministic red-flag detector over stored facts and persist.

    Analytical warning signals only — never a conclusion of fraud.
    """
    from backend.app.services.quality import detect_red_flags

    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found")
    require_workspace(db, user, company.workspace_id)

    facts = list(
        db.scalars(select(FinancialFact).where(FinancialFact.company_id == company_id)).all()
    )
    # Replace previous run for this company (idempotent re-analysis).
    for old in db.scalars(select(RedFlag).where(RedFlag.company_id == company_id)).all():
        db.delete(old)
    db.flush()

    created: list[RedFlag] = []
    for flag in detect_red_flags(company_id, facts):
        row = RedFlag(**flag)
        db.add(row)
        created.append(row)
    db.flush()
    return created
