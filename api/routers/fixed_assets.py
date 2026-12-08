"""api/routers/fixed_assets.py — Fixed assets register."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.fixed_assets import ASSET_CATEGORIES, AssetDepreciation, FixedAsset
from api.models.master import FinancialYear
from api.models.tenancy import Branch
from api.routers.auth import get_current_user
from api.routers.purchases import _get_or_create_fy

router = APIRouter(prefix="/fixed-assets", tags=["fixed-assets"])

_WRITE_ROLES  = {"owner", "accountant", "branch_manager"}
_ADMIN_ROLES  = {"owner", "accountant"}


class AssetIn(BaseModel):
    name: str
    category: str = "Other"
    purchase_date: str
    purchase_cost: float
    useful_life_months: int = 60
    depreciation_method: str = "SLM"
    salvage_value: float = 0
    notes: str | None = None


class DepreciationIn(BaseModel):
    period_label: str
    depreciation_amount: float
    entry_date: str
    notes: str | None = None


class DisposeIn(BaseModel):
    disposal_date: str
    disposal_value: float = 0
    notes: str | None = None


def _asset_dict(a: FixedAsset) -> dict:
    nbv = a.purchase_cost - a.accumulated_depreciation
    return {
        "id": a.id, "asset_code": a.asset_code, "name": a.name, "category": a.category,
        "purchase_date": a.purchase_date, "purchase_cost": a.purchase_cost,
        "useful_life_months": a.useful_life_months, "depreciation_method": a.depreciation_method,
        "salvage_value": a.salvage_value, "accumulated_depreciation": a.accumulated_depreciation,
        "net_book_value": max(nbv, a.salvage_value),
        "status": a.status, "disposal_date": a.disposal_date, "disposal_value": a.disposal_value,
        "notes": a.notes, "created_at": a.created_at,
    }


async def _next_code(db: AsyncSession, org_id: str) -> str:
    count = (await db.execute(
        select(func.count(FixedAsset.id)).where(FixedAsset.org_id == org_id)
    )).scalar_one() or 0
    return f"FA-{count + 1:04d}"


@router.get("/summary")
async def asset_summary(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    rows = (await db.execute(
        select(FixedAsset).where(FixedAsset.org_id == org_id, FixedAsset.deleted_at.is_(None))
    )).scalars().all()
    total = len(rows)
    active = sum(1 for r in rows if r.status == "Active")
    disposed = sum(1 for r in rows if r.status == "Disposed")
    total_cost = sum(r.purchase_cost for r in rows)
    total_nbv = sum(max(r.purchase_cost - r.accumulated_depreciation, r.salvage_value) for r in rows)
    return {
        "total_assets": total, "active_count": active, "disposed_count": disposed,
        "total_cost": total_cost, "total_net_book_value": total_nbv,
    }


@router.get("")
async def list_assets(
    category: str | None = Query(None),
    status: str | None = Query(None),
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    stmt = select(FixedAsset).where(
        FixedAsset.org_id == user["org_id"], FixedAsset.deleted_at.is_(None)
    )
    if category:
        stmt = stmt.where(FixedAsset.category == category)
    if status:
        stmt = stmt.where(FixedAsset.status == status)
    stmt = stmt.order_by(FixedAsset.purchase_date.desc())
    assets = (await db.execute(stmt)).scalars().all()
    return [_asset_dict(a) for a in assets]


@router.get("/categories")
async def get_categories():
    return list(ASSET_CATEGORIES)


@router.post("", status_code=201)
async def create_asset(
    body: AssetIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]
    branch_id = (await db.execute(select(Branch.id).where(Branch.org_id == org_id))).scalar_one_or_none()
    if not branch_id:
        raise HTTPException(422, "No branch found.")

    a = FixedAsset(
        id=new_uuid(), org_id=org_id, branch_id=branch_id,
        asset_code=await _next_code(db, org_id),
        name=body.name, category=body.category,
        purchase_date=body.purchase_date, purchase_cost=body.purchase_cost,
        useful_life_months=body.useful_life_months,
        depreciation_method=body.depreciation_method,
        salvage_value=body.salvage_value, notes=body.notes,
        created_by=user["user_id"],
    )
    db.add(a)
    await db.commit()
    await db.refresh(a)
    return _asset_dict(a)


@router.put("/{asset_id}")
async def update_asset(
    asset_id: str,
    body: AssetIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    a = (await db.execute(
        select(FixedAsset).where(
            FixedAsset.id == asset_id, FixedAsset.org_id == user["org_id"],
            FixedAsset.deleted_at.is_(None)
        )
    )).scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Asset not found.")
    a.name = body.name
    a.category = body.category
    a.purchase_date = body.purchase_date
    a.purchase_cost = body.purchase_cost
    a.useful_life_months = body.useful_life_months
    a.depreciation_method = body.depreciation_method
    a.salvage_value = body.salvage_value
    a.notes = body.notes
    await db.commit()
    await db.refresh(a)
    return _asset_dict(a)


@router.post("/{asset_id}/depreciation", status_code=201)
async def add_depreciation(
    asset_id: str,
    body: DepreciationIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]
    a = (await db.execute(
        select(FixedAsset).where(
            FixedAsset.id == asset_id, FixedAsset.org_id == org_id,
            FixedAsset.deleted_at.is_(None), FixedAsset.status == "Active",
        )
    )).scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Active asset not found.")

    fy_id = await _get_or_create_fy(db, org_id)
    dep = AssetDepreciation(
        id=new_uuid(), org_id=org_id, asset_id=asset_id,
        financial_year_id=fy_id,
        period_label=body.period_label,
        depreciation_amount=body.depreciation_amount,
        entry_date=body.entry_date, notes=body.notes,
        created_by=user["user_id"],
    )
    db.add(dep)
    a.accumulated_depreciation = round(a.accumulated_depreciation + body.depreciation_amount, 4)
    await db.commit()
    return {"id": dep.id, "period_label": dep.period_label, "depreciation_amount": dep.depreciation_amount}


@router.get("/{asset_id}/depreciation")
async def list_depreciation(
    asset_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    deps = (await db.execute(
        select(AssetDepreciation).where(
            AssetDepreciation.asset_id == asset_id, AssetDepreciation.org_id == org_id
        ).order_by(AssetDepreciation.entry_date)
    )).scalars().all()
    return [
        {"id": d.id, "period_label": d.period_label, "depreciation_amount": d.depreciation_amount,
         "entry_date": d.entry_date, "notes": d.notes}
        for d in deps
    ]


@router.post("/{asset_id}/dispose")
async def dispose_asset(
    asset_id: str,
    body: DisposeIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _ADMIN_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    a = (await db.execute(
        select(FixedAsset).where(
            FixedAsset.id == asset_id, FixedAsset.org_id == user["org_id"],
            FixedAsset.status == "Active", FixedAsset.deleted_at.is_(None)
        )
    )).scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Active asset not found.")
    a.status = "Disposed"
    a.disposal_date = body.disposal_date
    a.disposal_value = body.disposal_value
    if body.notes:
        a.notes = body.notes
    await db.commit()
    await db.refresh(a)
    return _asset_dict(a)
