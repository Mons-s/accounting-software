"""api/routers/products.py — Products CRUD.

Roles:
  - view: all authenticated users
  - create/update: owner, accountant, stock_manager
  - delete (soft): owner, accountant
  - purchase_price: exposed only to owner, accountant
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.master import Product
from api.routers.auth import get_current_user

router = APIRouter(prefix="/products", tags=["products"])

_WRITE_ROLES = {"owner", "accountant", "stock_manager"}
_COST_ROLES  = {"owner", "accountant"}


class ProductIn(BaseModel):
    name: str
    sku: str | None = None
    barcode: str | None = None
    hsn_code: str | None = None
    unit: str = "pcs"
    purchase_price: float | None = None
    sale_price: float = 0.0
    gst_rate: float = 18.0


class ProductOut(BaseModel):
    id: str
    name: str
    sku: str | None
    barcode: str | None
    hsn_code: str | None
    unit: str
    sale_price: float
    purchase_price: float | None
    gst_rate: float
    is_active: int
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}


def _out(p: Product, role: str) -> ProductOut:
    obj = ProductOut.model_validate(p)
    if role not in _COST_ROLES:
        obj.purchase_price = None
    return obj


@router.get("", response_model=dict)
async def list_products(
    q:         str | None = Query(None, description="Search name/SKU/barcode"),
    active:    int | None = Query(None, description="Filter by is_active (0 or 1)"),
    page:      int        = Query(1,  ge=1),
    page_size: int        = Query(50, ge=1, le=200),
    db:        AsyncSession = Depends(get_session),
    current:   dict        = Depends(get_current_user),
) -> dict:
    org_id = current["org_id"]
    base = select(Product).where(
        Product.org_id == org_id,
        Product.deleted_at.is_(None),
    )
    if q:
        base = base.where(
            or_(
                Product.name.icontains(q),
                Product.sku.icontains(q),
                Product.barcode.icontains(q),
            )
        )
    if active is not None:
        base = base.where(Product.is_active == active)

    total = await db.scalar(select(func.count()).select_from(base.subquery()))
    rows  = (await db.execute(
        base.order_by(Product.name)
            .offset((page - 1) * page_size)
            .limit(page_size)
    )).scalars().all()

    return {
        "items":     [_out(p, current["role"]) for p in rows],
        "total":     total,
        "page":      page,
        "page_size": page_size,
    }


@router.post("", response_model=ProductOut, status_code=201)
async def create_product(
    body:    ProductIn,
    db:      AsyncSession = Depends(get_session),
    current: dict         = Depends(get_current_user),
) -> ProductOut:
    if current["role"] not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")

    p = Product(
        id=new_uuid(), org_id=current["org_id"],
        name=body.name, sku=body.sku, barcode=body.barcode,
        hsn_code=body.hsn_code, unit=body.unit,
        purchase_price=body.purchase_price if current["role"] in _COST_ROLES else None,
        sale_price=body.sale_price, gst_rate=body.gst_rate,
    )
    db.add(p)
    await db.flush()
    return _out(p, current["role"])


@router.get("/{product_id}", response_model=ProductOut)
async def get_product(
    product_id: str,
    db:         AsyncSession = Depends(get_session),
    current:    dict         = Depends(get_current_user),
) -> ProductOut:
    p = await db.get(Product, product_id)
    if not p or p.org_id != current["org_id"] or p.deleted_at:
        raise HTTPException(404, "Product not found.")
    return _out(p, current["role"])


@router.put("/{product_id}", response_model=ProductOut)
async def update_product(
    product_id: str,
    body:       ProductIn,
    db:         AsyncSession = Depends(get_session),
    current:    dict         = Depends(get_current_user),
) -> ProductOut:
    if current["role"] not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")

    p = await db.get(Product, product_id)
    if not p or p.org_id != current["org_id"] or p.deleted_at:
        raise HTTPException(404, "Product not found.")

    p.name      = body.name
    p.sku       = body.sku
    p.barcode   = body.barcode
    p.hsn_code  = body.hsn_code
    p.unit      = body.unit
    p.sale_price = body.sale_price
    p.gst_rate  = body.gst_rate
    p.updated_at = utcnow()
    if current["role"] in _COST_ROLES:
        p.purchase_price = body.purchase_price

    return _out(p, current["role"])


@router.patch("/{product_id}/toggle", response_model=ProductOut)
async def toggle_product(
    product_id: str,
    db:         AsyncSession = Depends(get_session),
    current:    dict         = Depends(get_current_user),
) -> ProductOut:
    if current["role"] not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")

    p = await db.get(Product, product_id)
    if not p or p.org_id != current["org_id"] or p.deleted_at:
        raise HTTPException(404, "Product not found.")

    p.is_active  = 0 if p.is_active else 1
    p.updated_at = utcnow()
    return _out(p, current["role"])


@router.delete("/{product_id}", status_code=204)
async def delete_product(
    product_id: str,
    db:         AsyncSession = Depends(get_session),
    current:    dict         = Depends(get_current_user),
) -> None:
    if current["role"] not in _COST_ROLES:
        raise HTTPException(403, "Insufficient permissions.")

    p = await db.get(Product, product_id)
    if not p or p.org_id != current["org_id"]:
        raise HTTPException(404, "Product not found.")

    p.deleted_at = utcnow()
    p.is_active  = 0
