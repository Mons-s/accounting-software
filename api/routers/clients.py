"""api/routers/clients.py — Clients (customers) CRUD."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.master import Client
from api.routers.auth import get_current_user

router = APIRouter(prefix="/clients", tags=["clients"])

_WRITE_ROLES = {"owner", "accountant", "cashier"}


class ClientIn(BaseModel):
    name: str
    gstin: str | None = None
    pan: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    state_code: str | None = None
    credit_limit: float | None = None


class ClientOut(BaseModel):
    id: str
    name: str
    gstin: str | None
    pan: str | None
    phone: str | None
    email: str | None
    address: str | None
    state_code: str | None
    credit_limit: float | None
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}


@router.get("", response_model=dict)
async def list_clients(
    q:         str | None = Query(None, description="Search name/phone/GSTIN"),
    page:      int        = Query(1,  ge=1),
    page_size: int        = Query(50, ge=1, le=200),
    db:        AsyncSession = Depends(get_session),
    current:   dict        = Depends(get_current_user),
) -> dict:
    org_id = current["org_id"]
    base = select(Client).where(
        Client.org_id == org_id,
        Client.deleted_at.is_(None),
    )
    if q:
        base = base.where(
            or_(
                Client.name.icontains(q),
                Client.phone.icontains(q),
                Client.gstin.icontains(q),
            )
        )

    total = await db.scalar(select(func.count()).select_from(base.subquery()))
    rows  = (await db.execute(
        base.order_by(Client.name)
            .offset((page - 1) * page_size)
            .limit(page_size)
    )).scalars().all()

    return {
        "items":     [ClientOut.model_validate(c) for c in rows],
        "total":     total,
        "page":      page,
        "page_size": page_size,
    }


@router.post("", response_model=ClientOut, status_code=201)
async def create_client(
    body:    ClientIn,
    db:      AsyncSession = Depends(get_session),
    current: dict         = Depends(get_current_user),
) -> ClientOut:
    if current["role"] not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")

    c = Client(
        id=new_uuid(), org_id=current["org_id"],
        name=body.name, gstin=body.gstin, pan=body.pan,
        phone=body.phone, email=body.email, address=body.address,
        state_code=body.state_code, credit_limit=body.credit_limit,
    )
    db.add(c)
    await db.flush()
    return ClientOut.model_validate(c)


@router.get("/{client_id}", response_model=ClientOut)
async def get_client(
    client_id: str,
    db:        AsyncSession = Depends(get_session),
    current:   dict         = Depends(get_current_user),
) -> ClientOut:
    c = await db.get(Client, client_id)
    if not c or c.org_id != current["org_id"] or c.deleted_at:
        raise HTTPException(404, "Client not found.")
    return ClientOut.model_validate(c)


@router.put("/{client_id}", response_model=ClientOut)
async def update_client(
    client_id: str,
    body:      ClientIn,
    db:        AsyncSession = Depends(get_session),
    current:   dict         = Depends(get_current_user),
) -> ClientOut:
    if current["role"] not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")

    c = await db.get(Client, client_id)
    if not c or c.org_id != current["org_id"] or c.deleted_at:
        raise HTTPException(404, "Client not found.")

    c.name         = body.name
    c.gstin        = body.gstin
    c.pan          = body.pan
    c.phone        = body.phone
    c.email        = body.email
    c.address      = body.address
    c.state_code   = body.state_code
    c.credit_limit = body.credit_limit
    c.updated_at   = utcnow()

    return ClientOut.model_validate(c)


@router.delete("/{client_id}", status_code=204)
async def delete_client(
    client_id: str,
    db:        AsyncSession = Depends(get_session),
    current:   dict         = Depends(get_current_user),
) -> None:
    if current["role"] not in {"owner", "accountant"}:
        raise HTTPException(403, "Insufficient permissions.")

    c = await db.get(Client, client_id)
    if not c or c.org_id != current["org_id"]:
        raise HTTPException(404, "Client not found.")

    c.deleted_at = utcnow()
