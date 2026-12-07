"""api/routers/credit_notes.py — Credit notes (sales returns)."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.master import Client, FinancialYear
from api.models.sales import CreditNote, Invoice
from api.models.tenancy import Branch, GstRegistration
from api.routers.auth import get_current_user
from api.routers.financial_year import check_fy_not_locked
from api.routers.purchases import _get_or_create_fy

router = APIRouter(prefix="/credit-notes", tags=["credit_notes"])

_WRITE_ROLES  = {"owner", "accountant"}
_DELETE_ROLES = {"owner", "accountant"}


class CreditNoteIn(BaseModel):
    original_invoice_id: str | None = None
    client_id: str | None = None
    note_date: str | None = None
    reason: str | None = None
    total_amount: float
    cgst_amount: float = 0.0
    sgst_amount: float = 0.0
    igst_amount: float = 0.0


async def _enrich(db, notes: list[CreditNote], org_id: str) -> list[dict]:
    client_ids = {n.client_id for n in notes if n.client_id}
    cmap: dict[str, str] = {}
    if client_ids:
        rows = (await db.execute(
            select(Client.id, Client.name).where(Client.id.in_(client_ids), Client.org_id == org_id)
        )).all()
        cmap = {r[0]: r[1] for r in rows}

    inv_ids = {n.original_invoice_id for n in notes if n.original_invoice_id}
    imap: dict[str, str] = {}
    if inv_ids:
        rows = (await db.execute(
            select(Invoice.id, Invoice.invoice_number).where(Invoice.id.in_(inv_ids), Invoice.org_id == org_id)
        )).all()
        imap = {r[0]: r[1] for r in rows}

    return [
        {
            "id": n.id, "note_number": n.note_number, "note_date": n.note_date,
            "reason": n.reason, "total_amount": n.total_amount,
            "cgst_amount": n.cgst_amount, "sgst_amount": n.sgst_amount, "igst_amount": n.igst_amount,
            "client_id": n.client_id, "client_name": cmap.get(n.client_id or ""),
            "original_invoice_id": n.original_invoice_id,
            "original_invoice_number": imap.get(n.original_invoice_id or ""),
            "created_at": n.created_at, "updated_at": n.updated_at,
        }
        for n in notes
    ]


@router.get("")
async def list_credit_notes(
    skip: int = 0, limit: int = 50,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    stmt = select(CreditNote).where(
        CreditNote.org_id == org_id, CreditNote.deleted_at.is_(None)
    ).order_by(CreditNote.note_date.desc()).offset(skip).limit(limit)
    notes = (await db.execute(stmt)).scalars().all()
    return await _enrich(db, list(notes), org_id)


@router.post("", status_code=201)
async def create_credit_note(
    body: CreditNoteIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]

    branch = (await db.execute(select(Branch.id).where(Branch.org_id == org_id))).scalar_one_or_none()
    if not branch:
        raise HTTPException(422, "No branch found.")

    doc_date = body.note_date or date.today().isoformat()
    await check_fy_not_locked(db, org_id, doc_date)
    fy_id = await _get_or_create_fy(db, org_id)

    if body.client_id:
        ok = (await db.execute(
            select(Client.id).where(Client.id == body.client_id, Client.org_id == org_id, Client.deleted_at.is_(None))
        )).scalar_one_or_none()
        if not ok:
            raise HTTPException(422, "Invalid client.")

    if body.original_invoice_id:
        ok = (await db.execute(
            select(Invoice.id).where(Invoice.id == body.original_invoice_id, Invoice.org_id == org_id)
        )).scalar_one_or_none()
        if not ok:
            raise HTTPException(422, "Invalid invoice.")

    gst_reg = (await db.execute(
        select(GstRegistration.id).where(GstRegistration.org_id == org_id)
    )).scalar_one_or_none()

    # Auto-generate note number
    count = (await db.execute(
        select(CreditNote).where(CreditNote.org_id == org_id, CreditNote.financial_year_id == fy_id)
    )).scalars().all()
    note_number = f"CN-{len(count) + 1:04d}"

    n = CreditNote(
        id=new_uuid(), org_id=org_id, branch_id=branch, financial_year_id=fy_id,
        gst_registration_id=gst_reg,
        client_id=body.client_id, original_invoice_id=body.original_invoice_id,
        note_number=note_number,
        note_date=doc_date,
        reason=body.reason,
        total_amount=body.total_amount, cgst_amount=body.cgst_amount,
        sgst_amount=body.sgst_amount, igst_amount=body.igst_amount,
        created_by=user["user_id"],
    )
    db.add(n)
    await db.commit()
    await db.refresh(n)
    return (await _enrich(db, [n], org_id))[0]


@router.get("/{note_id}")
async def get_credit_note(
    note_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    n = (await db.execute(
        select(CreditNote).where(CreditNote.id == note_id, CreditNote.org_id == user["org_id"],
                                 CreditNote.deleted_at.is_(None))
    )).scalar_one_or_none()
    if not n:
        raise HTTPException(404, "Credit note not found.")
    return (await _enrich(db, [n], user["org_id"]))[0]


@router.delete("/{note_id}", status_code=204)
async def delete_credit_note(
    note_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _DELETE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    n = (await db.execute(
        select(CreditNote).where(CreditNote.id == note_id, CreditNote.org_id == user["org_id"],
                                 CreditNote.deleted_at.is_(None))
    )).scalar_one_or_none()
    if not n:
        raise HTTPException(404, "Credit note not found.")
    n.deleted_at = utcnow()
    await db.commit()
