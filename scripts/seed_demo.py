"""
scripts/seed_demo.py — Seed three demo users into the BIVAULT database.

Creates:
  Organisation  → "Demo Shop"
  LegalEntity   → "Demo Shop" (proprietorship)
  Branch        → "Main Branch" (head office)
  Users:
    owner@demo.com    / Owner@2024   role: owner
    cashier@demo.com  / Cash@2024    role: cashier
    account@demo.com  / Acct@2024    role: accountant

Safe to run multiple times — skips rows that already exist.

Usage:
    python scripts/seed_demo.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Allow running from project root or scripts/ folder
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.models.base import Base, new_uuid
from api.models.tenancy import Branch, LegalEntity, Organisation, User, UserBranchRole

_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")

DEMO_USERS = [
    {
        "name":     "Owner Admin",
        "email":    "owner@demo.com",
        "password": "Owner@2024",
        "role":     "owner",
    },
    {
        "name":     "Cashier Demo",
        "email":    "cashier@demo.com",
        "password": "Cash@2024",
        "role":     "cashier",
    },
    {
        "name":     "Accountant Demo",
        "email":    "account@demo.com",
        "password": "Acct@2024",
        "role":     "accountant",
    },
]


async def seed() -> None:
    db_path = Path(__file__).resolve().parent.parent / "bivault_api.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}")

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    Session = async_sessionmaker(engine, expire_on_commit=False)

    async with Session() as db:
        # ── Organisation ──────────────────────────────────────────────────────
        result = await db.execute(select(Organisation).where(Organisation.name == "Demo Shop"))
        org = result.scalar_one_or_none()
        if not org:
            org = Organisation(id=new_uuid(), name="Demo Shop")
            db.add(org)
            await db.flush()
            print(f"  + Organisation  : Demo Shop  ({org.id})")
        else:
            print(f"  = Organisation  : already exists  ({org.id})")

        # ── Legal Entity ──────────────────────────────────────────────────────
        result = await db.execute(select(LegalEntity).where(LegalEntity.org_id == org.id))
        le = result.scalar_one_or_none()
        if not le:
            le = LegalEntity(
                id=new_uuid(), org_id=org.id,
                name="Demo Shop", entity_type="proprietorship",
            )
            db.add(le)
            await db.flush()

        # ── Branch ────────────────────────────────────────────────────────────
        result = await db.execute(select(Branch).where(Branch.org_id == org.id))
        branch = result.scalar_one_or_none()
        if not branch:
            branch = Branch(
                id=new_uuid(), org_id=org.id, legal_entity_id=le.id,
                name="Main Branch", code="MAIN", is_head_office=1,
            )
            db.add(branch)
            await db.flush()
            print(f"  + Branch        : Main Branch  ({branch.id})")
        else:
            print(f"  = Branch        : already exists  ({branch.id})")

        # ── Users ─────────────────────────────────────────────────────────────
        for u in DEMO_USERS:
            result = await db.execute(
                select(User).where(User.org_id == org.id, User.email == u["email"])
            )
            existing = result.scalar_one_or_none()
            if existing:
                print(f"  = User          : {u['email']}  (already exists)")
                continue

            user = User(
                id=new_uuid(), org_id=org.id,
                name=u["name"], email=u["email"],
                password_hash=_pwd.hash(u["password"]),
                is_active=1,
            )
            db.add(user)
            await db.flush()

            ubr = UserBranchRole(
                id=new_uuid(), org_id=org.id,
                user_id=user.id, branch_id=branch.id,
                role=u["role"],
            )
            db.add(ubr)
            print(f"  + User          : {u['email']}  role={u['role']}")

        await db.commit()

    await engine.dispose()


if __name__ == "__main__":
    print("Seeding demo users…\n")
    asyncio.run(seed())
    print("\nDone. Login at http://127.0.0.1:8765/auth/login")
    print("\n  Email               Password     Role")
    print("  owner@demo.com      Owner@2024   owner")
    print("  cashier@demo.com    Cash@2024    cashier")
    print("  account@demo.com    Acct@2024    accountant")
