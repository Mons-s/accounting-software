# BIVAULT — DB Schema v2 Design

**Version:** 2.0  
**Date:** December 2026  
**Status:** Draft  
**Depends on:** `docs/ADR-001-tech-stack.md` (FastAPI + SQLAlchemy 2 + SQLite local + Supabase Postgres cloud)

---

## 1. Design Principles

| Principle | Rule |
|---|---|
| Multi-tenant from row 1 | `org_id` on every table — no data can exist outside an organisation |
| Offline-safe PKs | UUID (TEXT) for all primary keys — devices generate IDs without coordination |
| Soft deletes everywhere | `deleted_at TIMESTAMP` instead of hard `DELETE` — sync cannot propagate a row that is gone |
| Append-only journal entries | `journal_entries` and `journal_entry_lines` have **no** `updated_at` and **no** `deleted_at` — errors are corrected with a reversing entry |
| Sync columns on all mutable rows | `created_at`, `updated_at` on every row except JE lines (append-only) |
| Legal entity = accounting unit | `ledger_accounts`, `journal_entries` are scoped to `legal_entity_id`, not just `org_id` |
| Branch = GST invoicing unit | Each invoice belongs to a `gst_registration_id` — determines CGST/SGST vs IGST |
| Warehouse = stock unit | Stock quantities live at `warehouse_id` level |
| Financial year on JEs and invoices | `financial_year_id` on every transactional record — enables period locking |

---

## 2. The Seven Layers

```
Organisation
 └── Legal Entity          (the company / proprietorship)
      └── GST Registration  (GSTIN — per state)
           └── Branch        (physical shop / office)
                └── Warehouse (stock location within a branch)
                     └── User   (person with a role at this branch)
                          └── Terminal (POS device)
```

**Single-shop owner (most common):** 1 org → 1 legal entity → 1 GST reg → 1 branch → 1 warehouse → 1 user → 1 terminal. The hierarchy does not add complexity for them; it simply has depth of 1 at every level.

**Multi-branch chain:** 1 org → 1 legal entity → 2 GST regs (different states) → 3 branches → 3+ warehouses → N users with branch-specific roles.

---

## 3. Schema DDL (SQLite-compatible)

> **SQLite vs Postgres notes:**  
> - SQLite has no native UUID type; store as TEXT (36 chars). Postgres: `UUID DEFAULT gen_random_uuid()`.  
> - SQLite has no native BOOLEAN; use `INTEGER NOT NULL DEFAULT 0` (0 = false, 1 = true).  
> - SQLite enforces `NOT NULL` and `UNIQUE` but foreign keys are **off by default** — always `PRAGMA foreign_keys = ON` at connection open.  
> - Timestamps: store as `TEXT` in ISO-8601 format (`2026-12-06T14:30:00+05:30`) in SQLite. Postgres: `TIMESTAMPTZ`.

---

### 3.1 Tenancy Hierarchy

