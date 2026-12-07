"""Accounting: JournalEntry, JournalEntryLine, BankStatementLine.

CRITICAL: JournalEntry and JournalEntryLine are APPEND-ONLY.
Never UPDATE or DELETE these rows. Errors must be corrected with
a reversing entry followed by a new corrected entry.
"""

from __future__ import annotations

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base, new_uuid, utcnow


class JournalEntry(Base):
    __tablename__ = "journal_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    legal_entity_id: Mapped[str] = mapped_column(String(36), ForeignKey("legal_entities.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(String(36), ForeignKey("branches.id"), nullable=False)
    financial_year_id: Mapped[str] = mapped_column(String(36), ForeignKey("financial_years.id"), nullable=False)
    entry_date: Mapped[str] = mapped_column(String(10), nullable=False)
    ref_type: Mapped[str | None] = mapped_column(String(20))  # invoice | purchase | payment | manual | adjustment
    ref_id: Mapped[str | None] = mapped_column(String(36))
    narration: Mapped[str | None] = mapped_column(Text)
    is_reconciled: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    # NO updated_at — append-only
    # NO deleted_at — append-only

    lines: Mapped[list["JournalEntryLine"]] = relationship(back_populates="journal_entry")


class JournalEntryLine(Base):
    __tablename__ = "journal_entry_lines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    journal_entry_id: Mapped[str] = mapped_column(String(36), ForeignKey("journal_entries.id"), nullable=False)
    account_id: Mapped[str] = mapped_column(String(36), ForeignKey("ledger_accounts.id"), nullable=False)
    debit: Mapped[float] = mapped_column(Float, nullable=False, default=0)   # always >= 0
    credit: Mapped[float] = mapped_column(Float, nullable=False, default=0)  # always >= 0
    narration: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
    # NO updated_at — append-only
    # NO deleted_at — append-only

    journal_entry: Mapped["JournalEntry"] = relationship(back_populates="lines")


class BankStatementLine(Base):
    __tablename__ = "bank_statement_lines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(String(36), ForeignKey("branches.id"), nullable=False)
    ledger_account_id: Mapped[str] = mapped_column(String(36), ForeignKey("ledger_accounts.id"), nullable=False)
    txn_date: Mapped[str] = mapped_column(String(10), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    debit: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    credit: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    is_matched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    matched_je_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("journal_entries.id"))
    created_at: Mapped[str] = mapped_column(String(50), nullable=False, default=utcnow)
