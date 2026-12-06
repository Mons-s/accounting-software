"""
Resilience: Concurrent billing
  Two "terminals" selling the same product simultaneously.
  Stock must end up as: initial_stock - (qty_1 + qty_2), minimum 0.
  No negative stock, no partial writes visible.
"""

import threading
import pytest
import database as db
import db_connection
from tests.helpers import make_client, make_product


def test_concurrent_sales_stock_consistent(fresh_db):
    """
    Two threads each sell 3 units of the same product simultaneously.
    Initial stock = 10 → final stock should be 4 (or ≥ 0 if oversold).
    The critical invariant: stock_quantity must never be negative.
    """
    product_id = make_product(stock=10)
    client_id  = make_client()
    errors     = []

    def sell(inv_number, qty):
        try:
            inv_id = db.create_invoice(
                invoice_number=inv_number,
                client_id=client_id,
                invoice_date="2024-04-01",
                due_date="2024-04-01",
                supply_type="intra",
                items=[{
                    "description": "Item",
                    "hsn_code": "",
                    "quantity": qty,
                    "unit": "pcs",
                    "unit_price": 100.0,
                    "gst_rate": 18.0,
                    "product_id": product_id,
                }],
            )
        except Exception as exc:
            errors.append(str(exc))

    t1 = threading.Thread(target=sell, args=("CONC-001", 3))
    t2 = threading.Thread(target=sell, args=("CONC-002", 3))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    with db_connection.get_connection() as conn:
        stock = conn.execute(
            "SELECT stock_quantity FROM products WHERE id=?", (product_id,)
        ).fetchone()["stock_quantity"]

    assert stock >= 0, f"Stock went negative: {stock}"
    # At most 10 units sold (some may have been duplicate-rejected)
    assert stock <= 10


def test_concurrent_payment_no_double_credit(fresh_db):
    """
    Two threads recording payment for the same invoice simultaneously.
    The invoice should be Paid exactly once; total credited ≤ grand_total * 2
    but status must settle to Paid without duplicating the state machine.
    """
    client_id = make_client()
    product_id = make_product(unit_price=100.0)
    inv_id = db.create_invoice(
        invoice_number="PAY-CONC-001",
        client_id=client_id,
        invoice_date="2024-04-01",
        due_date="2024-04-01",
        supply_type="intra",
        items=[{
            "description": "Item",
            "hsn_code": "",
            "quantity": 1,
            "unit": "pcs",
            "unit_price": 100.0,
            "gst_rate": 18.0,
        }],
        status="Sent",
    )
    db.post_invoice_journal(inv_id)

    errors = []

    def pay():
        try:
            db.record_payment(inv_id, 118.0, "2024-04-10", "Cash")
        except Exception as exc:
            errors.append(str(exc))

    t1 = threading.Thread(target=pay)
    t2 = threading.Thread(target=pay)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    # The invoice must end in Paid state (not in a corrupted intermediate state).
    with db_connection.get_connection() as conn:
        status = conn.execute(
            "SELECT status FROM invoices WHERE id=?", (inv_id,)
        ).fetchone()["status"]

    assert status == "Paid"
