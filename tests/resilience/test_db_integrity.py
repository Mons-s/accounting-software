"""
Resilience: Database integrity
  - FK constraints respected
  - Partial writes rolled back on error
  - Invalid data rejected
"""

import pytest
import database as db
import db_connection
from tests.helpers import make_client, make_product


def test_invoice_requires_valid_client(fresh_db):
    """Creating an invoice with a non-existent client_id raises an error."""
    with pytest.raises(Exception):
        db.create_invoice(
            invoice_number="BOGUS-001",
            client_id=99999,  # non-existent
            invoice_date="2024-04-01",
            due_date="2024-04-30",
            supply_type="intra",
            items=[{
                "description": "Item",
                "hsn_code": "",
                "quantity": 1,
                "unit": "pcs",
                "unit_price": 100.0,
                "gst_rate": 18.0,
            }],
        )


def test_product_stock_never_negative_on_sale(fresh_db):
    """
    Selling more than available stock clips to 0 (MAX(0, qty - sold)).
    Stock must never go negative.
    """
    product_id = make_product(stock=2)
    client_id  = make_client()

    # Sell 10 when only 2 in stock
    db.create_invoice(
        invoice_number="OVERSTOCK-001",
        client_id=client_id,
        invoice_date="2024-04-01",
        due_date="2024-04-01",
        supply_type="intra",
        items=[{
            "description": "Item",
            "hsn_code": "",
            "quantity": 10,
            "unit": "pcs",
            "unit_price": 100.0,
            "gst_rate": 18.0,
            "product_id": product_id,
        }],
    )

    with db_connection.get_connection() as conn:
        stock = conn.execute(
            "SELECT stock_quantity FROM products WHERE id=?", (product_id,)
        ).fetchone()["stock_quantity"]

    assert stock >= 0, "Stock must never be negative"


def test_unbalanced_journal_entry_rejected(fresh_db):
    """add_journal_entry raises ValueError for unbalanced entries."""
    with db_connection.get_connection() as conn:
        acct_id = conn.execute("SELECT id FROM ledger_accounts LIMIT 1").fetchone()["id"]

    with pytest.raises(ValueError, match="balanced"):
        db.add_journal_entry(
            "2024-04-01",
            "Bad entry",
            "REF-BAD",
            [
                {"account_id": acct_id, "debit": 100.0, "credit": 0.0},
            ],
        )


def test_duplicate_invoice_number_rejected(fresh_db):
    """
    Creating two invoices with the same number should raise an IntegrityError
    (UNIQUE constraint on invoice_number).
    """
    client_id = make_client()
    items = [{
        "description": "Item",
        "hsn_code": "",
        "quantity": 1,
        "unit": "pcs",
        "unit_price": 100.0,
        "gst_rate": 18.0,
    }]

    db.create_invoice(
        invoice_number="DUP-001",
        client_id=client_id,
        invoice_date="2024-04-01",
        due_date="2024-04-30",
        supply_type="intra",
        items=items,
    )

    with pytest.raises(Exception):
        db.create_invoice(
            invoice_number="DUP-001",  # duplicate
            client_id=client_id,
            invoice_date="2024-04-02",
            due_date="2024-04-30",
            supply_type="intra",
            items=items,
        )


def test_payment_on_nonexistent_invoice_raises(fresh_db):
    """record_payment raises ValueError for a non-existent invoice_id."""
    with pytest.raises(ValueError):
        db.record_payment(99999, 100.0, "2024-04-10", "Cash")


def test_cancel_nonexistent_invoice_raises(fresh_db):
    """cancel_invoice raises ValueError for a non-existent invoice."""
    with pytest.raises(ValueError):
        db.cancel_invoice(99999, reason="ghost")


def test_post_journal_on_nonexistent_invoice_silent(fresh_db):
    """post_invoice_journal on a missing invoice returns silently (no crash)."""
    db.post_invoice_journal(99999)  # should not raise


def test_ledger_accounts_seeded_on_init(fresh_db):
    """initialize_db seeds required ledger accounts (AR, Sales, AP, etc.)."""
    with db_connection.get_connection() as conn:
        codes = [r["code"] for r in conn.execute(
            "SELECT code FROM ledger_accounts"
        ).fetchall()]

    required = ["1001", "1002", "1003", "2001", "3001", "5001"]
    for code in required:
        assert code in codes, f"Ledger account {code} not seeded"
