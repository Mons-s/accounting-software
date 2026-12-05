"""excel_import.py — Excel template generation and bulk import for products and clients."""

import io
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
import database as db

_HDR_FILL = PatternFill("solid", fgColor="0F3460")
_HDR_FONT = Font(bold=True, color="FFFFFF", size=10)
_EX_FILL  = PatternFill("solid", fgColor="EAF4FB")

_PROD_COLS = [
    ("Name",          "Product name (required)",                True),
    ("SKU",           "Stock Keeping Unit — blank = auto",       False),
    ("Barcode",       "Barcode / QR value",                     False),
    ("Category",      "e.g. Electronics, Pharma",               False),
    ("Unit",          "e.g. pcs, kg, ltr, box",                 False),
    ("HSN Code",      "6-digit HSN / SAC code",                 False),
    ("GST Rate %",    "0 / 5 / 12 / 18 / 28",                  False),
    ("Sale Price",    "Selling price (required)",               True),
    ("Cost Price",    "Purchase / cost price",                  False),
    ("Stock Qty",     "Current stock count (default 0)",        False),
    ("Reorder Level", "Alert when stock falls below this",      False),
    ("Description",   "Optional product description",           False),
]

_CLIENT_COLS = [
    ("Name",          "Client / customer name (required)",      True),
    ("Phone",         "10-digit mobile number",                 False),
    ("Email",         "Email address",                          False),
    ("GSTIN",         "15-character GSTIN",                     False),
    ("State",         "State name (for GST)",                   False),
    ("Address",       "Full billing address",                   False),
    ("Credit Limit",  "Max credit in ₹ (0 = no limit)",        False),
]


def _make_template(cols, sheet_name, example_rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name

    ws.append([f"BIVAULT {sheet_name} Import Template — columns marked * are required"])
    ws["A1"].font = Font(bold=True, size=11, color="0F3460")
    ws.append(["Rows with errors will be skipped. Do not change the header row."])
    ws["A2"].font = Font(italic=True, size=9, color="856404")
    ws["A2"].fill = PatternFill("solid", fgColor="FFF3CD")
    ws.append([])

    ws.append([f"{'*' if req else ''}{name}" for name, _, req in cols])
    hdr_row = ws.max_row
    for ci in range(1, len(cols) + 1):
        c = ws.cell(hdr_row, ci)
        c.fill = _HDR_FILL
        c.font = _HDR_FONT
        c.alignment = Alignment(horizontal="center")

    for row in example_rows:
        ws.append(row)
        ri = ws.max_row
        for ci in range(1, len(cols) + 1):
            ws.cell(ri, ci).fill = _EX_FILL

    for i, (name, hint, _) in enumerate(cols, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = max(len(name) + 4, 14)

    ws.freeze_panes = f"A{hdr_row + 1}"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def get_product_template():
    example = [
        ["Paracetamol 500mg", "MED001", "8901234567890", "Pharma",
         "strip", "3004", "12", "12.00", "8.00", "100", "10", "Pain relief tablet"],
        ["Rice 1kg", "GRC001", "", "Grocery", "kg", "1006", "5",
         "55.00", "42.00", "50", "5", ""],
    ]
    return _make_template(_PROD_COLS, "Products", example)


def get_client_template():
    example = [
        ["Rahul Pharmacy", "9876543210", "rahul@example.com",
         "29AABCT3518Q1ZV", "Kerala", "123 Main St, Kochi", "50000"],
        ["Walk-in Customer", "9999999999", "", "", "", "", "0"],
    ]
    return _make_template(_CLIENT_COLS, "Clients", example)


def _safe_float(val, default=0.0):
    try:
        return float(val) if val not in (None, "", "—") else default
    except (ValueError, TypeError):
        return default


def _safe_str(val, default=""):
    return str(val).strip() if val is not None else default


def _find_header_row(rows, required_col):
    for i, row in enumerate(rows):
        texts = [str(c).strip().lstrip("*") if c else "" for c in row]
        if required_col in texts:
            return i, texts
    return None, None


def parse_product_sheet(filepath):
    """Return (valid_rows, error_list). valid_rows are dicts ready for import."""
    try:
        wb = openpyxl.load_workbook(filepath, data_only=True)
    except Exception as e:
        return [], [f"Cannot open file: {e}"]

    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    hdr_idx, headers = _find_header_row(rows, "Sale Price")
    if hdr_idx is None:
        return [], ["Header row not found — use the BIVAULT template (must have 'Name' and 'Sale Price' columns)."]

    col = {h: i for i, h in enumerate(headers) if h}
    valid, errors = [], []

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
            "name":                name,
            "sku":                 _safe_str(row[col["SKU"]] if "SKU" in col else None),
            "barcode":             _safe_str(row[col["Barcode"]] if "Barcode" in col else None),
            "category":            _safe_str(row[col["Category"]] if "Category" in col else None),
            "unit":                _safe_str(row[col["Unit"]] if "Unit" in col else None) or "pcs",
            "hsn_code":            _safe_str(row[col["HSN Code"]] if "HSN Code" in col else None),
            "gst_rate":            _safe_float(row[col["GST Rate %"]] if "GST Rate %" in col else None, 18.0),
            "unit_price":          price,
            "cost_price":          _safe_float(row[col["Cost Price"]] if "Cost Price" in col else None),
            "stock_quantity":      int(_safe_float(row[col["Stock Qty"]] if "Stock Qty" in col else None)),
            "low_stock_threshold": int(_safe_float(row[col["Reorder Level"]] if "Reorder Level" in col else None)),
            "description":         _safe_str(row[col["Description"]] if "Description" in col else None),
        })

    return valid, errors


