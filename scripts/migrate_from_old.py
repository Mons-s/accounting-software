"""
Migrate data from accounting.db (old CustomTkinter app) to bivault_api.db (new API app).

Migrates: clients, products, vendors, invoices, invoice_items.
Idempotent — safe to run multiple times; skips already-migrated rows.
"""

import sqlite3
import uuid
import os
import sys
from datetime import datetime, timezone

OLD_DB = r"C:\Projects\Bivault\accounting.db"
NEW_DB = r"C:\Projects\Bivault\bivault_api.db"

INDIAN_STATE_CODES = {
    "andhra pradesh": "37", "arunachal pradesh": "12", "assam": "18",
    "bihar": "10", "chhattisgarh": "22", "goa": "30", "gujarat": "24",
    "haryana": "06", "himachal pradesh": "02", "jharkhand": "20",
    "karnataka": "29", "kerala": "32", "madhya pradesh": "23",
    "maharashtra": "27", "manipur": "14", "meghalaya": "17",
    "mizoram": "15", "nagaland": "13", "odisha": "21",
    "punjab": "03", "rajasthan": "08", "sikkim": "11",
    "tamil nadu": "33", "telangana": "36", "tripura": "16",
    "uttar pradesh": "09", "uttarakhand": "05", "west bengal": "19",
    "andaman and nicobar": "35", "chandigarh": "04", "dadra and nagar haveli": "26",
    "daman and diu": "25", "delhi": "07", "jammu and kashmir": "01",
    "ladakh": "38", "lakshadweep": "31", "puducherry": "34",
}


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f+00:00")


def state_code(state_name: str | None) -> str | None:
    if not state_name:
        return None
    return INDIAN_STATE_CODES.get(state_name.strip().lower())


def gen_id():
    return str(uuid.uuid4())


def get_new_db_context(new):
    """Return (org_id, branch_id, financial_year_id, admin_user_id) from the new DB."""
    org = new.execute("SELECT id FROM organisations LIMIT 1").fetchone()
    if not org:
        print("ERROR: No organisation found in bivault_api.db. Run seed_demo.py first.")
        sys.exit(1)
    org_id = org[0]

    branch = new.execute(
        "SELECT id FROM branches WHERE org_id=? LIMIT 1", (org_id,)
    ).fetchone()
    if not branch:
        print("ERROR: No branch found. Run seed_demo.py first.")
        sys.exit(1)
    branch_id = branch[0]

    # Get or find financial year — look for one covering today
    today = datetime.now().strftime("%Y-%m-%d")
    fy = new.execute(
        "SELECT id FROM financial_years WHERE org_id=? AND start_date<=? AND end_date>=? LIMIT 1",
        (org_id, today, today),
    ).fetchone()
    if not fy:
        # Create current Indian FY
        year = datetime.now().year
        month = datetime.now().month
        fy_start_year = year if month >= 4 else year - 1
        start_date = f"{fy_start_year}-04-01"
        end_date = f"{fy_start_year + 1}-03-31"
        year_label = f"{fy_start_year}-{str(fy_start_year + 1)[-2:]}"
        # Get legal_entity_id
        le = new.execute(
            "SELECT id FROM legal_entities WHERE org_id=? LIMIT 1", (org_id,)
        ).fetchone()
        if not le:
            print("ERROR: No legal entity found. Run seed_demo.py first.")
            sys.exit(1)
        le_id = le[0]
        fy_id = gen_id()
        new.execute(
            "INSERT INTO financial_years(id,org_id,legal_entity_id,year_label,start_date,end_date,is_locked,created_at) "
            "VALUES(?,?,?,?,?,?,0,?)",
            (fy_id, org_id, le_id, year_label, start_date, end_date, now_iso()),
        )
        financial_year_id = fy_id
        print(f"  Created financial year {year_label} ({start_date} to {end_date})")
    else:
        financial_year_id = fy[0]

    user = new.execute(
        "SELECT id FROM users WHERE org_id=? LIMIT 1", (org_id,)
    ).fetchone()
    if not user:
        print("ERROR: No users found. Run seed_demo.py first.")
        sys.exit(1)
    admin_user_id = user[0]

    return org_id, branch_id, financial_year_id, admin_user_id


def migrate_clients(old, new, org_id) -> dict:
    """Returns mapping of old_client_id -> new_client_id."""
    rows = old.execute("SELECT id,name,email,phone,address,gstin,state,created_at,credit_limit FROM clients").fetchall()
    mapping = {}
    inserted = skipped = 0
    for row in rows:
        old_id, name, email, phone, address, gstin, state, created_at, credit_limit = row
        ts = created_at or now_iso()
        sc = state_code(state)
        existing = new.execute(
            "SELECT id FROM clients WHERE org_id=? AND name=? LIMIT 1", (org_id, name)
        ).fetchone()
        if existing:
            mapping[old_id] = existing[0]
            skipped += 1
        else:
            new_id = gen_id()
            new.execute(
                "INSERT INTO clients(id,org_id,name,email,phone,address,gstin,state_code,credit_limit,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (new_id, org_id, name, email, phone, address, gstin, sc, credit_limit, ts, ts),
            )
            mapping[old_id] = new_id
            inserted += 1
    print(f"  Clients: {inserted} inserted, {skipped} skipped (already exist)")
    return mapping