```sql
-- ─── organisations ───────────────────────────────────────────────────────────
CREATE TABLE organisations (
    id          TEXT PRIMARY KEY,         -- UUID
    name        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

-- ─── legal_entities ──────────────────────────────────────────────────────────
CREATE TABLE legal_entities (
    id           TEXT PRIMARY KEY,
    org_id       TEXT NOT NULL REFERENCES organisations(id),
    name         TEXT NOT NULL,            -- "Rajan Trading Co"
    entity_type  TEXT NOT NULL,            -- proprietorship | partnership | pvt_ltd | llp | trust
    pan          TEXT,                     -- 10-char PAN
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    deleted_at   TEXT
);

-- ─── gst_registrations ───────────────────────────────────────────────────────
CREATE TABLE gst_registrations (
    id                TEXT PRIMARY KEY,
    org_id            TEXT NOT NULL,
    legal_entity_id   TEXT NOT NULL REFERENCES legal_entities(id),
    gstin             TEXT NOT NULL,        -- 15-char GSTIN
    trade_name        TEXT,
    state_code        TEXT NOT NULL,        -- 2-digit state code, e.g. "29" = Karnataka
    registration_type TEXT NOT NULL DEFAULT 'regular', -- regular | composition | unregistered
    is_active         INTEGER NOT NULL DEFAULT 1,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL,
    UNIQUE (org_id, gstin)
);

-- ─── branches ────────────────────────────────────────────────────────────────
CREATE TABLE branches (
    id                   TEXT PRIMARY KEY,
    org_id               TEXT NOT NULL,
    legal_entity_id      TEXT NOT NULL REFERENCES legal_entities(id),
    gst_registration_id  TEXT REFERENCES gst_registrations(id), -- NULL = unregistered branch
    name                 TEXT NOT NULL,     -- "Bangalore - Main Store"
    code                 TEXT NOT NULL,     -- short code for invoice numbers, e.g. "BLR"
    address              TEXT,
    is_head_office       INTEGER NOT NULL DEFAULT 0,
    created_at           TEXT NOT NULL,
    updated_at           TEXT NOT NULL,
    deleted_at           TEXT,
    UNIQUE (org_id, code)
);

-- ─── warehouses ──────────────────────────────────────────────────────────────
CREATE TABLE warehouses (
    id          TEXT PRIMARY KEY,
    org_id      TEXT NOT NULL,
    branch_id   TEXT NOT NULL REFERENCES branches(id),
    name        TEXT NOT NULL,
    is_default  INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    deleted_at  TEXT
);

-- ─── users ───────────────────────────────────────────────────────────────────
CREATE TABLE users (
    id            TEXT PRIMARY KEY,
    org_id        TEXT NOT NULL,
    name          TEXT NOT NULL,
    email         TEXT,
    phone         TEXT,
    password_hash TEXT,
    supabase_uid  TEXT,                    -- Supabase Auth user ID (NULL if no cloud account)
    is_active     INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL,
    UNIQUE (org_id, email)
);

-- ─── user_branch_roles ───────────────────────────────────────────────────────
-- A user can have different roles at different branches.
-- Role: owner | accountant | branch_manager | cashier | stock_manager | viewer
CREATE TABLE user_branch_roles (
    id         TEXT PRIMARY KEY,
    org_id     TEXT NOT NULL,
    user_id    TEXT NOT NULL REFERENCES users(id),
    branch_id  TEXT NOT NULL REFERENCES branches(id),
    role       TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (user_id, branch_id)
);

-- ─── terminals ───────────────────────────────────────────────────────────────
CREATE TABLE terminals (
    id             TEXT PRIMARY KEY,
    org_id         TEXT NOT NULL,
    branch_id      TEXT NOT NULL REFERENCES branches(id),
    name           TEXT NOT NULL,          -- "Counter 1"
    printer_config TEXT,                   -- JSON: {type, port, paper_width}
    scanner_config TEXT,                   -- JSON: {type, prefix, suffix}
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    deleted_at     TEXT
);
```

---

### 3.2 Reference / Master Data

```sql
-- ─── financial_years ─────────────────────────────────────────────────────────
CREATE TABLE financial_years (
    id               TEXT PRIMARY KEY,
    org_id           TEXT NOT NULL,
    legal_entity_id  TEXT NOT NULL REFERENCES legal_entities(id),
    year_label       TEXT NOT NULL,        -- "2026-27"
    start_date       TEXT NOT NULL,        -- "2026-04-01"
    end_date         TEXT NOT NULL,        -- "2027-03-31"
    is_locked        INTEGER NOT NULL DEFAULT 0,
    created_at       TEXT NOT NULL,
    UNIQUE (org_id, legal_entity_id, year_label)
);

-- ─── products ────────────────────────────────────────────────────────────────
CREATE TABLE products (
    id              TEXT PRIMARY KEY,
    org_id          TEXT NOT NULL,
    name            TEXT NOT NULL,
    sku             TEXT,
    barcode         TEXT,
    hsn_code        TEXT,                  -- for GST
    unit            TEXT NOT NULL DEFAULT 'pcs',
    purchase_price  REAL,                  -- admin-only column (never expose to cashier)
    sale_price      REAL NOT NULL DEFAULT 0,
    gst_rate        REAL NOT NULL DEFAULT 18,
    is_active       INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    deleted_at      TEXT,
    UNIQUE (org_id, sku)
);

-- ─── clients ─────────────────────────────────────────────────────────────────
CREATE TABLE clients (
    id          TEXT PRIMARY KEY,
    org_id      TEXT NOT NULL,
    name        TEXT NOT NULL,
    gstin       TEXT,
    pan         TEXT,
    phone       TEXT,
    email       TEXT,
    address     TEXT,
    state_code  TEXT,                      -- for IGST determination
    credit_limit REAL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    deleted_at  TEXT
);

-- ─── vendors ─────────────────────────────────────────────────────────────────
CREATE TABLE vendors (
    id          TEXT PRIMARY KEY,
    org_id      TEXT NOT NULL,
    name        TEXT NOT NULL,
    gstin       TEXT,
    pan         TEXT,
    phone       TEXT,
    email       TEXT,
    address     TEXT,
    state_code  TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    deleted_at  TEXT
);

-- ─── ledger_accounts ─────────────────────────────────────────────────────────
-- Each legal entity has its own chart of accounts.
CREATE TABLE ledger_accounts (
    id               TEXT PRIMARY KEY,
    org_id           TEXT NOT NULL,
    legal_entity_id  TEXT NOT NULL REFERENCES legal_entities(id),
    name             TEXT NOT NULL,
    account_type     TEXT NOT NULL,        -- asset | liability | equity | income | expense
    group_name       TEXT,                 -- e.g. "Current Assets", "Direct Income"
    parent_id        TEXT REFERENCES ledger_accounts(id),
    opening_balance  REAL NOT NULL DEFAULT 0,
    is_system        INTEGER NOT NULL DEFAULT 0,  -- system accounts cannot be deleted
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL,
    deleted_at       TEXT,
    UNIQUE (org_id, legal_entity_id, name)
);
```

