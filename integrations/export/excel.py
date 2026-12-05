"""Excel export/import adapter — wraps existing database export functions."""

from __future__ import annotations

from integrations import IntegrationBase, registry


class ExcelAdapter(IntegrationBase):
    name = "excel"
    category = "export"
    display_name = "Excel Import / Export"

    def is_configured(self) -> bool:
        try:
            import openpyxl  # noqa: F401
            return True
        except ImportError:
            return False

    def test_connection(self) -> tuple[bool, str]:
        try:
            import openpyxl
            return True, f"openpyxl {openpyxl.__version__} available"
        except ImportError:
            return False, "openpyxl not installed (pip install openpyxl)"

    # ── Exports ───────────────────────────────────────────────────────────────

    def export_products(self, path: str, include_cost_price: bool = False) -> tuple[bool, str]:
        try:
            import database as db
            db.export_products_to_excel(path, include_cost_price=include_cost_price)
            return True, path
        except Exception as exc:
            return False, str(exc)

    def export_clients(self, path: str) -> tuple[bool, str]:
        try:
            import database as db
            db.export_clients_to_excel(path)
            return True, path
        except Exception as exc:
            return False, str(exc)

    def export_invoices(self, path: str, from_date: str = "", to_date: str = "") -> tuple[bool, str]:
        try:
            import database as db
            db.export_invoices_to_excel(path, from_date=from_date, to_date=to_date)
            return True, path
        except Exception as exc:
            return False, str(exc)

    # ── Imports ───────────────────────────────────────────────────────────────

    def import_products(self, path: str) -> tuple[bool, str]:
        try:
            import database as db
            count = db.import_products_from_excel(path)
            return True, f"Imported {count} products"
        except Exception as exc:
            return False, str(exc)

    def import_clients(self, path: str) -> tuple[bool, str]:
        try:
            import database as db
            count = db.import_clients_from_excel(path)
            return True, f"Imported {count} clients"
        except Exception as exc:
            return False, str(exc)


registry.register(ExcelAdapter())
