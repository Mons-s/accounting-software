"""api/routers/settings.py — Org profile and user management."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import utcnow
from api.models.tenancy import Branch, GstRegistration, LegalEntity, Organisation, User, UserBranchRole
from api.routers.auth import get_current_user

router = APIRouter(prefix="/settings", tags=["settings"])


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class OrgProfileOut(BaseModel):
    org_id: str
    org_name: str
    legal_entity_name: str
    entity_type: str
    pan: str | None
    gstin: str | None
    trade_name: str | None
    state_code: str | None
    branch_name: str
    branch_code: str
    branch_address: str | None


class OrgProfileUpdate(BaseModel):
    org_name: str | None = None
    branch_address: str | None = None


class UserOut(BaseModel):
    id: str
    name: str
    email: str | None
    phone: str | None
    is_active: int
    role: str | None
    branch_id: str | None
    created_at: str


# ── Routes ────────────────────────────────────────────────────────────────────

@router.get("/profile", response_model=OrgProfileOut)
async def get_profile(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    org = (await db.execute(select(Organisation).where(Organisation.id == org_id))).scalar_one_or_none()
    if not org:
        raise HTTPException(404, "Organisation not found.")

    le = (await db.execute(
        select(LegalEntity).where(LegalEntity.org_id == org_id, LegalEntity.deleted_at.is_(None))
    )).scalar_one_or_none()

    gst = None
    if le:
        gst = (await db.execute(
            select(GstRegistration).where(GstRegistration.legal_entity_id == le.id, GstRegistration.is_active == 1)
        )).scalar_one_or_none()

    branch = (await db.execute(
        select(Branch).where(Branch.org_id == org_id, Branch.deleted_at.is_(None))
    )).scalar_one_or_none()

    return OrgProfileOut(
        org_id=org.id,
        org_name=org.name,
        legal_entity_name=le.name if le else org.name,
        entity_type=le.entity_type if le else "proprietorship",
        pan=le.pan if le else None,
        gstin=gst.gstin if gst else None,
        trade_name=gst.trade_name if gst else None,
        state_code=gst.state_code if gst else None,
        branch_name=branch.name if branch else "Main Branch",
        branch_code=branch.code if branch else "MAIN",
        branch_address=branch.address if branch else None,
    )


@router.patch("/profile")
async def update_profile(
    body: OrgProfileUpdate,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in {"owner", "accountant"}:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]

    if body.org_name is not None:
        org = (await db.execute(select(Organisation).where(Organisation.id == org_id))).scalar_one_or_none()
        if org:
            org.name = body.org_name
            org.updated_at = utcnow()

    if body.branch_address is not None:
        branch = (await db.execute(
            select(Branch).where(Branch.org_id == org_id, Branch.deleted_at.is_(None))
        )).scalar_one_or_none()
        if branch:
            branch.address = body.branch_address
            branch.updated_at = utcnow()

    await db.commit()
    return await get_profile(user=user, db=db)


@router.get("/users")
async def list_users(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    org_id = user["org_id"]
    users = (await db.execute(
        select(User).where(User.org_id == org_id).order_by(User.created_at)
    )).scalars().all()

    # Get roles for each user
    roles_r = (await db.execute(
        select(UserBranchRole).where(UserBranchRole.org_id == org_id)
    )).scalars().all()
    role_map: dict[str, tuple[str, str]] = {r.user_id: (r.role, r.branch_id) for r in roles_r}

    result = []
    for u in users:
        role_info = role_map.get(u.id)
        result.append(UserOut(
            id=u.id, name=u.name, email=u.email, phone=u.phone,
            is_active=u.is_active,
            role=role_info[0] if role_info else None,
            branch_id=role_info[1] if role_info else None,
            created_at=u.created_at,
        ).model_dump())
    return result


@router.patch("/users/{user_id}/toggle")
async def toggle_user_active(
    user_id: str,
    caller: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if caller.get("role") != "owner":
        raise HTTPException(403, "Only owners can enable/disable users.")
    if caller["user_id"] == user_id:
        raise HTTPException(422, "You cannot deactivate yourself.")

    u = (await db.execute(
        select(User).where(User.id == user_id, User.org_id == caller["org_id"])
    )).scalar_one_or_none()
    if not u:
        raise HTTPException(404, "User not found.")
    u.is_active = 0 if u.is_active else 1
    u.updated_at = utcnow()
    await db.commit()
    return {"id": u.id, "is_active": u.is_active}