---

### 3.3 Invoice Counters

GST-compliant invoice numbers must be sequential per GSTIN per financial year. A counter table prevents gaps and ensures uniqueness across devices (the counter is always incremented on the server or during sync).

```sql
CREATE TABLE invoice_counters (
    id                   TEXT PRIMARY KEY,
    org_id               TEXT NOT NULL,
    gst_registration_id  TEXT NOT NULL REFERENCES gst_registrations(id),
    financial_year_id    TEXT NOT NULL REFERENCES financial_years(id),
    series               TEXT NOT NULL DEFAULT 'INV',  -- e.g. INV, SINV, PINV
    last_number          INTEGER NOT NULL DEFAULT 0,
    updated_at           TEXT NOT NULL,
    UNIQUE (org_id, gst_registration_id, financial_year_id, series)
);

-- Invoice number format: {series}/{branch_code}/{FY_short}/{seq:04d}
-- Example: INV/BLR/2627/0001
-- Computed at invoice creation time, not stored separately.
```

---

### 3.4 Sales

```sql
-- ─── invoices ────────────────────────────────────────────────────────────────
CREATE TABLE invoices (
    id                   TEXT PRIMARY KEY,
    org_id               TEXT NOT NULL,
    branch_id            TEXT NOT NULL REFERENCES branches(id),
    gst_registration_id  TEXT REFERENCES gst_registrations(id),
    financial_year_id    TEXT NOT NULL REFERENCES financial_years(id),
    client_id            TEXT REFERENCES clients(id),
    invoice_number       TEXT,             -- NULL until confirmed (not draft)
    invoice_date         TEXT NOT NULL,
    due_date             TEXT,
    status               TEXT NOT NULL DEFAULT 'draft',  -- draft | sent | paid | partial | cancelled
    invoice_type         TEXT NOT NULL DEFAULT 'tax_invoice',  -- tax_invoice | proforma | challan
    supply_type          TEXT NOT NULL DEFAULT 'b2b',  -- b2b | b2c | export
    place_of_supply      TEXT,             -- buyer's state code for GST determination
    -- Amounts (all in INR, 2 decimal places)
    subtotal             REAL NOT NULL DEFAULT 0,
    discount_amount      REAL NOT NULL DEFAULT 0,
    taxable_value        REAL NOT NULL DEFAULT 0,
    cgst_amount          REAL NOT NULL DEFAULT 0,
    sgst_amount          REAL NOT NULL DEFAULT 0,
    igst_amount          REAL NOT NULL DEFAULT 0,
    cess_amount          REAL NOT NULL DEFAULT 0,
    round_off            REAL NOT NULL DEFAULT 0,
    total_amount         REAL NOT NULL DEFAULT 0,
    paid_amount          REAL NOT NULL DEFAULT 0,
    notes                TEXT,
    -- Tracking
    created_by           TEXT NOT NULL REFERENCES users(id),
    terminal_id          TEXT REFERENCES terminals(id),
    created_at           TEXT NOT NULL,
    updated_at           TEXT NOT NULL,
    deleted_at           TEXT,
    UNIQUE (org_id, gst_registration_id, financial_year_id, invoice_number)
);

-- ─── invoice_items ────────────────────────────────────────────────────────────
CREATE TABLE invoice_items (
    id              TEXT PRIMARY KEY,
    org_id          TEXT NOT NULL,
    invoice_id      TEXT NOT NULL REFERENCES invoices(id),
    product_id      TEXT REFERENCES products(id),
    description     TEXT NOT NULL,
    hsn_code        TEXT,
    quantity        REAL NOT NULL,
    unit            TEXT NOT NULL DEFAULT 'pcs',
    unit_price      REAL NOT NULL,
    discount_pct    REAL NOT NULL DEFAULT 0,
    taxable_value   REAL NOT NULL,
    gst_rate        REAL NOT NULL,
    cgst_rate       REAL NOT NULL DEFAULT 0,
    sgst_rate       REAL NOT NULL DEFAULT 0,
    igst_rate       REAL NOT NULL DEFAULT 0,
    cgst_amount     REAL NOT NULL DEFAULT 0,
    sgst_amount     REAL NOT NULL DEFAULT 0,
    igst_amount     REAL NOT NULL DEFAULT 0,
    total_amount    REAL NOT NULL,
    sort_order      INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL
);

-- ─── credit_notes ────────────────────────────────────────────────────────────
CREATE TABLE credit_notes (
    id                   TEXT PRIMARY KEY,
    org_id               TEXT NOT NULL,
    branch_id            TEXT NOT NULL,
    gst_registration_id  TEXT REFERENCES gst_registrations(id),
    financial_year_id    TEXT NOT NULL,
    client_id            TEXT REFERENCES clients(id),
    original_invoice_id  TEXT REFERENCES invoices(id),
    note_number          TEXT,
    note_date            TEXT NOT NULL,
    reason               TEXT,
    total_amount         REAL NOT NULL DEFAULT 0,
    cgst_amount          REAL NOT NULL DEFAULT 0,
    sgst_amount          REAL NOT NULL DEFAULT 0,
    igst_amount          REAL NOT NULL DEFAULT 0,
    created_by           TEXT NOT NULL,
    created_at           TEXT NOT NULL,
    updated_at           TEXT NOT NULL,
    deleted_at           TEXT
);

-- ─── recurring_invoices ───────────────────────────────────────────────────────
CREATE TABLE recurring_invoices (
    id               TEXT PRIMARY KEY,
    org_id           TEXT NOT NULL,
    branch_id        TEXT NOT NULL,
    client_id        TEXT REFERENCES clients(id),
    description      TEXT NOT NULL,
    frequency        TEXT NOT NULL,        -- monthly | weekly | quarterly | custom
    next_due         TEXT NOT NULL,        -- ISO date
    total_amount     REAL NOT NULL DEFAULT 0,
    is_active        INTEGER NOT NULL DEFAULT 1,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);
```

