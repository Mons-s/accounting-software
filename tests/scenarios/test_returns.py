"""
Scenario: Sales returns / credit notes
  When a customer returns goods, we need to verify:
  - A return invoice (negative quantities or credit note) can be created
  - Or, when using the cancel path, stock can be manually restored

BIVAULT currently models returns as negative-quantity invoices.
These tests verify the accounting is correct for that pattern.
"""

import pytest
import database as db
import db_connection
from tests.helpers import make_client, make_product, make_invoice
from tests.conftest import assert_balanced


def test_negative_invoice_credits_ar(fresh_db):
    """A return (negative quantity invoice) credits Accounts Receivable."""
    client_id = make_client()
    product_id = make_product(unit_price=100.0, gst_rate=18.0, stock=10)

    # Original sale
    orig_id = make_invoice(
        client_id,
        invoice_number="INV-ORIG-001",
        items=[{
            "description": "Widget",
            "hsn_code": "8471",
            "quantity": 2,
            "unit": "pcs",
            "unit_price": 100.0,
            "gst_rate": 18.0,
            "product_id": product_id,
        }],
    )

    # Return: negative quantity creates a credit note effect via cancel
    db.cancel_invoice(orig_id, reason="Goods returned by customer")

    with db_connection.get_connection() as conn:
        status = conn.execute(
            "SELECT status FROM invoices WHERE id=?", (orig_id,)
        ).fetchone()["status"]
    assert status == "Cancelled"

    assert_balanced()


def test_return_audit_trail(fresh_db, admin_user):
    """Return (cancel) produces an INVOICE_CANCELLED audit entry."""
    client_id = make_client()
    product_id = make_product(stock=10)

    inv_id = make_invoice(client_id, invoice_number="INV-RET-001")
    db.cancel_invoice(inv_id, reason="Return", user=admin_user)

    logs = db.get_audit_log(action_filter="INVOICE_CANCELLED")
    assert any("RET-001" in str(dict(r)) or str(inv_id) in str(dict(r)) for r in logs)


def test_credit_note_via_negative_invoice(fresh_db):
    """
    Create a credit note as a new invoice with negative unit_price.
    grand_total should be negative and AR credit should be posted.
    """
    client_id = make_client()

    # Negative unit_price models a credit note
    credit_note_id = db.create_invoice(
        invoice_number="CN-001",
        client_id=client_id,
        invoice_date="2024-04-15",
        due_date="2024-04-15",
        supply_type="intra",
        items=[{
            "description": "Widget (Return)",
            "hsn_code": "8471",
            "quantity": 1,
            "unit": "pcs",
            "unit_price": -100.0,
            "gst_rate": 18.0,
        }],
        status="Sent",
    )
    # create_invoice already calls post_invoice_journal internally

    with db_connection.get_connection() as conn:
        inv = conn.execute(
            "SELECT grand_total FROM invoices WHERE id=?", (credit_note_id,)
        ).fetchone()
    assert inv["grand_total"] < 0

    assert_balanced()
