"""
Migration framework for importing data from competitor software.

Usage:
    from integrations.migration import migration_registry
    adapter = migration_registry.get("tally")
    adapter.parse("export.xml")
    print(adapter.preview("products"))
    result = adapter.import_stage("products", dry_run=True)
    result = adapter.import_stage("products")
    report = adapter.reconcile()

Stages (in order — each is independently re-runnable):
    products         — stock items → products table
    parties          — debtors/creditors → clients + vendors tables
    ledgers          — chart of accounts → ledger_accounts table
    opening_balances — opening balances → journal entries
    vouchers         — sales/purchase vouchers → invoices/purchases (optional)
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

STAGES = ["products", "parties", "ledgers", "opening_balances", "vouchers"]


@dataclass
class MigrationResult:
    stage: str
    imported: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    dry_run: bool = False

    @property
    def success(self) -> bool:
        return not self.errors

    def summary(self) -> str:
        mode = "[DRY RUN] " if self.dry_run else ""
        return (
            f"{mode}Stage '{self.stage}': "
            f"{self.imported} imported, {self.skipped} skipped"
            + (f", {len(self.errors)} errors" if self.errors else "")
        )


class MigrationBase(ABC):
    """Base class for all data-migration adapters."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique slug, e.g. 'tally', 'busy'."""

    @property
    @abstractmethod
    def display_name(self) -> str:
        """Human-readable name shown in the UI."""

    @property
    @abstractmethod
    def supported_formats(self) -> list[str]:
        """File extensions this adapter accepts, e.g. ['.xml', '.xlsx']."""

    @abstractmethod
    def parse(self, path: str) -> None:
        """Load and parse the source file. Must be called before preview/import."""

    @abstractmethod
    def preview(self, stage: str) -> dict[str, Any]:
        """
        Return a dict describing what would be imported for the given stage.
        Keys: count (int), sample (list of dicts), warnings (list of str)
        """

    @abstractmethod
    def import_stage(self, stage: str, dry_run: bool = False) -> MigrationResult:
        """
        Execute one migration stage.
        dry_run=True validates and counts without writing to the database.
        """

    def import_all(self, dry_run: bool = False) -> list[MigrationResult]:
        """Run all stages in order. Stops on first stage with errors."""
        results = []
        for stage in STAGES:
            r = self.import_stage(stage, dry_run=dry_run)
            results.append(r)
            if not r.success:
                break
        return results

    def reconcile(self) -> dict[str, Any]:
        """
        Compare source totals with what was imported into BIVAULT.
        Returns a report dict: {stage: {source_total, bivault_total, match, diff}}
        """
        return {}


class MigrationRegistry:
    """Singleton registry for migration adapters."""

    _instance: Optional["MigrationRegistry"] = None

    def __new__(cls) -> "MigrationRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._adapters: dict[str, MigrationBase] = {}
        return cls._instance

    def register(self, adapter: MigrationBase) -> None:
        self._adapters[adapter.name] = adapter

    def get(self, name: str) -> Optional[MigrationBase]:
        return self._adapters.get(name)

    def all(self) -> list[MigrationBase]:
        return list(self._adapters.values())


migration_registry = MigrationRegistry()

# ── Auto-import all adapters ──────────────────────────────────────────────────
from integrations.migration import tally, busy, vyapar, excel_generic  # noqa: E402, F401
