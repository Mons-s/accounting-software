"""api/routers/invoices.py — Invoices CRUD + dashboard stats.

Roles:
  - view:   all authenticated users
  - create/update (draft only): all except viewer
  - confirm/cancel: owner, accountant, cashier
  - delete (soft): owner, accountant
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.master import Client, FinancialYear, Product
from api.models.sales import Invoice, InvoiceItem
from api.models.shifts import Shift
from api.models.tenancy import Branch, GstRegistration, LegalEntity, Organisation
from api.routers.audit import log_event
from api.routers.auth import get_current_user
from api.routers.financial_year import check_fy_not_locked
from api.utils.invoice_pdf import generate_invoice_pdf

router = APIRouter(prefix="/invoices", tags=["invoices"])

_WRITE_ROLES  = {"owner", "accountant", "cashier", "stock_manager", "branch_manager"}
_DELETE_ROLES = {"owner", "accountant"}
_STATUS_ROLES = {"owner", "accountant", "cashier"}


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class InvoiceItemIn(BaseModel):
    product_id: str | None = None
    description: str
    hsn_code: str | None = None
    quantity: float
    unit: str = "pcs"
    unit_price: float
    discount_pct: float = 0.0
    gst_rate: float = 18.0


class InvoiceIn(BaseModel):
    client_id: str | None = None
    invoice_date: str | None = None      # ISO date, defaults to today
    due_date: str | None = None
    supply_type: str = "b2c"             # b2c | b2b | export
    place_of_supply: str | None = None   # 2-char state code
    notes: str | None = None
    items: list[InvoiceItemIn]


class InvoiceItemOut(BaseModel):
    id: str
    product_id: str | None
    description: str
    hsn_code: str | None
    quantity: float
    unit: str
    unit_price: float
    discount_pct: float
    taxable_value: float
    gst_rate: float
    cgst_rate: float
    sgst_rate: float
    igst_rate: float
    cgst_amount: float
    sgst_amount: float
    igst_amount: float
    total_amount: float
    sort_order: int

    model_config = {"from_attributes": True}


class InvoiceOut(BaseModel):
    id: str
    invoice_number: str | None
    invoice_date: str
    due_date: str | None
    status: str
    supply_type: str
    client_id: str | None
    client_name: str | None = None
    subtotal: float
    discount_amount: float
    taxable_value: float
    cgst_amount: float
    sgst_amount: float
    igst_amount: float
    round_off: float
    total_amount: float
    paid_amount: float
    notes: str | None
    created_at: str
    updated_at: str
    items: list[InvoiceItemOut] = []

    model_config = {"from_attributes": True}


class StatusUpdate(BaseModel):
    status: str   # confirmed | paid | cancelled | draft


# ── Helpers ───────────────────────────────────────────────────────────────────

def _calc_items(items_in: list[InvoiceItemIn], supply_type: str) -> tuple[list[dict], dict]:
    """
    Returns (item_rows, totals).
    intra-state → CGST+SGST; inter-state/export → IGST.
    """
    is_igst = supply_type in ("export", "b2b_igst")
    # For simplicity default all b2c/b2b to intra-state (CGST+SGST)
    use_igst = is_igst

    rows = []
    subtotal = discount_total = taxable_total = 0.0
    cgst_total = sgst_total = igst_total = 0.0

    for i, item in enumerate(items_in):
        line_total_before_disc = round(item.quantity * item.unit_price, 2)
        disc_amount = round(line_total_before_disc * item.discount_pct / 100, 2)
        taxable = round(line_total_before_disc - disc_amount, 2)

        half_rate = round(item.gst_rate / 2, 2)
        if use_igst:
            cgst_rate = sgst_rate = 0.0
            igst_rate = item.gst_rate
            cgst_amt = sgst_amt = 0.0
            igst_amt = round(taxable * item.gst_rate / 100, 2)
        else:
            cgst_rate = sgst_rate = half_rate
            igst_rate = 0.0
            cgst_amt = round(taxable * half_rate / 100, 2)
            sgst_amt = round(taxable * half_rate / 100, 2)
            igst_amt = 0.0

        line_total = round(taxable + cgst_amt + sgst_amt + igst_amt, 2)

        subtotal      += line_total_before_disc
        discount_total += disc_amount
        taxable_total  += taxable
        cgst_total     += cgst_amt
        sgst_total     += sgst_amt
        igst_total     += igst_amt

        rows.append({
            "product_id":    item.product_id,
            "description":   item.description,
            "hsn_code":      item.hsn_code,
            "quantity":      item.quantity,
            "unit":          item.unit,
            "unit_price":    item.unit_price,
            "discount_pct":  item.discount_pct,
            "taxable_value": taxable,
            "gst_rate":      item.gst_rate,
            "cgst_rate":     cgst_rate,
            "sgst_rate":     sgst_rate,
            "igst_rate":     igst_rate,
            "cgst_amount":   cgst_amt,
            "sgst_amount":   sgst_amt,
            "igst_amount":   igst_amt,
            "total_amount":  line_total,
            "sort_order":    i,
        })

    grand = round(taxable_total + cgst_total + sgst_total + igst_total, 2)
    round_off = round(round(grand) - grand, 2)
    total = round(grand + round_off, 2)

    totals = {
        "subtotal":        round(subtotal, 2),
        "discount_amount": round(discount_total, 2),
        "taxable_value":   round(taxable_total, 2),
        "cgst_amount":     round(cgst_total, 2),
        "sgst_amount":     round(sgst_total, 2),
        "igst_amount":     round(igst_total, 2),
        "round_off":       round_off,
        "total_amount":    total,
    }
    return rows, totals


async def _get_or_create_fy(db: AsyncSession, org_id: str, branch: Branch) -> FinancialYear:
    today = date.today().isoformat()
    result = await db.execute(
        select(FinancialYear).where(
            FinancialYear.org_id == org_id,
            FinancialYear.start_date <= today,
            FinancialYear.end_date >= today,
        )
    )
    fy = result.scalar_one_or_none()
    if fy:
        return fy

    t = date.today()
    if t.month >= 4:
        fy_start = date(t.year, 4, 1)
        fy_end   = date(t.year + 1, 3, 31)
        label    = f"{t.year}-{str(t.year + 1)[2:]}"
    else:
        fy_start = date(t.year - 1, 4, 1)
        fy_end   = date(t.year, 3, 31)
        label    = f"{t.year - 1}-{str(t.year)[2:]}"

    fy = FinancialYear(
        id=new_uuid(), org_id=org_id,
        legal_entity_id=branch.legal_entity_id,
        year_label=label,
        start_date=fy_start.isoformat(),
        end_date=fy_end.isoformat(),
    )
    db.add(fy)
    await db.flush()
    return fy


async def _next_number(db: AsyncSession, org_id: str, fy: FinancialYear) -> str:
    result = await db.execute(
        select(func.count()).where(
            Invoice.org_id == org_id,
            Invoice.financial_year_id == fy.id,
            Invoice.deleted_at.is_(None),
            Invoice.invoice_number.is_not(None),
        )
    )
    count = (result.scalar_one() or 0) + 1
    yr = fy.year_label.split("-")[0][-2:]           # "2026-27" → "26"
    return f"INV-{yr}-{count:04d}"


async def _enrich(db: AsyncSession, inv: Invoice) -> InvoiceOut:
    out = InvoiceOut.model_validate(inv)
    if inv.client_id:
        r = await db.execute(
            select(Client.name).where(Client.id == inv.client_id, Client.org_id == inv.org_id)
        )
        out.client_name = r.scalar_one_or_none()
    out.items = [InvoiceItemOut.model_validate(it) for it in (inv.items or [])]
    return out


async def _validate_fks(
    db: AsyncSession,
    org_id: str,
    client_id: str | None,
    items: list[InvoiceItemIn],
) -> None:
    """Ensure client_id and product_ids belong to the caller's org (prevent IDOR)."""
    if client_id:
        r = await db.execute(
            select(Client.id).where(
                Client.id == client_id,
                Client.org_id == org_id,
                Client.deleted_at.is_(None),
            )
        )
        if r.scalar_one_or_none() is None:
            raise HTTPException(422, "Invalid client.")

    product_ids = {it.product_id for it in items if it.product_id}
    for pid in product_ids:
        r = await db.execute(
            select(Product.id).where(
                Product.id == pid,
                Product.org_id == org_id,
                Product.deleted_at.is_(None),
            )
        )
        if r.scalar_one_or_none() is None:
            raise HTTPException(422, f"Invalid product: {pid}")


