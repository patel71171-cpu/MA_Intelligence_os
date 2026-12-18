"""Company research: provider discovery, SEC ingestion, facts, metrics, red flags.

Data comes from the provenance-stamped engine layer (SEC XBRL) — never
fabricated. Non-US providers are stubbed with an explicit
``NotImplementedError`` (HTTP 501) rather than inventing figures.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api._workspace import require_workspace
from backend.app.config import get_settings
from backend.app.database import get_db
from backend.app.models import (
    Company,
    Filing,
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
# Providers
# ---------------------------------------------------------------------------
@router.get("/providers")
def providers_catalog(user: User = Depends(get_current_user)) -> list[dict[str, Any]]:
    """List available financial data providers and jurisdiction stubs."""
    from src.providers import list_providers

    return [
        {
            "id": p.id,
            "name": p.name,
            "jurisdictions": list(p.jurisdictions),
            "available": p.available,
            "offline_capable": p.offline_capable,
            "notes": p.notes,
        }
        for p in list_providers()
    ]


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


@router.post("/companies/{company_id}/ingest")
def ingest_company_data(
    company_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Ingest normalized XBRL facts, filings, and derived historical metrics
    using the company's configured data provider.
    """
    from src.providers import CompanyRef, get_provider
    from src.research import compute_historical_metrics
    from src.schema import STATEMENT_OF

    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found")
    require_workspace(db, user, company.workspace_id)

    settings = get_settings()
    try:
        provider = get_provider(company.provider or "sec_edgar", offline=settings.offline_mode)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    ref = CompanyRef(ticker=company.ticker, cik=company.cik, country=company.country)
    try:
        norm = provider.financial_statements(ref)
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"No offline SEC fixture found for ticker {company.ticker!r}: {exc}",
        ) from exc

    if norm.company.cik and not company.cik:
        company.cik = norm.company.cik
    if norm.company.name and (not company.name or company.name == company.ticker):
        company.name = norm.company.name
    if norm.company.sic and not company.industry:
        company.industry = f"SIC {norm.company.sic}"

    # Clear & re-populate facts/metrics idempotently so re-ingestion updates cleanly.
    for old_f in db.scalars(
        select(FinancialFact).where(FinancialFact.company_id == company_id)
    ).all():
        db.delete(old_f)
    for old_m in db.scalars(
        select(FinancialMetric).where(FinancialMetric.company_id == company_id)
    ).all():
        db.delete(old_m)
    for old_fil in db.scalars(select(Filing).where(Filing.company_id == company_id)).all():
        db.delete(old_fil)
    db.flush()

    # Record filings discovered from fixture or provider
    filing_by_acc: dict[str, Filing] = {}
    try:
        filings_list = provider.filings(ref)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Filing index unavailable for {company.ticker!r}: {exc}",
        ) from exc

    for fref in filings_list[:60]:
        if fref.accession in filing_by_acc:
            continue
        row_fil = Filing(
            company_id=company_id,
            form=fref.form,
            accession=fref.accession,
            filed=fref.filed,
            period_end=fref.report_date,
            source_url=fref.url,
            title=f"{fref.form} ({fref.filed.isoformat()})",
        )
        db.add(row_fil)
        filing_by_acc[fref.accession] = row_fil
    db.flush()

    # Persist normalized facts with full provenance
    seen_facts: set[tuple[str, date | None, date, str]] = set()
    fact_rows: list[FinancialFact] = []
    for fact in norm.facts.values():
        li = fact.line_item
        stmt_name = STATEMENT_OF.get(li)
        stmt_str = stmt_name.value if stmt_name is not None else "income_statement"
        acc = fact.provenance.accession or ""
        key = (li.value, fact.period.start, fact.period.end, acc)
        if key in seen_facts:
            continue
        seen_facts.add(key)

        if acc and acc not in filing_by_acc and fact.provenance.filed:
            fil_row = Filing(
                company_id=company_id,
                form=fact.provenance.form or "XBRL",
                accession=acc,
                filed=fact.provenance.filed,
                period_end=fact.period.end,
                source_url="",
                title=f"{fact.provenance.form or 'Filing'} ({acc})",
            )
            db.add(fil_row)
            db.flush()
            filing_by_acc[acc] = fil_row

        fil_obj = filing_by_acc.get(acc)
        ff = FinancialFact(
            company_id=company_id,
            filing_id=fil_obj.id if fil_obj else None,
            line_item=li.value,
            statement=stmt_str,
            period_type=fact.period.ptype.value,
            period_start=fact.period.start,
            period_end=fact.period.end,
            value=float(fact.value),
            currency=company.currency or "USD",
            unit=fact.provenance.unit.value,
            value_kind="reported_fact",
            xbrl_tag=fact.provenance.xbrl_tag,
            accession=acc or None,
            form=fact.provenance.form,
            filed=fact.provenance.filed,
            source_url=fil_obj.source_url if fil_obj else None,
            extraction_method="xbrl_companyfacts",
            validation_status="verified",
        )
        db.add(ff)
        fact_rows.append(ff)
    db.flush()

    # Compute derived historical metrics
    derived = compute_historical_metrics(fact_rows)
    seen_metrics: set[tuple[str, date]] = set()
    metric_count = 0
    for rec in derived:
        mk = (rec.metric, rec.period_end)
        if mk in seen_metrics:
            continue
        seen_metrics.add(mk)
        db.add(
            FinancialMetric(
                company_id=company_id,
                metric=rec.metric,
                period_end=rec.period_end,
                value=rec.value,
                unit=rec.unit,
                formula=rec.formula,
                inputs=rec.inputs,
                value_kind="derived_metric",
            )
        )
        metric_count += 1
    db.flush()

    return {
        "company_id": company.id,
        "ticker": company.ticker,
        "cik": company.cik,
        "provider": company.provider,
        "filings_ingested": len(filing_by_acc),
        "facts_ingested": len(fact_rows),
        "metrics_computed": metric_count,
    }


@router.get("/companies/{company_id}/filings")
def company_filings(
    company_id: str,
    form: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found")
    require_workspace(db, user, company.workspace_id)
    stmt = select(Filing).where(Filing.company_id == company_id)
    if form:
        stmt = stmt.where(Filing.form == form)
    rows = db.scalars(stmt.order_by(Filing.filed.desc())).all()
    return [
        {
            "id": r.id,
            "form": r.form,
            "accession": r.accession,
            "filed": r.filed,
            "period_end": r.period_end,
            "source_url": r.source_url,
            "title": r.title,
            "has_text": bool(r.document_text),
        }
        for r in rows
    ]


@router.get("/companies/{company_id}/statements")
def company_statements(
    company_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Assemble Income Statement, Balance Sheet, and Cash Flow grids."""
    from src.research import build_statement_grid

    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found")
    require_workspace(db, user, company.workspace_id)
    facts = list(
        db.scalars(select(FinancialFact).where(FinancialFact.company_id == company_id)).all()
    )
    grid = build_statement_grid(facts)
    return {
        "company_id": company.id,
        "ticker": company.ticker,
        "currency": company.currency,
        **grid,
    }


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
        flag.setdefault("company_id", company_id)
        row = RedFlag(**flag)
        db.add(row)
        created.append(row)
    db.flush()
    return created
