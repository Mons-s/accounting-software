"""Barcode scanner adapter.

HID (USB keyboard emulation) mode is handled transparently by the OS —
the scanner sends keystrokes and the app reads them like keyboard input.
This adapter adds optional RS-232 serial mode for scanners that don't
support HID, and documents configuration for both modes.
"""

from __future__ import annotations

from integrations import IntegrationBase, registry


class BarcodeScannerAdapter(IntegrationBase):
    name = "barcode_scanner"
    category = "hardware"
    display_name = "Barcode Scanner"

    def is_configured(self) -> bool:
        # HID mode needs no config — always "configured"
        cfg = self._get_config()
        return cfg.get("mode", "hid") in ("hid", "serial")

    def test_connection(self) -> tuple[bool, str]:
        cfg = self._get_config()
        mode = cfg.get("mode", "hid")
        if mode == "hid":
            return True, "HID mode — no connection test needed"
        port = cfg.get("port", "")
        if not port:
            return False, "Serial mode requires a COM port"
        try:
            import serial
            with serial.Serial(port, baudrate=cfg.get("baud", 9600), timeout=1):
                pass
            return True, f"Serial port {port} opened OK"
        except ImportError:
            return False, "pyserial not installed (pip install pyserial)"
        except Exception as exc:
            return False, str(exc)

    def read_serial(self, timeout: float = 2.0) -> str | None:
        """Block up to *timeout* seconds and return a scanned barcode string, or None."""
        cfg = self._get_config()
        if cfg.get("mode", "hid") != "serial":
            return None
        try:
            import serial
            port = cfg.get("port", "COM1")
            baud = cfg.get("baud", 9600)
            with serial.Serial(port, baudrate=baud, timeout=timeout) as ser:
                line = ser.readline().decode("ascii", errors="ignore").strip()
                return line or None
        except Exception:
            return None

    def configure(self, mode: str = "hid", port: str = "COM1", baud: int = 9600) -> None:
        self._save_config({"mode": mode, "port": port, "baud": baud})


registry.register(BarcodeScannerAdapter())
