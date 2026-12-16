"""Deal CRUD, assumption versioning and bundle retrieval."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api._workspace import get_workspace, require_workspace
from backend.app.database import get_db
from backend.app.models import (
    AuditLog,
    Deal,
    DealAssumption,
    ModelRun,
    User,
)
from backend.app.schemas import (
    AssumptionIn,
    AssumptionOut,
    DealCreate,
    DealOut,
    DealUpdate,
    ModelRunOut,
)
from backend.app.security import get_current_user

router = APIRouter(prefix="/deals", tags=["deals"])


def _audit(db: Session, user: User, action: str, entity_id: str, detail: Any) -> None:
    db.add(
        AuditLog(
            user_id=user.id,
            action=action,
            entity_type="deal",
            entity_id=entity_id,
            detail=detail,
        )
    )


@router.get("", response_model=list[DealOut])
def list_deals(
    workspace_id: str | None = None,
    stage: str | None = None,
    q: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from backend.app.api._workspace import user_workspaces

    if workspace_id:
        require_workspace(db, user, workspace_id)
        ws_ids = [workspace_id]
    else:
        ws_ids = [w.id for w in user_workspaces(db, user)]
    if not ws_ids:
        return []

    stmt = select(Deal).where(Deal.workspace_id.in_(ws_ids))
    if stage:
        stmt = stmt.where(Deal.stage == stage)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(Deal.name.ilike(like))
    return list(db.scalars(stmt.order_by(Deal.updated_at.desc())).all())


@router.post("", response_model=DealOut, status_code=201)
def create_deal(
    payload: DealCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_workspace(db, user, payload.workspace_id)
    data = payload.model_dump()
    deal = Deal(**data, created_by=user.id)
    db.add(deal)
    db.flush()
    _audit(db, user, "deal.create", deal.id, {"name": deal.name, "mode": deal.mode})
    return deal


@router.get("/{deal_id}", response_model=DealOut)
def read_deal(
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deal = _get_deal(db, user, deal_id)
    return deal


@router.patch("/{deal_id}", response_model=DealOut)
def update_deal(
    deal_id: str,
    payload: DealUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deal = _get_deal(db, user, deal_id)
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(deal, key, value)
    db.flush()
    _audit(db, user, "deal.update", deal_id, changes)
    return deal


@router.delete("/{deal_id}", status_code=204)
def delete_deal(
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deal = _get_deal(db, user, deal_id)
    db.delete(deal)
    _audit(db, user, "deal.delete", deal_id, None)


@router.post("/{deal_id}/clone", response_model=DealOut, status_code=201)
def clone_deal(
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Duplicate a deal with its assumptions (for scenario comparison)."""
    src = _get_deal(db, user, deal_id)
    copy = Deal(
        workspace_id=src.workspace_id,
        name=f"{src.name} (copy)",
        mode=src.mode,
        acquirer_ticker=src.acquirer_ticker,
        target_ticker=src.target_ticker,
        acquirer_company_id=src.acquirer_company_id,
        target_company_id=src.target_company_id,
        announce_date=src.announce_date,
        close_date=src.close_date,
        currency=src.currency,
        strategic_rationale=src.strategic_rationale,
        regulatory_risk=src.regulatory_risk,
        integration_complexity=src.integration_complexity,
        created_by=user.id,
    )
    db.add(copy)
    db.flush()
    for a in src.assumptions:
        db.add(
            DealAssumption(
                deal_id=copy.id,
                key=a.key,
                value=a.value,
                text_value=a.text_value,
                unit=a.unit,
                version=1,
                rationale=a.rationale,
                source=a.source,
                is_disclosed=a.is_disclosed,
                value_kind=a.value_kind,
            )
        )
    db.flush()
    _audit(db, user, "deal.clone", copy.id, {"from": deal_id})
    return copy


