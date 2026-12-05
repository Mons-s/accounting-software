"""
Accounting: GST calculations
  - Intra-state: CGST + SGST (each half the rate)
  - Inter-state: IGST (full rate)
  - Various GST slabs: 0%, 5%, 12%, 18%, 28%
  - Rounding consistency
"""

import pytest
import database as db
import db_connection
from tests.helpers import make_client, make_product, make_invoice, purchase_item


def _get_invoice(inv_id):
    with db_connection.get_connection() as conn:
        return conn.execute("SELECT * FROM invoices WHERE id=?", (inv_id,)).fetchone()


def test_intra_state_cgst_sgst_split(fresh_db):
    """Intra-state sale splits GST equally into CGST and SGST."""
    client_id = make_client()
    inv_id = db.create_invoice(
        invoice_number="GST-INTRA-001",
        client_id=client_id,
        invoice_date="2024-04-01",
        due_date="2024-04-30",
        supply_type="intra",
        items=[{
            "description": "Widget",
            "hsn_code": "8471",
            "quantity": 1,
            "unit": "pcs",
            "unit_price": 100.0,
            "gst_rate": 18.0,
        }],
        status="Sent",
    )

    inv = _get_invoice(inv_id)
    assert abs(inv["cgst_total"] - 9.0) < 0.01
    assert abs(inv["sgst_total"] - 9.0) < 0.01
    assert inv["igst_total"] == 0.0
    assert abs(inv["grand_total"] - 118.0) < 0.01


def test_inter_state_igst_only(fresh_db):
    """Inter-state sale uses IGST at full rate, no CGST/SGST."""
    client_id = make_client()
    inv_id = db.create_invoice(
        invoice_number="GST-INTER-001",
        client_id=client_id,
        invoice_date="2024-04-01",
        due_date="2024-04-30",
        supply_type="inter",
        items=[{
            "description": "Widget",
            "hsn_code": "8471",
            "quantity": 1,
            "unit": "pcs",
            "unit_price": 100.0,
            "gst_rate": 18.0,
        }],
        status="Sent",
    )

    inv = _get_invoice(inv_id)
    assert inv["cgst_total"] == 0.0
    assert inv["sgst_total"] == 0.0
    assert abs(inv["igst_total"] - 18.0) < 0.01
    assert abs(inv["grand_total"] - 118.0) < 0.01


def test_zero_gst_rate(fresh_db):
    """GST rate of 0% produces zero tax and grand_total == subtotal."""
    client_id = make_client()
    inv_id = db.create_invoice(
        invoice_number="GST-ZERO-001",
        client_id=client_id,
        invoice_date="2024-04-01",
        due_date="2024-04-30",
        supply_type="intra",
        items=[{
            "description": "Exempt item",
            "hsn_code": "",
            "quantity": 2,
            "unit": "pcs",
            "unit_price": 50.0,
            "gst_rate": 0.0,
        }],
        status="Sent",
    )

    inv = _get_invoice(inv_id)
    assert inv["cgst_total"] == 0.0
    assert inv["sgst_total"] == 0.0
    assert inv["igst_total"] == 0.0
    assert abs(inv["grand_total"] - 100.0) < 0.01


def test_5_percent_gst_slab(fresh_db):
    """5% GST: CGST 2.5% + SGST 2.5% each."""
    client_id = make_client()
    inv_id = db.create_invoice(
        invoice_number="GST-5-001",
        client_id=client_id,
        invoice_date="2024-04-01",
        due_date="2024-04-30",
        supply_type="intra",
        items=[{
            "description": "Food item",
            "hsn_code": "1905",
            "quantity": 1,
            "unit": "pcs",
            "unit_price": 200.0,
            "gst_rate": 5.0,
        }],
        status="Sent",
    )

    inv = _get_invoice(inv_id)
    assert abs(inv["cgst_total"] - 5.0) < 0.01
    assert abs(inv["sgst_total"] - 5.0) < 0.01
    assert abs(inv["grand_total"] - 210.0) < 0.01


