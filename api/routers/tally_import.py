"""api/routers/tally_import.py — Tally XML import endpoint.

Workflow:
  1. POST /tally-import/upload     → upload XML, get session_id
  2. GET  /tally-import/preview/{session_id}/{stage}  → see what will be imported
  3. POST /tally-import/import/{session_id}/{stage}?dry_run=true  → dry-run / import

Runs TallyAdapter.parse() synchronously in a thread pool since the XML parser is sync.
Actual DB writes use SQLAlchemy async directly (bypassing the old `database` module).
"""

from __future__ import annotations

import asyncio
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.master import Client, LedgerAccount, Product, Vendor
from api.models.tenancy import Branch, LegalEntity
from api.routers.auth import get_current_user
from api.routers.purchases import _get_or_create_fy

router = APIRouter(prefix="/tally-import", tags=["tally_import"])

_WRITE_ROLES = {"owner", "accountant"}

_SESSION_TTL = 3600   # sessions expire after 1 hour
_MAX_PER_USER = 3     # prevent session accumulation per user

# session_id → {"adapter": TallyAdapter, "org_id": str, "user_id": str, "created_at": float}
_sessions: dict[str, dict[str, Any]] = {}


def _evict_expired() -> None:
    now = time.time()
    stale = [k for k, v in _sessions.items() if now - v["created_at"] > _SESSION_TTL]
    for k in stale:
        _sessions.pop(k, None)


def _evict_user_overflow(user_id: str) -> None:
    user_keys = sorted(
        (k for k, v in _sessions.items() if v["user_id"] == user_id),
        key=lambda k: _sessions[k]["created_at"],
    )
    while len(user_keys) >= _MAX_PER_USER:
        _sessions.pop(user_keys.pop(0), None)


def _get_session(session_id: str, user: dict) -> dict[str, Any]:
    entry = _sessions.get(session_id)
    if not entry:
        raise HTTPException(404, "Import session not found. Please upload the XML file again.")
    if time.time() - entry["created_at"] > _SESSION_TTL:
        _sessions.pop(session_id, None)
        raise HTTPException(404, "Import session expired. Please upload the XML file again.")
    if entry["org_id"] != user["org_id"] or entry["user_id"] != user["user_id"]:
        raise HTTPException(404, "Import session not found.")
    return entry


