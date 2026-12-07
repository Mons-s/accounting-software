"""api/routers/financial_year.py — Financial year management."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.master import FinancialYear
from api.models.tenancy import LegalEntity
from api.routers.auth import get_current_user

router = APIRouter(prefix="/financial-years", tags=["financial_years"])

_WRITE_ROLES = {"owner", "accountant"}


class FYIn(BaseModel):
    year_label: str   # "2025-26"
    start_date: str   # "2025-04-01"
    end_date: str     # "2026-03-31"


@router.get("")
async def list_financial_years(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    rows = (await db.execute(
        select(FinancialYear).where(FinancialYear.org_id == org_id).order_by(FinancialYear.start_date.desc())
    )).scalars().all()
    return [
        {
            "id": fy.id, "year_label": fy.year_label,
            "start_date": fy.start_date, "end_date": fy.end_date,
            "is_locked": bool(fy.is_locked), "created_at": fy.created_at,
        }
        for fy in rows
    ]


@router.post("", status_code=201)
async def create_financial_year(
    body: FYIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]

    le = (await db.execute(select(LegalEntity.id).where(LegalEntity.org_id == org_id))).scalar_one_or_none()
    if not le:
        raise HTTPException(422, "No legal entity found.")

    existing = (await db.execute(
        select(FinancialYear.id).where(
            FinancialYear.org_id == org_id,
            FinancialYear.legal_entity_id == le,
            FinancialYear.year_label == body.year_label,
        )
    )).scalar_one_or_none()
    if existing:
        raise HTTPException(409, f"Financial year {body.year_label!r} already exists.")

    fy = FinancialYear(
        id=new_uuid(), org_id=org_id, legal_entity_id=le,
        year_label=body.year_label, start_date=body.start_date, end_date=body.end_date,
    )
    db.add(fy)
    await db.commit()
    await db.refresh(fy)
    return {"id": fy.id, "year_label": fy.year_label, "start_date": fy.start_date,
            "end_date": fy.end_date, "is_locked": bool(fy.is_locked), "created_at": fy.created_at}


@router.patch("/{fy_id}/lock")
async def toggle_lock(
    fy_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    fy = (await db.execute(
        select(FinancialYear).where(FinancialYear.id == fy_id, FinancialYear.org_id == user["org_id"])
    )).scalar_one_or_none()
    if not fy:
        raise HTTPException(404, "Financial year not found.")
    fy.is_locked = 0 if fy.is_locked else 1
    await db.commit()
    return {"id": fy.id, "year_label": fy.year_label, "start_date": fy.start_date,
            "end_date": fy.end_date, "is_locked": bool(fy.is_locked), "created_at": fy.created_at}
