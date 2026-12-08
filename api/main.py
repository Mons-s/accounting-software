"""BIVAULT FastAPI application.

Local (offline) mode: `uvicorn api.main:app --host 127.0.0.1 --port 8765`
Cloud mode: same code pointed at Supabase Postgres via BIVAULT_DB_URL env var.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from api.database import init_db
from api.routers import auth as auth_router
from api.routers import clients as clients_router
from api.routers import license as license_router
from api.routers import products as products_router
from api.routers import update as update_router
from api.routers import invoices as invoices_router
from api.routers import vendors as vendors_router
from api.routers import purchases as purchases_router
from api.routers import payments as payments_router
from api.routers import reports as reports_router
from api.routers import settings as settings_router
from api.routers import stock as stock_router
from api.routers import expenses as expenses_router
from api.routers import credit_notes as credit_notes_router
from api.routers import financial_year as financial_year_router
from api.routers import accounting as accounting_router
from api.routers import tds as tds_router
from api.routers import tally_import as tally_import_router
from api.routers import shifts as shifts_router
from api.routers import bank_recon as bank_recon_router
from api.routers import fixed_assets as fixed_assets_router
from api.routers import payroll as payroll_router
from api.routers import ai_assistant as ai_assistant_router
from api.routers import audit as audit_router
from api.routers import users as users_router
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
app.include_router(products_router.router)
app.include_router(clients_router.router)
app.include_router(vendors_router.router)
app.include_router(invoices_router.router)
app.include_router(purchases_router.router)
app.include_router(payments_router.router)
app.include_router(reports_router.router)
app.include_router(settings_router.router)
app.include_router(stock_router.router)
app.include_router(expenses_router.router)
app.include_router(credit_notes_router.router)
app.include_router(financial_year_router.router)
app.include_router(accounting_router.router)
app.include_router(tds_router.router)
app.include_router(tally_import_router.router)
app.include_router(shifts_router.router)
app.include_router(bank_recon_router.router)
app.include_router(fixed_assets_router.router)
app.include_router(payroll_router.router)
app.include_router(ai_assistant_router.router)
app.include_router(audit_router.router)
app.include_router(users_router.router)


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


# ── SPA fallback — must be LAST so API routes take priority ───────────────────
_FRONTEND_DIST  = Path(__file__).resolve().parent.parent / "frontend" / "dist"
_DIST_REAL: Path | None = _FRONTEND_DIST.resolve() if _FRONTEND_DIST.exists() else None


@app.get("/{full_path:path}", include_in_schema=False)
async def serve_spa(full_path: str, request: Request) -> FileResponse:
    """Serve built React SPA; fall through to index.html for unknown paths."""
    if _DIST_REAL is None:
        from fastapi import HTTPException
        raise HTTPException(404, "Frontend not built. Run: cd frontend && npm run build")

    index = _DIST_REAL / "index.html"

    # Resolve the requested path and check it stays inside dist (path-traversal guard).
    try:
        target = (_DIST_REAL / full_path).resolve()
    except (ValueError, OSError):
        return FileResponse(index)

    if not target.is_relative_to(_DIST_REAL) or not target.is_file():
        return FileResponse(index)

    return FileResponse(target)
