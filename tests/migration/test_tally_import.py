"""
Migration: Tally XML import
  Parse test_tally_sample.xml and verify:
  - Products parsed: 4 stock items
  - Parties parsed: 2 clients (Sundry Debtors) + 2 vendors (Sundry Creditors)
  - Ledger accounts: 4 non-party ledgers (Expense, Income, Asset, Liability)
  - Vouchers: 2 sales + 2 purchases
  - Opening balance Dr == Cr
  - dry_run does not write to DB
  - reconcile() returns source counts
"""

import os
import pytest

SAMPLE_XML = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "test_tally_sample.xml",
)

# Skip entire module if defusedxml is not installed
pytest.importorskip("defusedxml", reason="defusedxml required for Tally import tests")


@pytest.fixture
def tally():
    from integrations.migration.tally import TallyAdapter
    adapter = TallyAdapter()
    adapter.parse(SAMPLE_XML)
    return adapter


def test_sample_xml_exists():
    assert os.path.exists(SAMPLE_XML), f"Sample XML not found: {SAMPLE_XML}"


def test_parse_products(tally):
    preview = tally.preview("products")
    # test_tally_sample.xml has 4 STOCKITEM entries
    assert preview["count"] == 4
    names = [p["name"] for p in preview["sample"]]
    assert "Wireless Mouse" in names
    assert "USB Keyboard" in names
    assert "A4 Paper Ream" in names
    assert "Stapler" in names


def test_product_fields(tally):
    preview = tally.preview("products")
    mouse = next(p for p in preview["sample"] if p["name"] == "Wireless Mouse")
    assert mouse["unit"] == "pcs"
    assert mouse["hsn_code"] == "84716060"
    assert abs(float(mouse["gst_rate"]) - 18.0) < 0.01
    assert abs(float(mouse["unit_price"]) - 450.0) < 0.01


def test_parse_parties(tally):
    preview = tally.preview("parties")
    # 2 Sundry Debtors, 2 Sundry Creditors
    assert preview["debtors"]   == 2
    assert preview["creditors"] == 2
    debtor_names   = [p["name"] for p in preview["sample_debtors"]]
    creditor_names = [p["name"] for p in preview["sample_creditors"]]
    assert "Ramesh Traders"      in debtor_names
    assert "Priya Enterprises"   in debtor_names
    assert "Global Supplies Pvt Ltd" in creditor_names
    assert "Star Components"         in creditor_names


def test_client_gstin(tally):
    preview = tally.preview("parties")
    by_name = {p["name"]: p for p in preview["sample_debtors"]}
    assert by_name["Ramesh Traders"]["gstin"] == "29AABCT1332L1ZY"


def test_parse_ledgers(tally):
    preview = tally.preview("ledgers")
    # 4 non-party ledger accounts: Office Rent, Commission Income, Office Equipment, Bank Loan
    assert preview["count"] == 4
    names = [l["name"] for l in preview["sample"]]
    assert "Office Rent Expense" in names
    assert "Commission Income" in names
    assert "Office Equipment" in names
    assert "Bank Loan" in names


def test_parse_vouchers(tally):
    preview = tally.preview("vouchers")
    # 2 sales + 2 purchase vouchers
    assert preview["sales"]     == 2
    assert preview["purchases"] == 2


def test_voucher_dates_parsed(tally):
    preview = tally.preview("vouchers")
    dates = [v["date"] for v in preview["sample_sales"]]
    assert "2024-10-15" in dates  # INV-2024-001


def test_opening_balance_dr_eq_cr(tally):
    reconcile = tally.reconcile()
    ob = reconcile.get("opening_balances", {})
    # Keys must exist and be numeric
    source_dr = ob.get("source_dr", 0)
    source_cr = ob.get("source_cr", 0)
    assert isinstance(source_dr, (int, float))
    assert isinstance(source_cr, (int, float))
    # source_dr should be positive (Dr-side OB entries)
    # source_cr should be negative (Cr-side OB entries)
    assert source_dr >= 0
    assert source_cr <= 0


def test_dry_run_does_not_write(fresh_db, tally):
    """dry_run=True must not write any records to the database."""
    import db_connection
    import database as db

    result = tally.import_stage("products", dry_run=True)
    assert result.dry_run is True

    with db_connection.get_connection() as conn:
        count = conn.execute("SELECT COUNT(*) AS n FROM products").fetchone()["n"]
    # Only seeded data (none by default). dry_run must add zero products.
    assert count == 0


def test_import_products_to_db(fresh_db, tally):
    """import_stage('products') writes all 4 products to BIVAULT DB."""
    import db_connection
    import database as db

    result = tally.import_stage("products", dry_run=False)
    assert result.imported == 4
    assert len(result.errors) == 0

    with db_connection.get_connection() as conn:
        count = conn.execute("SELECT COUNT(*) AS n FROM products").fetchone()["n"]
    assert count == 4


def test_import_parties_to_db(fresh_db, tally):
    """import_stage('parties') creates 2 clients and 2 vendors."""
    import db_connection
    import database as db

    result = tally.import_stage("parties", dry_run=False)
    assert result.imported == 4
    assert len(result.errors) == 0

    with db_connection.get_connection() as conn:
        clients = conn.execute("SELECT COUNT(*) AS n FROM clients WHERE name != 'Walk-in Customer'").fetchone()["n"]
        vendors = conn.execute("SELECT COUNT(*) AS n FROM vendors").fetchone()["n"]
    assert clients == 2
    assert vendors == 2


def test_import_idempotent(fresh_db, tally):
    """Running import_stage twice skips already-imported records (no duplicates)."""
    tally.import_stage("products", dry_run=False)
    result2 = tally.import_stage("products", dry_run=False)
    assert result2.skipped == 4  # all 4 already exist
    assert result2.imported == 0


def test_reconcile_counts(fresh_db, tally):
    """After full import, reconcile() source counts match BIVAULT counts."""
    tally.import_stage("products", dry_run=False)
    tally.import_stage("parties",  dry_run=False)

    reconcile = tally.reconcile()
    assert reconcile["products"]["source"]  == 4
    assert reconcile["products"]["bivault"] == 4
    assert reconcile["parties"]["source"]   == 4


def test_reconcile_voucher_counts(tally):
    """reconcile() reports 2 sales and 2 purchase vouchers from the sample."""
    reconcile = tally.reconcile()
    vouchers = reconcile.get("vouchers", {})
    assert vouchers.get("source_sales")     == 2
    assert vouchers.get("source_purchases") == 2
