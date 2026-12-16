"""Audit trail: append-only record of mutations and model runs."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from backend.app.api._workspace import user_workspaces
from backend.app.database import get_db
from backend.app.models import AuditLog, Deal, Report, User
from backend.app.security import get_current_user

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("")
def list_audit(
    limit: int = Query(100, ge=1, le=500),
    action: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Entries the caller is entitled to see.

    Scoped three ways: the caller's own actions, plus actions against a deal,
    report or workspace they belong to. Anything else is not returned rather
    than being redacted after the fact.
    """
    ws_ids = [w.id for w in user_workspaces(db, user)]
    if not ws_ids:
        return {"entries": [], "total": 0, "note": "No workspaces available."}

    deal_ids = list(db.scalars(select(Deal.id).where(Deal.workspace_id.in_(ws_ids))))
    report_ids = list(db.scalars(select(Report.id).where(Report.workspace_id.in_(ws_ids))))

    scope = [
        AuditLog.user_id == user.id,
        and_(AuditLog.entity_type == "deal", AuditLog.entity_id.in_(deal_ids)),
        and_(AuditLog.entity_type == "report", AuditLog.entity_id.in_(report_ids)),
        and_(AuditLog.entity_type == "workspace", AuditLog.entity_id.in_(ws_ids)),
    ]

    stmt = select(AuditLog).where(or_(*scope))
    if action:
        stmt = stmt.where(AuditLog.action == action)

    rows = db.scalars(stmt.order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return {
        "entries": [
            {
                "id": r.id,
                "action": r.action,
                "entity_type": r.entity_type,
                "entity_id": r.entity_id,
                "detail": r.detail,
                "created_at": r.created_at,
                "user_id": r.user_id,
            }
            for r in rows
        ],
        "total": len(rows),
        "note": "Append-only; entries are never edited or deleted.",
    }
