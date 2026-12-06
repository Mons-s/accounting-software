# ADR-001 — Tech Stack for BIVAULT Commercial Product

**Status:** Accepted  
**Date:** December 2026  
**Deciders:** Moncy (owner)  
**Context document:** `docs/PRD.md`

---

## Context

BIVAULT is being rebuilt from a single-shop prototype (Python + customtkinter + SQLite) into a commercial product serving small Indian retailers. The PRD mandates:

- Desktop (Windows, macOS) + Web browser in v1
- Offline-first — invoicing and stock must work without internet (**primary constraint**)
- Cloud sync to Supabase Postgres
- Multi-tenant from day one (org → branch → user hierarchy)
- GST compliance, double-entry accounting, POS (barcode + thermal print)
- Mobile app deferred — build after establishing a paying client base

The current codebase is ~3,000 lines of Python. Its accounting engine (`journal_entries`, `ledger_accounts`, GST calculation, the SQL authorizer) is worth preserving. The customtkinter UI is a prototype and can be replaced.

The tech stack choice determines:
1. Whether offline capability is **structurally guaranteed** (not bolted on)
2. How the desktop and web frontends share code
3. How much of the Python accounting logic is reused
4. The path to mobile when the time comes (deferred — not a current driver)

---

## Decision Drivers

| Driver | Weight | Why |
|---|---|---|
| Offline-first (structural) | **Critical** | POS must function without internet — billing can't pause when connectivity drops |
| Python reuse | High | Accounting engine, GST logic, SQLite authorizer, 74-test suite — all in Python |
| Dev team size | High | Solo developer; minimise parallel surface area |
| Desktop installer size | Medium | Indian SMR market; smaller installer = easier distribution |
| Time to first web release | Medium | Commercial product needs web next after desktop |
| Mobile path | **Deferred** | Build after client base exists; React keeps the option open when ready |

---

## Options Considered

### Option A — FastAPI + React + PyWebView (Recommended)

**Backend:** FastAPI (Python 3.12)  
**Frontend:** React 18 + TypeScript  
**Desktop shell:** PyWebView 5 (wraps `http://localhost:PORT`)  
**Component library:** Ant Design (antd) — popular in India, POS-ready table/form components  
**State management:** Zustand (simple, React-first)  
**ORM:** SQLAlchemy 2 (async) — works with both SQLite and Postgres  
**Migrations:** Alembic  
**Auth:** Supabase Auth (JWT cached locally for offline sessions)

**How offline works:**
The desktop app bundles a local FastAPI server that starts on `localhost:8765` on launch. PyWebView opens that URL in a native window. All reads/writes hit the local SQLite database. A background sync thread pushes changes to Supabase Postgres when connectivity is available. The web version points the same React frontend at a cloud-deployed FastAPI instance backed by Supabase Postgres with RLS.

```
Desktop app
├── PyWebView (native window)
│   └── opens http://localhost:8765
├── FastAPI server (bundled, runs locally)
│   ├── SQLite (primary offline DB)
│   └── Background sync → Supabase Postgres
└── React frontend (served by FastAPI as static files)

Web browser
└── React frontend → FastAPI (cloud VPS) → Supabase Postgres (RLS)
```

**Pros:**
- **Structural offline guarantee**: local FastAPI + SQLite = billing never depends on a cloud connection
- Python backend preserves all accounting logic and the 74-test suite
- React frontend works identically in desktop shell and browser — one frontend codebase
- PyWebView desktop binary is ~15 MB (vs 120 MB for Electron)
- FastAPI generates OpenAPI docs automatically — AI assistant can introspect the API
- SQLAlchemy 2 async supports both SQLite (local) and Postgres (cloud) with the same ORM code
- Ant Design is widely used in Indian SaaS products; has POS-ready components
- When mobile becomes relevant, React → React Native is a straight line; nothing needs changing in the backend

**Cons:**
- Two languages (Python backend + TypeScript frontend) — more tooling
- React has a learning curve if starting from zero frontend
- Local FastAPI server startup adds ~1–2s to cold launch
- PyWebView's WebView2 (Windows) / WKWebView (macOS) has minor cross-platform quirks

---

### Option B — Django + HTMX

**Backend:** Django 5  
**Frontend:** HTMX + Alpine.js + Jinja2 templates  
**Desktop:** Electron (wraps Django dev server or compiled)

**Why rejected:**
HTMX is server-rendered — every UI interaction (product search in POS, barcode scan, quantity change) triggers an HTTP round-trip to the backend. This breaks offline-first structurally: the POS UI would freeze whenever connectivity is poor, which is the primary constraint. Electron adds 120 MB to the installer. Django admin is useful for backoffice, but BIVAULT needs a custom cashier POS, not an admin-panel UI.

