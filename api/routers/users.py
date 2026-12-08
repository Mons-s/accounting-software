"""api/routers/users.py — User management (ADMIN only)."""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from passlib.context import CryptContext
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.tenancy import Branch, User, UserBranchRole
from api.permissions import ADMIN, require_role
from api.routers.audit import log_event
from api.routers.auth import get_current_user

router = APIRouter(prefix="/users", tags=["users"])

_pwd_ctx  = CryptContext(schemes=["bcrypt"], deprecated="auto")
_executor = ThreadPoolExecutor(max_workers=2)

VALID_ROLES = {"owner", "accountant", "branch_manager", "cashier", "stock_manager", "viewer"}

RANK: dict[str, int] = {
    "owner": 5, "accountant": 4, "branch_manager": 3,
    "cashier": 2, "stock_manager": 2, "viewer": 1,
}


# ── Schemas ───────────────────────────────────────────────────────────────────

class UserCreate(BaseModel):
    name: str
    email: str
    password: str
    role: str
    branch_id: str | None = None   # defaults to first branch in org


class UserUpdate(BaseModel):
    name: str | None = None
    email: str | None = None
    role: str | None = None
    is_active: int | None = None   # 1 = active, 0 = deactivated


class UserOut(BaseModel):
    id: str
    name: str
    email: str | None
    role: str
    branch_id: str | None
    branch_name: str | None
    is_active: int
    created_at: str


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _fmt(db: AsyncSession, user: User, ubr: UserBranchRole | None) -> UserOut:
    branch_name: str | None = None
    if ubr:
        r = await db.execute(select(Branch.name).where(Branch.id == ubr.branch_id))
        branch_name = r.scalar_one_or_none()
    return UserOut(
        id=user.id, name=user.name, email=user.email,
        role=ubr.role if ubr else "viewer",
        branch_id=ubr.branch_id if ubr else None,
        branch_name=branch_name,
        is_active=user.is_active,
        created_at=user.created_at,
    )


# ── Routes ────────────────────────────────────────────────────────────────────

