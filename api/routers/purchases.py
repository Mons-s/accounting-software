"""api/routers/purchases.py — Purchases CRUD (vendor bills)."""
from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.master import FinancialYear, Product, Vendor
from api.models.purchases import Purchase, PurchaseItem
from api.models.tenancy import Branch
from api.routers.audit import log_event
from api.routers.auth import get_current_user
from api.routers.financial_year import check_fy_not_locked

router = APIRouter(prefix="/purchases", tags=["purchases"])

_WRITE_ROLES  = {"owner", "accountant", "stock_manager", "branch_manager"}
_DELETE_ROLES = {"owner", "accountant"}


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class PurchaseItemIn(BaseModel):
    product_id: str | None = None
    description: str
    hsn_code: str | None = None
    quantity: float
    unit: str = "pcs"
    unit_price: float
    gst_rate: float = 18.0
    supply_type: str = "b2b"  # b2b | interstate


class PurchaseIn(BaseModel):
    vendor_id: str | None = None
    bill_number: str | None = None
    bill_date: str | None = None
    due_date: str | None = None
    supply_type: str = "b2b"
    notes: str | None = None
    items: list[PurchaseItemIn]


class PurchaseItemOut(BaseModel):
    id: str
    product_id: str | None
    description: str
    hsn_code: str | None
    quantity: float
    unit: str
    unit_price: float
    taxable_value: float
    gst_rate: float
    cgst_amount: float
    sgst_amount: float
    igst_amount: float
    total_amount: float


class PurchaseOut(BaseModel):
    id: str
    bill_number: str | None
    bill_date: str
    due_date: str | None
    status: str
    vendor_id: str | None
    vendor_name: str | None
    subtotal: float
    taxable_value: float
    cgst_amount: float
    sgst_amount: float
    igst_amount: float
    total_amount: float
    paid_amount: float
    created_at: str
    updated_at: str
    items: list[PurchaseItemOut]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _calc_items(items_in: list[PurchaseItemIn], supply_type: str) -> tuple[list[dict], dict]:
    use_igst = supply_type in ("interstate", "export")
    rows: list[dict] = []
    totals = dict(subtotal=0.0, taxable=0.0, cgst=0.0, sgst=0.0, igst=0.0, total=0.0)

    for it in items_in:
        taxable = round(it.quantity * it.unit_price, 2)
        rate    = it.gst_rate
        gst_amt = round(taxable * rate / 100, 2)
        if use_igst:
            cgst = sgst = 0.0; igst = gst_amt
        else:
            igst = 0.0; cgst = sgst = round(gst_amt / 2, 2)
        rows.append(dict(
            product_id=it.product_id, description=it.description,
            hsn_code=it.hsn_code, quantity=it.quantity, unit=it.unit,
            unit_price=it.unit_price, taxable_value=taxable, gst_rate=rate,
            cgst_amount=cgst, sgst_amount=sgst, igst_amount=igst,
            total_amount=round(taxable + gst_amt, 2),
        ))
        totals["subtotal"] += taxable
        totals["taxable"]  += taxable
        totals["cgst"]     += cgst
        totals["sgst"]     += sgst
        totals["igst"]     += igst
        totals["total"]    += round(taxable + gst_amt, 2)

    for k in ("subtotal", "taxable", "cgst", "sgst", "igst", "total"):
        totals[k] = round(totals[k], 2)
    return rows, totals


async def _get_or_create_fy(db: AsyncSession, org_id: str) -> str:
    today = date.today().isoformat()
    r = await db.execute(
        select(FinancialYear.id).where(
            FinancialYear.org_id == org_id,
            FinancialYear.start_date <= today,
            FinancialYear.end_date >= today,
        )
    )
    fy_id = r.scalar_one_or_none()
    if fy_id:
        return fy_id
    from api.models.tenancy import LegalEntity
    le = (await db.execute(select(LegalEntity.id).where(LegalEntity.org_id == org_id))).scalar_one_or_none()
    if not le:
        raise HTTPException(422, "No legal entity found for org.")
    import datetime as _dt
    t = _dt.date.today()
    fy_start_year = t.year if t.month >= 4 else t.year - 1
    new_fy = FinancialYear(
        id=new_uuid(), org_id=org_id, legal_entity_id=le,
        year_label=f"{fy_start_year}-{str(fy_start_year+1)[-2:]}",
        start_date=f"{fy_start_year}-04-01",
        end_date=f"{fy_start_year+1}-03-31",
    )
    db.add(new_fy); await db.flush()
    return new_fy.id