def migrate_products(old, new, org_id) -> dict:
    """Returns mapping of old_product_id -> new_product_id."""
    rows = old.execute(
        "SELECT id,name,sku,unit_price,hsn_code,gst_rate,unit,cost_price,created_at FROM products"
    ).fetchall()
    mapping = {}
    inserted = skipped = 0
    for row in rows:
        old_id, name, sku, unit_price, hsn_code, gst_rate, unit, cost_price, created_at = row
        new_id = gen_id()
        ts = created_at or now_iso()
        unit = unit or "pcs"
        gst_rate = gst_rate or 18
        try:
            new.execute(
                "INSERT INTO products(id,org_id,name,sku,hsn_code,unit,sale_price,purchase_price,gst_rate,is_active,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,1,?,?)",
                (new_id, org_id, name, sku, hsn_code, unit, unit_price or 0, cost_price, gst_rate, ts, ts),
            )
            mapping[old_id] = new_id
            inserted += 1
        except sqlite3.IntegrityError:
            existing = new.execute(
                "SELECT id FROM products WHERE org_id=? AND name=? LIMIT 1", (org_id, name)
            ).fetchone()
            mapping[old_id] = existing[0] if existing else new_id
            skipped += 1
    print(f"  Products: {inserted} inserted, {skipped} skipped (already exist)")
    return mapping


def migrate_vendors(old, new, org_id) -> dict:
    """Returns mapping of old_vendor_id -> new_vendor_id."""
    rows = old.execute(
        "SELECT id,name,gstin,phone,email,address,state,created_at FROM vendors"
    ).fetchall()
    mapping = {}
    inserted = skipped = 0
    for row in rows:
        old_id, name, gstin, phone, email, address, state, created_at = row
        ts = created_at or now_iso()
        sc = state_code(state)
        existing = new.execute(
            "SELECT id FROM vendors WHERE org_id=? AND name=? LIMIT 1", (org_id, name)
        ).fetchone()
        if existing:
            mapping[old_id] = existing[0]
            skipped += 1
        else:
            new_id = gen_id()
            new.execute(
                "INSERT INTO vendors(id,org_id,name,gstin,phone,email,address,state_code,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (new_id, org_id, name, gstin, phone, email, address, sc, ts, ts),
            )
            mapping[old_id] = new_id
            inserted += 1
    print(f"  Vendors: {inserted} inserted, {skipped} skipped (already exist)")
    return mapping


STATUS_MAP = {
    "draft": "draft",
    "confirmed": "confirmed",
    "paid": "paid",
    "cancelled": "cancelled",
    "pending": "confirmed",
    "overdue": "confirmed",
}


