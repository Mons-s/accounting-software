"""Shared SQLAlchemy base and common column helpers."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Text, func
from sqlalchemy.orm import DeclarativeBase, mapped_column, MappedColumn


def new_uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class Base(DeclarativeBase):
    pass


# Type aliases used across models
UUIDStr = str  # TEXT column holding a UUID string