---

### Option C — Keep customtkinter + build parallel web

**Desktop:** Current customtkinter (keep running)  
**Web:** New FastAPI + React build in parallel

**Why deferred, not rejected:**
This is the **migration path**, not a final architecture. The customtkinter desktop continues shipping to existing users while the React POS is built. Once the React web POS is feature-complete (invoicing, stock, GST), the desktop switches to PyWebView + FastAPI. The two-codebase period is temporary. This option is explicitly the **transition strategy**.

---

### Option D — Electron + Node.js full-stack

**Backend:** Express or Fastify (Node.js)  
**Frontend:** React  
**Desktop:** Electron

**Why rejected:**
This requires rewriting the entire Python accounting engine in TypeScript/JavaScript — the double-entry logic, GST calculation, the SQL authorizer, Alembic migrations, all 74 tests. The existing Python code is correct and tested. The installer is 120 MB+. The only advantage over Option A is a single language, but that advantage disappears once a Python dev is productive in TypeScript.

---

## Decision

**Adopt Option A: FastAPI + React + PyWebView**

The offline-first constraint rules out HTMX (Option B). Rewriting the accounting engine rules out Node.js (Option D). Option C is the migration path, not the target.

The two-language boundary (Python/TypeScript) is the main cost. It is acceptable because:
1. The Python side is entirely backend/business-logic — no UI
2. The TypeScript side is entirely frontend — no accounting logic
3. FastAPI's OpenAPI schema gives TypeScript strict types for free via code generation (`openapi-typescript`)
4. The boundary is enforced by HTTP: the two sides communicate via REST, not shared imports

---

## Consequences

### Immediate (before schema v2)

- Keep customtkinter desktop running — no breaking changes to it
- Begin FastAPI project skeleton: `api/` directory, Alembic config, SQLAlchemy models mirroring current SQLite schema
- Extract accounting business logic from `main.py` → `core/` Python module (framework-agnostic)

### Schema v2

- Multi-tenant schema uses `org_id`, `branch_id` on every row (see ADR-002, forthcoming)
- SQLAlchemy models are the single source of truth; customtkinter queries are deprecated to raw SQLite for now and will migrate to FastAPI endpoints

### Frontend build (phased)

| Phase | Work | Ships |
|---|---|---|
| Phase 1 | FastAPI + SQLAlchemy skeleton, auth, core routes | Backend only |
| Phase 2 | React POS: invoice creation, stock, payment | Web beta |
| Phase 3 | PyWebView desktop shell, local server packaging | Desktop v2 |
| Phase 4 (future) | React Native — only after client base exists | Mobile |

### Desktop distribution

- Windows: PyInstaller → `BIVAULT-setup.exe` (NSIS) — PyWebView + FastAPI + SQLite bundled
- macOS: PyInstaller → `.app` bundle → `.dmg`
- Target installer size: < 25 MB

### Open questions resolved by this ADR

| PRD question | Resolution |
|---|---|
| FastAPI vs Django | FastAPI |
| Electron vs PyWebView | PyWebView |
| React vs HTMX | React |
| Mobile path | Deferred — React keeps option open; decide after first paying clients |

### Open questions NOT resolved here

| Question | Next step |
|---|---|
| SQLAlchemy vs raw SQL for accounting JEs | Decide in DB schema v2 — raw SQL may be cleaner for complex JE queries |
| Sync conflict model (last-write-wins vs CRDT) | ADR-002 or separate sync ADR |
| Invoice numbering (per-branch vs org-level sequential) | DB schema v2 |
| Monorepo structure (`api/` + `frontend/` in one repo vs separate) | Repo setup step |

---

## Implementation Checklist

- [ ] Create `api/` directory: FastAPI skeleton, Alembic, SQLAlchemy async engine
- [ ] Create `frontend/` directory: Vite + React 18 + TypeScript + antd
- [ ] Extract `core/accounting.py` from `main.py` — no FastAPI dependency
- [ ] Port 74-test suite to test `core/accounting.py` directly (no UI dependency)
- [ ] Schema v2 Alembic migration (multi-tenant)
- [ ] CI: run tests on both Python (`pytest`) and TypeScript (`vitest`) in one pipeline
- [ ] PyWebView packaging proof-of-concept (Windows first)

---

*Next document: DB schema v2 — multi-tenant schema design (ADR-002 or `docs/SCHEMA-V2.md`)*
