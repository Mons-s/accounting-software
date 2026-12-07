"""Reference / master data: FinancialYear, Product, Client, Vendor,
LedgerAccount, InvoiceCounter."""

from __future__ import annotations

from sqlalchemy import Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base, new_uuid, utcnow


class FinancialYear(Base):
    __tablename__ = "financial_years"
    __table_args__ = (UniqueConstraint("org_id", "legal_entity_id", "year_label"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    legal_entity_id: Mapped[str] = mapped_column(String(36), ForeignKey("legal_entities.id"), nullable=False)
    year_label: Mapped[str] = mapped_column(String(10), nullable=False)  # "2026-27"
    start_date: Mapped[str] = mapped_column(String(10), nullable=False)  # "2026-04-01"
    end_date: Mapped[str] = mapped_column(String(10), nullable=False)    # "2027-03-31"
    is_locked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("org_id", "sku"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    sku: Mapped[str | None] = mapped_column(String(100))
    barcode: Mapped[str | None] = mapped_column(String(100))
    hsn_code: Mapped[str | None] = mapped_column(String(10))
    unit: Mapped[str] = mapped_column(String(20), nullable=False, default="pcs")
    purchase_price: Mapped[float | None] = mapped_column(Float)  # admin-only — never expose to cashier
    sale_price: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    gst_rate: Mapped[float] = mapped_column(Float, nullable=False, default=18)
    is_active: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50))


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    gstin: Mapped[str | None] = mapped_column(String(15))
    pan: Mapped[str | None] = mapped_column(String(10))
    phone: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(Text)
    state_code: Mapped[str | None] = mapped_column(String(2))
    credit_limit: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50))


class Vendor(Base):
    __tablename__ = "vendors"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    gstin: Mapped[str | None] = mapped_column(String(15))
    pan: Mapped[str | None] = mapped_column(String(10))
    phone: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(Text)
    state_code: Mapped[str | None] = mapped_column(String(2))
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50))


class LedgerAccount(Base):
    """Each legal entity has its own chart of accounts."""
    __tablename__ = "ledger_accounts"
    __table_args__ = (UniqueConstraint("org_id", "legal_entity_id", "name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    legal_entity_id: Mapped[str] = mapped_column(String(36), ForeignKey("legal_entities.id"), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    account_type: Mapped[str] = mapped_column(String(20), nullable=False)  # asset | liability | equity | income | expense
    group_name: Mapped[str | None] = mapped_column(Text)
    parent_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("ledger_accounts.id"))
    opening_balance: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    is_system: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50))

    children: Mapped[list["LedgerAccount"]] = relationship("LedgerAccount")


class InvoiceCounter(Base):
    """Sequential counter per GSTIN per financial year — GST compliance."""
    __tablename__ = "invoice_counters"
    __table_args__ = (UniqueConstraint("org_id", "gst_registration_id", "financial_year_id", "series"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    gst_registration_id: Mapped[str] = mapped_column(String(36), ForeignKey("gst_registrations.id"), nullable=False)
    financial_year_id: Mapped[str] = mapped_column(String(36), ForeignKey("financial_years.id"), nullable=False)
    series: Mapped[str] = mapped_column(String(10), nullable=False, default="INV")
    last_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
