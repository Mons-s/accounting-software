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
from api.routers import auth as auth_router
from api.routers import license as license_router
from api.routers import update as update_router
from core.licensing import get_license
from core.telemetry import init_telemetry
from core.updater import start_background_check

_APP_VERSION = "0.1.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    import os
    if os.environ.get("BIVAULT_SKIP_CREATE_ALL") != "1":
        await init_db()

    # Initialise error reporting with license context (UUIDs only, no PII)
    lic = get_license()
    init_telemetry(
        version      = _APP_VERSION,
        shop_id      = lic.shop_id or "unlicensed",
        license_tier = lic.tier.value,
    )

    # Non-blocking version check — result cached for /update/check endpoint
    start_background_check()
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

app.include_router(auth_router.router)
app.include_router(update_router.router)
app.include_router(license_router.router)


@app.get("/health", tags=["meta"])
async def health() -> dict[str, Any]:
    """Liveness check used by PyWebView desktop shell."""
    from api.database import _db_url
    lic = get_license()
    return {
        "status":         "ok",
        "version":        _APP_VERSION,
        "db_backend":     "sqlite" if _db_url.startswith("sqlite") else "postgres",
        "license_status": lic.status.value,
        "license_tier":   lic.tier.value,
        "read_only":      lic.read_only,
    }
