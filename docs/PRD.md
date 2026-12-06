# BIVAULT — Product Requirements Document

**Version:** 1.0  
**Date:** December 2026  
**Status:** Draft — pending technical review

---

## 1. Product Vision

BIVAULT is the business operating system for India's small and micro retailers — offline-first, AI-powered, and simple enough for a single shop owner yet structured enough for a multi-branch chain.

---

## 2. Problem Statement

India has over 60 million small retailers. Most use one of:

| Tool | Pain |
|---|---|
| **Tally** | Expensive (₹18,750+/yr), complex 1990s UI, desktop-only, no mobile, steep learning curve |
| **Vyapar** | Simple but shallow — no double-entry accounting, limited reporting, no AI |
| **Zoho Books** | Good GST but cloud-only (data lost offline), expensive for micro-shops |
| **Khatabook** | Credit ledger only — no invoicing, no inventory, no accounting |

No tool in this segment is offline-first, AI-powered, and complete (invoicing + inventory + accounting + GST) at a price small retailers can sustain.

---

## 3. Target Market

**Primary:** India  
**Secondary:** South/Southeast Asia, then global (GST-equivalent markets first)  
**Segment:** Small and micro retail — kirana stores, textile shops, electronics retailers, hardware merchants, medical distributors, mobile/accessories shops

**Addressable shop types:**
- Single-owner kirana / general store
- Small clothing / textile retailer
- Electronics / mobile accessories shop
- Hardware / building materials dealer
- Pharmacy / medical distributor (non-scheduled drugs)
- Stationery / books
- Auto parts / tyres

---

## 4. Personas

### 4.1 Rajan — Shop Owner (Primary Decision Maker)

- Age 35–55, runs a shop alone or with 1–2 family members
- Handles billing, stock, and accounts himself
- Currently uses Vyapar or a paper register
- **Needs:** Fast invoicing, GST compliance, stock alerts, cash flow visibility
- **Fears:** Losing data, complex software, expensive subscriptions, tax mistakes
- **Decides to buy.** Price-sensitive. Needs a free trial to trust the product.

### 4.2 Priya — Cashier / Billing Staff

- Age 20–30, does billing 8 hours a day at a retail counter
- Not responsible for accounts — just raises invoices and collects payment
- **Needs:** Fast keyboard-driven POS, barcode scan, thermal print, clean POS UI
- **Fears:** Slow software, crashes during peak hours, complicated screens
- **Does not see:** financial reports, ledgers, cost prices

### 4.3 Suresh — Accountant / Bookkeeper

- Age 30–50, may manage books for 3–10 small clients simultaneously
- Opens BIVAULT to close the month, file GST, generate P&L and balance sheet
- **Needs:** Journal entries, ledger view, GST reports, TDS, trial balance, audit trail
- **Fears:** Data entry errors, incorrect GST calculations, missing reconciliation
- **Values:** Accuracy over speed. Wants drill-down from report to source voucher.

### 4.4 Meera — Branch Manager / Retail Chain Owner

- Age 35–55, owns or manages 2–5 branches
- Needs consolidated view across branches — total sales, stock, receivables
- **Needs:** Branch-level vs. consolidated reports, inter-branch stock transfers, role assignments per branch
- **Fears:** One branch's mistake affecting the whole picture, staff accessing wrong branch data

---

## 5. Competitive Positioning

| | BIVAULT | Vyapar | Tally | Zoho Books | Khatabook |
|---|---|---|---|---|---|
| Offline-first | ✅ | ✅ | ✅ | ❌ | ✅ |
| Cloud sync | ✅ | ✅ | ❌ | ✅ | ✅ |
| Double-entry accounting | ✅ | ❌ | ✅ | ✅ | ❌ |
| GST compliance (GSTR-1/3B/9) | ✅ | Partial | ✅ | ✅ | ❌ |
| AI business assistant | ✅ | ❌ | ❌ | ❌ | ❌ |
| Inventory (variants/batches) | ✅ | Partial | ✅ | Partial | ❌ |
| Multi-branch | ✅ (Pro) | Partial | ✅ | ✅ | ❌ |
| Modern UX | ✅ | ✅ | ❌ | ✅ | ✅ |
| Price (monthly) | ₹299–1,499 | ₹125–290 | ₹1,500+ | ₹999+ | Free/₹499 |

**Win themes:**
- vs. Vyapar: Full double-entry accounting + AI + multi-branch
- vs. Tally: Modern UX + offline + mobile + AI + 10x cheaper
- vs. Zoho Books: Offline-first + simpler + cheaper
- vs. Khatabook: Full product vs. one feature

---

## 6. Core User Journeys (v1)

### J1 — Daily Sale (Cashier / Owner)
1. Open BIVAULT → POS / New Invoice
2. Scan barcode or search product → auto-fill price, GST
3. Add multiple items → apply discount if any
4. Select payment mode (cash / UPI / card)
5. Print thermal receipt or share PDF via WhatsApp
6. Stock automatically decremented

