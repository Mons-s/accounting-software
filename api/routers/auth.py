"""
api/routers/auth.py — Local authentication for BIVAULT.

POST /auth/login  → verify email + bcrypt password → return JWT
GET  /auth/me     → decode JWT, return current user (no DB round-trip)

The JWT is validated entirely offline.  The secret is a per-process random
token unless BIVAULT_JWT_SECRET is set (useful for multi-process deployments
or persistent sessions across restarts).
"""

from __future__ import annotations

import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import asyncio
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.audit import AuditEvent
from api.models.base import new_uuid, utcnow
from api.models.tenancy import User, UserBranchRole

router = APIRouter(prefix="/auth", tags=["auth"])

# ── JWT config ────────────────────────────────────────────────────────────────
# Per-process secret by default; sessions are invalidated on server restart.
# Set BIVAULT_JWT_SECRET to persist sessions across restarts.
_JWT_SECRET: str = os.environ.get("BIVAULT_JWT_SECRET", secrets.token_hex(32))
_JWT_ALGORITHM = "HS256"
_JWT_EXPIRE_HOURS = 1

_pwd_ctx  = CryptContext(schemes=["bcrypt"], deprecated="auto")
_bearer   = HTTPBearer(auto_error=False)
_executor = ThreadPoolExecutor(max_workers=4)  # bcrypt is CPU-bound; run off the event loop


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    name: str
    role: str
    org_id: str
    branch_id: str | None = None


class MeResponse(BaseModel):
    user_id: str
    name: str
    role: str
    org_id: str
    branch_id: str | None = None


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_token(payload: dict[str, Any]) -> str:
    exp = datetime.now(timezone.utc) + timedelta(hours=_JWT_EXPIRE_HOURS)
    return jwt.encode({**payload, "exp": exp}, _JWT_SECRET, algorithm=_JWT_ALGORITHM)


def _decode_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, _JWT_SECRET, algorithms=[_JWT_ALGORITHM])
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
        )


async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """FastAPI dependency: parse Bearer token → user dict, verify account still active."""
    if not creds:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header.",
        )
    payload = _decode_token(creds.credentials)
    user_row = (await db.execute(
        select(User).where(User.id == payload["sub"])
    )).scalar_one_or_none()
    if not user_row or not user_row.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is deactivated.",
        )
    if payload.get("token_version", -1) != user_row.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session invalidated. Please log in again.",
        )
    return payload


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    db: AsyncSession = Depends(get_session),
) -> TokenResponse:
    """
    Authenticate with email + password.
    Returns a JWT valid for 12 hours.
    """
    email = body.email.lower().strip()

    result = await db.execute(
        select(User).where(User.email == email, User.is_active == 1)
    )
    user = result.scalar_one_or_none()

    if not user or not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    # Run bcrypt in a thread — it is CPU-bound and would block the event loop
    loop = asyncio.get_event_loop()
    password_ok = await loop.run_in_executor(
        _executor, _pwd_ctx.verify, body.password, user.password_hash
    )
    if not password_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    # Fetch the user's role for the first active branch assignment
    role_result = await db.execute(
        select(UserBranchRole).where(UserBranchRole.user_id == user.id)
    )
    ubr       = role_result.scalars().first()
    role      = ubr.role      if ubr else "viewer"
    branch_id = ubr.branch_id if ubr else None

    token = _make_token({
        "sub":           user.id,
        "user_id":       user.id,
        "org_id":        user.org_id,
        "branch_id":     branch_id,
        "role":          role,
        "name":          user.name,
        "token_version": user.token_version,
    })

    db.add(AuditEvent(
        id=new_uuid(), org_id=user.org_id,
        user_id=user.id, user_name=user.name, role=role,
        action="login.success",
    ))
    await db.commit()

    return TokenResponse(
        access_token=token,
        user_id=user.id,
        name=user.name,
        role=role,
        org_id=user.org_id,
        branch_id=branch_id,
    )


@router.get("/me", response_model=MeResponse)
async def me(current: dict[str, Any] = Depends(get_current_user)) -> MeResponse:
    """Return the current user decoded from the Bearer JWT (no DB call)."""
    return MeResponse(
        user_id=current["sub"],
        name=current["name"],
        role=current["role"],
        org_id=current["org_id"],
        branch_id=current.get("branch_id"),
    )


_ROLE_RANK: dict[str, int] = {
    "owner": 5, "accountant": 4, "branch_manager": 3,
    "cashier": 2, "stock_manager": 2, "viewer": 1,
}


@router.post("/invalidate/{user_id}", status_code=204)
async def invalidate_sessions(
    user_id: str,
    current: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> None:
    """Increment token_version for a user, immediately invalidating all their active tokens.

    Any user can invalidate their own sessions.  To invalidate another user:
      - Caller must be owner or accountant (read from DB, not JWT claim).
      - Accountant cannot invalidate an owner (rank check within the allowlist).
    """
    caller_id  = current.get("sub")
    caller_org = current.get("org_id")

    target = (await db.execute(
        select(User).where(User.id == user_id, User.org_id == caller_org)
    )).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")

    if caller_id != user_id:
        # Always read roles from DB — stale JWT claims must not grant privilege
        caller_ubr = (await db.execute(
            select(UserBranchRole).where(UserBranchRole.user_id == caller_id)
        )).scalar_one_or_none()
        caller_role_db = caller_ubr.role if caller_ubr else "viewer"

        # Explicit allowlist: only owner / accountant may invalidate other users
        if caller_role_db not in {"owner", "accountant"}:
            raise HTTPException(
                status_code=403,
                detail="Only owner or accountant can invalidate other users' sessions.",
            )

        # Within the allowlist: prevent accountant from invalidating an owner
        target_ubr = (await db.execute(
            select(UserBranchRole).where(UserBranchRole.user_id == user_id)
        )).scalar_one_or_none()
        target_role_db = target_ubr.role if target_ubr else "viewer"
        if _ROLE_RANK.get(caller_role_db, 1) <= _ROLE_RANK.get(target_role_db, 1):
            raise HTTPException(
                status_code=403,
                detail="Cannot invalidate sessions of a user with equal or higher privilege.",
            )

    target.token_version = (target.token_version or 0) + 1
    target.updated_at = utcnow()

    from api.routers.audit import log_event
    await log_event(db, current, "auth.invalidate", entity_type="user", entity_id=user_id,
                    meta={"target_name": target.name})
    await db.commit()
