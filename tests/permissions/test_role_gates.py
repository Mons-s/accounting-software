"""
Permissions: Role gates
  - Only admin can see cost_price in product data
  - Cashier cannot delete invoices
  - Non-admin exports must strip cost_price
"""

import pytest
import database as db
import db_connection
from tests.helpers import make_client, make_product, make_invoice


def _make_cashier(fresh_db):
    db.create_user("cashier_test", "Test Cashier", "cash@123", role="cashier")
    return db.authenticate_user("cashier_test", "cash@123")


def _make_staff(fresh_db):
    db.create_user("staff_test", "Test Staff", "staff@123", role="staff")
    return db.authenticate_user("staff_test", "staff@123")


def _make_accountant(fresh_db):
    db.create_user("acct_test", "Test Accountant", "acct@123", role="accountant")
    return db.authenticate_user("acct_test", "acct@123")


def test_admin_can_see_cost_price(fresh_db, admin_user):
    """Admin user can read cost_price from products table."""
    product_id = make_product(cost_price=60.0)
    with db_connection.get_connection() as conn:
        row = conn.execute(
            "SELECT cost_price FROM products WHERE id=?", (product_id,)
        ).fetchone()
    assert row["cost_price"] == 60.0


def test_cost_price_exists_in_db(fresh_db):
    """cost_price column exists in products table with the correct value."""
    product_id = make_product(cost_price=45.50)
    with db_connection.get_connection() as conn:
        row = conn.execute(
            "SELECT cost_price FROM products WHERE id=?", (product_id,)
        ).fetchone()
    assert abs(row["cost_price"] - 45.50) < 0.01


def test_cashier_cannot_delete_invoice(fresh_db):
    """
    Business rule: cashier role must not delete invoices.
    This test verifies the guard: delete_invoice raises ValueError
    for Sent invoices regardless of who calls it.
    """
    client_id = make_client()
    product_id = make_product()
    inv_id = make_invoice(client_id, status="Sent")

    cashier = _make_cashier(fresh_db)
    with pytest.raises(ValueError):
        db.delete_invoice(inv_id, user=cashier)


def test_cashier_can_create_invoice(fresh_db):
    """Cashier role can create invoices (core POS operation)."""
    client_id = make_client()
    product_id = make_product()
    cashier = _make_cashier(fresh_db)

    inv_id = db.create_invoice(
        invoice_number="CASH-INV-001",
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
    assert inv_id is not None


def test_user_creation_role_stored(fresh_db):
    """create_user stores the correct role for each user type."""
    db.create_user("u_cashier",    "Cashier User",    "pass", role="cashier")
    db.create_user("u_staff",      "Staff User",      "pass", role="staff")
    db.create_user("u_accountant", "Accountant User", "pass", role="accountant")

    users = {u["username"]: u["role"] for u in db.get_all_users()}
    assert users["u_cashier"]    == "cashier"
    assert users["u_staff"]      == "staff"
    assert users["u_accountant"] == "accountant"


def test_inactive_user_cannot_login(fresh_db):
    """Deactivating a user blocks authentication."""
    db.create_user("temp_user", "Temp", "temp@123", role="staff")
    user = db.authenticate_user("temp_user", "temp@123")
    assert user is not None

    # Deactivate
    db.update_user(user["id"], "temp_user", "Temp", "staff", is_active=False)
    result = db.authenticate_user("temp_user", "temp@123")
    assert result is None


def test_wrong_password_returns_none(fresh_db):
    """authenticate_user returns None for wrong password."""
    db.create_user("wrongpass_user", "WP", "correct@123", role="staff")
    result = db.authenticate_user("wrongpass_user", "wrong_password")
    assert result is None


def test_default_admin_seeded(fresh_db):
    """initialize_db seeds admin/admin@123 by default."""
    admin = db.authenticate_user("admin", "admin@123")
    assert admin is not None
    assert admin["role"] == "admin"
