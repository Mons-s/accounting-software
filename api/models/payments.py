"""Payments: PaymentReceipt, PaymentAllocation, PaymentDisbursement."""

from __future__ import annotations

from sqlalchemy import Float, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base, new_uuid, utcnow


class PaymentReceipt(Base):
    """Payment received from a client (replaces advance_payments + payments_received from v1)."""
    __tablename__ = "payment_receipts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(String(36), ForeignKey("branches.id"), nullable=False)
    client_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("clients.id"))
    receipt_date: Mapped[str] = mapped_column(String(10), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    payment_mode: Mapped[str] = mapped_column(String(20), nullable=False)  # cash | upi | card | bank_transfer | cheque
    reference: Mapped[str | None] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50))

    allocations: Mapped[list["PaymentAllocation"]] = relationship(back_populates="receipt")


class PaymentAllocation(Base):
    """Links a receipt to one or more invoices (partial payment support)."""
    __tablename__ = "payment_allocations"
    __table_args__ = (UniqueConstraint("receipt_id", "invoice_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    receipt_id: Mapped[str] = mapped_column(String(36), ForeignKey("payment_receipts.id"), nullable=False)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id"), nullable=False)
    allocated_amount: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)

    receipt: Mapped["PaymentReceipt"] = relationship(back_populates="allocations")


class PaymentDisbursement(Base):
    """Payment made to a vendor."""
    __tablename__ = "payment_disbursements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(String(36), ForeignKey("branches.id"), nullable=False)
    vendor_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("vendors.id"))
    payment_date: Mapped[str] = mapped_column(String(10), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    payment_mode: Mapped[str] = mapped_column(String(20), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(100))
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50))
