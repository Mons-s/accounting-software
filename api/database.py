"""
SQLAlchemy 2 async engine and session factory.

Supports SQLite (local offline) and PostgreSQL (Supabase cloud).
The URL is selected at startup:
  - sqlite+aiosqlite:///./accounting.db  (default, offline)
  - postgresql+asyncpg://...             (when BIVAULT_DB_URL is set)
"""

from __future__ import annotations

import os
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

_DEFAULT_SQLITE_URL = "sqlite+aiosqlite:///./bivault_api.db"

_db_url = os.environ.get("BIVAULT_DB_URL", _DEFAULT_SQLITE_URL)

_connect_args: dict = {}
if _db_url.startswith("sqlite"):
    # SQLite: enforce foreign keys on every connection
    _connect_args = {"check_same_thread": False}

engine = create_async_engine(
    _db_url,
    connect_args=_connect_args,
    echo=os.environ.get("BIVAULT_SQL_ECHO", "0") == "1",
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: yields an async DB session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    """Create all tables (dev/test only — production uses Alembic)."""
    from api.models.base import Base  # noqa: PLC0415

    async with engine.begin() as conn:
        if _db_url.startswith("sqlite"):
            await conn.execute(
                __import__("sqlalchemy").text("PRAGMA foreign_keys = ON")
            )
        await conn.run_sync(Base.metadata.create_all)
