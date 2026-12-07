"""api/routers/payments.py — Payment receipts (money received from clients)."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.master import Client
from api.models.payments import PaymentAllocation, PaymentReceipt
from api.models.sales import Invoice
from api.models.tenancy import Branch
from api.routers.auth import get_current_user

router = APIRouter(prefix="/payments", tags=["payments"])

_WRITE_ROLES  = {"owner", "accountant", "cashier", "branch_manager"}
_DELETE_ROLES = {"owner", "accountant"}

PAYMENT_MODES = {"cash", "upi", "card", "bank_transfer", "cheque"}


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class AllocationIn(BaseModel):
    invoice_id: str
    allocated_amount: float


class ReceiptIn(BaseModel):
    client_id: str | None = None
    receipt_date: str | None = None
    amount: float
    payment_mode: str = "cash"
    reference: str | None = None
    notes: str | None = None
    allocations: list[AllocationIn] = []


class AllocationOut(BaseModel):
    id: str
    invoice_id: str
    invoice_number: str | None
    allocated_amount: float


class ReceiptOut(BaseModel):
    id: str
    receipt_date: str
    amount: float
    payment_mode: str
    reference: str | None
    notes: str | None
    client_id: str | None
    client_name: str | None
    allocations: list[AllocationOut]
    created_at: str


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _enrich(db: AsyncSession, receipts: list[PaymentReceipt]) -> list[dict]:
    client_ids  = {r.client_id for r in receipts if r.client_id}
    cmap: dict[str, str] = {}
    if client_ids:
        rows = (await db.execute(select(Client.id, Client.name).where(Client.id.in_(client_ids)))).all()
        cmap = {r[0]: r[1] for r in rows}

    result = []
    for rec in receipts:
        allocs_r = (await db.execute(
            select(PaymentAllocation).where(PaymentAllocation.receipt_id == rec.id)
        )).scalars().all()

        inv_ids = {a.invoice_id for a in allocs_r}
        inv_map: dict[str, str | None] = {}
        if inv_ids:
            rows2 = (await db.execute(
                select(Invoice.id, Invoice.invoice_number).where(Invoice.id.in_(inv_ids))
            )).all()
            inv_map = {r[0]: r[1] for r in rows2}

        allocs_out = [AllocationOut(
            id=a.id, invoice_id=a.invoice_id,
            invoice_number=inv_map.get(a.invoice_id),
            allocated_amount=a.allocated_amount,
        ) for a in allocs_r]

        result.append(ReceiptOut(
            id=rec.id, receipt_date=rec.receipt_date, amount=rec.amount,
            payment_mode=rec.payment_mode, reference=rec.reference, notes=rec.notes,
            client_id=rec.client_id,
            client_name=cmap.get(rec.client_id or "") if rec.client_id else None,
            allocations=allocs_out, created_at=rec.created_at,
        ).model_dump())
    return result


# ── Routes ────────────────────────────────────────────────────────────────────

@router.get("")
async def list_receipts(
    q: str | None = Query(None),
    skip: int = 0, limit: int = 50,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    stmt = select(PaymentReceipt).where(
        PaymentReceipt.org_id == org_id,
        PaymentReceipt.deleted_at.is_(None),
    ).order_by(PaymentReceipt.receipt_date.desc()).offset(skip).limit(limit)
    receipts = (await db.execute(stmt)).scalars().all()
    return await _enrich(db, list(receipts))


@router.get("/stats")
async def payment_stats(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    today  = date.today().isoformat()
    today_total = (await db.execute(
        select(func.sum(PaymentReceipt.amount)).where(
            PaymentReceipt.org_id == org_id,
            PaymentReceipt.deleted_at.is_(None),
            PaymentReceipt.receipt_date == today,
        )
    )).scalar_one_or_none()
    month_total = (await db.execute(
        select(func.sum(PaymentReceipt.amount)).where(
            PaymentReceipt.org_id == org_id,
            PaymentReceipt.deleted_at.is_(None),
            PaymentReceipt.receipt_date >= today[:7] + "-01",
        )
    )).scalar_one_or_none()
    return {"today_received": today_total or 0, "month_received": month_total or 0}


@router.post("", status_code=201)
async def create_receipt(
    body: ReceiptIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]

    if body.payment_mode not in PAYMENT_MODES:
        raise HTTPException(422, f"Invalid payment_mode. Choose from: {', '.join(PAYMENT_MODES)}")

    branch = (await db.execute(select(Branch.id).where(Branch.org_id == org_id))).scalar_one_or_none()
    if not branch:
        raise HTTPException(422, "No branch found.")

    # Validate client belongs to org
    if body.client_id:
        c = (await db.execute(
            select(Client.id).where(Client.id == body.client_id, Client.org_id == org_id, Client.deleted_at.is_(None))
        )).scalar_one_or_none()
        if not c:
            raise HTTPException(422, "Invalid client.")

    # Validate allocations total <= amount
    alloc_total = sum(a.allocated_amount for a in body.allocations)
    if alloc_total > body.amount + 0.01:
        raise HTTPException(422, "Allocations total exceeds receipt amount.")

    rec = PaymentReceipt(
        id=new_uuid(), org_id=org_id, branch_id=branch,
        client_id=body.client_id,
        receipt_date=body.receipt_date or date.today().isoformat(),
        amount=body.amount, payment_mode=body.payment_mode,
        reference=body.reference, notes=body.notes,
        created_by=user["user_id"],
    )
    db.add(rec)
    await db.flush()

    for alloc in body.allocations:
        inv = (await db.execute(
            select(Invoice).where(Invoice.id == alloc.invoice_id, Invoice.org_id == org_id)
        )).scalar_one_or_none()
        if not inv:
            raise HTTPException(422, f"Invoice {alloc.invoice_id} not found.")
        db.add(PaymentAllocation(
            id=new_uuid(), org_id=org_id,
            receipt_id=rec.id, invoice_id=alloc.invoice_id,
            allocated_amount=alloc.allocated_amount,
        ))
        inv.paid_amount = round((inv.paid_amount or 0) + alloc.allocated_amount, 2)
        if inv.paid_amount >= inv.total_amount - 0.01:
            inv.status = "paid"
        inv.updated_at = utcnow()

    await db.commit()
    await db.refresh(rec)
    return (await _enrich(db, [rec]))[0]


@router.get("/{receipt_id}")
async def get_receipt(
    receipt_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    rec = (await db.execute(
        select(PaymentReceipt).where(
            PaymentReceipt.id == receipt_id, PaymentReceipt.org_id == user["org_id"],
            PaymentReceipt.deleted_at.is_(None),
        )
    )).scalar_one_or_none()
    if not rec:
        raise HTTPException(404, "Receipt not found.")
    return (await _enrich(db, [rec]))[0]


@router.delete("/{receipt_id}", status_code=204)
async def delete_receipt(
    receipt_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _DELETE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    rec = (await db.execute(
        select(PaymentReceipt).where(
            PaymentReceipt.id == receipt_id, PaymentReceipt.org_id == user["org_id"],
            PaymentReceipt.deleted_at.is_(None),
        )
    )).scalar_one_or_none()
    if not rec:
        raise HTTPException(404, "Receipt not found.")
    # Reverse any invoice paid_amount adjustments
    allocs = (await db.execute(
        select(PaymentAllocation).where(PaymentAllocation.receipt_id == rec.id)
    )).scalars().all()
    for alloc in allocs:
        inv = (await db.execute(select(Invoice).where(Invoice.id == alloc.invoice_id))).scalar_one_or_none()
        if inv:
            inv.paid_amount = max(0, round((inv.paid_amount or 0) - alloc.allocated_amount, 2))
            if inv.status == "paid" and inv.paid_amount < inv.total_amount - 0.01:
                inv.status = "confirmed"
            inv.updated_at = utcnow()
    rec.deleted_at = utcnow()
    await db.commit()
