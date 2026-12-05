"""
Accounting: Double-entry invariant
  Every transaction must keep Dr == Cr across all journal entries.
"""

import pytest
import database as db
import db_connection
from tests.helpers import make_client, make_product, make_vendor, make_invoice, purchase_item
from tests.conftest import assert_balanced


def _all_je_balanced(conn):
    """Return True if all journal entries are balanced."""
    rows = conn.execute("""
        SELECT je.id,
               COALESCE(SUM(jl.debit),  0) AS dr,
               COALESCE(SUM(jl.credit), 0) AS cr
        FROM journal_entries je
        LEFT JOIN journal_entry_lines jl ON je.id = jl.journal_id
        GROUP BY je.id
    """).fetchall()
    for r in rows:
        if abs(r["dr"] - r["cr"]) > 0.01:
            return False, r["id"], r["dr"], r["cr"]
    return True, None, None, None


def test_all_entries_balanced_after_sale(fresh_db):
    client_id = make_client()
    product_id = make_product(unit_price=200.0, gst_rate=18.0)
    inv_id = make_invoice(
        client_id,
        items=[{
            "description": "Widget",
            "hsn_code": "",
            "quantity": 3,
            "unit": "pcs",
            "unit_price": 200.0,
            "gst_rate": 18.0,
            "product_id": product_id,
        }],
    )
    with db_connection.get_connection() as conn:
        ok, bad_id, dr, cr = _all_je_balanced(conn)
    assert ok, f"Journal #{bad_id} unbalanced: Dr={dr} Cr={cr}"


def test_all_entries_balanced_after_purchase(fresh_db):
    vendor_id = make_vendor()
    item = purchase_item("Goods", qty=50, unit_price=100.0, gst_rate=12.0)
    db.save_purchase(
        vendor_id=vendor_id,
        bill_number="B-BAL-001",
        bill_date="2024-04-01",
        due_date="2024-05-01",
        items=[item],
        supply_type="intra",
        payment_mode="Credit",
    )
    with db_connection.get_connection() as conn:
        ok, bad_id, dr, cr = _all_je_balanced(conn)
    assert ok, f"Journal #{bad_id} unbalanced: Dr={dr} Cr={cr}"


def test_all_entries_balanced_after_payment(fresh_db):
    client_id = make_client()
    product_id = make_product(unit_price=100.0)
    inv_id = make_invoice(client_id)
    db.record_payment(inv_id, 118.0, "2024-04-10", "Cash")
    with db_connection.get_connection() as conn:
        ok, bad_id, dr, cr = _all_je_balanced(conn)
    assert ok, f"Journal #{bad_id} unbalanced: Dr={dr} Cr={cr}"


def test_unbalanced_manual_entry_rejected(fresh_db):
    """add_journal_entry must reject an unbalanced entry."""
    with db_connection.get_connection() as conn:
        la = conn.execute(
            "SELECT id FROM ledger_accounts LIMIT 1"
        ).fetchone()
    acct_id = la["id"]

    with pytest.raises(ValueError, match="balanced"):
        db.add_journal_entry(
            "2024-04-01",
            "Intentionally unbalanced",
            "REF-BAD",
            [
                {"account_id": acct_id, "debit": 100.0, "credit": 0.0},
                {"account_id": acct_id, "debit": 0.0,   "credit": 50.0},  # doesn't balance
            ],
        )


def test_multiple_transactions_all_balanced(fresh_db):
    """Run several different transaction types and verify global balance."""
    client_id = make_client()
    vendor_id = make_vendor()
    product_id = make_product(unit_price=100.0, cost_price=60.0)

    # Sale
    inv_id = make_invoice(
        client_id,
        items=[{
            "description": "Widget",
            "hsn_code": "",
            "quantity": 2,
            "unit": "pcs",
            "unit_price": 100.0,
            "gst_rate": 18.0,
            "product_id": product_id,
        }],
    )
    # Payment
    db.record_payment(inv_id, 236.0, "2024-04-10", "Bank")

    # Purchase
    item = purchase_item("Raw material", qty=10, unit_price=50.0, gst_rate=18.0)
    db.save_purchase(
        vendor_id=vendor_id,
        bill_number="B-MULTI",
        bill_date="2024-04-02",
        due_date="2024-04-30",
        items=[item],
        supply_type="intra",
        payment_mode="Credit",
    )

    with db_connection.get_connection() as conn:
        ok, bad_id, dr, cr = _all_je_balanced(conn)
    assert ok, f"Journal #{bad_id} unbalanced: Dr={dr} Cr={cr}"


def test_trial_balance_zero_net(fresh_db):
    """
    After any set of balanced transactions, total Dr across all accounts
    equals total Cr (global trial balance must net to zero).
    """
    client_id = make_client()
    vendor_id = make_vendor()
    product_id = make_product(unit_price=200.0)

    make_invoice(
        client_id,
        items=[{
            "description": "Widget",
            "hsn_code": "",
            "quantity": 1,
            "unit": "pcs",
            "unit_price": 200.0,
            "gst_rate": 18.0,
            "product_id": product_id,
        }],
    )

    with db_connection.get_connection() as conn:
        totals = conn.execute("""
            SELECT COALESCE(SUM(debit), 0)  AS total_dr,
                   COALESCE(SUM(credit), 0) AS total_cr
            FROM journal_entry_lines
        """).fetchone()

    diff = abs(totals["total_dr"] - totals["total_cr"])
    assert diff <= 0.01, f"Trial balance off by {diff}: Dr={totals['total_dr']} Cr={totals['total_cr']}"
