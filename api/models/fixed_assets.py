"""api/models/fixed_assets.py — Fixed assets register and depreciation."""

from __future__ import annotations

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from api.models.base import Base, new_uuid, utcnow

ASSET_CATEGORIES = (
    "Land", "Building", "Plant & Machinery", "Vehicle",
    "Furniture & Fixtures", "Computer & IT", "Office Equipment", "Other",
)
DEPRECIATION_METHODS = ("SLM", "WDV")  # Straight-Line, Written-Down Value
ASSET_STATUSES = ("Active", "Disposed", "Written Off")


class FixedAsset(Base):
    __tablename__ = "fixed_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(String(36), ForeignKey("branches.id"), nullable=False)

    asset_code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, default="Other")
    purchase_date: Mapped[str] = mapped_column(String(10), nullable=False)
    purchase_cost: Mapped[float] = mapped_column(Float, nullable=False)
    useful_life_months: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    depreciation_method: Mapped[str] = mapped_column(String(5), nullable=False, default="SLM")
    salvage_value: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    accumulated_depreciation: Mapped[float] = mapped_column(Float, nullable=False, default=0)

    status: Mapped[str] = mapped_column(String(15), nullable=False, default="Active")
    disposal_date: Mapped[str | None] = mapped_column(String(10))
    disposal_value: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50))


class AssetDepreciation(Base):
    __tablename__ = "asset_depreciation"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    asset_id: Mapped[str] = mapped_column(String(36), ForeignKey("fixed_assets.id"), nullable=False)
    financial_year_id: Mapped[str] = mapped_column(String(36), ForeignKey("financial_years.id"), nullable=False)

    period_label: Mapped[str] = mapped_column(String(50), nullable=False)
    depreciation_amount: Mapped[float] = mapped_column(Float, nullable=False)
    entry_date: Mapped[str] = mapped_column(String(10), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