async def _enrich(db: AsyncSession, purchases: list[Purchase], org_id: str) -> list[dict]:
    vendor_ids = {p.vendor_id for p in purchases if p.vendor_id}
    vmap: dict[str, str] = {}
    if vendor_ids:
        rows = (await db.execute(
            select(Vendor.id, Vendor.name).where(
                Vendor.id.in_(vendor_ids),
                Vendor.org_id == org_id,
            )
        )).all()
        vmap = {r[0]: r[1] for r in rows}

    result = []
    for p in purchases:
        items_r = (await db.execute(
            select(PurchaseItem).where(PurchaseItem.purchase_id == p.id)
        )).scalars().all()
        items_out = [PurchaseItemOut(
            id=it.id, product_id=it.product_id, description=it.description,
            hsn_code=it.hsn_code, quantity=it.quantity, unit=it.unit,
            unit_price=it.unit_price, taxable_value=it.taxable_value,
            gst_rate=it.gst_rate, cgst_amount=it.cgst_amount,
            sgst_amount=it.sgst_amount, igst_amount=it.igst_amount,
            total_amount=it.total_amount,
        ) for it in items_r]
        result.append(PurchaseOut(
            id=p.id, bill_number=p.bill_number, bill_date=p.bill_date,
            due_date=p.due_date, status=p.status,
            vendor_id=p.vendor_id, vendor_name=vmap.get(p.vendor_id or "") if p.vendor_id else None,
            subtotal=p.subtotal, taxable_value=p.taxable_value,
            cgst_amount=p.cgst_amount, sgst_amount=p.sgst_amount, igst_amount=p.igst_amount,
            total_amount=p.total_amount, paid_amount=p.paid_amount,
            created_at=p.created_at, updated_at=p.updated_at,
            items=items_out,
        ).model_dump())
    return result


# ── Routes ────────────────────────────────────────────────────────────────────

