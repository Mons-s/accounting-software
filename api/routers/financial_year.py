"""api/routers/financial_year.py — Financial year management."""
from __future__ import annotations

from datetime import date as _date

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

# Lazy import to avoid circular dependency (audit → auth → audit)
async def _log(db, user, action, entity_type=None, entity_id=None, meta=None):
    from api.routers.audit import log_event
    await log_event(db, user, action, entity_type=entity_type, entity_id=entity_id, meta=meta)

_WRITE_ROLES = {"owner", "accountant"}


class FYIn(BaseModel):
    year_label: str   # "2025-26"
    start_date: str   # "2025-04-01"
    end_date: str     # "2026-03-31"


async def check_fy_not_locked(db: AsyncSession, org_id: str, doc_date: str) -> None:
    """Raise 422 if the financial year covering doc_date is locked."""
    try:
        _date.fromisoformat(doc_date)
    except ValueError:
        raise HTTPException(422, f"Invalid date {doc_date!r}. Expected YYYY-MM-DD.")
    fy = (await db.execute(
        select(FinancialYear).where(
            FinancialYear.org_id == org_id,
            FinancialYear.start_date <= doc_date,
            FinancialYear.end_date >= doc_date,
            FinancialYear.is_locked == 1,
        )
    )).scalar_one_or_none()
    if fy:
        raise HTTPException(422, f"Financial year {fy.year_label} is locked. No new entries allowed.")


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

    # Validate dates
    try:
        sd = _date.fromisoformat(body.start_date)
        ed = _date.fromisoformat(body.end_date)
    except ValueError:
        raise HTTPException(422, "start_date and end_date must be valid ISO dates (YYYY-MM-DD).")
    if sd >= ed:
        raise HTTPException(422, "start_date must be before end_date.")
    # Validate label matches dates (e.g. "2025-26" → April 2025 – March 2026)
    expected_label = f"{sd.year}-{str(ed.year)[2:]}"
    if body.year_label != expected_label:
        raise HTTPException(422, f"year_label should be {expected_label!r} for dates {body.start_date} – {body.end_date}.")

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

    # Reject overlapping date ranges for the same legal entity
    overlap = (await db.execute(
        select(FinancialYear.id).where(
            FinancialYear.org_id == org_id,
            FinancialYear.legal_entity_id == le,
            FinancialYear.start_date <= body.end_date,
            FinancialYear.end_date >= body.start_date,
        )
    )).scalar_one_or_none()
    if overlap:
        raise HTTPException(409, "Date range overlaps an existing financial year.")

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
    action = "fy.locked" if fy.is_locked else "fy.unlocked"
    await _log(db, user, action, entity_type="financial_year", entity_id=fy.id,
               meta={"year_label": fy.year_label})
    await db.commit()
    return {"id": fy.id, "year_label": fy.year_label, "start_date": fy.start_date,
            "end_date": fy.end_date, "is_locked": bool(fy.is_locked), "created_at": fy.created_at}
