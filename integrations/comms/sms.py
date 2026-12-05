"""SMS adapter — MSG91 / Textlocal / Fast2SMS.

Sends OTPs, payment reminders, and invoice notifications via SMS.

Config keys:
    provider   — "msg91" | "textlocal" | "fast2sms"
    api_key    — provider API key
    sender_id  — 6-char DLT-registered sender ID
    template_id — DLT-registered template ID (MSG91)
"""

from __future__ import annotations

import urllib.parse
import urllib.request
import json

from integrations import IntegrationBase, registry


class SMSAdapter(IntegrationBase):
    name = "sms"
    category = "comms"
    display_name = "SMS"

    def is_configured(self) -> bool:
        cfg = self._get_config()
        return bool(cfg.get("api_key") and cfg.get("provider"))

    def test_connection(self) -> tuple[bool, str]:
        if not self.is_configured():
            return False, "api_key and provider required"
        cfg = self._get_config()
        provider = cfg.get("provider", "")
        if provider == "msg91":
            try:
                req = urllib.request.Request(
                    "https://api.msg91.com/api/v5/account",
                    headers={"authkey": cfg["api_key"]},
                )
                with urllib.request.urlopen(req, timeout=5) as r:
                    data = json.loads(r.read())
                return True, data.get("message", "OK")
            except Exception as exc:
                return False, str(exc)
        return True, f"Provider '{provider}' configured (no live test)"

    def send(self, phone: str, message: str) -> tuple[bool, str]:
        if not self.is_configured():
            return False, "SMS not configured"
        cfg = self._get_config()
        provider = cfg.get("provider", "")
        try:
            if provider == "msg91":
                return self._send_msg91(cfg, phone, message)
            if provider == "fast2sms":
                return self._send_fast2sms(cfg, phone, message)
            return False, f"Unsupported provider: {provider}"
        except Exception as exc:
            return False, str(exc)

    @staticmethod
    def _send_msg91(cfg: dict, phone: str, message: str) -> tuple[bool, str]:
        payload = json.dumps({
            "template_id": cfg.get("template_id", ""),
            "sender": cfg.get("sender_id", "BIVALT"),
            "short_url": "0",
            "mobiles": phone.lstrip("+"),
            "VAR1": message,
        }).encode()
        req = urllib.request.Request(
            "https://api.msg91.com/api/v5/flow/",
            data=payload,
            headers={"authkey": cfg["api_key"], "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read())
        if data.get("type") == "success":
            return True, "Sent"
        return False, data.get("message", "Unknown error")

    @staticmethod
    def _send_fast2sms(cfg: dict, phone: str, message: str) -> tuple[bool, str]:
        params = urllib.parse.urlencode({
            "route": "q",
            "message": message,
            "language": "english",
            "flash": 0,
            "numbers": phone.lstrip("+91"),
        })
        req = urllib.request.Request(
            f"https://www.fast2sms.com/dev/bulkV2?{params}",
            headers={"authorization": cfg["api_key"]},
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read())
        if data.get("return"):
            return True, "Sent"
        return False, str(data.get("message", "Unknown error"))

    def configure(self, provider: str, api_key: str, sender_id: str = "BIVALT", template_id: str = "") -> None:
        self._save_config({
            "provider": provider,
            "api_key": api_key,
            "sender_id": sender_id,
            "template_id": template_id,
        })


registry.register(SMSAdapter())
