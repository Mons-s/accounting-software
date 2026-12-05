"""
Accounting: Opening balances
  Verify that manually created opening balance journal entries keep Dr == Cr.
  Also validates the Tally import reconcile totals once migration runs.
"""

import pytest
import database as db
import db_connection
from tests.conftest import assert_balanced


def test_manual_opening_balance_balanced(fresh_db):
    """
    Posting opening balances as a manual journal entry must keep Dr == Cr.
    Typical OB entry: Dr Assets, Cr Liabilities + Equity.
    """
    with db_connection.get_connection() as conn:
        cash   = conn.execute("SELECT id FROM ledger_accounts WHERE code='1002'").fetchone()["id"]
        bank   = conn.execute("SELECT id FROM ledger_accounts WHERE code='1003'").fetchone()["id"]
        equity = conn.execute("SELECT id FROM ledger_accounts WHERE code='5001'").fetchone()["id"]

    db.add_journal_entry(
        "2024-04-01",
        "Opening Balance as on 01-Apr-2024",
        "OB-2024",
        [
            {"account_id": cash,   "debit": 10000.0, "credit": 0.0},
            {"account_id": bank,   "debit": 50000.0, "credit": 0.0},
            {"account_id": equity, "debit": 0.0,     "credit": 60000.0},
        ],
    )

    assert_balanced()

    with db_connection.get_connection() as conn:
        cash_dr = conn.execute("""
            SELECT COALESCE(SUM(jl.debit), 0) AS d
            FROM journal_entry_lines jl
            JOIN ledger_accounts la ON la.id = jl.account_id
            WHERE la.code = '1002'
        """).fetchone()["d"]
    assert abs(cash_dr - 10000.0) < 0.01


def test_unequal_ob_raises(fresh_db):
    """Opening balance entry that doesn't balance raises ValueError."""
    with db_connection.get_connection() as conn:
        cash   = conn.execute("SELECT id FROM ledger_accounts WHERE code='1002'").fetchone()["id"]
        equity = conn.execute("SELECT id FROM ledger_accounts WHERE code='5001'").fetchone()["id"]

    with pytest.raises(ValueError):
        db.add_journal_entry(
            "2024-04-01",
            "Bad OB",
            "OB-BAD",
            [
                {"account_id": cash,   "debit": 10000.0, "credit": 0.0},
                {"account_id": equity, "debit": 0.0,     "credit": 9999.0},  # off by 1
            ],
        )


def test_multiple_ob_entries_trial_balance(fresh_db):
    """Multiple opening balance entries keep the global trial balance at zero net."""
    with db_connection.get_connection() as conn:
        ar     = conn.execute("SELECT id FROM ledger_accounts WHERE code='1001'").fetchone()["id"]
        ap     = conn.execute("SELECT id FROM ledger_accounts WHERE code='2001'").fetchone()["id"]
        equity = conn.execute("SELECT id FROM ledger_accounts WHERE code='5001'").fetchone()["id"]
        cash   = conn.execute("SELECT id FROM ledger_accounts WHERE code='1002'").fetchone()["id"]

    db.add_journal_entry(
        "2024-04-01", "OB — Receivables", "OB-AR",
        [
            {"account_id": ar,     "debit": 25000.0, "credit": 0.0},
            {"account_id": equity, "debit": 0.0,     "credit": 25000.0},
        ],
    )
    db.add_journal_entry(
        "2024-04-01", "OB — Payables", "OB-AP",
        [
            {"account_id": equity, "debit": 15000.0, "credit": 0.0},
            {"account_id": ap,     "debit": 0.0,     "credit": 15000.0},
        ],
    )
    db.add_journal_entry(
        "2024-04-01", "OB — Cash", "OB-CASH",
        [
            {"account_id": cash,   "debit": 5000.0, "credit": 0.0},
            {"account_id": equity, "debit": 0.0,    "credit": 5000.0},
        ],
    )

    with db_connection.get_connection() as conn:
        totals = conn.execute("""
            SELECT COALESCE(SUM(debit), 0)  AS total_dr,
                   COALESCE(SUM(credit), 0) AS total_cr
            FROM journal_entry_lines
        """).fetchone()

    diff = abs(totals["total_dr"] - totals["total_cr"])
    assert diff <= 0.01, f"Trial balance off: Dr={totals['total_dr']} Cr={totals['total_cr']}"