---

### 3.5 Purchases

```sql
-- ─── purchases ───────────────────────────────────────────────────────────────
CREATE TABLE purchases (
    id                   TEXT PRIMARY KEY,
    org_id               TEXT NOT NULL,
    branch_id            TEXT NOT NULL REFERENCES branches(id),
    gst_registration_id  TEXT REFERENCES gst_registrations(id),
    financial_year_id    TEXT NOT NULL,
    vendor_id            TEXT REFERENCES vendors(id),
    bill_number          TEXT,
    bill_date            TEXT NOT NULL,
    due_date             TEXT,
    status               TEXT NOT NULL DEFAULT 'draft',
    subtotal             REAL NOT NULL DEFAULT 0,
    taxable_value        REAL NOT NULL DEFAULT 0,
    cgst_amount          REAL NOT NULL DEFAULT 0,
    sgst_amount          REAL NOT NULL DEFAULT 0,
    igst_amount          REAL NOT NULL DEFAULT 0,
    total_amount         REAL NOT NULL DEFAULT 0,
    paid_amount          REAL NOT NULL DEFAULT 0,
    created_by           TEXT NOT NULL,
    created_at           TEXT NOT NULL,
    updated_at           TEXT NOT NULL,
    deleted_at           TEXT
);

CREATE TABLE purchase_items (
    id              TEXT PRIMARY KEY,
    org_id          TEXT NOT NULL,
    purchase_id     TEXT NOT NULL REFERENCES purchases(id),
    product_id      TEXT REFERENCES products(id),
    description     TEXT NOT NULL,
    hsn_code        TEXT,
    quantity        REAL NOT NULL,
    unit            TEXT NOT NULL DEFAULT 'pcs',
    unit_price      REAL NOT NULL,
    taxable_value   REAL NOT NULL,
    gst_rate        REAL NOT NULL,
    cgst_amount     REAL NOT NULL DEFAULT 0,
    sgst_amount     REAL NOT NULL DEFAULT 0,
    igst_amount     REAL NOT NULL DEFAULT 0,
    total_amount    REAL NOT NULL,
    created_at      TEXT NOT NULL
);
```