@router.post("/upload")
async def upload_tally_xml(
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    if not file.filename or not file.filename.lower().endswith(".xml"):
        raise HTTPException(422, "Only .xml files are accepted.")

    content = await file.read()
    if len(content) > 50 * 1024 * 1024:  # 50 MB safety cap
        raise HTTPException(422, "File too large (max 50 MB).")

    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    try:
        from integrations.migration.tally import TallyAdapter
        adapter = TallyAdapter()
        await asyncio.to_thread(adapter.parse, tmp_path)
    except Exception as exc:
        raise HTTPException(422, f"Failed to parse Tally XML: {exc}") from exc
    finally:
        Path(tmp_path).unlink(missing_ok=True)

    _evict_expired()
    _evict_user_overflow(user["user_id"])
    session_id = str(uuid.uuid4())
    _sessions[session_id] = {
        "adapter":    adapter,
        "org_id":     user["org_id"],
        "user_id":    user["user_id"],
        "created_at": time.time(),
    }

    # Return summary counts for each stage
    preview_counts = {
        "products":         len(adapter._products),
        "parties":          len(adapter._debtors) + len(adapter._creditors),
        "ledgers":          len(adapter._ledgers),
        "opening_balances": len(adapter._ob_entries),
        "vouchers":         len(adapter._vouchers),
    }

    return {
        "session_id": session_id,
        "filename": file.filename,
        "preview_counts": preview_counts,
    }


@router.get("/preview/{session_id}/{stage}")
async def preview_stage(
    session_id: str,
    stage: str,
    user: dict = Depends(get_current_user),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    entry = _get_session(session_id, user)
    try:
        result = await asyncio.to_thread(entry["adapter"].preview, stage)
    except Exception as exc:
        raise HTTPException(422, str(exc)) from exc
    return result


@router.post("/import/{session_id}/{stage}")
async def import_stage(
    session_id: str,
    stage: str,
    dry_run: bool = Query(True),
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    entry = _get_session(session_id, user)
    adapter = entry["adapter"]
    org_id = user["org_id"]

    handlers = {
        "products":         _import_products,
        "parties":          _import_parties,
        "ledgers":          _import_ledgers,
        "opening_balances": _import_opening_balances,
        "vouchers":         _import_vouchers_stub,
    }
    fn = handlers.get(stage)
    if fn is None:
        raise HTTPException(422, f"Unknown stage: {stage!r}. Valid stages: {list(handlers)}")

    result = await fn(adapter, org_id, db, dry_run, user["user_id"])
    return result


# ── Stage implementations (async SQLAlchemy) ─────────────────────────────────

async def _import_products(adapter: Any, org_id: str, db: AsyncSession, dry_run: bool, user_id: str) -> dict:
    imported = skipped = 0
    errors: list[str] = []

    for p in adapter._products:
        try:
            exists = (await db.execute(
                select(Product.id).where(Product.org_id == org_id, Product.name == p["name"],
                                         Product.deleted_at.is_(None))
            )).scalar_one_or_none()
            if exists:
                skipped += 1
                continue
            if not dry_run:
                # Build a unique-enough SKU from the name
                sku = p["name"][:50].strip().upper().replace(" ", "_")
                db.add(Product(
                    id=new_uuid(), org_id=org_id,
                    name=p["name"],
                    sku=sku,
                    unit=p.get("unit", "pcs") or "pcs",
                    hsn_code=p.get("hsn_code") or None,
                    gst_rate=float(p.get("gst_rate") or 18),
                    purchase_price=float(p.get("cost_price") or 0),
                    sale_price=float(p.get("sale_price") or 0),
                ))
            imported += 1
        except Exception as exc:
            errors.append(f"{p.get('name', '?')}: {exc}")

    if not dry_run and not errors:
        await db.commit()

    return {"stage": "products", "dry_run": dry_run,
            "imported": imported, "skipped": skipped, "errors": errors}


async def _import_parties(adapter: Any, org_id: str, db: AsyncSession, dry_run: bool, user_id: str) -> dict:
    imported = skipped = 0
    errors: list[str] = []

    # Debtors → Clients
    for party in adapter._debtors:
        try:
            exists = (await db.execute(
                select(Client.id).where(Client.org_id == org_id, Client.name == party["name"],
                                        Client.deleted_at.is_(None))
            )).scalar_one_or_none()
            if exists:
                skipped += 1
                continue
            if not dry_run:
                db.add(Client(
                    id=new_uuid(), org_id=org_id,
                    name=party["name"],
                    gstin=party.get("gstin") or None,
                    phone=party.get("phone") or None,
                    email=party.get("email") or None,
                    address=party.get("address") or None,
                ))
            imported += 1
        except Exception as exc:
            errors.append(f"Client {party.get('name', '?')}: {exc}")

    # Creditors → Vendors
    for party in adapter._creditors:
        try:
            exists = (await db.execute(
                select(Vendor.id).where(Vendor.org_id == org_id, Vendor.name == party["name"],
                                        Vendor.deleted_at.is_(None))
            )).scalar_one_or_none()
            if exists:
                skipped += 1
                continue
            if not dry_run:
                db.add(Vendor(
                    id=new_uuid(), org_id=org_id,
                    name=party["name"],
                    gstin=party.get("gstin") or None,
                    phone=party.get("phone") or None,
                    email=party.get("email") or None,
                    address=party.get("address") or None,
                ))
            imported += 1
        except Exception as exc:
            errors.append(f"Vendor {party.get('name', '?')}: {exc}")

    if not dry_run and not errors:
        await db.commit()

    return {"stage": "parties", "dry_run": dry_run,
            "imported": imported, "skipped": skipped, "errors": errors}


async def _import_ledgers(adapter: Any, org_id: str, db: AsyncSession, dry_run: bool, user_id: str) -> dict:
    imported = skipped = 0
    errors: list[str] = []

    le = (await db.execute(select(LegalEntity.id).where(LegalEntity.org_id == org_id))).scalar_one_or_none()
    if not le:
        return {"stage": "ledgers", "dry_run": dry_run, "imported": 0, "skipped": 0,
                "errors": ["No legal entity found — set up your company first."]}

    for led in adapter._ledgers:
        try:
            exists = (await db.execute(
                select(LedgerAccount.id).where(
                    LedgerAccount.org_id == org_id,
                    LedgerAccount.legal_entity_id == le,
                    LedgerAccount.name == led["name"],
                    LedgerAccount.deleted_at.is_(None),
                )
            )).scalar_one_or_none()
            if exists:
                skipped += 1
                continue
            if not dry_run:
                db.add(LedgerAccount(
                    id=new_uuid(), org_id=org_id, legal_entity_id=le,
                    name=led["name"],
                    account_type=led.get("account_type", "other"),
                    group_name=led.get("parent") or None,
                    opening_balance=float(led.get("opening_bal") or 0),
                ))
            imported += 1
        except Exception as exc:
            errors.append(f"{led.get('name', '?')}: {exc}")

    if not dry_run and not errors:
        await db.commit()

    return {"stage": "ledgers", "dry_run": dry_run,
            "imported": imported, "skipped": skipped, "errors": errors}


async def _import_opening_balances(adapter: Any, org_id: str, db: AsyncSession, dry_run: bool, user_id: str) -> dict:
    if not adapter._ob_entries:
        return {"stage": "opening_balances", "dry_run": dry_run, "imported": 0, "skipped": 0,
                "errors": [], "warnings": ["No opening balances in source file."]}

    le = (await db.execute(select(LegalEntity.id).where(LegalEntity.org_id == org_id))).scalar_one_or_none()
    branch = (await db.execute(select(Branch.id).where(Branch.org_id == org_id))).scalar_one_or_none()
    if not le or not branch:
        return {"stage": "opening_balances", "dry_run": dry_run, "imported": 0, "skipped": 0,
                "errors": ["No legal entity or branch found."]}

    fy_id = await _get_or_create_fy(db, org_id)

    from api.models.accounting import JournalEntry, JournalEntryLine
    from datetime import date as _date

    lines_data = [e for e in adapter._ob_entries if e.get("amount", 0) != 0.0]
    if not lines_data:
        return {"stage": "opening_balances", "dry_run": dry_run, "imported": 0, "skipped": 0,
                "errors": [], "warnings": ["All opening balances are zero."]}

    if dry_run:
        return {"stage": "opening_balances", "dry_run": True,
                "imported": len(lines_data), "skipped": 0, "errors": []}

    # Resolve ledger account IDs by name
    names = [e["name"] for e in lines_data]
    rows = (await db.execute(
        select(LedgerAccount.id, LedgerAccount.name).where(
            LedgerAccount.org_id == org_id,
            LedgerAccount.legal_entity_id == le,
            LedgerAccount.name.in_(names),
            LedgerAccount.deleted_at.is_(None),
        )
    )).all()
    name_to_id = {r[1]: r[0] for r in rows}

    imported = 0
    errors: list[str] = []

    je = JournalEntry(
        id=new_uuid(), org_id=org_id, legal_entity_id=le, branch_id=branch,
        financial_year_id=fy_id,
        entry_date=_date.today().isoformat(),
        ref_type="manual",
        narration="Opening balances imported from Tally",
        created_by=user_id,
    )
    db.add(je)

    for entry in lines_data:
        acct_id = name_to_id.get(entry["name"])
        if not acct_id:
            errors.append(f"Ledger account not found: {entry['name']!r} — import Ledgers stage first")
            continue
        amt = float(entry["amount"])
        db.add(JournalEntryLine(
            id=new_uuid(), org_id=org_id,
            journal_entry_id=je.id,
            account_id=acct_id,
            debit=amt if amt > 0 else 0.0,
            credit=-amt if amt < 0 else 0.0,
        ))
        imported += 1

    if not errors:
        await db.commit()
    else:
        await db.rollback()

    return {"stage": "opening_balances", "dry_run": False,
            "imported": imported, "skipped": 0, "errors": errors}


async def _import_vouchers_stub(adapter: Any, org_id: str, db: AsyncSession, dry_run: bool, user_id: str) -> dict:
    """Voucher import creates invoices/purchases — requires manual review. Dry-run only for now."""
    sales = [v for v in adapter._vouchers if v["type"] == "Sales"]
    purchases = [v for v in adapter._vouchers if v["type"] == "Purchase"]
    return {
        "stage": "vouchers",
        "dry_run": True,
        "imported": 0,
        "skipped": len(adapter._vouchers),
        "errors": [],
        "warnings": [
            f"Voucher import ({len(sales)} sales, {len(purchases)} purchases) is not yet automated. "
            "Review the vouchers in Tally and re-enter critical ones manually in BIVAULT."
        ],
    }