def migrate_invoices(
    old, new, org_id, branch_id, financial_year_id, admin_user_id,
    client_map: dict, product_map: dict
):
    rows = old.execute(
        "SELECT id,invoice_number,client_id,invoice_date,due_date,supply_type,"
        "subtotal,discount_amt,cgst_total,sgst_total,igst_total,grand_total,"
        "status,notes,created_at FROM invoices"
    ).fetchall()

    items_rows = old.execute(
        "SELECT id,invoice_id,description,hsn_code,quantity,unit,unit_price,"
        "gst_rate,taxable_value,cgst_rate,cgst_amt,sgst_rate,sgst_amt,"
        "igst_rate,igst_amt,total_amt,product_id FROM invoice_items"
    ).fetchall()
    items_by_invoice = {}
    for item in items_rows:
        items_by_invoice.setdefault(item[1], []).append(item)

    inv_inserted = inv_skipped = item_inserted = 0
    for row in rows:
        (old_inv_id, invoice_number, old_client_id, invoice_date, due_date,
         supply_type, subtotal, discount_amt, cgst_total, sgst_total, igst_total,
         grand_total, status, notes, created_at) = row

        # Check already migrated
        existing = new.execute(
            "SELECT id FROM invoices WHERE org_id=? AND invoice_number=? AND invoice_number IS NOT NULL LIMIT 1",
            (org_id, invoice_number),
        ).fetchone()
        if existing:
            inv_skipped += 1
            continue

        new_inv_id = gen_id()
        new_client_id = client_map.get(old_client_id) if old_client_id else None
        supply_type = supply_type or "b2b"
        status = STATUS_MAP.get((status or "draft").lower(), "draft")
        subtotal = subtotal or 0
        discount_amt = discount_amt or 0
        cgst_total = cgst_total or 0
        sgst_total = sgst_total or 0
        igst_total = igst_total or 0
        grand_total = grand_total or 0
        taxable_value = subtotal - discount_amt
        ts = created_at or now_iso()
        invoice_date = invoice_date or datetime.now().strftime("%Y-%m-%d")

        new.execute(
            "INSERT INTO invoices("
            "id,org_id,branch_id,financial_year_id,client_id,invoice_number,"
            "invoice_date,due_date,status,invoice_type,supply_type,subtotal,discount_amount,"
            "taxable_value,cgst_amount,sgst_amount,igst_amount,cess_amount,"
            "round_off,total_amount,paid_amount,notes,created_by,created_at,updated_at"
            ") VALUES(?,?,?,?,?,?,?,?,?,'tax_invoice',?,?,?,?,?,?,?,0,0,?,0,?,?,?,?)",
            (
                new_inv_id, org_id, branch_id, financial_year_id,
                new_client_id, invoice_number if invoice_number else None,
                invoice_date, due_date, status, supply_type,
                subtotal, discount_amt, taxable_value,
                cgst_total, sgst_total, igst_total,
                grand_total, notes, admin_user_id, ts, ts,
            ),
        )
        inv_inserted += 1

        for item in items_by_invoice.get(old_inv_id, []):
            (_, _, desc, hsn_code, qty, unit, unit_price, gst_rate,
             taxable_val, cgst_rate, cgst_amt, sgst_rate, sgst_amt,
             igst_rate, igst_amt, total_amt, old_pid) = item

            new_pid = product_map.get(old_pid) if old_pid else None
            new.execute(
                "INSERT INTO invoice_items("
                "id,org_id,invoice_id,product_id,description,hsn_code,"
                "quantity,unit,unit_price,discount_pct,taxable_value,gst_rate,"
                "cgst_rate,sgst_rate,igst_rate,cgst_amount,sgst_amount,igst_amount,"
                "total_amount,sort_order,created_at"
                ") VALUES(?,?,?,?,?,?,?,?,?,0,?,?,?,?,?,?,?,?,?,0,?)",
                (
                    gen_id(), org_id, new_inv_id, new_pid,
                    desc or "", hsn_code, qty or 1, unit or "pcs",
                    unit_price or 0, taxable_val or 0,
                    gst_rate or 0, cgst_rate or 0, sgst_rate or 0, igst_rate or 0,
                    cgst_amt or 0, sgst_amt or 0, igst_amt or 0,
                    total_amt or 0, now_iso(),
                ),
            )
            item_inserted += 1

    print(f"  Invoices: {inv_inserted} inserted, {inv_skipped} skipped (already exist)")
    print(f"  Invoice items: {item_inserted} inserted")


def main():
    if not os.path.exists(OLD_DB):
        print(f"ERROR: Old DB not found: {OLD_DB}")
        sys.exit(1)
    if not os.path.exists(NEW_DB):
        print(f"ERROR: New DB not found: {NEW_DB}")
        print("Run seed_demo.py first to initialise the new database.")
        sys.exit(1)

    print("BIVAULT data migration: accounting.db → bivault_api.db")
    print("=" * 60)

    old = sqlite3.connect(OLD_DB)
    old.row_factory = sqlite3.Row

    new = sqlite3.connect(NEW_DB)
    new.execute("PRAGMA foreign_keys = OFF")  # relax FKs during bulk insert

    try:
        print("\n[1/5] Reading new DB context...")
        org_id, branch_id, financial_year_id, admin_user_id = get_new_db_context(new)
        print(f"  org_id={org_id[:8]}... branch_id={branch_id[:8]}... fy_id={financial_year_id[:8]}...")

        print("\n[2/5] Migrating clients...")
        client_map = migrate_clients(old, new, org_id)

        print("\n[3/5] Migrating products...")
        product_map = migrate_products(old, new, org_id)

        print("\n[4/5] Migrating vendors...")
        migrate_vendors(old, new, org_id)

        print("\n[5/5] Migrating invoices + items...")
        migrate_invoices(
            old, new, org_id, branch_id, financial_year_id, admin_user_id,
            client_map, product_map,
        )

        new.commit()
        print("\n" + "=" * 60)
        print("Migration complete.")

        # Summary
        print("\nNew DB row counts:")
        for tbl in ("clients", "products", "vendors", "invoices", "invoice_items"):
            n = new.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            print(f"  {tbl}: {n}")

    except Exception as e:
        new.rollback()
        print(f"\nERROR — rolled back: {e}")
        raise
    finally:
        new.execute("PRAGMA foreign_keys = ON")
        old.close()
        new.close()


if __name__ == "__main__":
    main()
