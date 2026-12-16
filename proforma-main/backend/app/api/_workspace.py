"""Workspace helpers shared by routers."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import Organization, OrganizationMember, User, Workspace


def user_organizations(db: Session, user: User) -> list[Organization]:
    rows = db.scalars(
        select(Organization)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(OrganizationMember.user_id == user.id)
    ).all()
    return list(rows)


def user_workspaces(db: Session, user: User) -> list[Workspace]:
    org_ids = [o.id for o in user_organizations(db, user)]
    if not org_ids:
        return []
    rows = db.scalars(
        select(Workspace)
        .where(Workspace.organization_id.in_(org_ids))
        .order_by(Workspace.created_at)
    ).all()
    return list(rows)


def get_workspace(db: Session, user: User, workspace_id: str) -> Workspace:
    ws = db.get(Workspace, workspace_id)
    if ws is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    allowed = {w.id for w in user_workspaces(db, user)}
    if ws.id not in allowed:
        raise HTTPException(status_code=403, detail="Not a member of this workspace")
    return ws


def require_workspace(db: Session, user: User, workspace_id: str | None) -> Workspace:
    """Resolve an explicit id, or fall back to the user's first workspace."""
    workspaces = user_workspaces(db, user)
    if workspace_id:
        return get_workspace(db, user, workspace_id)
    if not workspaces:
        raise HTTPException(status_code=400, detail="No workspace available")
    return workspaces[0]