# ── Routes ────────────────────────────────────────────────────────────────────

@router.get("/stats", tags=["invoices"])
async def invoice_stats(
    db: AsyncSession = Depends(get_session),
    current: dict   = Depends(get_current_user),
) -> dict[str, Any]:
    """Dashboard stats: today's sales, invoice count, pending payments."""
    org_id = current["org_id"]
    today  = date.today().isoformat()

    today_sales_r = await db.execute(
        select(func.coalesce(func.sum(Invoice.total_amount), 0)).where(
            Invoice.org_id == org_id,
            Invoice.invoice_date == today,
            Invoice.deleted_at.is_(None),
            Invoice.status.in_(["confirmed", "paid"]),
        )
    )
    today_count_r = await db.execute(
        select(func.count()).where(
            Invoice.org_id == org_id,
            Invoice.invoice_date == today,
            Invoice.deleted_at.is_(None),
            Invoice.status.in_(["confirmed", "paid"]),
        )
    )
    pending_r = await db.execute(
        select(func.coalesce(func.sum(Invoice.total_amount - Invoice.paid_amount), 0)).where(
            Invoice.org_id == org_id,
            Invoice.deleted_at.is_(None),
            Invoice.status == "confirmed",
            Invoice.total_amount > Invoice.paid_amount,
        )
    )

    return {
        "today_sales":    round(float(today_sales_r.scalar_one()), 2),
        "invoices_today": int(today_count_r.scalar_one()),
        "pending_amount": round(float(pending_r.scalar_one()), 2),
        "low_stock":      0,  # placeholder until inventory module is built
    }


