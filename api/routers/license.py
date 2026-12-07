"""
api/routers/license.py — License status and activation endpoints.

GET  /license/status    → current license info (called on every app startup)
POST /license/activate  → paste/upload a new license file
"""

from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from api.routers.update import _verify_token   # reuse the same local-token guard
from core.licensing import (
    LicenseInfo,
    LicenseStatus,
    get_license,
    install_license_from_string,
)

router = APIRouter(prefix="/license", tags=["license"])


# ── Response schema ───────────────────────────────────────────────────────────

class LicenseStatusResponse(BaseModel):
    status:      str
    shop_name:   str
    licensee:    str
    tier:        str
    expires_at:  str
    days_left:   int
    is_active:   bool
    read_only:   bool
    features:    list[str]
    error:       str


def _to_response(info: LicenseInfo) -> LicenseStatusResponse:
    return LicenseStatusResponse(
        status     = info.status.value,
        shop_name  = info.shop_name,
        licensee   = info.licensee,
        tier       = info.tier.value,
        expires_at = info.expires_at,
        days_left  = info.days_left,
        is_active  = info.is_active,
        read_only  = info.read_only,
        features   = info.features,
        error      = info.error,
    )


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/status", response_model=LicenseStatusResponse)
async def license_status(
    x_bivault_local_token: str | None = Header(default=None),
):
    """Return the current license state. Called on every app startup."""
    _verify_token(x_bivault_local_token)
    return _to_response(get_license())


class ActivateRequest(BaseModel):
    license_json: str   # full contents of the .lic file, pasted as a string


@router.post("/activate", response_model=LicenseStatusResponse)
async def activate_license(
    body: ActivateRequest,
    x_bivault_local_token: str | None = Header(default=None),
):
    """
    Validate and install a new license.
    The frontend should call /license/status again after this succeeds.
    """
    _verify_token(x_bivault_local_token)
    try:
        info = install_license_from_string(body.license_json)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    # Invalidate cache so the next /status call reflects the new license
    import core.licensing as _lic
    _lic._cached_license = info
    return _to_response(info)