def test_28_percent_gst_slab(fresh_db):
    """28% GST slab (luxury goods)."""
    client_id = make_client()
    inv_id = db.create_invoice(
        invoice_number="GST-28-001",
        client_id=client_id,
        invoice_date="2024-04-01",
        due_date="2024-04-30",
        supply_type="intra",
        items=[{
            "description": "Luxury item",
            "hsn_code": "8703",
            "quantity": 1,
            "unit": "pcs",
            "unit_price": 100.0,
            "gst_rate": 28.0,
        }],
        status="Sent",
    )

    inv = _get_invoice(inv_id)
    assert abs(inv["cgst_total"] - 14.0) < 0.01
    assert abs(inv["sgst_total"] - 14.0) < 0.01
    assert abs(inv["grand_total"] - 128.0) < 0.01


def test_multiple_line_items_gst(fresh_db):
    """Multi-line invoice: each line has its own GST rate; totals accumulate correctly."""
    client_id = make_client()
    inv_id = db.create_invoice(
        invoice_number="GST-MULTI-001",
        client_id=client_id,
        invoice_date="2024-04-01",
        due_date="2024-04-30",
        supply_type="intra",
        items=[
            {"description": "A", "hsn_code": "", "quantity": 1, "unit": "pcs",
             "unit_price": 100.0, "gst_rate": 18.0},
            {"description": "B", "hsn_code": "", "quantity": 2, "unit": "pcs",
             "unit_price": 50.0,  "gst_rate": 12.0},
        ],
        status="Sent",
    )

    inv = _get_invoice(inv_id)
    # Line A: 100 * 18% = 18 GST → CGST 9, SGST 9
    # Line B: 100 * 12% = 12 GST → CGST 6, SGST 6
    # Total CGST = 15, SGST = 15, grand_total = 200 + 30 = 230
    assert abs(inv["cgst_total"] - 15.0) < 0.01
    assert abs(inv["sgst_total"] - 15.0) < 0.01
    assert abs(inv["grand_total"] - 230.0) < 0.01


def test_discount_applied_after_gst(fresh_db):
    """Discount reduces grand_total; journal stays balanced (Dr AR == Cr Sales + Cr GST)."""
    client_id = make_client()
    inv_id = db.create_invoice(
        invoice_number="GST-DISC-001",
        client_id=client_id,
        invoice_date="2024-04-01",
        due_date="2024-04-30",
        supply_type="intra",
        items=[{
            "description": "Widget",
            "hsn_code": "",
            "quantity": 1,
            "unit": "pcs",
            "unit_price": 100.0,
            "gst_rate": 18.0,
        }],
        status="Sent",
        discount_pct=10.0,
    )

    inv = _get_invoice(inv_id)
    # subtotal=100, cgst=9, sgst=9 → pre_discount=118; 10% → discount_amt=11.80; grand_total=106.20
    assert abs(inv["grand_total"] - 106.20) < 0.01
    assert abs(inv["discount_amt"] - 11.80) < 0.01

    from tests.conftest import assert_balanced
    assert_balanced()


def test_purchase_gst_intra(fresh_db):
    """Purchase with intra-state GST posts CGST/SGST Input Tax Credit."""
    from tests.helpers import make_vendor
    vendor_id = make_vendor()
    item = purchase_item("Goods", qty=1, unit_price=100.0, gst_rate=18.0)
    purchase_id = db.save_purchase(
        vendor_id=vendor_id,
        bill_number="PUR-GST-001",
        bill_date="2024-04-01",
        due_date=None,
        items=[item],
        supply_type="intra",
        payment_mode="Credit",
    )

    with db_connection.get_connection() as conn:
        p = conn.execute("SELECT * FROM purchases WHERE id=?", (purchase_id,)).fetchone()
    assert abs(p["cgst_total"] - 9.0) < 0.01
    assert abs(p["sgst_total"] - 9.0) < 0.01
    assert p["igst_total"] == 0.0
    assert abs(p["grand_total"] - 118.0) < 0.01
