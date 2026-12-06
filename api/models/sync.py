"""Offline sync infrastructure: SyncDevice, SyncLog."""

from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from api.models.base import Base, new_uuid, utcnow


class SyncDevice(Base):
    """One row per device that has ever synced this org's data."""
    __tablename__ = "sync_devices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    device_name: Mapped[str | None] = mapped_column(Text)
    platform: Mapped[str | None] = mapped_column(String(10))  # windows | macos | web
    last_seen_at: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)


class SyncLog(Base):
    """Records every local write; used to push only changed rows to Supabase."""
    __tablename__ = "sync_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    table_name: Mapped[str] = mapped_column(String(50), nullable=False)
    row_id: Mapped[str] = mapped_column(String(36), nullable=False)
    operation: Mapped[str] = mapped_column(String(15), nullable=False)  # insert | update | soft_delete
    device_id: Mapped[str] = mapped_column(String(36), nullable=False)
    synced_at: Mapped[str | None] = mapped_column(String(50))  # NULL = pending sync to cloud
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
