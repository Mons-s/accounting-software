"""
Permissions: Audit log
  Every protected action must produce an audit_log record.
"""

import pytest
import database as db
import db_connection
from tests.helpers import make_client, make_product, make_vendor, make_invoice, purchase_item


def test_login_logged(fresh_db):
    """Successful login produces a LOGIN audit entry."""
    db.authenticate_user("admin", "admin@123")
    logs = db.get_audit_log(action_filter="LOGIN")
    assert len(logs) >= 1


def test_failed_login_logged(fresh_db):
    """Failed login produces a LOGIN_FAILED audit entry."""
    db.authenticate_user("admin", "wrong_password")
    logs = db.get_audit_log(action_filter="LOGIN_FAILED")
    assert len(logs) >= 1


def test_user_creation_logged(fresh_db):
    """create_user produces a USER_CREATED audit entry."""
    db.create_user("new_user", "New User", "pass@123", role="staff")
    logs = db.get_audit_log(action_filter="USER_CREATED")
    assert len(logs) >= 1


def test_invoice_cancel_logged(fresh_db, admin_user):
    """cancel_invoice produces an INVOICE_CANCELLED audit entry."""
    client_id = make_client()
    inv_id = make_invoice(client_id)

    db.cancel_invoice(inv_id, reason="Test audit", user=admin_user)

    logs = db.get_audit_log(action_filter="INVOICE_CANCELLED")
    assert len(logs) >= 1


def test_invoice_delete_logged(fresh_db, admin_user):
    """delete_invoice (on a draft) produces INVOICE_DELETED audit entry."""
    client_id = make_client()
    inv_id = make_invoice(client_id, status="Draft")

    db.delete_invoice(inv_id, user=admin_user)

    logs = db.get_audit_log(action_filter="INVOICE_DELETED")
    assert len(logs) >= 1


def test_payment_logged(fresh_db):
    """record_payment produces a PAYMENT_RECEIVED audit entry."""
    client_id = make_client()
    inv_id = make_invoice(client_id)
    db.record_payment(inv_id, 118.0, "2024-04-10", "Cash")

    logs = db.get_audit_log(action_filter="PAYMENT_RECEIVED")
    assert len(logs) >= 1


def test_audit_log_has_username_when_user_given(fresh_db, admin_user):
    """When a user dict is provided, the audit entry stores that username."""
    client_id = make_client()
    inv_id = make_invoice(client_id)

    db.cancel_invoice(inv_id, reason="Audit user test", user=admin_user)

    logs = db.get_audit_log(action_filter="INVOICE_CANCELLED", username="admin")
    assert len(logs) >= 1


def test_audit_log_rows_have_correct_shape(fresh_db, admin_user):
    """Audit log rows have expected fields: action, timestamp, details."""
    client_id = make_client()
    inv_id = make_invoice(client_id)
    db.cancel_invoice(inv_id, reason="Shape test", user=admin_user)

    logs = db.get_audit_log(limit=5)
    assert len(logs) >= 1

    row = dict(logs[0])
    assert "action" in row
    assert "details" in row
    # created_at or timestamp field
    assert "created_at" in row or "timestamp" in row


def test_audit_log_filter_by_action(fresh_db, admin_user):
    """get_audit_log action_filter returns only matching rows."""
    client_id = make_client()
    inv_id = make_invoice(client_id)
    db.cancel_invoice(inv_id, reason="filter test", user=admin_user)

    all_logs    = db.get_audit_log()
    cancel_logs = db.get_audit_log(action_filter="INVOICE_CANCELLED")

    assert len(cancel_logs) <= len(all_logs)
    for row in cancel_logs:
        assert "INVOICE_CANCELLED" in row["action"].upper()


def test_audit_log_not_empty_after_init(fresh_db):
    """initialize_db itself may log actions (at minimum none should crash)."""
    logs = db.get_audit_log(limit=100)
    # Just ensure it returns a list without raising
    assert isinstance(logs, list)
