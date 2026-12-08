"""api/routers/accounting.py — Ledger accounts and journal entries (read + manual entry)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.accounting import JournalEntry, JournalEntryLine
from api.models.master import LedgerAccount
from api.models.tenancy import LegalEntity
from api.permissions import ADMIN, require_role
from api.routers.auth import get_current_user

router = APIRouter(prefix="/accounting", tags=["accounting"])

_WRITE_ROLES = {"owner", "accountant"}


@router.get("/ledger-accounts")
async def list_ledger_accounts(
    account_type: str | None = Query(None),
    q: str | None = Query(None),
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    require_role(user, ADMIN)
    org_id = user["org_id"]
    stmt = select(LedgerAccount).where(
        LedgerAccount.org_id == org_id, LedgerAccount.deleted_at.is_(None)
    )
    if account_type:
        stmt = stmt.where(LedgerAccount.account_type == account_type)
    if q:
        stmt = stmt.where(LedgerAccount.name.ilike(f"%{q}%"))
    stmt = stmt.order_by(LedgerAccount.account_type, LedgerAccount.name)
    accounts = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": a.id, "name": a.name, "account_type": a.account_type,
            "group_name": a.group_name, "parent_id": a.parent_id,
            "opening_balance": a.opening_balance, "is_system": bool(a.is_system),
        }
        for a in accounts
    ]


@router.get("/journal-entries")
async def list_journal_entries(
    from_date: str | None = Query(None),
    to_date: str | None = Query(None),
    ref_type: str | None = Query(None),
    skip: int = 0, limit: int = 50,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    require_role(user, ADMIN)
    org_id = user["org_id"]
    stmt = select(JournalEntry).where(JournalEntry.org_id == org_id)
    if from_date:
        stmt = stmt.where(JournalEntry.entry_date >= from_date)
    if to_date:
        stmt = stmt.where(JournalEntry.entry_date <= to_date)
    if ref_type:
        stmt = stmt.where(JournalEntry.ref_type == ref_type)
    stmt = stmt.order_by(JournalEntry.entry_date.desc(), JournalEntry.created_at.desc()).offset(skip).limit(limit)
    entries = (await db.execute(stmt)).scalars().all()

    result = []
    for je in entries:
        lines = (await db.execute(
            select(JournalEntryLine).where(JournalEntryLine.journal_entry_id == je.id)
        )).scalars().all()
        result.append({
            "id": je.id, "entry_date": je.entry_date, "ref_type": je.ref_type, "ref_id": je.ref_id,
            "narration": je.narration, "is_reconciled": bool(je.is_reconciled), "created_at": je.created_at,
            "lines": [
                {"id": l.id, "account_id": l.account_id, "debit": l.debit, "credit": l.credit, "narration": l.narration}
                for l in lines
            ],
        })
    return result


@router.get("/trial-balance")
async def trial_balance(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    """Sum all JE lines by account to produce a trial balance."""
    require_role(user, ADMIN)
    from sqlalchemy import func
    org_id = user["org_id"]

    rows = (await db.execute(
        select(
            JournalEntryLine.account_id,
            LedgerAccount.name,
            LedgerAccount.account_type,
            func.sum(JournalEntryLine.debit).label("total_debit"),
            func.sum(JournalEntryLine.credit).label("total_credit"),
        )
        .join(LedgerAccount, JournalEntryLine.account_id == LedgerAccount.id)
        .where(JournalEntryLine.org_id == org_id)
        .group_by(JournalEntryLine.account_id, LedgerAccount.name, LedgerAccount.account_type)
        .order_by(LedgerAccount.account_type, LedgerAccount.name)
    )).all()

    return [
        {
            "account_id": r.account_id, "name": r.name, "account_type": r.account_type,
            "total_debit": round(r.total_debit or 0, 2), "total_credit": round(r.total_credit or 0, 2),
            "balance": round((r.total_debit or 0) - (r.total_credit or 0), 2),
        }
        for r in rows
    ]
