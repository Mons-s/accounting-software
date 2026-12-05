"""
Shared pytest fixtures for BIVAULT tests.

Each test gets a fresh, isolated SQLite database via tmp_path.
Never use mocks for the database layer — always hit real SQLite.
"""

import sys
import os
import pytest

# Ensure the project root is on the path so `import database` works.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import database as db
import db_connection


@pytest.fixture
def fresh_db(tmp_path):
    """
    Redirect SQLite to a temp file, initialize schema + seed data, yield.
    Each test gets a completely independent database.
    """
    db_path = str(tmp_path / "test.db")
    db_connection.set_sqlite_path(db_path)
    db.initialize_db()
    yield db_path
    # Cleanup: redirect away so the next test's fixture starts clean.
    db_connection.set_sqlite_path(str(tmp_path / "cleanup.db"))


@pytest.fixture
def admin_user(fresh_db):
    """Return the seeded admin user dict (admin / admin@123)."""
    user = db.authenticate_user("admin", "admin@123")
    assert user is not None, "Default admin not seeded"
    return user


def assert_balanced(conn_or_db=None):
    """
    Assert that every journal entry in the current DB is balanced (Dr == Cr).
    Pass a connection, or leave None to use get_connection().
    """
    if conn_or_db is None:
        conn = db_connection.get_connection()
    else:
        conn = conn_or_db

    rows = conn.execute("""
        SELECT je.id, je.narration,
               COALESCE(SUM(jl.debit),  0) AS total_dr,
               COALESCE(SUM(jl.credit), 0) AS total_cr
        FROM journal_entries je
        LEFT JOIN journal_entry_lines jl ON je.id = jl.journal_id
        GROUP BY je.id
    """).fetchall()

    for row in rows:
        diff = abs(row["total_dr"] - row["total_cr"])
        assert diff <= 0.01, (
            f"Journal #{row['id']} '{row['narration']}' unbalanced: "
            f"Dr={row['total_dr']:.2f} Cr={row['total_cr']:.2f}"
        )
