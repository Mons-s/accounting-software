"""api/routers/audit.py — Audit trail: read endpoint + write helper.

The log_event() helper is imported by other routers to record
security-sensitive operations (login, invoice confirm, FY lock, etc.).
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.audit import AuditEvent
from api.models.base import new_uuid
from api.permissions import ADMIN, require_role
from api.routers.auth import get_current_user

router = APIRouter(prefix="/audit", tags=["audit"])


# ── Write helper (imported by other routers) ──────────────────────────────────

async def log_event(
    db: AsyncSession,
    user: dict,
    action: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
    meta: dict | None = None,
) -> None:
    """Append an audit event row. Call before commit; the session flushes it."""
    db.add(AuditEvent(
        id          = new_uuid(),
        org_id      = user.get("org_id", ""),
        user_id     = user.get("sub", user.get("user_id", "")),
        user_name   = user.get("name", ""),
        role        = user.get("role", ""),
        action      = action,
        entity_type = entity_type,
        entity_id   = entity_id,
        meta        = json.dumps(meta) if meta else None,
    ))


# ── Read endpoint (ADMIN only) ────────────────────────────────────────────────

@router.get("/events")
async def list_audit_events(
    action: str | None = Query(None),
    entity_type: str | None = Query(None),
    user_id: str | None = Query(None),
    from_date: str | None = Query(None),
    to_date: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    current: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    require_role(current, ADMIN)
    org_id = current["org_id"]

    stmt = select(AuditEvent).where(AuditEvent.org_id == org_id)
    if action:
        stmt = stmt.where(AuditEvent.action == action)
    if entity_type:
        stmt = stmt.where(AuditEvent.entity_type == entity_type)
    if user_id:
        stmt = stmt.where(AuditEvent.user_id == user_id)
    if from_date:
        stmt = stmt.where(AuditEvent.created_at >= from_date)
    if to_date:
        stmt = stmt.where(AuditEvent.created_at <= to_date + "Z")  # ISO prefix compare

    stmt = stmt.order_by(AuditEvent.created_at.desc()).offset(skip).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()

    return [
        {
            "id":          r.id,
            "user_id":     r.user_id,
            "user_name":   r.user_name,
            "role":        r.role,
            "action":      r.action,
            "entity_type": r.entity_type,
            "entity_id":   r.entity_id,
            "meta":        json.loads(r.meta) if r.meta else None,
            "created_at":  r.created_at,
        }
        for r in rows
    ]
