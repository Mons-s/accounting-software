"""BIVAULT FastAPI application.

Local (offline) mode: `uvicorn api.main:app --host 127.0.0.1 --port 8765`
Cloud mode: same code pointed at Supabase Postgres via BIVAULT_DB_URL env var.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.database import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Run create_all on startup (dev/test only; production uses Alembic).
    # In production set BIVAULT_SKIP_CREATE_ALL=1 to skip.
    import os
    if os.environ.get("BIVAULT_SKIP_CREATE_ALL") != "1":
        await init_db()
    yield


app = FastAPI(
    title="BIVAULT API",
    version="0.1.0",
    description="Offline-first accounting and POS API for Indian retailers.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],  # Vite dev server
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["meta"])
async def health() -> dict[str, Any]:
    """Liveness check used by PyWebView desktop shell."""
    import os
    from api.database import _db_url
    return {
        "status": "ok",
        "version": "0.1.0",
        "db_backend": "sqlite" if _db_url.startswith("sqlite") else "postgres",
    }
