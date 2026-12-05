"""Payment gateway adapter — Razorpay / PayU.

Creates payment links and verifies webhook signatures.

Config keys:
    provider    — "razorpay" | "payu"
    key_id      — Razorpay key_id OR PayU merchant key
    key_secret  — Razorpay key_secret OR PayU salt
"""

from __future__ import annotations

import hashlib
import hmac
import json
import urllib.request

from integrations import IntegrationBase, registry


class PaymentGatewayAdapter(IntegrationBase):
    name = "payment_gateway"
    category = "payments"
    display_name = "Payment Gateway"

    def is_configured(self) -> bool:
        cfg = self._get_config()
        return bool(cfg.get("key_id") and cfg.get("key_secret") and cfg.get("provider"))

    def test_connection(self) -> tuple[bool, str]:
        if not self.is_configured():
            return False, "key_id, key_secret, and provider required"
        cfg = self._get_config()
        if cfg["provider"] == "razorpay":
            try:
                import base64
                token = base64.b64encode(
                    f"{cfg['key_id']}:{cfg['key_secret']}".encode()
                ).decode()
                req = urllib.request.Request(
                    "https://api.razorpay.com/v1/payments?count=1",
                    headers={"Authorization": f"Basic {token}"},
                )
                with urllib.request.urlopen(req, timeout=5):
                    pass
                return True, "Razorpay credentials valid"
            except Exception as exc:
                return False, str(exc)
        return True, f"{cfg['provider']} configured (no live test)"

    def create_payment_link(
        self, amount: float, invoice_number: str, customer_name: str = "", customer_phone: str = ""
    ) -> tuple[bool, str]:
        """Return (success, payment_link_url or error_message)."""
        if not self.is_configured():
            return False, "Payment gateway not configured"
        cfg = self._get_config()
        if cfg["provider"] == "razorpay":
            return self._razorpay_create_link(cfg, amount, invoice_number, customer_name, customer_phone)
        return False, f"Unsupported provider: {cfg['provider']}"

    def _razorpay_create_link(
        self, cfg: dict, amount: float, invoice_number: str, name: str, phone: str
    ) -> tuple[bool, str]:
        try:
            import base64
            token = base64.b64encode(f"{cfg['key_id']}:{cfg['key_secret']}".encode()).decode()
            payload = json.dumps({
                "amount": int(amount * 100),  # paise
                "currency": "INR",
                "description": f"Invoice {invoice_number}",
                "customer": {"name": name, "contact": phone} if name or phone else {},
                "notify": {"sms": bool(phone), "email": False},
                "reminder_enable": True,
                "callback_url": "",
                "callback_method": "get",
            }).encode()
            req = urllib.request.Request(
                "https://api.razorpay.com/v1/payment_links",
                data=payload,
                headers={
                    "Authorization": f"Basic {token}",
                    "Content-Type": "application/json",
                },
            )
            with urllib.request.urlopen(req, timeout=10) as r:
                data = json.loads(r.read())
            return True, data.get("short_url", data.get("id", ""))
        except Exception as exc:
            return False, str(exc)

    def verify_signature(self, payment_id: str, order_id: str, signature: str) -> bool:
        """Verify Razorpay webhook/redirect signature."""
        cfg = self._get_config()
        if cfg.get("provider") != "razorpay":
            return False
        expected = hmac.new(
            cfg["key_secret"].encode(),
            f"{order_id}|{payment_id}".encode(),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)

    def configure(self, provider: str, key_id: str, key_secret: str) -> None:
        self._save_config({"provider": provider, "key_id": key_id, "key_secret": key_secret})


registry.register(PaymentGatewayAdapter())
