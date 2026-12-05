"""BUSY accounting software → BIVAULT migration adapter.

BUSY exports data via Excel (.xlsx). Typical export sheets:
    Masters → Accounts (ledgers + parties)
    Masters → Items (products/stock items)
    Reports → Outstanding Receivables
    Reports → Outstanding Payables
    Transactions → Sales Register
    Transactions → Purchase Register

To export from BUSY:
    Reports → Export → Select report → Excel format
"""

from __future__ import annotations

from typing import Any

from integrations.migration import MigrationBase, MigrationResult, migration_registry


class BUSYAdapter(MigrationBase):
    name = "busy"
    display_name = "BUSY Accounting"
    supported_formats = [".xlsx", ".xls"]

    def __init__(self) -> None:
        self._path: str = ""
        self._parsed = False

    def parse(self, path: str) -> None:
        try:
            import openpyxl  # noqa: F401
        except ImportError:
            raise RuntimeError("openpyxl required: pip install openpyxl")
        self._path = path
        self._parsed = True

    def preview(self, stage: str) -> dict[str, Any]:
        return {"message": f"BUSY {stage} preview — full implementation pending"}

    def import_stage(self, stage: str, dry_run: bool = False) -> MigrationResult:
        r = MigrationResult(stage=stage, dry_run=dry_run)
        r.errors.append(
            "BUSY Excel import not yet implemented. "
            "Export your data from BUSY as Excel and use the Generic Excel importer for now."
        )
        return r


migration_registry.register(BUSYAdapter())
