"""api/permissions.py — Single source of truth for BIVAULT role constants.

Usage in routers:
    from api.permissions import ADMIN, MGR_UP, OPS, SALES, require_role

Hierarchy (each set includes all roles to its left):
    owner / accountant  →  ADMIN
    + branch_manager    →  MGR_UP
    + stock_manager     →  OPS
    + cashier           →  SALES
    + viewer            →  ALL_STAFF
"""
from __future__ import annotations

from fastapi import HTTPException


# ── Role groups ───────────────────────────────────────────────────────────────

ADMIN: frozenset[str] = frozenset({"owner", "accountant"})

MGR_UP: frozenset[str] = frozenset({"owner", "accountant", "branch_manager"})

OPS: frozenset[str] = frozenset({"owner", "accountant", "branch_manager", "stock_manager"})

SALES: frozenset[str] = frozenset({"owner", "accountant", "branch_manager", "cashier"})

ALL_STAFF: frozenset[str] = frozenset(
    {"owner", "accountant", "branch_manager", "cashier", "stock_manager", "viewer"}
)

# ── Field-level ───────────────────────────────────────────────────────────────

COST_ROLES: frozenset[str] = ADMIN   # may see purchase_price / cost_price / margins


# ── Permission matrix (module → minimum role group for read / write / delete) ─
#
# module               read        write       delete
# ─────────────────── ─────────── ─────────── ───────────
# reports.*            MGR_UP      —           —
# accounting.*         ADMIN       ADMIN       ADMIN
# payroll.*            MGR_UP      MGR_UP      ADMIN
# financial_year.*     ADMIN       ADMIN       ADMIN
# bank_recon.*         ADMIN       ADMIN       —
# tds.*                ADMIN       ADMIN       —
# fixed_assets.*       ADMIN       ADMIN       ADMIN
# products.*           ALL_STAFF   OPS         ADMIN
# invoices.*           SALES       SALES       ADMIN
# purchases.*          OPS         OPS         ADMIN
# clients.*            SALES       SALES       ADMIN
# vendors.*            OPS         OPS         ADMIN
# expenses.*           MGR_UP      MGR_UP      ADMIN
# credit_notes.*       MGR_UP      MGR_UP      ADMIN
# stock.*              OPS         OPS         ADMIN
# shifts.*             ALL_STAFF   ALL_STAFF   ADMIN
# payments.*           MGR_UP      MGR_UP      ADMIN
# ai_assistant.*       MGR_UP      —           —
# settings.*           ADMIN       ADMIN       —
# tally_import.*       ADMIN       ADMIN       —


# ── Helpers ───────────────────────────────────────────────────────────────────

def require_role(user: dict, allowed: frozenset[str]) -> None:
    """Raise HTTP 403 if the user's role is not in *allowed*."""
    if user.get("role") not in allowed:
        raise HTTPException(status_code=403, detail="Insufficient permissions.")