@router.get("")
async def list_purchases(
    q: str | None = Query(None),
    status: str | None = Query(None),
    skip: int = 0, limit: int = 50,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    stmt = select(Purchase).where(Purchase.org_id == org_id, Purchase.deleted_at.is_(None))
    # Stock manager / cashier sees only their own branch's purchases
    if user.get("role") in {"cashier", "stock_manager"}:
        bid = user.get("branch_id")
        if bid:
            stmt = stmt.where(Purchase.branch_id == bid)
    if status:
        stmt = stmt.where(Purchase.status == status)
    if q:
        stmt = stmt.where(Purchase.bill_number.ilike(f"%{q}%"))
    stmt = stmt.order_by(Purchase.bill_date.desc()).offset(skip).limit(limit)
    purchases = (await db.execute(stmt)).scalars().all()
    return await _enrich(db, list(purchases), org_id)


@router.get("/stats")
async def purchase_stats(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    today  = date.today().isoformat()
    stmt = select(
        func.sum(Purchase.total_amount).label("total"),
        func.count(Purchase.id).label("count"),
    ).where(
        Purchase.org_id == org_id,
        Purchase.deleted_at.is_(None),
        Purchase.status.in_(["confirmed", "paid"]),
        Purchase.bill_date == today,
    )
    row = (await db.execute(stmt)).one()
    pending = (await db.execute(
        select(func.sum(Purchase.total_amount - Purchase.paid_amount)).where(
            Purchase.org_id == org_id,
            Purchase.deleted_at.is_(None),
            Purchase.status == "confirmed",
        )
    )).scalar_one_or_none()
    return {"today_purchases": row.total or 0, "bills_today": row.count or 0, "pending_payable": pending or 0}


@router.post("", status_code=201)
async def create_purchase(
    body: PurchaseIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]

    bill_date = body.bill_date or date.today().isoformat()
    await check_fy_not_locked(db, org_id, bill_date)

    branch = (await db.execute(select(Branch.id).where(Branch.org_id == org_id))).scalar_one_or_none()
    if not branch:
        raise HTTPException(422, "No branch found.")
    fy_id = await _get_or_create_fy(db, org_id)

    if body.vendor_id:
        ok = (await db.execute(
            select(Vendor.id).where(
                Vendor.id == body.vendor_id,
                Vendor.org_id == org_id,
                Vendor.deleted_at.is_(None),
            )
        )).scalar_one_or_none()
        if not ok:
            raise HTTPException(422, "Invalid vendor.")

    for item in body.items:
        if item.product_id:
            ok = (await db.execute(
                select(Product.id).where(
                    Product.id == item.product_id,
                    Product.org_id == org_id,
                    Product.deleted_at.is_(None),
                )
            )).scalar_one_or_none()
            if not ok:
                raise HTTPException(422, "Invalid product.")

    rows, totals = _calc_items(body.items, body.supply_type)
    p = Purchase(
        id=new_uuid(), org_id=org_id, branch_id=branch, financial_year_id=fy_id,
        vendor_id=body.vendor_id, bill_number=body.bill_number,
        bill_date=bill_date,
        due_date=body.due_date, status="draft",
        subtotal=totals["subtotal"], taxable_value=totals["taxable"],
        cgst_amount=totals["cgst"], sgst_amount=totals["sgst"], igst_amount=totals["igst"],
        total_amount=totals["total"], paid_amount=0,
        created_by=user["user_id"],
    )
    db.add(p)
    await db.flush()
    for i, row in enumerate(rows):
        db.add(PurchaseItem(id=new_uuid(), org_id=org_id, purchase_id=p.id, sort_order=i, **row))
    await db.commit()
    await db.refresh(p)
    return (await _enrich(db, [p], org_id))[0]


@router.get("/{purchase_id}")
async def get_purchase(
    purchase_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    p = (await db.execute(
        select(Purchase).where(Purchase.id == purchase_id, Purchase.org_id == user["org_id"],
                               Purchase.deleted_at.is_(None))
    )).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "Purchase not found.")
    return (await _enrich(db, [p], user["org_id"]))[0]


@router.patch("/{purchase_id}/status")
async def update_purchase_status(
    purchase_id: str,
    body: dict[str, str],
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    p = (await db.execute(
        select(Purchase).where(Purchase.id == purchase_id, Purchase.org_id == user["org_id"],
                               Purchase.deleted_at.is_(None))
    )).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "Purchase not found.")
    new_status = body.get("status", "")
    valid = {"draft": {"confirmed", "cancelled"}, "confirmed": {"paid", "cancelled", "draft"}, "paid": {"cancelled"}}
    if new_status not in valid.get(p.status, set()):
        raise HTTPException(422, f"Cannot move from {p.status} → {new_status}.")
    # Block any transition that touches the books in a locked period:
    # confirming posts entries; cancelling or un-confirming (→draft) requires a reversing entry
    if new_status == "confirmed" or (
        new_status in ("cancelled", "draft") and p.status in ("confirmed", "paid")
    ):
        await check_fy_not_locked(db, user["org_id"], p.bill_date)
    p.status = new_status
    p.updated_at = utcnow()
    await db.commit()
    return (await _enrich(db, [p], user["org_id"]))[0]


@router.delete("/{purchase_id}", status_code=204)
async def delete_purchase(
    purchase_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _DELETE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    p = (await db.execute(
        select(Purchase).where(Purchase.id == purchase_id, Purchase.org_id == user["org_id"],
                               Purchase.deleted_at.is_(None))
    )).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "Purchase not found.")
    if p.status != "draft":
        raise HTTPException(422, "Only draft purchases can be deleted.")
    p.deleted_at = utcnow()
    await db.commit()
