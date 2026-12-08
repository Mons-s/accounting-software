"""api/models/shifts.py — Cash shift management."""

from __future__ import annotations

from sqlalchemy import Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from api.models.base import Base, new_uuid, utcnow


class Shift(Base):
    __tablename__ = "shifts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(String(36), ForeignKey("branches.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)

    opened_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    closed_at: Mapped[str | None] = mapped_column(String(50))

    opening_cash: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    closing_cash: Mapped[float | None] = mapped_column(Float)
    expected_cash: Mapped[float | None] = mapped_column(Float)
    sales_total: Mapped[float | None] = mapped_column(Float)
    discrepancy: Mapped[float | None] = mapped_column(Float)

    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="open")  # open | closed

    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
