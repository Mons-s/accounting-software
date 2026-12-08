"""api/routers/reports.py — GST summary, sales summary, P&L."""
from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.master import Client, Product
from api.models.purchases import Purchase
from api.models.sales import Invoice, InvoiceItem
from api.permissions import MGR_UP, require_role
from api.routers.auth import get_current_user

router = APIRouter(prefix="/reports", tags=["reports"])


def _this_month() -> tuple[str, str]:
    today = date.today()
    start = today.replace(day=1).isoformat()
    return start, today.isoformat()


# ── Sales Summary ─────────────────────────────────────────────────────────────

@router.get("/sales-summary")
async def sales_summary(
    from_date: str | None = Query(None),
    to_date:   str | None = Query(None),
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    require_role(user, MGR_UP)
    org_id = user["org_id"]
    start, end = from_date or _this_month()[0], to_date or _this_month()[1]

    base = select(Invoice).where(
        Invoice.org_id == org_id,
        Invoice.deleted_at.is_(None),
        Invoice.status.in_(["confirmed", "paid"]),
        Invoice.invoice_date >= start,
        Invoice.invoice_date <= end,
    )
    invoices = (await db.execute(base)).scalars().all()

    totals = dict(
        invoice_count=len(invoices),
        subtotal=sum(i.subtotal for i in invoices),
        discount_amount=sum(i.discount_amount for i in invoices),
        taxable_value=sum(i.taxable_value for i in invoices),
        cgst_amount=sum(i.cgst_amount for i in invoices),
        sgst_amount=sum(i.sgst_amount for i in invoices),
        igst_amount=sum(i.igst_amount for i in invoices),
        total_amount=sum(i.total_amount for i in invoices),
        paid_amount=sum(i.paid_amount for i in invoices),
    )
    totals["pending_amount"] = round(totals["total_amount"] - totals["paid_amount"], 2)
    for k in ("subtotal", "discount_amount", "taxable_value", "cgst_amount",
              "sgst_amount", "igst_amount", "total_amount", "paid_amount"):
        totals[k] = round(totals[k], 2)

    # Daily breakdown
    daily: dict[str, float] = {}
    for inv in invoices:
        daily[inv.invoice_date] = round(daily.get(inv.invoice_date, 0) + inv.total_amount, 2)
    daily_list = [{"date": k, "total": v} for k, v in sorted(daily.items())]

    # Top clients
    client_map: dict[str, float] = {}
    for inv in invoices:
        if inv.client_id:
            client_map[inv.client_id] = round(client_map.get(inv.client_id, 0) + inv.total_amount, 2)
    client_ids = list(client_map.keys())
    cnames: dict[str, str] = {}
    if client_ids:
        rows = (await db.execute(select(Client.id, Client.name).where(Client.id.in_(client_ids)))).all()
        cnames = {r[0]: r[1] for r in rows}
    top_clients = sorted(
        [{"client_id": k, "name": cnames.get(k, "Walk-in"), "total": v} for k, v in client_map.items()],
        key=lambda x: -x["total"]
    )[:10]

    return {"from_date": start, "to_date": end, "totals": totals, "daily": daily_list, "top_clients": top_clients}


# ── GST Summary ───────────────────────────────────────────────────────────────

@router.get("/gst-summary")
async def gst_summary(
    from_date: str | None = Query(None),
    to_date:   str | None = Query(None),
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    require_role(user, MGR_UP)
    org_id = user["org_id"]
    start, end = from_date or _this_month()[0], to_date or _this_month()[1]

    items = (await db.execute(
        select(InvoiceItem).join(Invoice, Invoice.id == InvoiceItem.invoice_id).where(
            Invoice.org_id == org_id,
            Invoice.deleted_at.is_(None),
            Invoice.status.in_(["confirmed", "paid"]),
            Invoice.invoice_date >= start,
            Invoice.invoice_date <= end,
        )
    )).scalars().all()

    # Group by GST rate
    by_rate: dict[float, dict] = {}
    for it in items:
        rate = it.gst_rate
        if rate not in by_rate:
            by_rate[rate] = dict(gst_rate=rate, taxable_value=0, cgst=0, sgst=0, igst=0, total_tax=0)
        r = by_rate[rate]
        r["taxable_value"] = round(r["taxable_value"] + it.taxable_value, 2)
        r["cgst"]          = round(r["cgst"] + it.cgst_amount, 2)
        r["sgst"]          = round(r["sgst"] + it.sgst_amount, 2)
        r["igst"]          = round(r["igst"] + it.igst_amount, 2)
        r["total_tax"]     = round(r["total_tax"] + it.cgst_amount + it.sgst_amount + it.igst_amount, 2)

    rows = sorted(by_rate.values(), key=lambda x: x["gst_rate"])
    grand = dict(
        taxable_value=round(sum(r["taxable_value"] for r in rows), 2),
        cgst=round(sum(r["cgst"] for r in rows), 2),
        sgst=round(sum(r["sgst"] for r in rows), 2),
        igst=round(sum(r["igst"] for r in rows), 2),
        total_tax=round(sum(r["total_tax"] for r in rows), 2),
    )
    return {"from_date": start, "to_date": end, "by_rate": rows, "grand": grand}


# ── P&L Summary ───────────────────────────────────────────────────────────────

@router.get("/profit-loss")
async def profit_loss(
    from_date: str | None = Query(None),
    to_date:   str | None = Query(None),
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    require_role(user, MGR_UP)
    org_id = user["org_id"]
    start, end = from_date or _this_month()[0], to_date or _this_month()[1]

    income = (await db.execute(
        select(func.sum(Invoice.taxable_value)).where(
            Invoice.org_id == org_id, Invoice.deleted_at.is_(None),
            Invoice.status.in_(["confirmed", "paid"]),
            Invoice.invoice_date >= start, Invoice.invoice_date <= end,
        )
    )).scalar_one_or_none() or 0

    cogs = (await db.execute(
        select(func.sum(Purchase.taxable_value)).where(
            Purchase.org_id == org_id, Purchase.deleted_at.is_(None),
            Purchase.status.in_(["confirmed", "paid"]),
            Purchase.bill_date >= start, Purchase.bill_date <= end,
        )
    )).scalar_one_or_none() or 0

    gross_profit = round(income - cogs, 2)
    gp_pct = round(gross_profit / income * 100, 1) if income else 0

    return {
        "from_date": start, "to_date": end,
        "income":       round(income, 2),
        "cogs":         round(cogs, 2),
        "gross_profit": gross_profit,
        "gp_pct":       gp_pct,
    }


# ── Top Products ──────────────────────────────────────────────────────────────

@router.get("/top-products")
async def top_products(
    from_date: str | None = Query(None),
    to_date:   str | None = Query(None),
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    require_role(user, MGR_UP)
    org_id = user["org_id"]
    start, end = from_date or _this_month()[0], to_date or _this_month()[1]

    items = (await db.execute(
        select(InvoiceItem).join(Invoice, Invoice.id == InvoiceItem.invoice_id).where(
            Invoice.org_id == org_id,
            Invoice.deleted_at.is_(None),
            Invoice.status.in_(["confirmed", "paid"]),
            Invoice.invoice_date >= start,
            Invoice.invoice_date <= end,
        )
    )).scalars().all()

    prod_map: dict[str, dict] = {}
    for it in items:
        key = it.product_id or it.description
        if key not in prod_map:
            prod_map[key] = {"product_id": it.product_id, "description": it.description, "qty": 0, "total": 0}
        prod_map[key]["qty"]   = round(prod_map[key]["qty"] + it.quantity, 2)
        prod_map[key]["total"] = round(prod_map[key]["total"] + it.total_amount, 2)

    # Enrich with product names
    pids = [v["product_id"] for v in prod_map.values() if v["product_id"]]
    pnames: dict[str, str] = {}
    if pids:
        rows = (await db.execute(select(Product.id, Product.name).where(Product.id.in_(pids)))).all()
        pnames = {r[0]: r[1] for r in rows}
    for v in prod_map.values():
        if v["product_id"]:
            v["name"] = pnames.get(v["product_id"], v["description"])
        else:
            v["name"] = v["description"]

    top = sorted(prod_map.values(), key=lambda x: -x["total"])[:20]
    return {"from_date": start, "to_date": end, "products": top}