@router.get("", response_model=dict)
async def list_invoices(
    q:         str | None = Query(None),
    status_:   str | None = Query(None, alias="status"),
    date_from: str | None = Query(None),
    date_to:   str | None = Query(None),
    page:      int        = Query(1,  ge=1),
    page_size: int        = Query(50, ge=1, le=200),
    db:        AsyncSession = Depends(get_session),
    current:   dict        = Depends(get_current_user),
) -> dict:
    org_id = current["org_id"]
    base = select(Invoice).where(
        Invoice.org_id == org_id,
        Invoice.deleted_at.is_(None),
    )
    # Cashier/stock_manager see only their own branch's invoices
    if current.get("role") in {"cashier", "stock_manager"}:
        bid = current.get("branch_id")
        if bid:
            base = base.where(Invoice.branch_id == bid)
    # Cashier: further scope to their current open shift's time window
    if current.get("role") == "cashier":
        shift = (await db.execute(
            select(Shift).where(
                Shift.org_id == current["org_id"],
                Shift.user_id == current["user_id"],
                Shift.status == "open",
            ).order_by(Shift.opened_at.desc()).limit(1)
        )).scalar_one_or_none()
        if shift:
            base = base.where(Invoice.created_at >= shift.opened_at)
    if status_:
        base = base.where(Invoice.status == status_)
    if date_from:
        base = base.where(Invoice.invoice_date >= date_from)
    if date_to:
        base = base.where(Invoice.invoice_date <= date_to)
    if q:
        # search by invoice number; to search by client name we'd need a join
        base = base.where(Invoice.invoice_number.icontains(q))

    total_r = await db.execute(select(func.count()).select_from(base.subquery()))
    total   = total_r.scalar_one()

    rows_r = await db.execute(
        base.options(selectinload(Invoice.items))
            .order_by(Invoice.invoice_date.desc(), Invoice.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
    )
    invoices = rows_r.scalars().all()

    items = []
    for inv in invoices:
        out = InvoiceOut.model_validate(inv)
        if inv.client_id:
            r = await db.execute(
                select(Client.name).where(Client.id == inv.client_id, Client.org_id == org_id)
            )
            out.client_name = r.scalar_one_or_none()
        items.append(out.model_dump())

    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("", response_model=InvoiceOut, status_code=status.HTTP_201_CREATED)
async def create_invoice(
    body:    InvoiceIn,
    db:      AsyncSession = Depends(get_session),
    current: dict         = Depends(get_current_user),
) -> InvoiceOut:
    if current.get("role", "viewer") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    if not body.items:
        raise HTTPException(422, "Invoice must have at least one line item.")

    org_id    = current["org_id"]
    branch_id = current.get("branch_id")

    await _validate_fks(db, org_id, body.client_id, body.items)

    invoice_date = body.invoice_date or date.today().isoformat()
    await check_fy_not_locked(db, org_id, invoice_date)

    branch_r = await db.execute(select(Branch).where(Branch.org_id == org_id))
    branch   = branch_r.scalar_one_or_none()
    if not branch:
        raise HTTPException(422, "No branch found for this organisation.")
    if branch_id:
        branch_r2 = await db.execute(select(Branch).where(Branch.id == branch_id))
        b2 = branch_r2.scalar_one_or_none()
        if b2:
            branch = b2

    fy = await _get_or_create_fy(db, org_id, branch)

    item_rows, totals = _calc_items(body.items, body.supply_type)

    inv = Invoice(
        id                  = new_uuid(),
        org_id              = org_id,
        branch_id           = branch.id,
        financial_year_id   = fy.id,
        client_id           = body.client_id,
        invoice_date        = invoice_date,
        due_date            = body.due_date,
        status              = "draft",
        supply_type         = body.supply_type,
        place_of_supply     = body.place_of_supply,
        notes               = body.notes,
        created_by          = current["user_id"],
        **totals,
    )
    db.add(inv)
    await db.flush()

    for row in item_rows:
        db.add(InvoiceItem(id=new_uuid(), org_id=org_id, invoice_id=inv.id, **row))

    await db.commit()
    await db.refresh(inv)

    # reload items
    items_r = await db.execute(select(InvoiceItem).where(InvoiceItem.invoice_id == inv.id))
    inv.items = list(items_r.scalars().all())

    return await _enrich(db, inv)


@router.get("/{invoice_id}", response_model=InvoiceOut)
async def get_invoice(
    invoice_id: str,
    db:         AsyncSession = Depends(get_session),
    current:    dict         = Depends(get_current_user),
) -> InvoiceOut:
    r = await db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.org_id == current["org_id"],
                              Invoice.deleted_at.is_(None))
    )
    inv = r.scalar_one_or_none()
    if not inv:
        raise HTTPException(404, "Invoice not found.")

    items_r = await db.execute(
        select(InvoiceItem).where(InvoiceItem.invoice_id == inv.id)
                           .order_by(InvoiceItem.sort_order)
    )
    inv.items = list(items_r.scalars().all())
    return await _enrich(db, inv)