### J2 — Purchase Entry (Owner / Accountant)
1. Receive goods from vendor → open Purchase Entry
2. Enter vendor, bill number, items, quantity, price
3. System posts double-entry JE (Stock Dr / Accounts Payable Cr)
4. GST input tax credit captured automatically
5. Stock updated

### J3 — GST Filing (Accountant)
1. Month-end → open GST Reports
2. Review GSTR-1 (outward supplies) — flag mismatches
3. Review GSTR-3B (net tax liability) — ITC applied automatically
4. Export JSON / Excel → upload to GST portal
5. Mark period as filed

### J4 — Cash Flow & Business Health (Owner)
1. Open Dashboard → today's sales, cash position, overdue
2. AI Assistant: "What's my profit this month?" → instant answer
3. Cash flow forecast → 12-week projection with receivables
4. Low stock alert → tap to create purchase order

### J5 — Month-End Close (Accountant)
1. Reconcile advance payments against invoices
2. Run trial balance — check for imbalances
3. Generate P&L and Balance Sheet
4. Lock the period against further entries

### J6 — Multi-Branch Consolidated View (Manager / Owner)
1. Select "All Branches" → consolidated dashboard
2. Drill into one branch → branch-level P&L
3. Initiate inter-branch stock transfer
4. Compare branch performance side by side

---

## 7. Feature Specification

### 7.1 Invoicing & Sales
- Sales invoices with GST (CGST/SGST for intrastate, IGST for interstate)
- Proforma invoice, delivery challan, credit note, debit note
- Recurring invoice scheduling (weekly / monthly / custom)
- Invoice templates — customisable header, logo, columns
- Payment collection: cash, UPI, card, bank transfer, cheque
- Partial payment / advance payment
- Payment reminder generation (WhatsApp / SMS)
- Bulk invoice import from Excel

### 7.2 Inventory Management
- 3-tier units: purchase unit → stock unit → sales unit (e.g. carton → box → piece)
- Product variants (size, colour, weight)
- Batch / lot tracking with expiry dates
- Serial number tracking
- Reorder level alerts
- Stock adjustment (shortage / damage write-off)
- Godown / warehouse management
- Inter-branch stock transfer

### 7.3 Purchases & Vendor Management
- Purchase invoices with ITC capture
- Purchase orders with approval workflow
- Vendor ledger and payment tracking
- Debit notes for purchase returns
- GSTR-2B reconciliation (match purchase ITC vs. supplier filings)

### 7.4 GST Compliance
- GSTR-1 (outward supplies) — auto-generated from invoices
- GSTR-3B (monthly return) — net liability after ITC
- GSTR-9 / 9C (annual return) — requires Accountant role
- E-way bill generation (for consignments > ₹50,000)
- HSN / SAC code master with GST rate lookup
- TDS tracking (Section 194C/194J where applicable)
- GST rate change management (new rates applied from effective date)

### 7.5 Accounting
- Double-entry bookkeeping — every transaction posts balanced JEs
- Chart of accounts (India-standard, customisable)
- Ledger accounts with opening balances
- Journal voucher (manual entries)
- Trial balance, P&L, Balance Sheet
- Day book, cash book, bank book
- Bank statement import and reconciliation
- Audit log — every record change is tracked

### 7.6 AI Business Assistant
- Natural language queries against live business data
- Pre-built prompt library (sales today, overdue invoices, low stock, profit this month)
- Read-only access via SQLite authoriser (no data modification via AI)
- Role-aware: cashier cannot query cost or salary data
- Works offline with local model fallback (future)

### 7.7 Reports & Analytics
- Dashboard: today's sales, cash, receivables, payables, low stock count
- Sales reports: by product, by customer, by period, by salesperson
- Purchase reports: by vendor, by period, ITC summary
- Inventory reports: stock value, movement, slow-moving, expiry
- Financial reports: P&L, balance sheet, cash flow statement
- GST reports: GSTR-1, 3B, 9, HSN summary
- Custom report builder (Pro tier)

### 7.8 Multi-Branch & Roles
- Org → Legal Entity → GST Registration → Branch → Warehouse → User → Terminal
- Role permissions: Owner / Accountant / Branch Manager / Cashier / Stock Manager / Viewer
- Branch-level data isolation with consolidated head-office view
- Per-role column suppression (e.g. cost price hidden from cashier)
- Terminal-level settings (printer, barcode scanner, cash drawer)

### 7.9 Cloud Sync & Backup
- SQLite on device as primary (offline-first)
- Supabase Postgres as cloud store
- Append-only sync for journal entries (no duplicate accounting transactions)
- Conflict resolution: last-write-wins for master data, never overwrite JEs
- Incremental sync — only changed records since last sync
- Manual backup export (encrypted ZIP)
- Sync status visible in UI (last synced: X minutes ago)

### 7.10 Integrations & Hardware
- Thermal receipt printer (ESC/POS protocol)
- Barcode scanner (USB HID, Bluetooth)
- Weighing scale (serial/USB)
- Cash drawer
- WhatsApp Business API (payment reminders, invoice sharing)
- Payment gateways: Razorpay, PayU, PhonePe for Business
- GST portal: JSON export (direct API filing — future)
- Tally / BUSY / Vyapar import (migration tool)

