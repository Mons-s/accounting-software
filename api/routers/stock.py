"""api/routers/stock.py — Stock levels and adjustments."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.inventory import Stock, StockMovement
from api.models.master import Product
from api.models.tenancy import Warehouse
from api.routers.auth import get_current_user

router = APIRouter(prefix="/stock", tags=["stock"])

_WRITE_ROLES = {"owner", "accountant", "stock_manager", "branch_manager"}


class AdjustmentIn(BaseModel):
    warehouse_id: str
    product_id: str
    quantity_change: float
    reason: str = "adjustment"


@router.get("/warehouses")
async def list_warehouses(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    rows = (await db.execute(
        select(Warehouse).where(Warehouse.org_id == org_id, Warehouse.deleted_at.is_(None))
    )).scalars().all()
    return [{"id": w.id, "name": w.name, "branch_id": w.branch_id, "is_default": w.is_default} for w in rows]


@router.get("")
async def list_stock(
    warehouse_id: str | None = Query(None),
    q: str | None = Query(None),
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    stmt = (
        select(Stock, Product.name, Product.sku, Product.unit)
        .join(Product, Stock.product_id == Product.id)
        .where(Stock.org_id == org_id, Product.org_id == org_id, Product.deleted_at.is_(None))
    )
    if warehouse_id:
        stmt = stmt.where(Stock.warehouse_id == warehouse_id)
    if q:
        stmt = stmt.where(Product.name.ilike(f"%{q}%"))
    stmt = stmt.order_by(Product.name)
    rows = (await db.execute(stmt)).all()
    return [
        {
            "id": r.Stock.id,
            "warehouse_id": r.Stock.warehouse_id,
            "product_id": r.Stock.product_id,
            "product_name": r.name,
            "sku": r.sku,
            "unit": r.unit,
            "quantity": r.Stock.quantity,
            "updated_at": r.Stock.updated_at,
        }
        for r in rows
    ]


@router.get("/summary")
async def stock_summary(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    total_items = (await db.execute(
        select(func.count(Stock.id)).where(Stock.org_id == org_id)
    )).scalar_one_or_none() or 0
    low_stock = (await db.execute(
        select(func.count(Stock.id)).where(Stock.org_id == org_id, Stock.quantity <= 5, Stock.quantity > 0)
    )).scalar_one_or_none() or 0
    out_of_stock = (await db.execute(
        select(func.count(Stock.id)).where(Stock.org_id == org_id, Stock.quantity <= 0)
    )).scalar_one_or_none() or 0
    return {"total_items": total_items, "low_stock": low_stock, "out_of_stock": out_of_stock}


@router.post("/adjustment", status_code=201)
async def adjust_stock(
    body: AdjustmentIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]

    # Validate warehouse belongs to org
    wh = (await db.execute(
        select(Warehouse.id).where(Warehouse.id == body.warehouse_id, Warehouse.org_id == org_id)
    )).scalar_one_or_none()
    if not wh:
        raise HTTPException(422, "Invalid warehouse.")

    # Validate product belongs to org
    prod = (await db.execute(
        select(Product.id).where(Product.id == body.product_id, Product.org_id == org_id, Product.deleted_at.is_(None))
    )).scalar_one_or_none()
    if not prod:
        raise HTTPException(422, "Invalid product.")

    # Upsert Stock row
    stock = (await db.execute(
        select(Stock).where(Stock.warehouse_id == body.warehouse_id, Stock.product_id == body.product_id)
    )).scalar_one_or_none()

    if stock:
        stock.quantity = round(stock.quantity + body.quantity_change, 4)
        stock.updated_at = utcnow()
    else:
        stock = Stock(
            id=new_uuid(), org_id=org_id,
            warehouse_id=body.warehouse_id, product_id=body.product_id,
            quantity=round(body.quantity_change, 4),
        )
        db.add(stock)

    db.add(StockMovement(
        id=new_uuid(), org_id=org_id,
        warehouse_id=body.warehouse_id, product_id=body.product_id,
        movement_type="adjustment", quantity_change=body.quantity_change,
        ref_type="adjustment", created_by=user["user_id"],
    ))
    await db.commit()
    return {"quantity": stock.quantity}