---

### 3.6 Payments

```sql
-- ─── payment_receipts ────────────────────────────────────────────────────────
-- Replaces advance_payments + payments_received from v1.
CREATE TABLE payment_receipts (
    id              TEXT PRIMARY KEY,
    org_id          TEXT NOT NULL,
    branch_id       TEXT NOT NULL,
    client_id       TEXT REFERENCES clients(id),
    receipt_date    TEXT NOT NULL,
    amount          REAL NOT NULL,
    payment_mode    TEXT NOT NULL,         -- cash | upi | card | bank_transfer | cheque
    reference       TEXT,                  -- UTR, cheque number, etc.
    notes           TEXT,
    created_by      TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    deleted_at      TEXT
);

-- Links a receipt to one or more invoices (partial payment support).
CREATE TABLE payment_allocations (
    id               TEXT PRIMARY KEY,
    org_id           TEXT NOT NULL,
    receipt_id       TEXT NOT NULL REFERENCES payment_receipts(id),
    invoice_id       TEXT NOT NULL REFERENCES invoices(id),
    allocated_amount REAL NOT NULL,
    created_at       TEXT NOT NULL,
    UNIQUE (receipt_id, invoice_id)
);

-- Similar structure for vendor payments (payment_disbursements).
CREATE TABLE payment_disbursements (
    id              TEXT PRIMARY KEY,
    org_id          TEXT NOT NULL,
    branch_id       TEXT NOT NULL,
    vendor_id       TEXT REFERENCES vendors(id),
    payment_date    TEXT NOT NULL,
    amount          REAL NOT NULL,
    payment_mode    TEXT NOT NULL,
    reference       TEXT,
    created_by      TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    deleted_at      TEXT
);
```

---

### 3.7 Inventory

```sql
-- ─── stock ───────────────────────────────────────────────────────────────────
-- Current stock quantity per product per warehouse.
-- Never update directly — use stock_movements as the source of truth.
CREATE TABLE stock (
    id              TEXT PRIMARY KEY,
    org_id          TEXT NOT NULL,
    warehouse_id    TEXT NOT NULL REFERENCES warehouses(id),
    product_id      TEXT NOT NULL REFERENCES products(id),
    quantity        REAL NOT NULL DEFAULT 0,
    updated_at      TEXT NOT NULL,
    UNIQUE (warehouse_id, product_id)
);

-- ─── stock_movements ─────────────────────────────────────────────────────────
-- Append-only audit trail of every stock change.
CREATE TABLE stock_movements (
    id              TEXT PRIMARY KEY,
    org_id          TEXT NOT NULL,
    warehouse_id    TEXT NOT NULL REFERENCES warehouses(id),
    product_id      TEXT NOT NULL REFERENCES products(id),
    movement_type   TEXT NOT NULL,         -- sale | purchase | adjustment | transfer_in | transfer_out | return
    quantity_change REAL NOT NULL,         -- positive = in, negative = out
    ref_type        TEXT,                  -- invoice | purchase | transfer | adjustment
    ref_id          TEXT,
    created_by      TEXT NOT NULL,
    created_at      TEXT NOT NULL
    -- No updated_at — append-only
);

-- ─── stock_transfers ─────────────────────────────────────────────────────────
CREATE TABLE stock_transfers (
    id                   TEXT PRIMARY KEY,
    org_id               TEXT NOT NULL,
    from_warehouse_id    TEXT NOT NULL REFERENCES warehouses(id),
    to_warehouse_id      TEXT NOT NULL REFERENCES warehouses(id),
    product_id           TEXT NOT NULL REFERENCES products(id),
    quantity             REAL NOT NULL,
    transfer_date        TEXT NOT NULL,
    status               TEXT NOT NULL DEFAULT 'pending',  -- pending | completed | cancelled
    notes                TEXT,
    created_by           TEXT NOT NULL,
    created_at           TEXT NOT NULL,
    updated_at           TEXT NOT NULL
);
```