@router.get("", response_model=list[UserOut])
async def list_users(
    q: str | None = Query(None),
    role: str | None = Query(None),
    is_active: int | None = Query(None),
    current: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> list[UserOut]:
    require_role(current, ADMIN)
    org_id = current["org_id"]

    stmt = select(User).where(User.org_id == org_id)
    if q:
        stmt = stmt.where(
            User.name.icontains(q) | User.email.icontains(q)
        )
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    stmt = stmt.order_by(User.name)

    users = (await db.execute(stmt)).scalars().all()

    # Batch-fetch all branch roles for this org
    ubr_rows = (await db.execute(
        select(UserBranchRole).where(UserBranchRole.org_id == org_id)
    )).scalars().all()
    ubr_map: dict[str, UserBranchRole] = {r.user_id: r for r in ubr_rows}

    result = []
    for u in users:
        ubr = ubr_map.get(u.id)
        if role and (not ubr or ubr.role != role):
            continue
        result.append(await _fmt(db, u, ubr))
    return result


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    body: UserCreate,
    current: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> UserOut:
    require_role(current, ADMIN)
    org_id = current["org_id"]

    if body.role not in VALID_ROLES:
        raise HTTPException(422, f"Invalid role. Must be one of: {', '.join(sorted(VALID_ROLES))}")

    # Caller (accountant) cannot create a user with equal or higher privilege
    caller_rank = RANK.get(current.get("role", ""), 0)
    target_rank = RANK.get(body.role, 1)
    if caller_rank <= target_rank and current.get("role") != "owner":
        raise HTTPException(403, "Cannot create a user with equal or higher privilege than your own.")

    # Duplicate email check
    existing = (await db.execute(
        select(User.id).where(User.org_id == org_id, User.email == body.email.lower().strip())
    )).scalar_one_or_none()
    if existing:
        raise HTTPException(409, "A user with this email already exists.")

    # Resolve branch
    if body.branch_id:
        branch = (await db.execute(
            select(Branch).where(Branch.id == body.branch_id, Branch.org_id == org_id,
                                 Branch.deleted_at.is_(None))
        )).scalar_one_or_none()
        if not branch:
            raise HTTPException(422, "Branch not found.")
    else:
        branch = (await db.execute(
            select(Branch).where(Branch.org_id == org_id, Branch.deleted_at.is_(None))
        )).scalar_one_or_none()
        if not branch:
            raise HTTPException(422, "No branch found for this organisation.")

    loop = asyncio.get_event_loop()
    pw_hash = await loop.run_in_executor(_executor, _pwd_ctx.hash, body.password)

    user = User(
        id=new_uuid(), org_id=org_id,
        name=body.name.strip(),
        email=body.email.lower().strip(),
        password_hash=pw_hash,
        is_active=1,
    )
    db.add(user)
    await db.flush()

    ubr = UserBranchRole(
        id=new_uuid(), org_id=org_id,
        user_id=user.id, branch_id=branch.id,
        role=body.role,
    )
    db.add(ubr)

    await log_event(db, current, "user.created", entity_type="user", entity_id=user.id,
                    meta={"name": user.name, "role": body.role})
    await db.commit()
    await db.refresh(user)
    return await _fmt(db, user, ubr)


@router.get("/{user_id}", response_model=UserOut)
async def get_user(
    user_id: str,
    current: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> UserOut:
    require_role(current, ADMIN)
    user = (await db.execute(
        select(User).where(User.id == user_id, User.org_id == current["org_id"])
    )).scalar_one_or_none()
    if not user:
        raise HTTPException(404, "User not found.")
    ubr = (await db.execute(
        select(UserBranchRole).where(UserBranchRole.user_id == user_id)
    )).scalar_one_or_none()
    return await _fmt(db, user, ubr)


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: str,
    body: UserUpdate,
    current: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> UserOut:
    require_role(current, ADMIN)
    org_id = current["org_id"]

    user = (await db.execute(
        select(User).where(User.id == user_id, User.org_id == org_id)
    )).scalar_one_or_none()
    if not user:
        raise HTTPException(404, "User not found.")

    ubr = (await db.execute(
        select(UserBranchRole).where(UserBranchRole.user_id == user_id)
    )).scalar_one_or_none()

    # Blanket privilege check: caller must outrank the target's CURRENT role before any edit
    caller_rank = RANK.get(current.get("role", ""), 0)
    current_target_rank = RANK.get(ubr.role if ubr else "viewer", 1)
    if current.get("role") != "owner" and caller_rank <= current_target_rank:
        raise HTTPException(403, "Cannot modify a user with equal or higher privilege than your own.")

    if body.role is not None:
        if body.role not in VALID_ROLES:
            raise HTTPException(422, f"Invalid role. Must be one of: {', '.join(sorted(VALID_ROLES))}")
        new_target_rank = RANK.get(body.role, 1)
        if current.get("role") != "owner" and caller_rank <= new_target_rank:
            raise HTTPException(403, "Cannot assign a role with equal or higher privilege than your own.")
        if ubr:
            ubr.role = body.role
        else:
            # Create a role assignment if one doesn't exist yet
            branch = (await db.execute(
                select(Branch).where(Branch.org_id == org_id, Branch.deleted_at.is_(None))
            )).scalar_one_or_none()
            if branch:
                ubr = UserBranchRole(
                    id=new_uuid(), org_id=org_id,
                    user_id=user.id, branch_id=branch.id, role=body.role,
                )
                db.add(ubr)

    if body.name is not None:
        user.name = body.name.strip()
    if body.email is not None:
        dup = (await db.execute(
            select(User.id).where(User.org_id == org_id, User.email == body.email.lower().strip(),
                                  User.id != user_id)
        )).scalar_one_or_none()
        if dup:
            raise HTTPException(409, "Email already in use by another user.")
        user.email = body.email.lower().strip()
    if body.is_active is not None:
        user.is_active = body.is_active
        if body.is_active == 0:
            # Bump token_version to immediately invalidate existing sessions
            user.token_version = (user.token_version or 0) + 1

    user.updated_at = utcnow()

    await log_event(db, current, "user.updated", entity_type="user", entity_id=user.id,
                    meta={"changes": body.model_dump(exclude_none=True)})
    await db.commit()
    await db.refresh(user)
    return await _fmt(db, user, ubr)


@router.post("/{user_id}/reset-password", status_code=204)
async def reset_password(
    user_id: str,
    body: dict[str, str],
    current: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> None:
    """Owner/accountant can reset any lower-ranked user's password."""
    require_role(current, ADMIN)
    org_id = current["org_id"]

    new_pw = body.get("password", "").strip()
    if len(new_pw) < 6:
        raise HTTPException(422, "Password must be at least 6 characters.")

    user = (await db.execute(
        select(User).where(User.id == user_id, User.org_id == org_id)
    )).scalar_one_or_none()
    if not user:
        raise HTTPException(404, "User not found.")

    # Privilege check: caller must outrank the target (owner can reset any password)
    target_ubr = (await db.execute(
        select(UserBranchRole).where(UserBranchRole.user_id == user_id)
    )).scalar_one_or_none()
    caller_rank = RANK.get(current.get("role", ""), 0)
    target_rank = RANK.get(target_ubr.role if target_ubr else "viewer", 1)
    if current.get("role") != "owner" and caller_rank <= target_rank:
        raise HTTPException(403, "Cannot reset the password of a user with equal or higher privilege.")

    loop = asyncio.get_event_loop()
    user.password_hash = await loop.run_in_executor(_executor, _pwd_ctx.hash, new_pw)
    user.token_version = (user.token_version or 0) + 1  # invalidate existing sessions
    user.updated_at = utcnow()

    await log_event(db, current, "user.password_reset", entity_type="user", entity_id=user_id,
                    meta={"target_name": user.name})
    await db.commit()
