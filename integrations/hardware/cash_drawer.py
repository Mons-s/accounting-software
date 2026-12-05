"""Cash drawer adapter.

Most cash drawers connect via the thermal printer's RJ11/RJ12 kick port.
Opening the drawer = sending ESC p <pin> <t1> <t2> to the printer.
No separate driver needed.
"""

from __future__ import annotations

from integrations import IntegrationBase, registry

# ESC/POS kick command: ESC p pin t1 t2
# pin 0 = drawer 1 (pin 2), pin 1 = drawer 2 (pin 5)
_KICK_DRAWER_1 = b"\x1b\x70\x00\x19\xfa"
_KICK_DRAWER_2 = b"\x1b\x70\x01\x19\xfa"


class CashDrawerAdapter(IntegrationBase):
    name = "cash_drawer"
    category = "hardware"
    display_name = "Cash Drawer"

    def is_configured(self) -> bool:
        cfg = self._get_config()
        # Works if we have a port OR if we're piggybacking on the thermal printer
        return bool(cfg.get("port") or cfg.get("via_printer", True))

    def test_connection(self) -> tuple[bool, str]:
        cfg = self._get_config()
        if cfg.get("via_printer", True):
            thermal = _get_thermal()
            if thermal is None:
                return False, "Thermal printer adapter not found"
            ok, msg = thermal.test_connection()
            return ok, f"Via thermal printer: {msg}"
        return self._send_raw(b"")  # open port without kicking

    def open_drawer(self, drawer: int = 1) -> tuple[bool, str]:
        """Send kick pulse to open the cash drawer (1 or 2)."""
        cmd = _KICK_DRAWER_1 if drawer == 1 else _KICK_DRAWER_2
        cfg = self._get_config()

        if cfg.get("via_printer", True):
            return self._send_via_printer(cmd)
        return self._send_raw(cmd)

    def _send_via_printer(self, cmd: bytes) -> tuple[bool, str]:
        cfg = self._get_config()
        port = cfg.get("printer_port", "")
        if not port:
            # Try to discover port from thermal adapter config
            thermal = _get_thermal()
            if thermal:
                port = thermal._get_config().get("port", "")
        if not port:
            return False, "No printer port known; configure thermal printer first"
        return self._write_to_port(port, cmd)

    def _send_raw(self, cmd: bytes) -> tuple[bool, str]:
        cfg = self._get_config()
        port = cfg.get("port", "")
        if not port:
            return False, "No serial port configured"
        return self._write_to_port(port, cmd)

    @staticmethod
    def _write_to_port(port: str, data: bytes) -> tuple[bool, str]:
        try:
            import serial
            with serial.Serial(port, baudrate=9600, timeout=1) as ser:
                if data:
                    ser.write(data)
            return True, f"Sent to {port}"
        except ImportError:
            return False, "pyserial not installed (pip install pyserial)"
        except Exception as exc:
            return False, str(exc)

    def configure(self, via_printer: bool = True, port: str = "", printer_port: str = "") -> None:
        self._save_config({
            "via_printer": via_printer,
            "port": port,
            "printer_port": printer_port,
        })


def _get_thermal():
    from integrations import registry as _reg
    return _reg.get("thermal_printer")


registry.register(CashDrawerAdapter())