---

### 3.8 Accounting (append-only journal entries)

```sql
-- ─── journal_entries ─────────────────────────────────────────────────────────
-- APPEND-ONLY. Never UPDATE or DELETE.
-- Errors are corrected by: (1) reversing entry, (2) new corrected entry.
CREATE TABLE journal_entries (
    id               TEXT PRIMARY KEY,
    org_id           TEXT NOT NULL,
    legal_entity_id  TEXT NOT NULL REFERENCES legal_entities(id),
    branch_id        TEXT NOT NULL REFERENCES branches(id),
    financial_year_id TEXT NOT NULL REFERENCES financial_years(id),
    entry_date       TEXT NOT NULL,
    ref_type         TEXT,                 -- invoice | purchase | payment | manual | adjustment
    ref_id           TEXT,
    narration        TEXT,
    is_reconciled    INTEGER NOT NULL DEFAULT 0,
    created_by       TEXT NOT NULL REFERENCES users(id),
    created_at       TEXT NOT NULL
    -- NO updated_at. NO deleted_at. Append-only.
);

-- ─── journal_entry_lines ─────────────────────────────────────────────────────
-- APPEND-ONLY. Each JE must have balanced debit = credit.
CREATE TABLE journal_entry_lines (
    id              TEXT PRIMARY KEY,
    org_id          TEXT NOT NULL,
    journal_entry_id TEXT NOT NULL REFERENCES journal_entries(id),
    account_id      TEXT NOT NULL REFERENCES ledger_accounts(id),
    debit           REAL NOT NULL DEFAULT 0,   -- always >= 0
    credit          REAL NOT NULL DEFAULT 0,   -- always >= 0
    narration       TEXT,
    created_at      TEXT NOT NULL
    -- NO updated_at. NO deleted_at. Append-only.
);

-- ─── bank_statement_lines ────────────────────────────────────────────────────
CREATE TABLE bank_statement_lines (
    id              TEXT PRIMARY KEY,
    org_id          TEXT NOT NULL,
    branch_id       TEXT NOT NULL,
    ledger_account_id TEXT NOT NULL REFERENCES ledger_accounts(id),
    txn_date        TEXT NOT NULL,
    description     TEXT,
    debit           REAL NOT NULL DEFAULT 0,
    credit          REAL NOT NULL DEFAULT 0,
    is_matched      INTEGER NOT NULL DEFAULT 0,
    matched_je_id   TEXT REFERENCES journal_entries(id),
    created_at      TEXT NOT NULL
);
```

---

### 3.9 Offline Sync Infrastructure

```sql
-- ─── sync_devices ────────────────────────────────────────────────────────────
-- One row per device that has ever synced this org's data.
CREATE TABLE sync_devices (
    id           TEXT PRIMARY KEY,         -- UUID, generated once on first install
    org_id       TEXT NOT NULL,
    device_name  TEXT,                     -- "Moncy's Dell Laptop"
    platform     TEXT,                     -- windows | macos | web
    last_seen_at TEXT,
    created_at   TEXT NOT NULL
);

-- ─── sync_log ────────────────────────────────────────────────────────────────
-- Records every local write, used to push only new changes to Supabase.
CREATE TABLE sync_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id      TEXT NOT NULL,
    table_name  TEXT NOT NULL,
    row_id      TEXT NOT NULL,
    operation   TEXT NOT NULL,             -- insert | update | soft_delete
    device_id   TEXT NOT NULL,
    synced_at   TEXT,                      -- NULL = pending sync to cloud
    created_at  TEXT NOT NULL
);

CREATE INDEX idx_sync_log_pending ON sync_log (org_id, synced_at)
    WHERE synced_at IS NULL;
```

---

## 4. Conflict Resolution Rules

| Data type | Rule | Rationale |
|---|---|---|
| `journal_entries` / lines | No conflict possible — append-only | Devices only insert; no overwrites |
| `invoices` (master) | Last-write-wins by `updated_at` | Acceptable: same invoice edited on two devices simultaneously is rare |
| `products` / `clients` / `vendors` | Last-write-wins by `updated_at` | Same as above |
| `stock` quantities | Recalculate from `stock_movements` | Never set stock directly — always via movements |
| `payment_receipts` | Last-write-wins by `updated_at` | Payments are entered at a single terminal |
| Soft deletes | `deleted_at` wins over null | A deleted record stays deleted even if another device has an older non-deleted version |

