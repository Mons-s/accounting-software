"""api/routers/shifts.py — Cash shift management."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.shifts import Shift
from api.models.tenancy import Branch, User
from api.routers.auth import get_current_user

router = APIRouter(prefix="/shifts", tags=["shifts"])

_OPEN_ROLES  = {"owner", "cashier", "branch_manager"}
_ADMIN_ROLES = {"owner", "accountant", "branch_manager"}


class OpenShiftIn(BaseModel):
    opening_cash: float = 0
    notes: str | None = None


class CloseShiftIn(BaseModel):
    closing_cash: float
    notes: str | None = None


def _fmt(s: Shift, user_name: str = "") -> dict:
    return {
        "id": s.id,
        "user_id": s.user_id,
        "user_name": user_name,
        "opened_at": s.opened_at,
        "closed_at": s.closed_at,
        "opening_cash": s.opening_cash,
        "closing_cash": s.closing_cash,
        "expected_cash": s.expected_cash,
        "sales_total": s.sales_total,
        "discrepancy": s.discrepancy,
        "notes": s.notes,
        "status": s.status,
    }


@router.get("/current")
async def get_current_shift(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    """Get the currently open shift for the caller."""
    shift = (await db.execute(
        select(Shift).where(
            Shift.org_id == user["org_id"],
            Shift.user_id == user["user_id"],
            Shift.status == "open",
        ).order_by(Shift.opened_at.desc()).limit(1)
    )).scalar_one_or_none()
    if not shift:
        return None
    return _fmt(shift)


@router.get("")
async def list_shifts(
    from_date: str | None = Query(None),
    to_date: str | None = Query(None),
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    stmt = select(Shift).where(Shift.org_id == org_id)
    if from_date:
        stmt = stmt.where(Shift.opened_at >= from_date)
    if to_date:
        stmt = stmt.where(Shift.opened_at <= to_date + "T23:59:59")
    stmt = stmt.order_by(Shift.opened_at.desc()).limit(200)
    shifts = (await db.execute(stmt)).scalars().all()

    # Enrich user names
    uids = {s.user_id for s in shifts}
    umap: dict[str, str] = {}
    if uids:
        rows = (await db.execute(
            select(User.id, User.name).where(User.id.in_(uids))
        )).all()
        umap = {r[0]: r[1] for r in rows}

    return [_fmt(s, umap.get(s.user_id, "")) for s in shifts]


@router.post("/open", status_code=201)
async def open_shift(
    body: OpenShiftIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _OPEN_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]

    # Check no existing open shift
    existing = (await db.execute(
        select(Shift.id).where(
            Shift.org_id == org_id, Shift.user_id == user["user_id"], Shift.status == "open"
        )
    )).scalar_one_or_none()
    if existing:
        raise HTTPException(409, "You already have an open shift. Close it first.")

    branch_id = (await db.execute(select(Branch.id).where(Branch.org_id == org_id))).scalar_one_or_none()
    if not branch_id:
        raise HTTPException(422, "No branch found.")

    s = Shift(
        id=new_uuid(), org_id=org_id, branch_id=branch_id,
        user_id=user["user_id"], opening_cash=body.opening_cash,
        notes=body.notes, status="open",
    )
    db.add(s)
    await db.commit()
    await db.refresh(s)
    return _fmt(s)


@router.patch("/{shift_id}/close")
async def close_shift(
    shift_id: str,
    body: CloseShiftIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    shift = (await db.execute(
        select(Shift).where(Shift.id == shift_id, Shift.org_id == org_id, Shift.status == "open")
    )).scalar_one_or_none()
    if not shift:
        raise HTTPException(404, "Open shift not found.")

    # Only the shift owner or admin can close
    if shift.user_id != user["user_id"] and user.get("role") not in _ADMIN_ROLES:
        raise HTTPException(403, "Cannot close another user's shift.")

    # Compute expected cash: opening + cash sales
    from api.models.sales import Invoice
    sales_cash = (await db.execute(
        select(func.sum(Invoice.total)).where(
            Invoice.org_id == org_id,
            Invoice.payment_mode == "cash",
            Invoice.created_at >= shift.opened_at,
            Invoice.deleted_at.is_(None),
        )
    )).scalar_one_or_none() or 0

    shift.closed_at = utcnow()
    shift.closing_cash = body.closing_cash
    shift.sales_total = float(sales_cash)
    shift.expected_cash = shift.opening_cash + float(sales_cash)
    shift.discrepancy = body.closing_cash - shift.expected_cash
    shift.status = "closed"
    if body.notes:
        shift.notes = body.notes
    await db.commit()
    await db.refresh(shift)
    return _fmt(shift)
