"""Generic column-mapped Excel importer — covers Marg, custom exports, any Excel.

The user maps their spreadsheet's columns to BIVAULT fields before import.
Supports products and parties (clients/vendors).

Column mapping format:
    {
      "products": {
        "name":       "Item Name",
        "category":   "Group",
        "unit":       "Unit",
        "hsn_code":   "HSN",
        "gst_rate":   "GST %",
        "sale_price": "Sale Price",
        "cost_price": "Purchase Price",
      },
      "parties": {
        "name":    "Party Name",
        "phone":   "Mobile",
        "email":   "Email",
        "address": "Address",
        "gstin":   "GSTIN",
        "type":    "Type",          # "customer" or "vendor"
      }
    }

Pass the mapping dict to configure() before calling parse().
"""

from __future__ import annotations

from typing import Any

from integrations.migration import MigrationBase, MigrationResult, migration_registry

_DEFAULT_PRODUCT_MAP = {
    "name":       "Name",
    "category":   "Category",
    "unit":       "Unit",
    "hsn_code":   "HSN Code",
    "gst_rate":   "GST Rate",
    "sale_price": "Sale Price",
    "cost_price": "Cost Price",
}

_DEFAULT_PARTY_MAP = {
    "name":    "Name",
    "phone":   "Phone",
    "email":   "Email",
    "address": "Address",
    "gstin":   "GSTIN",
    "type":    "Type",
}


class GenericExcelAdapter(MigrationBase):
    name = "excel_generic"
    display_name = "Generic Excel (Marg / Custom)"
    supported_formats = [".xlsx", ".xls", ".csv"]

    def __init__(self) -> None:
        self._path: str = ""
        self._mapping: dict = {"products": _DEFAULT_PRODUCT_MAP, "parties": _DEFAULT_PARTY_MAP}
        self._rows: list[dict] = []
        self._parsed = False

    def configure(self, mapping: dict) -> None:
        """Set column mapping before calling parse()."""
        self._mapping.update(mapping)

    def parse(self, path: str) -> None:
        try:
            import openpyxl
        except ImportError:
            raise RuntimeError("openpyxl required: pip install openpyxl")
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        wb.close()

        if not rows:
            self._rows = []
            self._parsed = True
            return

        headers = [str(h).strip() if h else f"col_{i}" for i, h in enumerate(rows[0])]
        self._rows = [
            {headers[i]: (cell if cell is not None else "") for i, cell in enumerate(row)}
            for row in rows[1:]
            if any(cell for cell in row)
        ]
        self._path = path
        self._parsed = True

    def preview(self, stage: str) -> dict[str, Any]:
        if not self._parsed:
            return {"error": "Call parse() first"}
        col_map = self._mapping.get(stage, {})
        mapped = self._map_rows(col_map)
        return {"count": len(mapped), "sample": mapped[:5], "column_map": col_map}

    def import_stage(self, stage: str, dry_run: bool = False) -> MigrationResult:
        import database as db
        r = MigrationResult(stage=stage, dry_run=dry_run)
        col_map = self._mapping.get(stage, {})
        if not col_map:
            r.errors.append(f"No column mapping configured for stage: {stage}")
            return r

        rows = self._map_rows(col_map)
        if stage == "products":
            for row in rows:
                name = str(row.get("name", "")).strip()
                if not name:
                    r.skipped += 1
                    continue
                if dry_run:
                    r.imported += 1
                    continue
                try:
                    if db.get_product_by_name(name):
                        r.skipped += 1
                        continue
                    db.create_product(
                        name=name,
                        category=str(row.get("category", "")),
                        unit=str(row.get("unit", "pcs")),
                        hsn_code=str(row.get("hsn_code", "")),
                        gst_rate=_to_float(row.get("gst_rate")),
                        cost_price=_to_float(row.get("cost_price")),
                        sale_price=_to_float(row.get("sale_price")),
                    )
                    r.imported += 1
                except Exception as exc:
                    r.errors.append(f"{name}: {exc}")

        elif stage == "parties":
            for row in rows:
                name = str(row.get("name", "")).strip()
                if not name:
                    r.skipped += 1
                    continue
                if dry_run:
                    r.imported += 1
                    continue
                try:
                    if db.get_client_by_name(name):
                        r.skipped += 1
                        continue
                    db.create_client(
                        name=name,
                        phone=str(row.get("phone", "")),
                        email=str(row.get("email", "")),
                        address=str(row.get("address", "")),
                        gst_number=str(row.get("gstin", "")),
                        client_type=str(row.get("type", "customer")).lower(),
                    )
                    r.imported += 1
                except Exception as exc:
                    r.errors.append(f"{name}: {exc}")
        else:
            r.errors.append(f"Generic Excel importer: stage '{stage}' not yet implemented")

        return r

    def _map_rows(self, col_map: dict) -> list[dict]:
        result = []
        for row in self._rows:
            mapped = {field: row.get(src_col, "") for field, src_col in col_map.items()}
            result.append(mapped)
        return result


def _to_float(val: Any) -> float:
    try:
        return float(str(val).replace(",", "").strip() or "0")
    except (ValueError, TypeError):
        return 0.0


migration_registry.register(GenericExcelAdapter())
