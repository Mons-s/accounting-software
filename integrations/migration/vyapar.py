"""Vyapar → BIVAULT migration adapter.

Vyapar exports data via Excel (.xlsx). Typical export sheets:
    Items Report (products)
    Party Report (customers + suppliers)
    Sale Invoice Report
    Purchase Invoice Report

To export from Vyapar:
    Reports → Item/Party/Sale/Purchase Report → Export to Excel
"""

from __future__ import annotations

from typing import Any

from integrations.migration import MigrationBase, MigrationResult, migration_registry


class VyaparAdapter(MigrationBase):
    name = "vyapar"
    display_name = "Vyapar"
    supported_formats = [".xlsx", ".xls"]

    def __init__(self) -> None:
        self._path: str = ""
        self._parsed = False
        self._products:  list[dict] = []
        self._parties:   list[dict] = []

    def parse(self, path: str) -> None:
        try:
            import openpyxl
        except ImportError:
            raise RuntimeError("openpyxl required: pip install openpyxl")

        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        self._products.clear()
        self._parties.clear()

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                continue
            headers = [str(h).strip().lower() if h else "" for h in rows[0]]

            if "item name" in headers or "product name" in headers:
                self._products = _parse_sheet(rows, headers)
            elif "party name" in headers or "customer name" in headers:
                self._parties = _parse_sheet(rows, headers)

        wb.close()
        self._path = path
        self._parsed = True

    def preview(self, stage: str) -> dict[str, Any]:
        if not self._parsed:
            return {"error": "Call parse() first"}
        if stage == "products":
            return {"count": len(self._products), "sample": self._products[:5]}
        if stage == "parties":
            return {"count": len(self._parties), "sample": self._parties[:5]}
        return {"message": f"Vyapar {stage} preview — stage not yet implemented"}

    def import_stage(self, stage: str, dry_run: bool = False) -> MigrationResult:
        r = MigrationResult(stage=stage, dry_run=dry_run)
        if stage not in ("products", "parties"):
            r.errors.append(f"Vyapar importer: stage '{stage}' not yet implemented")
            return r
        data = self._products if stage == "products" else self._parties
        if dry_run:
            r.imported = len(data)
            return r
        r.errors.append("Vyapar import write path not yet implemented — column mapping needed")
        return r


def _parse_sheet(rows: list, headers: list[str]) -> list[dict]:
    return [
        {headers[i]: (cell if cell is not None else "") for i, cell in enumerate(row)}
        for row in rows[1:]
        if any(cell for cell in row)
    ]


migration_registry.register(VyaparAdapter())
