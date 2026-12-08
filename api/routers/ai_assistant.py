"""api/routers/ai_assistant.py — Business insights derived from local data."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.inventory import Stock
from api.models.master import Client, Product
from api.models.purchases import Purchase
from api.models.sales import Invoice
from api.routers.auth import get_current_user

router = APIRouter(prefix="/ai-assistant", tags=["ai-assistant"])

_COST_ROLES = {"owner", "accountant"}


@router.get("/insights")
async def get_insights(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    is_admin = user.get("role") in _COST_ROLES

    inv_q = await db.execute(
        select(
            func.count(Invoice.id).label("count"),
            func.coalesce(func.sum(Invoice.total_amount), 0).label("total"),
            func.coalesce(
                func.sum(Invoice.total_amount - Invoice.paid_amount), 0
            ).label("outstanding"),
        ).where(Invoice.org_id == org_id, Invoice.deleted_at.is_(None))
    )
    inv_row = inv_q.one()

    client_count = (await db.execute(
        select(func.count(Client.id)).where(Client.org_id == org_id, Client.deleted_at.is_(None))
    )).scalar_one() or 0

    product_count = (await db.execute(
        select(func.count(Product.id)).where(Product.org_id == org_id, Product.deleted_at.is_(None))
    )).scalar_one() or 0

    top_clients = (await db.execute(
        select(Client.name, func.sum(Invoice.total_amount).label("total"))
        .join(Invoice, Invoice.client_id == Client.id)
        .where(Invoice.org_id == org_id, Invoice.deleted_at.is_(None))
        .group_by(Client.id, Client.name)
        .order_by(func.sum(Invoice.total_amount).desc())
        .limit(5)
    )).all()

    recent_inv = (await db.execute(
        select(Invoice.invoice_number, Invoice.invoice_date, Invoice.total_amount, Invoice.status)
        .where(Invoice.org_id == org_id, Invoice.deleted_at.is_(None))
        .order_by(Invoice.invoice_date.desc())
        .limit(5)
    )).all()

    total = float(inv_row.total)
    outstanding = float(inv_row.outstanding)
    out: dict = {
        "invoicing": {
            "total_invoices": inv_row.count,
            "total_sales": total,
            "outstanding": outstanding,
            "collection_rate": round((1 - outstanding / total) * 100, 1) if total else 100.0,
        },
        "master_data": {
            "clients": client_count,
            "products": product_count,
        },
        "top_clients": [
            {"name": r.name, "total": float(r.total)} for r in top_clients
        ],
        "recent_invoices": [
            {
                "invoice_number": r.invoice_number,
                "date": r.invoice_date,
                "total": float(r.total_amount),
                "status": r.status,
            }
            for r in recent_inv
        ],
    }

    if is_admin:
        pur_q = await db.execute(
            select(
                func.count(Purchase.id).label("count"),
                func.coalesce(func.sum(Purchase.total_amount), 0).label("total"),
            ).where(Purchase.org_id == org_id, Purchase.deleted_at.is_(None))
        )
        pur_row = pur_q.one()
        out["purchasing"] = {
            "total_purchases": pur_row.count,
            "total_purchase_value": float(pur_row.total),
        }

    return out


@router.get("/cashflow")
async def cashflow_summary(
    months: int = 6,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    is_admin = user.get("role") in _COST_ROLES

    sales_rows = (await db.execute(
        select(
            func.substr(Invoice.invoice_date, 1, 7).label("month"),
            func.sum(Invoice.total_amount).label("sales"),
        )
        .where(Invoice.org_id == org_id, Invoice.deleted_at.is_(None))
        .group_by(func.substr(Invoice.invoice_date, 1, 7))
        .order_by(func.substr(Invoice.invoice_date, 1, 7).desc())
        .limit(months)
    )).all()

    sales_map = {r.month: float(r.sales) for r in sales_rows}

    if is_admin:
        purchase_rows = (await db.execute(
            select(
                func.substr(Purchase.bill_date, 1, 7).label("month"),
                func.sum(Purchase.total_amount).label("purchases"),
            )
            .where(Purchase.org_id == org_id, Purchase.deleted_at.is_(None))
            .group_by(func.substr(Purchase.bill_date, 1, 7))
            .order_by(func.substr(Purchase.bill_date, 1, 7).desc())
            .limit(months)
        )).all()
        purchases_map = {r.month: float(r.purchases) for r in purchase_rows}
    else:
        purchases_map = {}

    all_months = sorted(set(list(sales_map.keys()) + list(purchases_map.keys())), reverse=True)[:months]

    if is_admin:
        return [
            {
                "month": m,
                "sales": sales_map.get(m, 0),
                "purchases": purchases_map.get(m, 0),
                "net": sales_map.get(m, 0) - purchases_map.get(m, 0),
            }
            for m in all_months
        ]
    return [{"month": m, "sales": sales_map.get(m, 0)} for m in all_months]


@router.get("/alerts")
async def business_alerts(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    alerts = []

    # Invoices with outstanding balance that are past due date
    overdue = (await db.execute(
        select(
            func.count(Invoice.id),
            func.sum(Invoice.total_amount - Invoice.paid_amount)
        )
        .where(
            Invoice.org_id == org_id,
            Invoice.deleted_at.is_(None),
            Invoice.status.in_(["confirmed", "partial"]),
            Invoice.paid_amount < Invoice.total_amount,
            Invoice.due_date.isnot(None),
            Invoice.due_date < func.date("now"),
        )
    )).one()
    if overdue[0]:
        alerts.append({
            "type": "overdue_invoices",
            "severity": "high",
            "message": f"{overdue[0]} invoice(s) overdue totalling ₹{float(overdue[1] or 0):,.2f}",
        })

    zero_stock = (await db.execute(
        select(func.count(Stock.id))
        .where(
            Stock.org_id == org_id,
            Stock.quantity <= 0,
        )
    )).scalar_one() or 0
    if zero_stock:
        alerts.append({
            "type": "out_of_stock",
            "severity": "medium",
            "message": f"{zero_stock} product(s) with zero or negative stock",
        })

    return alerts
