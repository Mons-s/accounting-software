"""api/routers/tds.py — TDS (Tax Deducted at Source) CRUD."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.master import Vendor, FinancialYear
from api.models.tds import TDSEntry
from api.models.tenancy import Branch
from api.routers.auth import get_current_user
from api.routers.financial_year import check_fy_not_locked
from api.routers.purchases import _get_or_create_fy

router = APIRouter(prefix="/tds", tags=["tds"])

_WRITE_ROLES  = {"owner", "accountant"}
_DELETE_ROLES = {"owner", "accountant"}

TDS_SECTIONS = [
    "192", "194", "194A", "194B", "194C", "194D", "194E",
    "194G", "194H", "194I", "194IA", "194IB", "194J", "194K",
    "194LA", "194M", "194N", "194O", "194Q", "206C", "Other",
]


class TDSEntryIn(BaseModel):
    deductee_name: str
    deductee_pan: str | None = None
    vendor_id: str | None = None
    section: str
    payment_date: str | None = None
    payment_amount: float
    tds_rate: float
    tds_amount: float | None = None   # auto-computed if omitted
    challan_number: str | None = None
    deposited_at: str | None = None
    description: str | None = None


class TDSUpdateIn(BaseModel):
    challan_number: str | None = None
    deposited_at: str | None = None


def _to_dict(e: TDSEntry, vendor_name: str | None = None) -> dict:
    return {
        "id": e.id,
        "section": e.section,
        "payment_date": e.payment_date,
        "payment_amount": e.payment_amount,
        "tds_rate": e.tds_rate,
        "tds_amount": e.tds_amount,
        "deductee_name": e.deductee_name,
        "deductee_pan": e.deductee_pan,
        "vendor_id": e.vendor_id,
        "vendor_name": vendor_name,
        "challan_number": e.challan_number,
        "deposited_at": e.deposited_at,
        "description": e.description,
        "financial_year_id": e.financial_year_id,
        "created_at": e.created_at,
        "updated_at": e.updated_at,
    }


@router.get("/summary")
async def tds_summary(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    rows = (await db.execute(
        select(
            TDSEntry.section,
            func.count(TDSEntry.id).label("count"),
            func.sum(TDSEntry.payment_amount).label("payment_total"),
            func.sum(TDSEntry.tds_amount).label("tds_total"),
        ).where(TDSEntry.org_id == org_id, TDSEntry.deleted_at.is_(None))
        .group_by(TDSEntry.section)
    )).all()

    total_tds = sum(r.tds_total or 0 for r in rows)
    deposited = (await db.execute(
        select(func.sum(TDSEntry.tds_amount)).where(
            TDSEntry.org_id == org_id,
            TDSEntry.deleted_at.is_(None),
            TDSEntry.deposited_at.isnot(None),
        )
    )).scalar_one_or_none() or 0

    return {
        "total_tds_deducted": round(total_tds, 2),
        "total_tds_deposited": round(deposited, 2),
        "pending_deposit": round(total_tds - deposited, 2),
        "by_section": [
            {
                "section": r.section,
                "count": r.count,
                "payment_total": round(r.payment_total or 0, 2),
                "tds_total": round(r.tds_total or 0, 2),
            }
            for r in rows
        ],
    }


@router.get("")
async def list_tds_entries(
    section: str | None = Query(None),
    skip: int = 0,
    limit: int = 50,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    stmt = (
        select(TDSEntry)
        .where(TDSEntry.org_id == org_id, TDSEntry.deleted_at.is_(None))
    )
    if section:
        stmt = stmt.where(TDSEntry.section == section)
    stmt = stmt.order_by(TDSEntry.payment_date.desc()).offset(skip).limit(limit)
    entries = (await db.execute(stmt)).scalars().all()

    vendor_ids = {e.vendor_id for e in entries if e.vendor_id}
    vmap: dict[str, str] = {}
    if vendor_ids:
        rows = (await db.execute(
            select(Vendor.id, Vendor.name).where(Vendor.id.in_(vendor_ids), Vendor.org_id == org_id)
        )).all()
        vmap = {r[0]: r[1] for r in rows}

    return [_to_dict(e, vmap.get(e.vendor_id or "")) for e in entries]


@router.post("", status_code=201)
async def create_tds_entry(
    body: TDSEntryIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]

    if body.section not in TDS_SECTIONS:
        raise HTTPException(422, f"Unknown TDS section {body.section!r}.")

    branch = (await db.execute(select(Branch.id).where(Branch.org_id == org_id))).scalar_one_or_none()
    if not branch:
        raise HTTPException(422, "No branch found.")

    doc_date = body.payment_date or date.today().isoformat()
    await check_fy_not_locked(db, org_id, doc_date)
    fy_id = await _get_or_create_fy(db, org_id)

    if body.vendor_id:
        ok = (await db.execute(
            select(Vendor.id).where(Vendor.id == body.vendor_id, Vendor.org_id == org_id, Vendor.deleted_at.is_(None))
        )).scalar_one_or_none()
        if not ok:
            raise HTTPException(422, "Invalid vendor.")

    tds_amount = body.tds_amount
    if tds_amount is None:
        tds_amount = round(body.payment_amount * body.tds_rate / 100, 2)

    e = TDSEntry(
        id=new_uuid(), org_id=org_id, branch_id=branch, financial_year_id=fy_id,
        vendor_id=body.vendor_id,
        deductee_name=body.deductee_name,
        deductee_pan=body.deductee_pan,
        section=body.section,
        payment_date=doc_date,
        payment_amount=body.payment_amount,
        tds_rate=body.tds_rate,
        tds_amount=tds_amount,
        challan_number=body.challan_number,
        deposited_at=body.deposited_at,
        description=body.description,
        created_by=user["user_id"],
    )
    db.add(e)
    await db.commit()
    await db.refresh(e)
    return _to_dict(e)


@router.patch("/{entry_id}")
async def update_tds_entry(
    entry_id: str,
    body: TDSUpdateIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    e = (await db.execute(
        select(TDSEntry).where(TDSEntry.id == entry_id, TDSEntry.org_id == user["org_id"],
                               TDSEntry.deleted_at.is_(None))
    )).scalar_one_or_none()
    if not e:
        raise HTTPException(404, "TDS entry not found.")
    if body.challan_number is not None:
        e.challan_number = body.challan_number
    if body.deposited_at is not None:
        e.deposited_at = body.deposited_at
    await db.commit()
    await db.refresh(e)
    return _to_dict(e)


@router.delete("/{entry_id}", status_code=204)
async def delete_tds_entry(
    entry_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _DELETE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    e = (await db.execute(
        select(TDSEntry).where(TDSEntry.id == entry_id, TDSEntry.org_id == user["org_id"],
                               TDSEntry.deleted_at.is_(None))
    )).scalar_one_or_none()
    if not e:
        raise HTTPException(404, "TDS entry not found.")
    e.deleted_at = utcnow()
    await db.commit()
