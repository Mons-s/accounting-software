"""
Shared test helpers — thin wrappers over database functions so test
bodies stay readable. Never assert here; only create/return data.
"""

import database as db
import db_connection


def make_product(name="Test Item", sku="TST-001", unit_price=100.0,
                 cost_price=60.0, stock=10, gst_rate=18.0, unit="pcs",
                 hsn_code="8471"):
    """Add a product and return its id."""
    db.add_product(
        name=name, sku=sku, description=name,
        unit_price=unit_price, stock_quantity=stock,
        low_stock_threshold=2, unit=unit, hsn_code=hsn_code,
        gst_rate=gst_rate, cost_price=cost_price,
    )
    with db_connection.get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM products WHERE sku=? ORDER BY id DESC LIMIT 1", (sku,)
        ).fetchone()
    return row["id"]


def make_client(name="Test Client", phone="9900000001", gstin="", state="Kerala"):
    """Add a client and return its id."""
    db.add_client(name=name, phone=phone, gstin=gstin, state=state)
    with db_connection.get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM clients WHERE phone=? ORDER BY id DESC LIMIT 1", (phone,)
        ).fetchone()
    return row["id"]


def make_vendor(name="Test Vendor", phone="9800000001", gstin="", state="Kerala"):
    """Add a vendor and return its id."""
    db.add_vendor(name=name, phone=phone, gstin=gstin, state=state)
    with db_connection.get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM vendors WHERE phone=? ORDER BY id DESC LIMIT 1", (phone,)
        ).fetchone()
    return row["id"]


def make_invoice(client_id, items=None, invoice_number="INV-TEST-001",
                 date="2024-04-01", supply_type="intra", status="Sent"):
    """Create an invoice and return its id. Default: 1 × 100 item at 18% GST."""
    if items is None:
        items = [{
            "description": "Test Item",
            "hsn_code": "8471",
            "quantity": 1,
            "unit": "pcs",
            "unit_price": 100.0,
            "gst_rate": 18.0,
        }]
    # create_invoice already calls post_invoice_journal internally
    inv_id = db.create_invoice(
        invoice_number=invoice_number,
        client_id=client_id,
        invoice_date=date,
        due_date=date,
        supply_type=supply_type,
        items=items,
        status=status,
    )
    return inv_id


def purchase_item(description="Raw Material", qty=10, unit_price=50.0,
                  gst_rate=18.0, supply_type="intra", product_id=None):
    """Return a purchase item dict with pre-computed tax fields."""
    taxable = round(qty * unit_price, 2)
    if supply_type == "intra":
        half = gst_rate / 2
        cgst = round(taxable * half / 100, 2)
        sgst = round(taxable * half / 100, 2)
        igst = 0.0
    else:
        cgst = sgst = 0.0
        igst = round(taxable * gst_rate / 100, 2)
    total = round(taxable + cgst + sgst + igst, 2)
    item = {
        "description": description,
        "quantity": qty,
        "unit_price": unit_price,
        "gst_rate": gst_rate,
        "taxable_value": taxable,
        "cgst_amt": cgst,
        "sgst_amt": sgst,
        "igst_amt": igst,
        "total_amt": total,
    }
    if product_id is not None:
        item["product_id"] = product_id
    return item


def get_je_lines_for_reference(reference: str) -> list:
    """Return all journal entry lines for a given reference string."""
    with db_connection.get_connection() as conn:  # type: ignore[attr-defined]
        return conn.execute("""
            SELECT jl.debit, jl.credit, la.code, la.name
            FROM journal_entry_lines jl
            JOIN journal_entries je ON je.id = jl.journal_id
            JOIN ledger_accounts la ON la.id = jl.account_id
            WHERE je.reference = ?
        """, (reference,)).fetchall()