---

## 8. Pricing Tiers

| | **Starter** | **Business** | **Pro** | **Enterprise** |
|---|---|---|---|---|
| Price (monthly, billed monthly) | ₹299 | ₹799 | ₹1,499 | Custom |
| Price (billed annually) | ₹249/mo | ₹649/mo | ₹1,199/mo | Custom |
| Users | 1 | 5 | Unlimited | Unlimited |
| Branches | 1 | 1 | 3 | Unlimited |
| Invoices / month | 500 | Unlimited | Unlimited | Unlimited |
| Invoicing + GST filing | ✅ | ✅ | ✅ | ✅ |
| Inventory management | Basic | Full | Full | Full |
| Cloud backup | ✅ | ✅ | ✅ | ✅ |
| Offline sync (multi-device) | ❌ | ✅ | ✅ | ✅ |
| AI business assistant | ❌ | Basic | Full | Full |
| Multi-branch consolidated view | ❌ | ❌ | ✅ | ✅ |
| Custom reports | ❌ | ❌ | ✅ | ✅ |
| API access | ❌ | ❌ | ❌ | ✅ |
| White-label option | ❌ | ❌ | ❌ | ✅ |
| Support | Email | Email + Chat | Priority | Dedicated |

**Free trial:** 30 days, full Pro features, no credit card required.

---

## 9. Non-Functional Requirements

### 9.1 Offline capability
- Invoice creation, stock update, payment collection: fully offline
- GST reports viewable offline (data already synced)
- AI assistant: requires internet (local model fallback — future)
- Sync resumes automatically on reconnection

### 9.2 Performance
- Invoice creation: < 2 seconds
- Product search (10,000+ products): < 500ms
- Monthly GST report generation: < 5 seconds
- Dashboard load: < 3 seconds
- Sync latency: < 60 seconds from connection restored

### 9.3 Data security
- AES-256 encryption at rest (SQLite WAL, Supabase)
- TLS 1.3 in transit
- Row-level tenant isolation in Postgres (Supabase RLS)
- Role-based column suppression enforced at DB level, not just UI
- API keys stored in OS keychain, not plain config files

### 9.4 GST compliance
- GST rate table updated within 30 days of CBIC notification
- HSN/SAC master covers all 8-digit codes
- E-way bill API integration (NIC sandbox tested before every CBIC API version change)
- Financial year: April 1 – March 31

### 9.5 Languages (v1)
- English (default)
- Hindi
- Malayalam
- Architecture: i18n strings from day 1, additional languages added via translation file

### 9.6 Platforms (phased)
- v1: Desktop (Windows, macOS) + Web browser (Chrome, Edge, Firefox)
- v2: Android app
- v3: iOS app

---

## 10. Out of Scope — v1

The following are explicitly deferred to future versions:

| Feature | Reason |
|---|---|
| Mobile app (Android/iOS) | Build web first; wrap as PWA or React Native after v1 ships |
| Manufacturing / production orders | Different user segment; adds schema complexity |
| Payroll / HR | Standalone HR tools are better; integrate via API later |
| Multi-currency | India-first; add when expanding to global markets |
| E-commerce integration (Shopify, Meesho) | Post-v1 — requires separate connector layer |
| Banking API feed (auto bank statement) | Regulatory (account aggregator licence); use manual import for now |
| GST portal direct filing API | GSTN API is unstable; use export + manual upload for v1 |
| White-label / reseller portal | Enterprise tier only; not needed until client base exists |

---

## 11. Success Metrics

### Acquisition
- 1,000 free trials in first 6 months
- 15% free-to-paid conversion within 30-day trial

### Activation
- User raises first invoice within 48 hours of signup
- 70% of trial users complete the "first week" flow (invoice + purchase + GST report)

### Retention
- Monthly churn < 5% (for small business SaaS in India, < 3% is best-in-class)
- Net Revenue Retention > 100% at 12 months

### Product health
- Invoice creation time < 2 seconds (p95)
- Zero data loss incidents from sync conflicts
- GST report accuracy: zero wrong-amount filings (tracked via support tickets)

---

## 12. Open Questions

These need resolution before DB schema v2 is finalised:

1. **Tech stack:** Python/FastAPI backend + React web? or Django + HTMX? Decision needed before schema work starts.
2. **Desktop distribution:** Electron wrapping the web app, or keep Python desktop as a parallel build?
3. **Sync conflict model:** Last-write-wins for master data is simple but loses changes. Is there an acceptable edge case, or do we need CRDT/OT?
4. **Invoice numbering:** Per-branch sequential, or org-level with branch prefix? Affects schema.
5. **Pricing localisation:** Should pricing differ by state / tier-2 vs. tier-1 city?

---

*Next step: DB schema v2 — multi-tenant from row 1, incorporating the 7-layer hierarchy.*