def parse_client_sheet(filepath):
    """Return (valid_rows, error_list)."""
    try:
        wb = openpyxl.load_workbook(filepath, data_only=True)
    except Exception as e:
        return [], [f"Cannot open file: {e}"]

    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    hdr_idx, headers = _find_header_row(rows, "Name")
    if hdr_idx is None:
        return [], ["Header row not found — use the BIVAULT template."]

    col = {h: i for i, h in enumerate(headers) if h}
    valid, errors = [], []

    for ri, row in enumerate(rows[hdr_idx + 1:], start=hdr_idx + 2):
        if all(c in (None, "") for c in row):
            continue
        name = _safe_str(row[col["Name"]] if "Name" in col else None)
        if not name:
            errors.append(f"Row {ri}: Name is required — skipped.")
            continue
        valid.append({
            "name":         name,
            "phone":        _safe_str(row[col["Phone"]] if "Phone" in col else None),
            "email":        _safe_str(row[col["Email"]] if "Email" in col else None),
            "gstin":        _safe_str(row[col["GSTIN"]] if "GSTIN" in col else None),
            "state":        _safe_str(row[col["State"]] if "State" in col else None),
            "address":      _safe_str(row[col["Address"]] if "Address" in col else None),
            "credit_limit": _safe_float(row[col["Credit Limit"]] if "Credit Limit" in col else None),
        })

    return valid, errors


def import_products(rows):
    """Upsert product rows. Returns {"added", "updated", "skipped"} counts."""
    existing = {(p["sku"] or "").strip().lower(): dict(p)
                for p in db.get_all_products() if p["sku"]}
    added = updated = skipped = 0
    for r in rows:
        try:
            sku_key = r["sku"].strip().lower() if r["sku"] else ""
            if sku_key and sku_key in existing:
                p = existing[sku_key]
                db.update_product(
                    p["id"], r["name"], r["sku"], r["description"],
                    r["unit_price"], r["stock_quantity"], r["low_stock_threshold"],
                    r["unit"], r["hsn_code"], r["gst_rate"], r["cost_price"],
                    r["category"], r["barcode"],
                )
                updated += 1
            else:
                db.add_product(
                    r["name"], r["sku"], r["description"], r["unit_price"],
                    r["stock_quantity"], r["low_stock_threshold"],
                    r["unit"], r["hsn_code"], r["gst_rate"], r["cost_price"],
                    r["category"], r["barcode"],
                )
                added += 1
        except Exception:
            skipped += 1
    return {"added": added, "updated": updated, "skipped": skipped}


def import_clients(rows):
    """Upsert client rows. Returns {"added", "updated", "skipped"} counts."""
    existing = {str(c["phone"] or "").strip(): dict(c)
                for c in db.get_all_clients() if c["phone"]}
    added = updated = skipped = 0
    for r in rows:
        try:
            ph = r["phone"].strip() if r["phone"] else ""
            if ph and ph in existing:
                c = existing[ph]
                db.update_client(
                    c["id"], r["name"], r["email"], r["phone"],
                    r["address"], r["gstin"], r["state"], r["credit_limit"],
                )
                updated += 1
            else:
                db.add_client(
                    r["name"], r["email"], r["phone"],
                    r["address"], r["gstin"], r["state"], r["credit_limit"],
                )
                added += 1
        except Exception:
            skipped += 1
    return {"added": added, "updated": updated, "skipped": skipped}
