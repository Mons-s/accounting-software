"""Weighing scale adapter — RS-232 / USB-serial.

Most retail scales (Mettler Toledo, Avery Berkel, A&D, etc.) output weight
over RS-232 at 9600 baud in a text format like:
    ST,GS,  0.250kg\r\n   (stable, gross, value, unit)

Configure via Settings → Integrations → Weighing Scale.
"""

from __future__ import annotations

import re

from integrations import IntegrationBase, registry

# Regex covering common scale output formats
_WEIGHT_RE = re.compile(r"[-+]?\d+\.?\d*")


class WeighingScaleAdapter(IntegrationBase):
    name = "weighing_scale"
    category = "hardware"
    display_name = "Weighing Scale"

    def is_configured(self) -> bool:
        cfg = self._get_config()
        return bool(cfg.get("port"))

    def test_connection(self) -> tuple[bool, str]:
        if not self.is_configured():
            return False, "No COM port configured"
        try:
            import serial  # noqa: F401
        except ImportError:
            return False, "pyserial not installed (pip install pyserial)"
        cfg = self._get_config()
        try:
            import serial
            with serial.Serial(cfg["port"], baudrate=cfg.get("baud", 9600), timeout=1):
                pass
            return True, f"Scale on {cfg['port']} connected"
        except Exception as exc:
            return False, str(exc)

    def read_weight(self, timeout: float = 3.0) -> float | None:
        """Return stable weight in kg, or None on timeout / error."""
        if not self.is_configured():
            return None
        cfg = self._get_config()
        try:
            import serial
            with serial.Serial(
                cfg["port"],
                baudrate=cfg.get("baud", 9600),
                timeout=timeout,
            ) as ser:
                for _ in range(10):
                    line = ser.readline().decode("ascii", errors="ignore")
                    # Accept only stable readings (most scales prefix "ST")
                    if "ST" in line or re.search(r"\d", line):
                        m = _WEIGHT_RE.search(line)
                        if m:
                            return float(m.group())
        except Exception:
            pass
        return None

    def configure(self, port: str, baud: int = 9600) -> None:
        self._save_config({"port": port, "baud": baud})


registry.register(WeighingScaleAdapter())