@router.put("/{invoice_id}", response_model=InvoiceOut)
async def update_invoice(
    invoice_id: str,
    body:       InvoiceIn,
    db:         AsyncSession = Depends(get_session),
    current:    dict         = Depends(get_current_user),
) -> InvoiceOut:
    if current.get("role", "viewer") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")

    org_id = current["org_id"]
    r = await db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.org_id == org_id,
                              Invoice.deleted_at.is_(None))
    )
    inv = r.scalar_one_or_none()
    if not inv:
        raise HTTPException(404, "Invoice not found.")
    if inv.status not in ("draft",):
        raise HTTPException(422, "Only draft invoices can be edited.")
    if not body.items:
        raise HTTPException(422, "Invoice must have at least one line item.")

    await _validate_fks(db, org_id, body.client_id, body.items)

    item_rows, totals = _calc_items(body.items, body.supply_type)

    inv.client_id       = body.client_id
    inv.invoice_date    = body.invoice_date or inv.invoice_date
    inv.due_date        = body.due_date
    inv.supply_type     = body.supply_type
    inv.place_of_supply = body.place_of_supply
    inv.notes           = body.notes
    inv.updated_at      = utcnow()
    for k, v in totals.items():
        setattr(inv, k, v)

    # replace line items
    old_r = await db.execute(select(InvoiceItem).where(InvoiceItem.invoice_id == inv.id))
    for old in old_r.scalars().all():
        await db.delete(old)
    await db.flush()

    for row in item_rows:
        db.add(InvoiceItem(id=new_uuid(), org_id=inv.org_id, invoice_id=inv.id, **row))

    await db.commit()
    await db.refresh(inv)

    items_r = await db.execute(select(InvoiceItem).where(InvoiceItem.invoice_id == inv.id))
    inv.items = list(items_r.scalars().all())
    return await _enrich(db, inv)


