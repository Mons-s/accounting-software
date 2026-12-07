"""api/routers/expenses.py — Business expenses CRUD."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.expenses import Expense
from api.models.master import FinancialYear, Vendor
from api.models.tenancy import Branch
from api.routers.auth import get_current_user
from api.routers.financial_year import check_fy_not_locked
from api.routers.purchases import _get_or_create_fy  # reuse helper

router = APIRouter(prefix="/expenses", tags=["expenses"])

_WRITE_ROLES  = {"owner", "accountant", "stock_manager", "branch_manager"}
_DELETE_ROLES = {"owner", "accountant"}

MODES = ("cash", "upi", "card", "bank_transfer", "cheque")


class ExpenseIn(BaseModel):
    expense_date: str | None = None
    category: str = "other"
    description: str | None = None
    amount: float
    payment_mode: str = "cash"
    vendor_id: str | None = None
    reference: str | None = None


@router.get("/stats")
async def expense_stats(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    today = date.today().isoformat()
    month_start = today[:7] + "-01"
    today_total = (await db.execute(
        select(func.sum(Expense.amount)).where(
            Expense.org_id == org_id, Expense.deleted_at.is_(None), Expense.expense_date == today,
        )
    )).scalar_one_or_none() or 0
    month_total = (await db.execute(
        select(func.sum(Expense.amount)).where(
            Expense.org_id == org_id, Expense.deleted_at.is_(None),
            Expense.expense_date >= month_start, Expense.expense_date <= today,
        )
    )).scalar_one_or_none() or 0
    return {"today_expenses": today_total, "month_expenses": month_total}


@router.get("")
async def list_expenses(
    q: str | None = Query(None),
    category: str | None = Query(None),
    skip: int = 0, limit: int = 50,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    stmt = select(Expense).where(Expense.org_id == org_id, Expense.deleted_at.is_(None))
    if category:
        stmt = stmt.where(Expense.category == category)
    if q:
        stmt = stmt.where(Expense.description.ilike(f"%{q}%"))
    stmt = stmt.order_by(Expense.expense_date.desc()).offset(skip).limit(limit)
    expenses = (await db.execute(stmt)).scalars().all()

    # Enrich vendor names
    vendor_ids = {e.vendor_id for e in expenses if e.vendor_id}
    vmap: dict[str, str] = {}
    if vendor_ids:
        rows = (await db.execute(
            select(Vendor.id, Vendor.name).where(Vendor.id.in_(vendor_ids), Vendor.org_id == org_id)
        )).all()
        vmap = {r[0]: r[1] for r in rows}

    return [
        {
            "id": e.id, "expense_date": e.expense_date, "category": e.category,
            "description": e.description, "amount": e.amount, "payment_mode": e.payment_mode,
            "vendor_id": e.vendor_id, "vendor_name": vmap.get(e.vendor_id or "") if e.vendor_id else None,
            "reference": e.reference, "created_at": e.created_at,
        }
        for e in expenses
    ]


@router.post("", status_code=201)
async def create_expense(
    body: ExpenseIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]

    branch = (await db.execute(select(Branch.id).where(Branch.org_id == org_id))).scalar_one_or_none()
    if not branch:
        raise HTTPException(422, "No branch found.")

    doc_date = body.expense_date or date.today().isoformat()
    await check_fy_not_locked(db, org_id, doc_date)
    fy_id = await _get_or_create_fy(db, org_id)

    if body.vendor_id:
        ok = (await db.execute(
            select(Vendor.id).where(Vendor.id == body.vendor_id, Vendor.org_id == org_id, Vendor.deleted_at.is_(None))
        )).scalar_one_or_none()
        if not ok:
            raise HTTPException(422, "Invalid vendor.")

    if body.payment_mode not in MODES:
        raise HTTPException(422, f"Invalid payment_mode. Must be one of {MODES}.")

    e = Expense(
        id=new_uuid(), org_id=org_id, branch_id=branch, financial_year_id=fy_id,
        expense_date=doc_date,
        category=body.category, description=body.description,
        amount=body.amount, payment_mode=body.payment_mode,
        vendor_id=body.vendor_id, reference=body.reference,
        created_by=user["user_id"],
    )
    db.add(e)
    await db.commit()
    await db.refresh(e)
    return {"id": e.id, "expense_date": e.expense_date, "category": e.category,
            "description": e.description, "amount": e.amount, "payment_mode": e.payment_mode,
            "vendor_id": e.vendor_id, "vendor_name": None, "reference": e.reference, "created_at": e.created_at}


@router.delete("/{expense_id}", status_code=204)
async def delete_expense(
    expense_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _DELETE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    e = (await db.execute(
        select(Expense).where(Expense.id == expense_id, Expense.org_id == user["org_id"],
                              Expense.deleted_at.is_(None))
    )).scalar_one_or_none()
    if not e:
        raise HTTPException(404, "Expense not found.")
    e.deleted_at = utcnow()
    await db.commit()
