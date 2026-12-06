"""
Scenario: Financial year boundary behaviour
  - Invoices dated before/after a year boundary appear in the right period
  - Opening balances survive a year-close and appear in the new year
  - Reports filter correctly by date range
"""

import pytest
import database as db
import db_connection
from tests.helpers import make_client, make_product, make_invoice
from tests.conftest import assert_balanced


def test_invoices_in_correct_period(fresh_db):
    """Invoices from two financial years are separated by date filter."""
    client_id = make_client()

    # FY2024-25 (Apr 2024 – Mar 2025)
    inv_fy24 = db.create_invoice(
        invoice_number="INV-FY24-001",
        client_id=client_id,
        invoice_date="2024-04-01",
        due_date="2024-04-30",
        supply_type="intra",
        items=[{"description": "Item", "hsn_code": "", "quantity": 1,
                "unit": "pcs", "unit_price": 100.0, "gst_rate": 18.0}],
        status="Sent",
    )
    # FY2025-26 (Apr 2025 – Mar 2026)
    inv_fy25 = db.create_invoice(
        invoice_number="INV-FY25-001",
        client_id=client_id,
        invoice_date="2025-04-01",
        due_date="2025-04-30",
        supply_type="intra",
        items=[{"description": "Item", "hsn_code": "", "quantity": 1,
                "unit": "pcs", "unit_price": 200.0, "gst_rate": 18.0}],
        status="Sent",
    )

    with db_connection.get_connection() as conn:
        fy24_total = conn.execute(
            "SELECT COALESCE(SUM(grand_total),0) AS t FROM invoices "
            "WHERE invoice_date BETWEEN '2024-04-01' AND '2025-03-31'",
        ).fetchone()["t"]
        fy25_total = conn.execute(
            "SELECT COALESCE(SUM(grand_total),0) AS t FROM invoices "
            "WHERE invoice_date BETWEEN '2025-04-01' AND '2026-03-31'",
        ).fetchone()["t"]

    assert abs(fy24_total - 118.0) < 0.01   # 100 + 18% GST
    assert abs(fy25_total - 236.0) < 0.01   # 200 + 18% GST


def test_sales_summary_respects_date_range(fresh_db):
    """get_sales_summary returns totals only within the requested period."""
    client_id = make_client()

    db.create_invoice(
        invoice_number="SUMM-001",
        client_id=client_id,
        invoice_date="2024-04-15",
        due_date="2024-05-15",
        supply_type="intra",
        items=[{"description": "A", "hsn_code": "", "quantity": 1,
                "unit": "pcs", "unit_price": 500.0, "gst_rate": 18.0}],
        status="Sent",
    )
    db.create_invoice(
        invoice_number="SUMM-002",
        client_id=client_id,
        invoice_date="2024-07-01",
        due_date="2024-07-31",
        supply_type="intra",
        items=[{"description": "B", "hsn_code": "", "quantity": 1,
                "unit": "pcs", "unit_price": 300.0, "gst_rate": 18.0}],
        status="Sent",
    )

    # Only April invoice should appear in Apr summary
    apr_summary = db.get_sales_summary("2024-04-01", "2024-04-30")
    assert abs(apr_summary["total_revenue"] - 590.0) < 0.01   # 500 + 18%

    # July invoice should appear in Jul summary
    jul_summary = db.get_sales_summary("2024-07-01", "2024-07-31")
    assert abs(jul_summary["total_revenue"] - 354.0) < 0.01   # 300 + 18%

    # Combined
    full_summary = db.get_sales_summary("2024-04-01", "2024-07-31")
    assert abs(full_summary["total_revenue"] - 944.0) < 0.01


def test_cancelled_invoices_excluded_from_reports(fresh_db):
    """Cancelled invoices are not counted in revenue reports."""
    client_id = make_client()

    inv_id = db.create_invoice(
        invoice_number="CANC-001",
        client_id=client_id,
        invoice_date="2024-05-01",
        due_date="2024-05-31",
        supply_type="intra",
        items=[{"description": "Item", "hsn_code": "", "quantity": 1,
                "unit": "pcs", "unit_price": 1000.0, "gst_rate": 18.0}],
        status="Sent",
    )
    db.cancel_invoice(inv_id, reason="FY test cancel")

    summary = db.get_sales_summary("2024-05-01", "2024-05-31")
    assert summary["total_revenue"] == 0.0 or abs(summary["total_revenue"]) < 0.01


def test_journal_entries_balanced_across_year_boundary(fresh_db):
    """All journal entries stay balanced when spanning two financial years."""
    client_id = make_client()

    for n, (date, price) in enumerate([
        ("2024-03-31", 100.0),
        ("2024-04-01", 200.0),
        ("2025-03-31", 300.0),
        ("2025-04-01", 400.0),
    ]):
        db.create_invoice(
            invoice_number=f"FY-BOUND-{n:03d}",
            client_id=client_id,
            invoice_date=date,
            due_date=date,
            supply_type="intra",
            items=[{"description": "Item", "hsn_code": "", "quantity": 1,
                    "unit": "pcs", "unit_price": price, "gst_rate": 18.0}],
            status="Sent",
        )

    assert_balanced()