@router.patch("/{invoice_id}/status", response_model=InvoiceOut)
async def update_status(
    invoice_id: str,
    body:       StatusUpdate,
    db:         AsyncSession = Depends(get_session),
    current:    dict         = Depends(get_current_user),
) -> InvoiceOut:
    if current.get("role", "viewer") not in _STATUS_ROLES:
        raise HTTPException(403, "Insufficient permissions.")

    r = await db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.org_id == current["org_id"],
                              Invoice.deleted_at.is_(None))
    )
    inv = r.scalar_one_or_none()
    if not inv:
        raise HTTPException(404, "Invoice not found.")

    new_status = body.status
    allowed: dict[str, set[str]] = {
        "draft":     {"confirmed", "cancelled"},
        "confirmed": {"paid", "cancelled", "draft"},
        "paid":      {"cancelled"},
        "cancelled": set(),
    }
    if new_status not in allowed.get(inv.status, set()):
        raise HTTPException(422, f"Cannot move from '{inv.status}' to '{new_status}'.")

    # Block any transition that touches the books in a locked period:
    # confirming posts entries; cancelling or un-confirming (→draft) requires a reversing entry
    if new_status == "confirmed" or (
        new_status in ("cancelled", "draft") and inv.status in ("confirmed", "paid")
    ):
        await check_fy_not_locked(db, current["org_id"], inv.invoice_date)

    # Assign invoice number on first confirm
    if new_status == "confirmed" and not inv.invoice_number:
        fy_r = await db.execute(select(FinancialYear).where(FinancialYear.id == inv.financial_year_id))
        fy   = fy_r.scalar_one()
        inv.invoice_number = await _next_number(db, inv.org_id, fy)

    if new_status == "paid":
        inv.paid_amount = inv.total_amount

    inv.status     = new_status
    inv.updated_at = utcnow()

    await log_event(db, current, f"invoice.{new_status}",
                    entity_type="invoice", entity_id=inv.id,
                    meta={"invoice_number": inv.invoice_number, "total": inv.total_amount})

    await db.commit()
    await db.refresh(inv)

    items_r = await db.execute(select(InvoiceItem).where(InvoiceItem.invoice_id == inv.id))
    inv.items = list(items_r.scalars().all())
    return await _enrich(db, inv)


@router.delete("/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_invoice(
    invoice_id: str,
    db:         AsyncSession = Depends(get_session),
    current:    dict         = Depends(get_current_user),
) -> None:
    if current.get("role", "viewer") not in _DELETE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")

    r = await db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.org_id == current["org_id"],
                              Invoice.deleted_at.is_(None))
    )
    inv = r.scalar_one_or_none()
    if not inv:
        raise HTTPException(404, "Invoice not found.")

    # Deleting any invoice that ever touched the books (confirmed/paid, or was confirmed then
    # reverted to draft but retains its invoice_number) is blocked in a locked period
    if inv.status in ("confirmed", "paid") or inv.invoice_number:
        await check_fy_not_locked(db, current["org_id"], inv.invoice_date)

    inv.deleted_at = utcnow()
    inv.updated_at = utcnow()
    await db.commit()