---

## 5. GST Determination Logic

```
Given invoice:
  branch.gst_registration → state_code (seller's state)
  client.state_code (buyer's state)

If seller_state == buyer_state:
    supply_type = "intrastate"
    cgst_rate = gst_rate / 2
    sgst_rate = gst_rate / 2
    igst_rate = 0

If seller_state != buyer_state:
    supply_type = "interstate"
    igst_rate = gst_rate
    cgst_rate = 0
    sgst_rate = 0

If client has no state_code (B2C local sale):
    treat as intrastate (most common for walk-in retail)
```

---

## 6. Invoice Number Generation

Invoice numbers must be sequential per GSTIN per financial year (GST audit requirement).

```
Format: {series}/{branch_code}/{FY_short}/{seq:04d}
Example: INV/BLR/2627/0001

Steps at invoice confirmation (status: draft → sent):
1. Lock invoice_counters row: SELECT ... FOR UPDATE (Postgres) / BEGIN EXCLUSIVE (SQLite)
2. Increment last_number
3. Build invoice_number string
4. Set invoices.invoice_number = built string
5. Commit

Offline (desktop): lock is local to the device.
Sync: invoice_number is part of the row; counter sync uses last-write-wins on last_number.
Gap handling: if two devices both increment offline, a gap appears on sync. Gaps in invoice
numbers are acceptable under GST rules as long as they are explained in the audit log.
```

---

## 7. Migration from Schema v1

The current production schema (v1) has integer PKs, no `org_id`, no multi-tenancy. Migration steps:

```
Step 1 — Create a default organisation from firm_settings
  INSERT INTO organisations VALUES (gen_uuid(), firm_settings.company_name, now(), now())
  → save as DEFAULT_ORG_ID

Step 2 — Create default legal entity, GST registration, branch, warehouse, financial year
  Use firm_settings.gstin, firm_settings.state for GST reg
  Create one branch ("Main Branch", code = "MAIN")
  Create one warehouse ("Main Warehouse", is_default = 1)

Step 3 — Add org_id to all existing tables (nullable first)
  ALTER TABLE invoices ADD COLUMN org_id TEXT;
  ALTER TABLE invoices ADD COLUMN branch_id TEXT;
  ... (all transactional tables)

Step 4 — Backfill with DEFAULT_ORG_ID and default branch/warehouse
  UPDATE invoices SET org_id = DEFAULT_ORG_ID, branch_id = DEFAULT_BRANCH_ID;
  ... (all tables)

Step 5 — Add sync UUID column to all tables (for cross-device sync)
  ALTER TABLE invoices ADD COLUMN sync_uuid TEXT;
  UPDATE invoices SET sync_uuid = lower(hex(randomblob(16)));
  CREATE UNIQUE INDEX ... ON invoices(sync_uuid);

Step 6 — Make org_id NOT NULL (via table recreation in SQLite)

Step 7 — Create sync_devices entry for the existing device
  INSERT INTO sync_devices (device_id, org_id, platform, created_at) VALUES (...)
```

> **Keep integer PKs for now.** The SQLite tables keep `INTEGER PRIMARY KEY AUTOINCREMENT` during the transition. The `sync_uuid` column handles cross-device identity. New tables (created as part of v2) use UUID PKs from day one. Full UUID migration of existing tables happens in v3 when the React frontend is live.

---

## 8. Open Questions (to resolve before implementation)

| Question | Options | Recommendation |
|---|---|---|
| SQLAlchemy ORM vs raw SQL for JE queries | ORM: safer, testable; Raw: more explicit for complex aggregations | Use ORM for CRUD; raw SQL for reports and balance calculations |
| Sync conflict on invoice_counters (gap handling) | Accept gaps vs. reserve blocks vs. cloud-only increment | Accept gaps — GST allows gaps with explanation |
| `products` shared across branches or per-branch | Shared (simpler) vs. per-branch pricing | Shared master with optional branch-level price override in v2.1 |
| Postgres RLS policy structure | Per-org policies vs. per-branch | Per-org (simpler to manage), branch enforced at application layer |

---

*Next step: Set up the FastAPI project skeleton — `api/` directory, Alembic migrations for this schema, SQLAlchemy async models.*
