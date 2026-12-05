"""Thermal printer adapter — wraps thermal_receipt.py."""

from __future__ import annotations

from integrations import IntegrationBase, registry


class ThermalPrinterAdapter(IntegrationBase):
    name = "thermal_printer"
    category = "hardware"
    display_name = "Thermal Printer"

    def is_configured(self) -> bool:
        cfg = self._get_config()
        return bool(cfg.get("port") or cfg.get("use_default", True))

    def test_connection(self) -> tuple[bool, str]:
        try:
            import thermal_receipt  # noqa: F401
            return True, "thermal_receipt module loaded OK"
        except ImportError as exc:
            return False, str(exc)

    def print_receipt(self, invoice_data: dict) -> tuple[bool, str]:
        """Print a receipt for the given invoice data dict."""
        try:
            import thermal_receipt
            thermal_receipt.print_receipt(invoice_data)
            return True, "Printed"
        except Exception as exc:
            return False, str(exc)

    def configure(self, port: str = "", width_mm: int = 80) -> None:
        self._save_config({"port": port, "width_mm": width_mm, "use_default": not port})


registry.register(ThermalPrinterAdapter())
