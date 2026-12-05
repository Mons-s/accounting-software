"""
Scenario: Purchase cycle
  buy stock → Accounts Payable created → pay vendor → liability settled
"""

import pytest
import database as db
import db_connection
from tests.helpers import make_vendor, make_product, purchase_item
from tests.conftest import assert_balanced


def test_purchase_creates_liability(fresh_db):
    """Saving a credit purchase posts Dr Inventory / Cr Accounts Payable."""
    vendor_id = make_vendor()
    item = purchase_item("Rice", qty=100, unit_price=40.0, gst_rate=5.0)

    purchase_id = db.save_purchase(
        vendor_id=vendor_id,
        bill_number="BILL-001",
        bill_date="2024-04-01",
        due_date="2024-04-30",
        items=[item],
        supply_type="intra",
        payment_mode="Credit",
    )

    assert purchase_id is not None

    with db_connection.get_connection() as conn:
        # Purchase exists
        p = conn.execute("SELECT * FROM purchases WHERE id=?", (purchase_id,)).fetchone()
        assert p["status"] == "Unpaid"
        assert abs(p["subtotal"] - 4000.0) < 0.01

        # Accounts Payable has a credit
        ap = conn.execute("""
            SELECT COALESCE(SUM(jl.credit), 0) AS total_cr
            FROM journal_entry_lines jl
            JOIN ledger_accounts la ON la.id = jl.account_id
            WHERE la.code = '2001'
        """).fetchone()
        assert ap["total_cr"] > 0

    assert_balanced()


def test_purchase_increases_stock(fresh_db):
    """Purchasing a product_id-linked item increases stock_quantity."""
    vendor_id = make_vendor()
    product_id = make_product(stock=5)

    item = purchase_item("Test Item", qty=20, unit_price=50.0, gst_rate=18.0,
                         product_id=product_id)

    db.save_purchase(
        vendor_id=vendor_id,
        bill_number="BILL-002",
        bill_date="2024-04-01",
        due_date="2024-04-30",
        items=[item],
        supply_type="intra",
        payment_mode="Credit",
    )

    with db_connection.get_connection() as conn:
        stock = conn.execute(
            "SELECT stock_quantity FROM products WHERE id=?", (product_id,)
        ).fetchone()["stock_quantity"]

    assert stock == 25  # 5 initial + 20 purchased


def test_cash_purchase_no_liability(fresh_db):
    """Cash purchase credits Cash, not Accounts Payable."""
    vendor_id = make_vendor()
    item = purchase_item("Stationery", qty=5, unit_price=20.0, gst_rate=18.0)

    purchase_id = db.save_purchase(
        vendor_id=vendor_id,
        bill_number="BILL-003",
        bill_date="2024-04-01",
        due_date=None,
        items=[item],
        supply_type="intra",
        payment_mode="Cash",
    )

    with db_connection.get_connection() as conn:
        p = conn.execute("SELECT status FROM purchases WHERE id=?", (purchase_id,)).fetchone()
        assert p["status"] == "Paid"

        # No new Accounts Payable credit (code 2001 should have zero or no credit from this entry)
        ap_credit = conn.execute("""
            SELECT COALESCE(SUM(jl.credit), 0) AS total
            FROM journal_entry_lines jl
            JOIN journal_entries je ON je.id = jl.journal_id
            JOIN ledger_accounts la ON la.id = jl.account_id
            WHERE la.code = '2001' AND je.reference = 'BILL-003'
        """).fetchone()["total"]
        assert ap_credit == 0.0

    assert_balanced()


def test_purchase_journal_balanced(fresh_db):
    """Every journal entry after a purchase is balanced."""
    vendor_id = make_vendor()
    items = [
        purchase_item("Item A", qty=10, unit_price=100.0, gst_rate=18.0),
        purchase_item("Item B", qty=5,  unit_price=200.0, gst_rate=12.0),
    ]
    db.save_purchase(
        vendor_id=vendor_id,
        bill_number="MULTI-001",
        bill_date="2024-04-02",
        due_date="2024-05-02",
        items=items,
        supply_type="intra",
        payment_mode="Credit",
    )
    assert_balanced()


def test_inter_state_purchase_uses_igst(fresh_db):
    """Inter-state purchase uses IGST, not CGST/SGST."""
    vendor_id = make_vendor()
    item = purchase_item("Goods", qty=10, unit_price=100.0, gst_rate=18.0,
                         supply_type="inter")
    # Override to inter supply_type
    item["cgst_amt"] = 0.0
    item["sgst_amt"] = 0.0
    item["igst_amt"] = round(1000.0 * 18.0 / 100, 2)
    item["total_amt"] = round(1000.0 + item["igst_amt"], 2)

    db.save_purchase(
        vendor_id=vendor_id,
        bill_number="INTER-001",
        bill_date="2024-04-03",
        due_date="2024-05-03",
        items=[item],
        supply_type="inter",
        payment_mode="Credit",
    )

    with db_connection.get_connection() as conn:
        igst_dr = conn.execute("""
            SELECT COALESCE(SUM(jl.debit), 0) AS total
            FROM journal_entry_lines jl
            JOIN journal_entries je ON je.id = jl.journal_id
            JOIN ledger_accounts la ON la.id = jl.account_id
            WHERE la.code = '1013' AND je.reference = 'INTER-001'
        """).fetchone()["total"]
        assert igst_dr > 0

    assert_balanced()
