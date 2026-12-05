"""
Scenario: Sales cycle
  sell goods → receivable created → collect payment → invoice marked Paid
"""

import pytest
import database as db
import db_connection
from tests.helpers import make_client, make_product, make_invoice
from tests.conftest import assert_balanced


def _invoice_items(product_id, qty=2, unit_price=100.0, gst_rate=18.0):
    return [{
        "description": "Test Item",
        "hsn_code": "8471",
        "quantity": qty,
        "unit": "pcs",
        "unit_price": unit_price,
        "gst_rate": gst_rate,
        "product_id": product_id,
    }]


def test_invoice_creates_receivable(fresh_db):
    """Creating a Sent invoice posts Dr Accounts Receivable."""
    client_id = make_client()
    product_id = make_product(unit_price=100.0, gst_rate=18.0, stock=5)

    inv_id = db.create_invoice(
        invoice_number="INV-001",
        client_id=client_id,
        invoice_date="2024-04-01",
        due_date="2024-04-15",
        supply_type="intra",
        items=_invoice_items(product_id),
        status="Sent",
    )
    # create_invoice already calls post_invoice_journal internally

    with db_connection.get_connection() as conn:
        ar = conn.execute("""
            SELECT COALESCE(SUM(jl.debit), 0) AS total_dr
            FROM journal_entry_lines jl
            JOIN ledger_accounts la ON la.id = jl.account_id
            WHERE la.code = '1001'
        """).fetchone()
        assert ar["total_dr"] > 0

    assert_balanced()


def test_payment_marks_invoice_paid(fresh_db):
    """Recording full payment marks the invoice Paid."""
    client_id = make_client()
    product_id = make_product(unit_price=100.0, gst_rate=18.0)
    inv_id = make_invoice(client_id, items=_invoice_items(product_id, qty=1))

    # qty=1: grand_total = 100 + 9 (CGST) + 9 (SGST) = 118
    db.record_payment(inv_id, 118.0, "2024-04-10", "Cash")

    with db_connection.get_connection() as conn:
        status = conn.execute(
            "SELECT status FROM invoices WHERE id=?", (inv_id,)
        ).fetchone()["status"]
    assert status == "Paid"

    assert_balanced()


def test_partial_payment_status(fresh_db):
    """Partial payment sets status to 'Partially Paid'."""
    client_id = make_client()
    product_id = make_product(unit_price=200.0, gst_rate=18.0)
    inv_id = make_invoice(
        client_id,
        items=[{
            "description": "Item",
            "hsn_code": "",
            "quantity": 1,
            "unit": "pcs",
            "unit_price": 200.0,
            "gst_rate": 18.0,
            "product_id": product_id,
        }],
    )
    # grand_total = 236. Pay only 100.
    db.record_payment(inv_id, 100.0, "2024-04-05", "Bank")

    with db_connection.get_connection() as conn:
        status = conn.execute(
            "SELECT status FROM invoices WHERE id=?", (inv_id,)
        ).fetchone()["status"]
    assert status == "Partially Paid"

    assert_balanced()


def test_invoice_reduces_stock(fresh_db):
    """Saving an invoice with product_id deducts stock."""
    client_id = make_client()
    product_id = make_product(stock=10)

    db.create_invoice(
        invoice_number="INV-STOCK-001",
        client_id=client_id,
        invoice_date="2024-04-01",
        due_date="2024-04-15",
        supply_type="intra",
        items=_invoice_items(product_id, qty=3),
        status="Sent",
    )

    with db_connection.get_connection() as conn:
        stock = conn.execute(
            "SELECT stock_quantity FROM products WHERE id=?", (product_id,)
        ).fetchone()["stock_quantity"]
    assert stock == 7


def test_multiple_payments_accumulate(fresh_db):
    """Two partial payments together equalling grand_total → Paid."""
    client_id = make_client()
    product_id = make_product(unit_price=100.0, gst_rate=18.0)
    inv_id = make_invoice(client_id, items=_invoice_items(product_id, qty=1))
    # qty=1: grand_total = 118; split into two payments
    db.record_payment(inv_id, 60.0, "2024-04-05", "Cash")
    db.record_payment(inv_id, 58.0, "2024-04-10", "Cash")

    with db_connection.get_connection() as conn:
        status = conn.execute(
            "SELECT status FROM invoices WHERE id=?", (inv_id,)
        ).fetchone()["status"]
    assert status == "Paid"

    assert_balanced()


def test_payment_produces_audit_log(fresh_db, admin_user):
    """record_payment creates a PAYMENT_RECEIVED audit entry."""
    client_id = make_client()
    product_id = make_product()
    inv_id = make_invoice(client_id, items=_invoice_items(product_id))
    db.record_payment(inv_id, 118.0, "2024-04-10", "Cash")

    logs = db.get_audit_log(action_filter="PAYMENT_RECEIVED")
    assert len(logs) >= 1


def test_sales_report_totals_match(fresh_db):
    """Sales summary revenue equals sum of invoice grand_totals."""
    client_id = make_client()
    product_id = make_product(unit_price=100.0)

    inv_id1 = make_invoice(
        client_id,
        invoice_number="INV-R-001",
        date="2024-04-01",
        items=_invoice_items(product_id, qty=2),
    )
    inv_id2 = make_invoice(
        client_id,
        invoice_number="INV-R-002",
        date="2024-04-02",
        items=_invoice_items(product_id, qty=1),
    )

    with db_connection.get_connection() as conn:
        db_total = conn.execute("""
            SELECT COALESCE(SUM(grand_total), 0) AS t FROM invoices
            WHERE status NOT IN ('Cancelled') AND invoice_date BETWEEN '2024-04-01' AND '2024-04-30'
        """).fetchone()["t"]

    summary = db.get_sales_summary("2024-04-01", "2024-04-30")
    assert abs(summary["total_revenue"] - db_total) < 0.01
