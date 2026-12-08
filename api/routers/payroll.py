"""api/routers/payroll.py — Employee master + payroll run processing."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_session
from api.models.base import new_uuid, utcnow
from api.models.payroll import Employee, PayrollItem, PayrollRun
from api.models.tenancy import Branch
from api.routers.auth import get_current_user

router = APIRouter(prefix="/payroll", tags=["payroll"])

_WRITE_ROLES = {"owner", "accountant", "branch_manager"}
_ADMIN_ROLES  = {"owner", "accountant"}


class EmployeeIn(BaseModel):
    name: str
    employee_code: str | None = None
    designation: str | None = None
    department: str | None = None
    pan: str | None = None
    uan: str | None = None
    basic_salary: float = 0
    hra: float = 0
    da: float = 0
    other_allowances: float = 0
    pf_applicable: int = 0
    esic_applicable: int = 0
    joining_date: str | None = None
    notes: str | None = None


class PayrollRunIn(BaseModel):
    month: str  # YYYY-MM
    items: list[dict]


def _emp_dict(e: Employee) -> dict:
    gross = e.basic_salary + e.hra + e.da + e.other_allowances
    return {
        "id": e.id, "employee_code": e.employee_code, "name": e.name,
        "designation": e.designation, "department": e.department,
        "pan": e.pan, "uan": e.uan,
        "basic_salary": e.basic_salary, "hra": e.hra, "da": e.da,
        "other_allowances": e.other_allowances, "gross_salary": gross,
        "pf_applicable": e.pf_applicable, "esic_applicable": e.esic_applicable,
        "joining_date": e.joining_date, "leaving_date": e.leaving_date,
        "status": e.status, "notes": e.notes, "created_at": e.created_at,
    }


async def _next_emp_code(db, org_id: str) -> str:
    from sqlalchemy import func
    count = (await db.execute(
        select(func.count(Employee.id)).where(Employee.org_id == org_id)
    )).scalar_one() or 0
    return f"EMP-{count + 1:04d}"


@router.get("/summary")
async def payroll_summary(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _ADMIN_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]
    emps = (await db.execute(
        select(Employee).where(Employee.org_id == org_id, Employee.deleted_at.is_(None))
    )).scalars().all()
    active = [e for e in emps if e.status == "Active"]
    gross = sum(e.basic_salary + e.hra + e.da + e.other_allowances for e in active)
    runs = (await db.execute(
        select(PayrollRun).where(PayrollRun.org_id == org_id).order_by(PayrollRun.month.desc())
    )).scalars().all()
    return {
        "total_employees": len(emps),
        "active_employees": len(active),
        "monthly_gross_liability": gross,
        "payroll_runs": len(runs),
        "last_run_month": runs[0].month if runs else None,
    }


@router.get("/employees")
async def list_employees(
    status: str | None = Query(None),
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _ADMIN_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    stmt = select(Employee).where(
        Employee.org_id == user["org_id"], Employee.deleted_at.is_(None)
    )
    if status:
        stmt = stmt.where(Employee.status == status)
    stmt = stmt.order_by(Employee.name)
    emps = (await db.execute(stmt)).scalars().all()
    return [_emp_dict(e) for e in emps]


@router.post("/employees", status_code=201)
async def create_employee(
    body: EmployeeIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]
    branch_id = (await db.execute(select(Branch.id).where(Branch.org_id == org_id))).scalar_one_or_none()
    if not branch_id:
        raise HTTPException(422, "No branch found.")

    code = body.employee_code or await _next_emp_code(db, org_id)
    e = Employee(
        id=new_uuid(), org_id=org_id, branch_id=branch_id,
        employee_code=code, name=body.name, designation=body.designation,
        department=body.department, pan=body.pan, uan=body.uan,
        basic_salary=body.basic_salary, hra=body.hra, da=body.da,
        other_allowances=body.other_allowances,
        pf_applicable=body.pf_applicable, esic_applicable=body.esic_applicable,
        joining_date=body.joining_date, notes=body.notes,
        created_by=user["user_id"],
    )
    db.add(e)
    await db.commit()
    await db.refresh(e)
    return _emp_dict(e)


@router.put("/employees/{emp_id}")
async def update_employee(
    emp_id: str,
    body: EmployeeIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _WRITE_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    e = (await db.execute(
        select(Employee).where(
            Employee.id == emp_id, Employee.org_id == user["org_id"],
            Employee.deleted_at.is_(None)
        )
    )).scalar_one_or_none()
    if not e:
        raise HTTPException(404, "Employee not found.")
    e.name = body.name
    e.designation = body.designation
    e.department = body.department
    e.pan = body.pan
    e.uan = body.uan
    e.basic_salary = body.basic_salary
    e.hra = body.hra
    e.da = body.da
    e.other_allowances = body.other_allowances
    e.pf_applicable = body.pf_applicable
    e.esic_applicable = body.esic_applicable
    e.joining_date = body.joining_date
    e.notes = body.notes
    await db.commit()
    await db.refresh(e)
    return _emp_dict(e)


@router.patch("/employees/{emp_id}/terminate")
async def terminate_employee(
    emp_id: str,
    leaving_date: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _ADMIN_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    e = (await db.execute(
        select(Employee).where(
            Employee.id == emp_id, Employee.org_id == user["org_id"],
            Employee.deleted_at.is_(None)
        )
    )).scalar_one_or_none()
    if not e:
        raise HTTPException(404, "Employee not found.")
    e.status = "Resigned"
    e.leaving_date = leaving_date
    await db.commit()
    return _emp_dict(e)


@router.delete("/employees/{emp_id}", status_code=204)
async def delete_employee(
    emp_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _ADMIN_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    e = (await db.execute(
        select(Employee).where(
            Employee.id == emp_id, Employee.org_id == user["org_id"],
            Employee.deleted_at.is_(None)
        )
    )).scalar_one_or_none()
    if not e:
        raise HTTPException(404, "Employee not found.")
    e.deleted_at = utcnow()
    await db.commit()


@router.get("/runs")
async def list_runs(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _ADMIN_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    runs = (await db.execute(
        select(PayrollRun).where(PayrollRun.org_id == user["org_id"])
        .order_by(PayrollRun.month.desc())
    )).scalars().all()
    return [
        {
            "id": r.id, "month": r.month, "employee_count": r.employee_count,
            "total_gross": r.total_gross, "total_deductions": r.total_deductions,
            "total_net": r.total_net, "processed_at": r.processed_at,
        }
        for r in runs
    ]


@router.post("/runs", status_code=201)
async def process_payroll(
    body: PayrollRunIn,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _ADMIN_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    org_id = user["org_id"]

    existing = (await db.execute(
        select(PayrollRun).where(PayrollRun.org_id == org_id, PayrollRun.month == body.month)
    )).scalar_one_or_none()
    if existing:
        raise HTTPException(409, f"Payroll for {body.month} already processed.")

    branch_id = (await db.execute(select(Branch.id).where(Branch.org_id == org_id))).scalar_one_or_none()

    total_gross = total_deductions = total_net = 0.0
    run_id = new_uuid()

    items_out = []
    for item in body.items:
        emp_id = item.get("employee_id")
        basic = float(item.get("basic", 0))
        hra = float(item.get("hra", 0))
        da = float(item.get("da", 0))
        other = float(item.get("other_allowances", 0))
        gross = basic + hra + da + other

        pf = round(basic * 0.12, 2) if item.get("pf_applicable") else 0
        esic = round(gross * 0.0075, 2) if item.get("esic_applicable") else 0
        tds = float(item.get("tds_deduction", 0))
        other_ded = float(item.get("other_deductions", 0))
        deductions = pf + esic + tds + other_ded
        net = gross - deductions

        total_gross += gross
        total_deductions += deductions
        total_net += net

        pi = PayrollItem(
            id=new_uuid(), org_id=org_id, payroll_run_id=run_id,
            employee_id=emp_id,
            basic=basic, hra=hra, da=da, other_allowances=other,
            gross=gross, pf_deduction=pf, esic_deduction=esic,
            tds_deduction=tds, other_deductions=other_ded, net_pay=net,
        )
        db.add(pi)
        items_out.append({"employee_id": emp_id, "gross": gross, "deductions": deductions, "net": net})

    run = PayrollRun(
        id=run_id, org_id=org_id, branch_id=branch_id, month=body.month,
        processed_at=utcnow(), processed_by=user["user_id"],
        total_gross=round(total_gross, 2), total_deductions=round(total_deductions, 2),
        total_net=round(total_net, 2), employee_count=len(body.items),
    )
    db.add(run)
    await db.commit()
    return {
        "id": run_id, "month": body.month, "employee_count": len(body.items),
        "total_gross": run.total_gross, "total_deductions": run.total_deductions,
        "total_net": run.total_net, "items": items_out,
    }


@router.get("/runs/{run_id}/items")
async def run_items(
    run_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if user.get("role") not in _ADMIN_ROLES:
        raise HTTPException(403, "Insufficient permissions.")
    items = (await db.execute(
        select(PayrollItem).where(
            PayrollItem.payroll_run_id == run_id, PayrollItem.org_id == user["org_id"]
        )
    )).scalars().all()
    return [
        {"id": i.id, "employee_id": i.employee_id,
         "basic": i.basic, "hra": i.hra, "da": i.da, "other_allowances": i.other_allowances,
         "gross": i.gross, "pf_deduction": i.pf_deduction, "esic_deduction": i.esic_deduction,
         "tds_deduction": i.tds_deduction, "other_deductions": i.other_deductions,
         "net_pay": i.net_pay}
        for i in items
    ]
