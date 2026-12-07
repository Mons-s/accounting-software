"""Sales: Invoice, InvoiceItem, CreditNote, RecurringInvoice."""

from __future__ import annotations

from sqlalchemy import Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base, new_uuid, utcnow


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("org_id", "gst_registration_id", "financial_year_id", "invoice_number"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(String(36), ForeignKey("branches.id"), nullable=False)
    gst_registration_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("gst_registrations.id"))
    financial_year_id: Mapped[str] = mapped_column(String(36), ForeignKey("financial_years.id"), nullable=False)
    client_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("clients.id"))
    invoice_number: Mapped[str | None] = mapped_column(String(30))  # NULL until confirmed
    invoice_date: Mapped[str] = mapped_column(String(10), nullable=False)
    due_date: Mapped[str | None] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    invoice_type: Mapped[str] = mapped_column(String(30), nullable=False, default="tax_invoice")
    supply_type: Mapped[str] = mapped_column(String(10), nullable=False, default="b2b")
    place_of_supply: Mapped[str | None] = mapped_column(String(2))
    subtotal: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    discount_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    taxable_value: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    cgst_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    sgst_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    igst_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    cess_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    round_off: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    total_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    paid_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    terminal_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("terminals.id"))
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50))

    items: Mapped[list["InvoiceItem"]] = relationship(back_populates="invoice")


class InvoiceItem(Base):
    __tablename__ = "invoice_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id"), nullable=False)
    product_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("products.id"))
    description: Mapped[str] = mapped_column(Text, nullable=False)
    hsn_code: Mapped[str | None] = mapped_column(String(10))
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False, default="pcs")
    unit_price: Mapped[float] = mapped_column(Float, nullable=False)
    discount_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    taxable_value: Mapped[float] = mapped_column(Float, nullable=False)
    gst_rate: Mapped[float] = mapped_column(Float, nullable=False)
    cgst_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    sgst_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    igst_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    cgst_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    sgst_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    igst_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    total_amount: Mapped[float] = mapped_column(Float, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)

    invoice: Mapped["Invoice"] = relationship(back_populates="items")


class CreditNote(Base):
    __tablename__ = "credit_notes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(String(36), ForeignKey("branches.id"), nullable=False)
    gst_registration_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("gst_registrations.id"))
    financial_year_id: Mapped[str] = mapped_column(String(36), ForeignKey("financial_years.id"), nullable=False)
    client_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("clients.id"))
    original_invoice_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("invoices.id"))
    note_number: Mapped[str | None] = mapped_column(String(30))
    note_date: Mapped[str] = mapped_column(String(10), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    total_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    cgst_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    sgst_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    igst_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50))


class RecurringInvoice(Base):
    __tablename__ = "recurring_invoices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(String(36), ForeignKey("branches.id"), nullable=False)
    client_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("clients.id"))
    description: Mapped[str] = mapped_column(Text, nullable=False)
    frequency: Mapped[str] = mapped_column(String(20), nullable=False)  # monthly | weekly | quarterly | custom
    next_due: Mapped[str] = mapped_column(String(10), nullable=False)
    total_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    is_active: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
