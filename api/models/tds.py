"""api/models/tds.py — TDS (Tax Deducted at Source) entries."""

from __future__ import annotations

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from api.models.base import Base, new_uuid, utcnow


class TDSEntry(Base):
    __tablename__ = "tds_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(String(36), ForeignKey("branches.id"), nullable=False)
    financial_year_id: Mapped[str] = mapped_column(String(36), ForeignKey("financial_years.id"), nullable=False)

    # Deductee details (denormalised for portability)
    vendor_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("vendors.id"))
    deductee_name: Mapped[str] = mapped_column(Text, nullable=False)
    deductee_pan: Mapped[str | None] = mapped_column(String(10))

    # TDS computation
    section: Mapped[str] = mapped_column(String(10), nullable=False)  # 194C, 194J, etc.
    payment_date: Mapped[str] = mapped_column(String(10), nullable=False)
    payment_amount: Mapped[float] = mapped_column(Float, nullable=False)
    tds_rate: Mapped[float] = mapped_column(Float, nullable=False)      # percentage
    tds_amount: Mapped[float] = mapped_column(Float, nullable=False)

    # Filing / deposit tracking
    challan_number: Mapped[str | None] = mapped_column(String(50))
    deposited_at: Mapped[str | None] = mapped_column(String(10))        # YYYY-MM-DD

    description: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50))