@router.get("/{invoice_id}/pdf")
async def download_invoice_pdf(
    invoice_id: str,
    db:         AsyncSession = Depends(get_session),
    current:    dict         = Depends(get_current_user),
) -> StreamingResponse:
    """Generate and return the invoice as a PDF (application/pdf)."""
    org_id = current["org_id"]

    r = await db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.org_id == org_id,
                              Invoice.deleted_at.is_(None))
    )
    inv = r.scalar_one_or_none()
    if not inv:
        raise HTTPException(404, "Invoice not found.")

    items_r = await db.execute(
        select(InvoiceItem).where(InvoiceItem.invoice_id == inv.id).order_by(InvoiceItem.sort_order)
    )
    inv_items = list(items_r.scalars().all())

    # Fetch client details
    client_name  = client_addr = client_gstin = client_state = ""
    client_email = client_phone = ""
    if inv.client_id:
        cr = await db.execute(select(Client).where(Client.id == inv.client_id, Client.org_id == org_id))
        c  = cr.scalar_one_or_none()
        if c:
            client_name  = c.name or ""
            client_addr  = c.address or ""
            client_gstin = c.gstin or ""
            client_state = c.state_code or ""
            client_email = c.email or ""
            client_phone = c.phone or ""

    # Fetch firm details (org → legal entity → gst reg → branch)
    org = (await db.execute(select(Organisation).where(Organisation.id == org_id))).scalar_one_or_none()
    le  = (await db.execute(
        select(LegalEntity).where(LegalEntity.org_id == org_id, LegalEntity.deleted_at.is_(None))
    )).scalar_one_or_none()
    gst = None
    if le:
        gst = (await db.execute(
            select(GstRegistration).where(GstRegistration.org_id == org_id, GstRegistration.is_active == 1)
        )).scalar_one_or_none()
    branch = (await db.execute(
        select(Branch).where(Branch.org_id == org_id, Branch.deleted_at.is_(None))
    )).scalar_one_or_none()

    firm = {
        "firm_name":  (gst.trade_name if gst and gst.trade_name else None) or (le.name if le else None) or (org.name if org else ""),
        "trade_name": gst.trade_name if gst else None,
        "gstin":      gst.gstin if gst else None,
        "address":    branch.address if branch else None,
        "state":      gst.state_code if gst else None,
        "phone":      None,
        "email":      None,
        "bank_name":  None, "bank_account": None, "bank_ifsc": None, "bank_branch": None,
        "upi_id":     None, "terms": None,
    }

    invoice_dict = {
        "invoice_number": inv.invoice_number,
        "invoice_date":   inv.invoice_date,
        "due_date":       inv.due_date,
        "status":         inv.status,
        "supply_type":    inv.supply_type,
        "subtotal":       inv.subtotal,
        "taxable_value":  inv.taxable_value,
        "cgst_amount":    inv.cgst_amount,
        "sgst_amount":    inv.sgst_amount,
        "igst_amount":    inv.igst_amount,
        "round_off":      inv.round_off,
        "total_amount":   inv.total_amount,
        "notes":          inv.notes,
        "client_name":    client_name,
        "client_address": client_addr,
        "client_gstin":   client_gstin,
        "client_state":   client_state,
        "client_email":   client_email,
        "client_phone":   client_phone,
    }

    items_list = [
        {
            "description":   it.description,
            "hsn_code":      it.hsn_code,
            "quantity":      it.quantity,
            "unit":          it.unit,
            "unit_price":    it.unit_price,
            "taxable_value": it.taxable_value,
            "cgst_rate":     it.cgst_rate,
            "cgst_amount":   it.cgst_amount,
            "sgst_rate":     it.sgst_rate,
            "sgst_amount":   it.sgst_amount,
            "igst_rate":     it.igst_rate,
            "igst_amount":   it.igst_amount,
            "total_amount":  it.total_amount,
        }
        for it in inv_items
    ]

    pdf_bytes = generate_invoice_pdf(invoice_dict, items_list, firm)
    fname = f"invoice-{inv.invoice_number or inv.id}.pdf"

    import io
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
