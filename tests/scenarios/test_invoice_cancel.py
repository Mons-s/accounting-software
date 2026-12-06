"""
Scenario: Invoice cancellation
  cancel posted invoice → status = Cancelled → audit record created
"""

import pytest
import database as db
import db_connection
from tests.helpers import make_client, make_product, make_invoice
from tests.conftest import assert_balanced


def test_cancel_invoice(fresh_db, admin_user):
    """Cancelling a Sent invoice marks it Cancelled and logs the action."""
    client_id = make_client()
    product_id = make_product()
    inv_id = make_invoice(client_id)

    db.cancel_invoice(inv_id, reason="Wrong item ordered", user=admin_user)

    with db_connection.get_connection() as conn:
        inv = conn.execute(
            "SELECT status, cancel_reason FROM invoices WHERE id=?", (inv_id,)
        ).fetchone()

    assert inv["status"] == "Cancelled"
    assert "Wrong item" in inv["cancel_reason"]


def test_cancel_produces_audit_log(fresh_db, admin_user):
    """Cancelling an invoice creates an INVOICE_CANCELLED audit entry."""
    client_id = make_client()
    product_id = make_product()
    inv_id = make_invoice(client_id)

    db.cancel_invoice(inv_id, reason="Test cancel", user=admin_user)

    logs = db.get_audit_log(action_filter="INVOICE_CANCELLED")
    assert len(logs) >= 1
    assert str(inv_id) in str(dict(logs[0]))


def test_cancel_already_cancelled_raises(fresh_db, admin_user):
    """Re-cancelling a Cancelled invoice raises ValueError."""
    client_id = make_client()
    product_id = make_product()
    inv_id = make_invoice(client_id)

    db.cancel_invoice(inv_id, reason="First cancel", user=admin_user)

    with pytest.raises(ValueError, match="already cancelled"):
        db.cancel_invoice(inv_id, reason="Second cancel", user=admin_user)


def test_delete_sent_invoice_raises(fresh_db, admin_user):
    """Deleting a Sent invoice raises ValueError — must cancel first."""
    client_id = make_client()
    product_id = make_product()
    inv_id = make_invoice(client_id, status="Sent")

    with pytest.raises(ValueError):
        db.delete_invoice(inv_id, user=admin_user)


def test_delete_draft_invoice_allowed(fresh_db, admin_user):
    """Draft invoices can be deleted without prior cancellation."""
    client_id = make_client()
    product_id = make_product()
    inv_id = make_invoice(client_id, status="Draft")

    db.delete_invoice(inv_id, user=admin_user)

    with db_connection.get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM invoices WHERE id=?", (inv_id,)
        ).fetchone()
    assert row is None


def test_delete_after_cancel_allowed(fresh_db, admin_user):
    """A Cancelled invoice can be deleted."""
    client_id = make_client()
    product_id = make_product()
    inv_id = make_invoice(client_id, status="Sent")

    db.cancel_invoice(inv_id, reason="Cancelled first", user=admin_user)
    db.delete_invoice(inv_id, user=admin_user)

    with db_connection.get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM invoices WHERE id=?", (inv_id,)
        ).fetchone()
    assert row is None


def test_journal_entries_persist_after_cancel(fresh_db, admin_user):
    """Cancelling an invoice does NOT delete the original journal entries (audit trail)."""
    client_id = make_client()
    product_id = make_product()
    inv_id = make_invoice(client_id)

    with db_connection.get_connection() as conn:
        inv = conn.execute("SELECT invoice_number FROM invoices WHERE id=?", (inv_id,)).fetchone()
        inv_num = inv["invoice_number"]

    db.cancel_invoice(inv_id, reason="Void", user=admin_user)

    with db_connection.get_connection() as conn:
        je_count = conn.execute(
            "SELECT COUNT(*) AS n FROM journal_entries WHERE reference=?", (inv_num,)
        ).fetchone()["n"]

    assert je_count >= 1  # original entry preserved
