"""api/models/audit.py — Immutable audit trail for security-sensitive operations.

Rows are APPEND-ONLY: never UPDATE or DELETE them.
"""
from __future__ import annotations

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from api.models.base import Base, new_uuid, utcnow


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    user_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), nullable=False)

    # What happened — e.g. "invoice.confirmed", "fy.locked", "login.success"
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)

    # What was affected
    entity_type: Mapped[str | None] = mapped_column(String(50))   # "invoice" | "purchase" | ...
    entity_id: Mapped[str | None] = mapped_column(String(36))

    # JSON blob for extra context (old_status, new_status, amount, etc.)
    meta: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    # NO updated_at / deleted_at — append-only
