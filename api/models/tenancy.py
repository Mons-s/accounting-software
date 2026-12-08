"""Tenancy hierarchy: Organisation → LegalEntity → GstRegistration →
Branch → Warehouse → User / UserBranchRole / Terminal."""

from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base, new_uuid, utcnow


class Organisation(Base):
    __tablename__ = "organisations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)

    legal_entities: Mapped[list["LegalEntity"]] = relationship(back_populates="organisation")


class LegalEntity(Base):
    __tablename__ = "legal_entities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), ForeignKey("organisations.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(30), nullable=False)  # proprietorship | partnership | pvt_ltd | llp | trust
    pan: Mapped[str | None] = mapped_column(String(10))
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50))

    organisation: Mapped["Organisation"] = relationship(back_populates="legal_entities")
    gst_registrations: Mapped[list["GstRegistration"]] = relationship(back_populates="legal_entity")
    branches: Mapped[list["Branch"]] = relationship(back_populates="legal_entity")


class GstRegistration(Base):
    __tablename__ = "gst_registrations"
    __table_args__ = (UniqueConstraint("org_id", "gstin"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    legal_entity_id: Mapped[str] = mapped_column(String(36), ForeignKey("legal_entities.id"), nullable=False)
    gstin: Mapped[str] = mapped_column(String(15), nullable=False)
    trade_name: Mapped[str | None] = mapped_column(Text)
    state_code: Mapped[str] = mapped_column(String(2), nullable=False)
    registration_type: Mapped[str] = mapped_column(String(20), nullable=False, default="regular")
    is_active: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)

    legal_entity: Mapped["LegalEntity"] = relationship(back_populates="gst_registrations")
    branches: Mapped[list["Branch"]] = relationship(back_populates="gst_registration")


class Branch(Base):
    __tablename__ = "branches"
    __table_args__ = (UniqueConstraint("org_id", "code"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    legal_entity_id: Mapped[str] = mapped_column(String(36), ForeignKey("legal_entities.id"), nullable=False)
    gst_registration_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("gst_registrations.id"))
    name: Mapped[str] = mapped_column(Text, nullable=False)
    code: Mapped[str] = mapped_column(String(10), nullable=False)
    address: Mapped[str | None] = mapped_column(Text)
    is_head_office: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50))

    legal_entity: Mapped["LegalEntity"] = relationship(back_populates="branches")
    gst_registration: Mapped["GstRegistration | None"] = relationship(back_populates="branches")
    warehouses: Mapped[list["Warehouse"]] = relationship(back_populates="branch")
    user_roles: Mapped[list["UserBranchRole"]] = relationship(back_populates="branch")
    terminals: Mapped[list["Terminal"]] = relationship(back_populates="branch")


class Warehouse(Base):
    __tablename__ = "warehouses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(String(36), ForeignKey("branches.id"), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    is_default: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50))

    branch: Mapped["Branch"] = relationship(back_populates="warehouses")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("org_id", "email"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(20))
    password_hash: Mapped[str | None] = mapped_column(Text)
    supabase_uid: Mapped[str | None] = mapped_column(String(36))
    is_active: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)

    branch_roles: Mapped[list["UserBranchRole"]] = relationship(back_populates="user")


class UserBranchRole(Base):
    __tablename__ = "user_branch_roles"
    __table_args__ = (UniqueConstraint("user_id", "branch_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(String(36), ForeignKey("branches.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(30), nullable=False)  # owner | accountant | branch_manager | cashier | stock_manager | viewer
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)

    user: Mapped["User"] = relationship(back_populates="branch_roles")
    branch: Mapped["Branch"] = relationship(back_populates="user_roles")


class Terminal(Base):
    __tablename__ = "terminals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(String(36), ForeignKey("branches.id"), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    printer_config: Mapped[str | None] = mapped_column(Text)  # JSON
    scanner_config: Mapped[str | None] = mapped_column(Text)  # JSON
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50))

    branch: Mapped["Branch"] = relationship(back_populates="terminals")