# ---------------------------------------------------------------------------
# Assumptions (versioned)
# ---------------------------------------------------------------------------
@router.get("/{deal_id}/assumptions", response_model=list[AssumptionOut])
def list_assumptions(
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_deal(db, user, deal_id)
    rows = db.scalars(
        select(DealAssumption)
        .where(DealAssumption.deal_id == deal_id)
        .order_by(DealAssumption.key, DealAssumption.version.desc())
    ).all()
    # Only expose the latest version of each key.
    seen: set[str] = set()
    latest = []
    for row in rows:
        if row.key in seen:
            continue
        seen.add(row.key)
        latest.append(row)
    return latest


@router.put("/{deal_id}/assumptions", response_model=list[AssumptionOut])
def upsert_assumptions(
    deal_id: str,
    payloads: list[AssumptionIn],
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Write assumptions, bumping version so history is never destroyed."""
    _get_deal(db, user, deal_id)
    for p in payloads:
        current = db.scalars(
            select(DealAssumption)
            .where(DealAssumption.deal_id == deal_id, DealAssumption.key == p.key)
            .order_by(DealAssumption.version.desc())
        ).first()
        next_version = (current.version + 1) if current else 1
        if (
            current is not None
            and current.value == p.value
            and (current.text_value == p.text_value)
        ):
            continue  # no-op write
        db.add(
            DealAssumption(
                deal_id=deal_id,
                key=p.key,
                value=p.value,
                text_value=p.text_value,
                unit=p.unit,
                version=next_version,
                rationale=p.rationale,
                source=p.source,
                is_disclosed=p.is_disclosed,
                value_kind="reported_fact" if p.is_disclosed else "assumption",
            )
        )
    db.flush()
    _audit(
        db,
        user,
        "assumptions.update",
        deal_id,
        {"keys": [p.key for p in payloads]},
    )
    return list_assumptions(deal_id, user=user, db=db)


# ---------------------------------------------------------------------------
# Model runs
# ---------------------------------------------------------------------------
@router.get("/{deal_id}/models", response_model=list[ModelRunOut])
def list_model_runs(
    deal_id: str,
    model_kind: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_deal(db, user, deal_id)
    stmt = select(ModelRun).where(ModelRun.deal_id == deal_id)
    if model_kind:
        stmt = stmt.where(ModelRun.model_kind == model_kind)
    return list(db.scalars(stmt.order_by(ModelRun.created_at.desc()).limit(50)).all())


@router.get("/{deal_id}/bundle")
def get_bundle(
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the deterministic engine bundle summary for this deal.

    The engine bundle is built from committed SEC fixtures for the historical
    benchmark deals; hypothetical deals expose their stored assumptions and
    model runs instead of a fabricated bundle.
    """
    from backend.app.engine_bridge import (
        EngineUnavailable,
        build_historical_bundle,
        engine_summary_to_dict,
        run_invariants,
        summarize_bundle,
    )

    deal = _get_deal(db, user, deal_id)

    if deal.mode == "historical":
        try:
            bundle = build_historical_bundle(precedents_csv="data/curated/precedents_software.csv")
        except EngineUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        summary = summarize_bundle(bundle)
        invariants = run_invariants(bundle)
        return {
            "deal_id": deal.id,
            "mode": "historical",
            "source": "SEC EDGAR committed fixtures (offline)",
            "bundle": engine_summary_to_dict(summary),
            "invariants": invariants,
        }

    # Hypothetical: assemble from stored assumptions + latest model run.
    assumptions = {
        a.key: (a.value if a.value is not None else a.text_value) for a in deal.assumptions
    }
    latest = db.scalars(
        select(ModelRun).where(ModelRun.deal_id == deal.id).order_by(ModelRun.created_at.desc())
    ).first()
    return {
        "deal_id": deal.id,
        "mode": "hypothetical",
        "source": "user-provided assumptions",
        "assumptions": assumptions,
        "latest_model": ModelRunOut.model_validate(latest).model_dump(mode="json")
        if latest
        else None,
        "bundle": None,
        "invariants": None,
    }


def _get_deal(db: Session, user: User, deal_id: str) -> Deal:
    deal = db.get(Deal, deal_id)
    if deal is None:
        raise HTTPException(status_code=404, detail="Deal not found")
    # A deal the caller cannot see is reported as not found rather than
    # forbidden, so resource IDs cannot be probed for existence.
    try:
        get_workspace(db, user, deal.workspace_id)
    except HTTPException as exc:
        if exc.status_code == 403:
            raise HTTPException(status_code=404, detail="Deal not found") from exc
        raise
    return deal
