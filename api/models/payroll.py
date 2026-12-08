"""api/models/payroll.py — Employee master and monthly payroll processing."""

from __future__ import annotations

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from api.models.base import Base, new_uuid, utcnow

DEPARTMENTS = ("Management", "Accounts", "Sales", "Operations", "IT", "HR", "Other")
EMPLOYEE_STATUSES = ("Active", "Inactive", "Resigned")


class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(String(36), ForeignKey("branches.id"), nullable=False)

    employee_code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    designation: Mapped[str | None] = mapped_column(String(100))
    department: Mapped[str | None] = mapped_column(String(50))
    pan: Mapped[str | None] = mapped_column(String(10))
    uan: Mapped[str | None] = mapped_column(String(12))  # PF account

    basic_salary: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    hra: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    da: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    other_allowances: Mapped[float] = mapped_column(Float, nullable=False, default=0)

    pf_applicable: Mapped[int] = mapped_column(Integer, nullable=False, default=0)   # 0/1
    esic_applicable: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # 0/1

    joining_date: Mapped[str] = mapped_column(String(10), nullable=False)
    leaving_date: Mapped[str | None] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(15), nullable=False, default="Active")
    notes: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50))


class PayrollRun(Base):
    __tablename__ = "payroll_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(String(36), ForeignKey("branches.id"), nullable=False)

    month: Mapped[str] = mapped_column(String(7), nullable=False)  # YYYY-MM
    processed_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    processed_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    total_gross: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    total_deductions: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    total_net: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    employee_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class PayrollItem(Base):
    __tablename__ = "payroll_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    payroll_run_id: Mapped[str] = mapped_column(String(36), ForeignKey("payroll_runs.id"), nullable=False)
    employee_id: Mapped[str] = mapped_column(String(36), ForeignKey("employees.id"), nullable=False)

    basic: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    hra: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    da: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    other_allowances: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    gross: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    pf_deduction: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    esic_deduction: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    tds_deduction: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    other_deductions: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    net_pay: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
