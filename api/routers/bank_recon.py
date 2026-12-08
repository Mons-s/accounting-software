"""api/routers/bank_recon.py — Bank statement import and reconciliation."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.accounting import BankStatementLine, JournalEntry, JournalEntryLine
from api.models.base import new_uuid, utcnow
from api.models.master import LedgerAccount
from api.models.tenancy import Branch
from api.routers.auth import get_current_user

router = APIRouter(prefix="/bank-recon", tags=["bank-recon"])

_WRITE_ROLES = {"owner", "accountant", "branch_manager"}


class StatementLineIn(BaseModel):
    ledger_account_id: str
    txn_date: str
    description: str | None = None
    debit: float = 0
    credit: float = 0


@router.get("/accounts")
async def list_bank_accounts(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    """Return ledger accounts of type Bank or Cash for account selection."""
    rows = (await db.execute(
        select(LedgerAccount).where(
            LedgerAccount.org_id == user["org_id"],
            LedgerAccount.deleted_at.is_(None),
            LedgerAccount.account_type.in_(["Bank", "Cash"]),
        ).order_by(LedgerAccount.name)
    )).scalars().all()
    return [{"id": r.id, "name": r.name, "account_type": r.account_type} for r in rows]


@router.get("/statement")
async def list_statement(
    ledger_account_id: str = Query(...),
    month: str = Query(...),   # YYYY-MM
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    start = month + "-01"
    # end of month
    y, m = int(month[:4]), int(month[5:7])
    if m == 12:
        end = f"{y+1}-01-01"
    else:
        end = f"{y}-{m+1:02d}-01"

    lines = (await db.execute(
        select(BankStatementLine).where(
            BankStatementLine.org_id == org_id,
            BankStatementLine.ledger_account_id == ledger_account_id,
            BankStatementLine.txn_date >= start,
            BankStatementLine.txn_date < end,
        ).order_by(BankStatementLine.txn_date)
    )).scalars().all()
    return [
        {
            "id": l.id,
            "txn_date": l.txn_date,
            "description": l.description,
            "debit": l.debit,
            "credit": l.credit,
            "is_matched": bool(l.is_matched),
            "matched_je_id": l.matched_je_id,
        }
        for l in lines
    ]


@router.get("/journal-entries")
async def list_journal_entries_for_recon(
    ledger_account_id: str = Query(...),
    month: str = Query(...),
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    """Return JE lines touching the given account for the month."""
    org_id = user["org_id"]
    start = month + "-01"
    y, m = int(month[:4]), int(month[5:7])
    end = f"{y+1}-01-01" if m == 12 else f"{y}-{m+1:02d}-01"

    lines = (await db.execute(
        select(JournalEntryLine, JournalEntry).join(
            JournalEntry, JournalEntryLine.journal_entry_id == JournalEntry.id
        ).where(
            JournalEntryLine.org_id == org_id,
            JournalEntryLine.account_id == ledger_account_id,
            JournalEntry.entry_date >= start,
            JournalEntry.entry_date < end,
        ).order_by(JournalEntry.entry_date)
    )).all()

    return [
        {
            "je_id": je.id,
            "line_id": line.id,
            "entry_date": je.entry_date,
            "narration": je.narration,
            "debit": line.debit,
            "credit": line.credit,
            "is_reconciled": bool(je.is_reconciled),
            "ref_type": je.ref_type,
        }
        for line, je in lines
    ]


@router.post("/statement", status_code=201)
async def add_statement_line(
    body: StatementLineIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]

    # Validate ledger account belongs to org
    acct = (await db.execute(
        select(LedgerAccount.id).where(
            LedgerAccount.id == body.ledger_account_id,
            LedgerAccount.org_id == org_id,
        )
    )).scalar_one_or_none()
    if not acct:
        raise HTTPException(422, "Invalid ledger account.")

    branch_id = (await db.execute(select(Branch.id).where(Branch.org_id == org_id))).scalar_one_or_none()
    line = BankStatementLine(
        id=new_uuid(), org_id=org_id, branch_id=branch_id,
        ledger_account_id=body.ledger_account_id,
        txn_date=body.txn_date, description=body.description,
        debit=body.debit, credit=body.credit,
    )
    db.add(line)
    await db.commit()
    await db.refresh(line)
    return {"id": line.id, "txn_date": line.txn_date, "description": line.description,
            "debit": line.debit, "credit": line.credit, "is_matched": False}


@router.post("/statement/{line_id}/match")
async def match_statement_line(
    line_id: str,
    je_id: str = Query(...),
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]

    line = (await db.execute(
        select(BankStatementLine).where(
            BankStatementLine.id == line_id, BankStatementLine.org_id == org_id
        )
    )).scalar_one_or_none()
    if not line:
        raise HTTPException(404, "Statement line not found.")

    je = (await db.execute(
        select(JournalEntry).where(JournalEntry.id == je_id, JournalEntry.org_id == org_id)
    )).scalar_one_or_none()
    if not je:
        raise HTTPException(404, "Journal entry not found.")

    line.is_matched = 1
    line.matched_je_id = je_id
    je.is_reconciled = 1
    await db.commit()
    return {"matched": True}


@router.delete("/statement/{line_id}/match")
async def unmatch_statement_line(
    line_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    line = (await db.execute(
        select(BankStatementLine).where(
            BankStatementLine.id == line_id, BankStatementLine.org_id == user["org_id"]
        )
    )).scalar_one_or_none()
    if not line:
        raise HTTPException(404)

    if line.matched_je_id:
        je = (await db.execute(
            select(JournalEntry).where(JournalEntry.id == line.matched_je_id)
        )).scalar_one_or_none()
        if je:
            je.is_reconciled = 0

    line.is_matched = 0
    line.matched_je_id = None
    await db.commit()
    return {"matched": False}


@router.delete("/statement/{line_id}", status_code=204)
async def delete_statement_line(
    line_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    line = (await db.execute(
        select(BankStatementLine).where(
            BankStatementLine.id == line_id, BankStatementLine.org_id == user["org_id"]
        )
    )).scalar_one_or_none()
    if not line:
        raise HTTPException(404)
    if line.is_matched:
        raise HTTPException(409, "Cannot delete a matched statement line. Unmatch it first.")
    await db.delete(line)
    await db.commit()
