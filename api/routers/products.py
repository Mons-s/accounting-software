"""api/routers/products.py — Products CRUD.

Roles:
  - view: all authenticated users
  - create/update: owner, accountant, stock_manager
  - delete (soft): owner, accountant
  - purchase_price: exposed only to owner, accountant
"""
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


@router.get("/import-template")
async def product_import_template(
    _user: dict = Depends(get_current_user),
) -> StreamingResponse:
    """Download the Excel import template for bulk product upload."""
    xlsx = _make_product_template()
    return StreamingResponse(
        io.BytesIO(xlsx),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="bivault_products_template.xlsx"'},
    )


@router.post("/import")
async def import_products(
    file:    UploadFile = File(...),
    db:      AsyncSession = Depends(get_session),
    current: dict         = Depends(get_current_user),
) -> dict:
    """Bulk-import products from an Excel file (BIVAULT template)."""
    if current["role"] not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    if not file.filename or not file.filename.endswith((".xlsx", ".xls")):
        raise HTTPException(422, "Please upload an Excel file (.xlsx or .xls).")

    suffix = ".xlsx" if file.filename.endswith(".xlsx") else ".xls"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name

    try:
        rows, errors = _parse_product_sheet(tmp_path)
    finally:
        os.unlink(tmp_path)

    if not rows and errors:
        raise HTTPException(422, "; ".join(errors[:5]))

    org_id = current["org_id"]
    added = updated = skipped = 0

    for r in rows:
        try:
            existing = None
            if r["sku"]:
                res = await db.execute(
                    select(Product).where(Product.org_id == org_id, Product.sku == r["sku"],
                                          Product.deleted_at.is_(None))
                )
                existing = res.scalar_one_or_none()

            if existing:
                existing.name           = r["name"]
                existing.barcode        = r["barcode"]
                existing.hsn_code       = r["hsn_code"]
                existing.unit           = r["unit"]
                existing.gst_rate       = r["gst_rate"]
                existing.sale_price     = r["sale_price"]
                if r["purchase_price"] is not None:
                    existing.purchase_price = r["purchase_price"]
                existing.updated_at     = utcnow()
                updated += 1
            else:
                db.add(Product(
                    id=new_uuid(), org_id=org_id,
                    name=r["name"], sku=r["sku"], barcode=r["barcode"],
                    hsn_code=r["hsn_code"], unit=r["unit"],
                    gst_rate=r["gst_rate"], sale_price=r["sale_price"],
                    purchase_price=r["purchase_price"],
                ))
                added += 1
        except Exception:
            skipped += 1

    await db.commit()
    return {"added": added, "updated": updated, "skipped": skipped, "errors": errors}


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
    await db.commit()


# ── Excel import ──────────────────────────────────────────────────────────────

_PROD_COLS = [
    ("*Name",        "Product name (required)"),
    ("SKU",          "Stock Keeping Unit — blank = auto"),
    ("Barcode",      "Barcode / QR value"),
    ("HSN Code",     "6-digit HSN / SAC code"),
    ("Unit",         "e.g. pcs, kg, ltr, box"),
    ("GST Rate %",   "0 / 5 / 12 / 18 / 28"),
    ("*Sale Price",  "Selling price (required)"),
    ("Cost Price",   "Purchase / cost price (admin only)"),
]

_HDR_FILL = openpyxl.styles.PatternFill("solid", fgColor="0F3460")
_HDR_FONT = openpyxl.styles.Font(bold=True, color="FFFFFF", size=10)
_EX_FILL  = openpyxl.styles.PatternFill("solid", fgColor="EAF4FB")


def _make_product_template() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Products"
    ws.append(["BIVAULT Product Import Template — columns marked * are required"])
    ws["A1"].font = openpyxl.styles.Font(bold=True, size=11, color="0F3460")
    ws.append(["Rows with errors will be skipped. Do not change the header row."])
    ws["A2"].font = openpyxl.styles.Font(italic=True, size=9, color="856404")
    ws["A2"].fill = openpyxl.styles.PatternFill("solid", fgColor="FFF3CD")
    ws.append([])
    ws.append([name for name, _ in _PROD_COLS])
    hdr = ws.max_row
    for ci in range(1, len(_PROD_COLS) + 1):
        c = ws.cell(hdr, ci)
        c.fill = _HDR_FILL
        c.font = _HDR_FONT
        c.alignment = openpyxl.styles.Alignment(horizontal="center")
    example_rows = [
        ["Paracetamol 500mg", "MED001", "8901234567890", "3004", "strip", "12", "12.00", "8.00"],
        ["Rice 1kg", "GRC001", "", "1006", "kg", "5", "55.00", "42.00"],
    ]
    for row in example_rows:
        ws.append(row)
        ri = ws.max_row
        for ci in range(1, len(_PROD_COLS) + 1):
            ws.cell(ri, ci).fill = _EX_FILL
    for i in range(1, len(_PROD_COLS) + 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = 16
    ws.freeze_panes = f"A{hdr + 1}"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _safe_float(val: object, default: float = 0.0) -> float:
    try:
        return float(val) if val not in (None, "", "—") else default
    except (ValueError, TypeError):
        return default


def _safe_str(val: object) -> str:
    return str(val).strip() if val is not None else ""


def _parse_product_sheet(filepath: str) -> tuple[list[dict], list[str]]:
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
        if "Sale Price" in texts:
            hdr_idx, headers = i, texts
            break
    if hdr_idx is None:
        return [], ["Header row not found — use the BIVAULT template (must have '*Sale Price' column)."]
    col = {h: i for i, h in enumerate(headers) if h}
    valid: list[dict] = []
    errors: list[str] = []
    for ri, row in enumerate(rows[hdr_idx + 1:], start=hdr_idx + 2):
        if all(c in (None, "") for c in row):
            continue
        name = _safe_str(row[col["Name"]] if "Name" in col else None)
        if not name:
            errors.append(f"Row {ri}: Name is required — skipped.")
            continue
        price = _safe_float(row[col["Sale Price"]] if "Sale Price" in col else None)
        if price <= 0:
            errors.append(f"Row {ri}: Sale Price must be > 0 — skipped.")
            continue
        valid.append({
            "name":           name,
            "sku":            _safe_str(row[col["SKU"]] if "SKU" in col else None) or None,
            "barcode":        _safe_str(row[col["Barcode"]] if "Barcode" in col else None) or None,
            "hsn_code":       _safe_str(row[col["HSN Code"]] if "HSN Code" in col else None) or None,
            "unit":           _safe_str(row[col["Unit"]] if "Unit" in col else None) or "pcs",
            "gst_rate":       _safe_float(row[col["GST Rate %"]] if "GST Rate %" in col else None, 18.0),
            "sale_price":     price,
            "purchase_price": _safe_float(row[col["Cost Price"]] if "Cost Price" in col else None) or None,
        })
    return valid, errors


