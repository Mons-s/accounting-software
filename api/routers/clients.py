"""api/routers/clients.py — Clients (customers) CRUD."""
from __future__ import annotations

import io
import tempfile
import os

import openpyxl
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.master import Client
from api.routers.auth import get_current_user

router = APIRouter(prefix="/clients", tags=["clients"])

_WRITE_ROLES = {"owner", "accountant", "cashier"}


class ClientIn(BaseModel):
    name: str
    gstin: str | None = None
    pan: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    state_code: str | None = None
    credit_limit: float | None = None


class ClientOut(BaseModel):
    id: str
    name: str
    gstin: str | None
    pan: str | None
    phone: str | None
    email: str | None
    address: str | None
    state_code: str | None
    credit_limit: float | None
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}


@router.get("", response_model=dict)
async def list_clients(
    q:         str | None = Query(None, description="Search name/phone/GSTIN"),
    page:      int        = Query(1,  ge=1),
    page_size: int        = Query(50, ge=1, le=200),
    db:        AsyncSession = Depends(get_session),
    current:   dict        = Depends(get_current_user),
) -> dict:
    org_id = current["org_id"]
    base = select(Client).where(
        Client.org_id == org_id,
        Client.deleted_at.is_(None),
    )
    if q:
        base = base.where(
            or_(
                Client.name.icontains(q),
                Client.phone.icontains(q),
                Client.gstin.icontains(q),
            )
        )

    total = await db.scalar(select(func.count()).select_from(base.subquery()))
    rows  = (await db.execute(
        base.order_by(Client.name)
            .offset((page - 1) * page_size)
            .limit(page_size)
    )).scalars().all()

    return {
        "items":     [ClientOut.model_validate(c) for c in rows],
        "total":     total,
        "page":      page,
        "page_size": page_size,
    }


@router.post("", response_model=ClientOut, status_code=201)
async def create_client(
    body:    ClientIn,
    db:      AsyncSession = Depends(get_session),
    current: dict         = Depends(get_current_user),
) -> ClientOut:
    if current["role"] not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")

    c = Client(
        id=new_uuid(), org_id=current["org_id"],
        name=body.name, gstin=body.gstin, pan=body.pan,
        phone=body.phone, email=body.email, address=body.address,
        state_code=body.state_code, credit_limit=body.credit_limit,
    )
    db.add(c)
    await db.flush()
    return ClientOut.model_validate(c)


@router.get("/import-template")
async def client_import_template(
    _user: dict = Depends(get_current_user),
) -> StreamingResponse:
    """Download the Excel import template for bulk client upload."""
    xlsx = _make_client_template()
    return StreamingResponse(
        io.BytesIO(xlsx),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="bivault_clients_template.xlsx"'},
    )


@router.post("/import")
async def import_clients(
    file:    UploadFile = File(...),
    db:      AsyncSession = Depends(get_session),
    current: dict         = Depends(get_current_user),
) -> dict:
    """Bulk-import clients from an Excel file (BIVAULT template)."""
    if current["role"] not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    if not file.filename or not file.filename.endswith((".xlsx", ".xls")):
        raise HTTPException(422, "Please upload an Excel file (.xlsx or .xls).")

    suffix = ".xlsx" if file.filename.endswith(".xlsx") else ".xls"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name

    try:
        rows, errors = _parse_client_sheet(tmp_path)
    finally:
        os.unlink(tmp_path)

    if not rows and errors:
        raise HTTPException(422, "; ".join(errors[:5]))

    org_id = current["org_id"]
    added = updated = skipped = 0

    for r in rows:
        try:
            existing = None
            if r["phone"]:
                res = await db.execute(
                    select(Client).where(Client.org_id == org_id, Client.phone == r["phone"],
                                          Client.deleted_at.is_(None))
                )
                existing = res.scalar_one_or_none()

            if existing:
                existing.name         = r["name"]
                existing.email        = r["email"]
                existing.gstin        = r["gstin"]
                existing.state_code   = r["state_code"]
                existing.address      = r["address"]
                if r["credit_limit"] is not None:
                    existing.credit_limit = r["credit_limit"]
                existing.updated_at   = utcnow()
                updated += 1
            else:
                db.add(Client(
                    id=new_uuid(), org_id=org_id,
                    name=r["name"], phone=r["phone"], email=r["email"],
                    gstin=r["gstin"], state_code=r["state_code"],
                    address=r["address"], credit_limit=r["credit_limit"],
                ))
                added += 1
        except Exception:
            skipped += 1

    await db.commit()
    return {"added": added, "updated": updated, "skipped": skipped, "errors": errors}


@router.get("/{client_id}", response_model=ClientOut)
async def get_client(
    client_id: str,
    db:        AsyncSession = Depends(get_session),
    current:   dict         = Depends(get_current_user),
) -> ClientOut:
    c = await db.get(Client, client_id)
    if not c or c.org_id != current["org_id"] or c.deleted_at:
        raise HTTPException(404, "Client not found.")
    return ClientOut.model_validate(c)


