"""api/routers/vendors.py — Vendors (suppliers) CRUD."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.master import Vendor
from api.routers.auth import get_current_user

router = APIRouter(prefix="/vendors", tags=["vendors"])

_WRITE_ROLES = {"owner", "accountant", "stock_manager"}


class VendorIn(BaseModel):
    name: str
    gstin: str | None = None
    pan: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    state_code: str | None = None


class VendorOut(BaseModel):
    id: str
    name: str
    gstin: str | None
    pan: str | None
    phone: str | None
    email: str | None
    address: str | None
    state_code: str | None
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}


@router.get("", response_model=dict)
async def list_vendors(
    q:         str | None = Query(None),
    page:      int        = Query(1,  ge=1),
    page_size: int        = Query(50, ge=1, le=200),
    db:        AsyncSession = Depends(get_session),
    current:   dict        = Depends(get_current_user),
) -> dict:
    org_id = current["org_id"]
    base = select(Vendor).where(
        Vendor.org_id == org_id,
        Vendor.deleted_at.is_(None),
    )
    if q:
        base = base.where(
            or_(
                Vendor.name.icontains(q),
                Vendor.phone.icontains(q),
                Vendor.gstin.icontains(q),
            )
        )

    total = await db.scalar(select(func.count()).select_from(base.subquery()))
    rows  = (await db.execute(
        base.order_by(Vendor.name)
            .offset((page - 1) * page_size)
            .limit(page_size)
    )).scalars().all()

    return {
        "items":     [VendorOut.model_validate(v) for v in rows],
        "total":     total,
        "page":      page,
        "page_size": page_size,
    }


@router.post("", response_model=VendorOut, status_code=201)
async def create_vendor(
    body:    VendorIn,
    db:      AsyncSession = Depends(get_session),
    current: dict         = Depends(get_current_user),
) -> VendorOut:
    if current["role"] not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")

    v = Vendor(
        id=new_uuid(), org_id=current["org_id"],
        name=body.name, gstin=body.gstin, pan=body.pan,
        phone=body.phone, email=body.email, address=body.address,
        state_code=body.state_code,
    )
    db.add(v)
    await db.flush()
    return VendorOut.model_validate(v)


@router.get("/{vendor_id}", response_model=VendorOut)
async def get_vendor(
    vendor_id: str,
    db:        AsyncSession = Depends(get_session),
    current:   dict         = Depends(get_current_user),
) -> VendorOut:
    v = await db.get(Vendor, vendor_id)
    if not v or v.org_id != current["org_id"] or v.deleted_at:
        raise HTTPException(404, "Vendor not found.")
    return VendorOut.model_validate(v)


@router.put("/{vendor_id}", response_model=VendorOut)
async def update_vendor(
    vendor_id: str,
    body:      VendorIn,
    db:        AsyncSession = Depends(get_session),
    current:   dict         = Depends(get_current_user),
) -> VendorOut:
    if current["role"] not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")

    v = await db.get(Vendor, vendor_id)
    if not v or v.org_id != current["org_id"] or v.deleted_at:
        raise HTTPException(404, "Vendor not found.")

    v.name        = body.name
    v.gstin       = body.gstin
    v.pan         = body.pan
    v.phone       = body.phone
    v.email       = body.email
    v.address     = body.address
    v.state_code  = body.state_code
    v.updated_at  = utcnow()

    return VendorOut.model_validate(v)


@router.delete("/{vendor_id}", status_code=204)
async def delete_vendor(
    vendor_id: str,
    db:        AsyncSession = Depends(get_session),
    current:   dict         = Depends(get_current_user),
) -> None:
    if current["role"] not in {"owner", "accountant"}:
        raise HTTPException(403, "Insufficient permissions.")

    v = await db.get(Vendor, vendor_id)
    if not v or v.org_id != current["org_id"]:
        raise HTTPException(404, "Vendor not found.")

    v.deleted_at = utcnow()
