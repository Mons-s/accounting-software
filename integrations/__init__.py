"""
Integration framework for BIVAULT.

Usage:
    from integrations import registry
    adapter = registry.get("cash_drawer")
    if adapter and adapter.is_configured():
        adapter.open_drawer()

Adding a new integration:
    1. Subclass IntegrationBase in integrations/<category>/<name>.py
    2. Call registry.register(MyAdapter()) at the bottom of that module
    3. Import the module here in the auto-import block below
"""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from typing import Optional

_CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")


class IntegrationBase(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """Unique slug, e.g. 'cash_drawer', 'whatsapp'."""

    @property
    @abstractmethod
    def category(self) -> str:
        """One of: hardware, comms, payments, gst, export."""

    @property
    def display_name(self) -> str:
        return self.name.replace("_", " ").title()

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True only when this adapter has enough config to actually work."""

    def test_connection(self) -> tuple[bool, str]:
        """Return (success, human-readable message). Override in each adapter."""
        return False, "Not implemented"

    # ── config helpers ────────────────────────────────────────────────────────

    def _get_config(self) -> dict:
        try:
            with open(_CONFIG_PATH, encoding="utf-8") as f:
                data = json.load(f)
            return data.get("integrations", {}).get(self.name, {})
        except Exception:
            return {}

    def _save_config(self, cfg: dict) -> None:
        try:
            with open(_CONFIG_PATH, encoding="utf-8") as f:
                data = json.load(f)
            data.setdefault("integrations", {})[self.name] = cfg
            with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception:
            pass


class IntegrationRegistry:
    """Singleton registry of all adapters."""

    _instance: Optional["IntegrationRegistry"] = None

    def __new__(cls) -> "IntegrationRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._adapters: dict[str, IntegrationBase] = {}
        return cls._instance

    def register(self, adapter: IntegrationBase) -> None:
        self._adapters[adapter.name] = adapter

    def get(self, name: str) -> Optional[IntegrationBase]:
        return self._adapters.get(name)

    def all(self) -> list[IntegrationBase]:
        return list(self._adapters.values())

    def by_category(self, category: str) -> list[IntegrationBase]:
        return [a for a in self._adapters.values() if a.category == category]


registry = IntegrationRegistry()

# ── Auto-import all adapters so they self-register ────────────────────────────
from integrations.hardware import thermal, barcode, scale, cash_drawer  # noqa: E402, F401
from integrations.comms import whatsapp, sms, email_sender               # noqa: E402, F401
from integrations.payments import upi, gateway                            # noqa: E402, F401
from integrations.gst import einvoice, ewaybill                          # noqa: E402, F401
from integrations.export import excel                                     # noqa: E402, F401
import integrations.migration                                             # noqa: E402, F401