@router.put("/{client_id}", response_model=ClientOut)
async def update_client(
    client_id: str,
    body:      ClientIn,
    db:        AsyncSession = Depends(get_session),
    current:   dict         = Depends(get_current_user),
) -> ClientOut:
    if current["role"] not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")

    c = await db.get(Client, client_id)
    if not c or c.org_id != current["org_id"] or c.deleted_at:
        raise HTTPException(404, "Client not found.")

    c.name         = body.name
    c.gstin        = body.gstin
    c.pan          = body.pan
    c.phone        = body.phone
    c.email        = body.email
    c.address      = body.address
    c.state_code   = body.state_code
    c.credit_limit = body.credit_limit
    c.updated_at   = utcnow()

    return ClientOut.model_validate(c)


@router.delete("/{client_id}", status_code=204)
async def delete_client(
    client_id: str,
    db:        AsyncSession = Depends(get_session),
    current:   dict         = Depends(get_current_user),
) -> None:
    if current["role"] not in {"owner", "accountant"}:
        raise HTTPException(403, "Insufficient permissions.")

    c = await db.get(Client, client_id)
    if not c or c.org_id != current["org_id"]:
        raise HTTPException(404, "Client not found.")

    c.deleted_at = utcnow()
    await db.commit()


# ── Excel import ──────────────────────────────────────────────────────────────

_CLIENT_COLS = [
    ("*Name",        "Client / customer name (required)"),
    ("Phone",        "10-digit mobile number"),
    ("Email",        "Email address"),
    ("GSTIN",        "15-character GSTIN"),
    ("State Code",   "2-char state code (e.g. 32 for Kerala)"),
    ("Address",      "Full billing address"),
    ("Credit Limit", "Max credit in ₹ (0 = no limit)"),
]

_HDR_FILL = openpyxl.styles.PatternFill("solid", fgColor="0F3460")
_HDR_FONT = openpyxl.styles.Font(bold=True, color="FFFFFF", size=10)
_EX_FILL  = openpyxl.styles.PatternFill("solid", fgColor="EAF4FB")


def _make_client_template() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Clients"
    ws.append(["BIVAULT Client Import Template — columns marked * are required"])
    ws["A1"].font = openpyxl.styles.Font(bold=True, size=11, color="0F3460")
    ws.append(["Rows with errors will be skipped. Do not change the header row."])
    ws["A2"].font = openpyxl.styles.Font(italic=True, size=9, color="856404")
    ws["A2"].fill = openpyxl.styles.PatternFill("solid", fgColor="FFF3CD")
    ws.append([])
    ws.append([name for name, _ in _CLIENT_COLS])
    hdr = ws.max_row
    for ci in range(1, len(_CLIENT_COLS) + 1):
        c = ws.cell(hdr, ci)
        c.fill = _HDR_FILL
        c.font = _HDR_FONT
        c.alignment = openpyxl.styles.Alignment(horizontal="center")
    example_rows = [
        ["Rahul Pharmacy", "9876543210", "rahul@example.com", "29AABCT3518Q1ZV", "29", "123 Main St, Bengaluru", "50000"],
        ["Walk-in Customer", "9999999999", "", "", "", "", "0"],
    ]
    for row in example_rows:
        ws.append(row)
        ri = ws.max_row
        for ci in range(1, len(_CLIENT_COLS) + 1):
            ws.cell(ri, ci).fill = _EX_FILL
    for i in range(1, len(_CLIENT_COLS) + 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = 20
    ws.freeze_panes = f"A{hdr + 1}"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _safe_float_c(val: object, default: float = 0.0) -> float:
    try:
        return float(val) if val not in (None, "", "—") else default
    except (ValueError, TypeError):
        return default


def _safe_str_c(val: object) -> str:
    return str(val).strip() if val is not None else ""


def _parse_client_sheet(filepath: str) -> tuple[list[dict], list[str]]:
    try:
        wb = openpyxl.load_workbook(filepath, data_only=True)
    except Exception as e:
        return [], [f"Cannot open file: {e}"]
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    hdr_idx = None
    headers: list[str] = []
    for i, row in enumerate(rows):
        texts = [str(c).strip().lstrip("*") if c else "" for c in row]
        if "Name" in texts:
            hdr_idx, headers = i, texts
            break
    if hdr_idx is None:
        return [], ["Header row not found — use the BIVAULT template (must have '*Name' column)."]
    col = {h: i for i, h in enumerate(headers) if h}
    valid: list[dict] = []
    errors: list[str] = []
    for ri, row in enumerate(rows[hdr_idx + 1:], start=hdr_idx + 2):
        if all(c in (None, "") for c in row):
            continue
        name = _safe_str_c(row[col["Name"]] if "Name" in col else None)
        if not name:
            errors.append(f"Row {ri}: Name is required — skipped.")
            continue
        valid.append({
            "name":         name,
            "phone":        _safe_str_c(row[col["Phone"]] if "Phone" in col else None) or None,
            "email":        _safe_str_c(row[col["Email"]] if "Email" in col else None) or None,
            "gstin":        _safe_str_c(row[col["GSTIN"]] if "GSTIN" in col else None) or None,
            "state_code":   _safe_str_c(row[col["State Code"]] if "State Code" in col else None) or None,
            "address":      _safe_str_c(row[col["Address"]] if "Address" in col else None) or None,
            "credit_limit": _safe_float_c(row[col["Credit Limit"]] if "Credit Limit" in col else None) or None,
        })
    return valid, errors


