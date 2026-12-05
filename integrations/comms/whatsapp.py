"""WhatsApp Business API adapter.

Sends invoice PDFs to customers via WhatsApp.
Requires a WhatsApp Business API account (Meta Cloud API or a BSP like Interakt, Wati, etc.).

Config keys:
    phone_number_id  — your WhatsApp Business phone number ID
    access_token     — permanent / long-lived token from Meta
    template_name    — approved message template name (default: "invoice_share")
"""

from __future__ import annotations

from integrations import IntegrationBase, registry

_API_URL = "https://graph.facebook.com/v19.0/{phone_number_id}/messages"


class WhatsAppAdapter(IntegrationBase):
    name = "whatsapp"
    category = "comms"
    display_name = "WhatsApp"

    def is_configured(self) -> bool:
        cfg = self._get_config()
        return bool(cfg.get("phone_number_id") and cfg.get("access_token"))

    def test_connection(self) -> tuple[bool, str]:
        if not self.is_configured():
            return False, "phone_number_id and access_token required"
        try:
            import urllib.request, json
            cfg = self._get_config()
            url = f"https://graph.facebook.com/v19.0/{cfg['phone_number_id']}"
            req = urllib.request.Request(
                url,
                headers={"Authorization": f"Bearer {cfg['access_token']}"},
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read())
            return True, f"Connected: {data.get('display_phone_number', 'OK')}"
        except Exception as exc:
            return False, str(exc)

    def send_invoice(
        self,
        phone: str,
        invoice_number: str,
        pdf_url: str | None = None,
        pdf_path: str | None = None,
        customer_name: str = "",
    ) -> tuple[bool, str]:
        """Send invoice notification. Requires either a public pdf_url or pdf_path to upload."""
        if not self.is_configured():
            return False, "WhatsApp not configured"
        # Stub — full implementation needs Meta media upload + template message send
        return False, "Not yet implemented — configure WhatsApp Business API credentials first"

    def send_text(self, phone: str, message: str) -> tuple[bool, str]:
        """Send a plain text message (useful for payment reminders)."""
        if not self.is_configured():
            return False, "WhatsApp not configured"
        try:
            import urllib.request, json
            cfg = self._get_config()
            payload = json.dumps({
                "messaging_product": "whatsapp",
                "to": phone.lstrip("+"),
                "type": "text",
                "text": {"body": message},
            }).encode()
            url = _API_URL.format(phone_number_id=cfg["phone_number_id"])
            req = urllib.request.Request(
                url,
                data=payload,
                headers={
                    "Authorization": f"Bearer {cfg['access_token']}",
                    "Content-Type": "application/json",
                },
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                result = json.loads(resp.read())
            msg_id = result.get("messages", [{}])[0].get("id", "")
            return True, f"Sent (id={msg_id})"
        except Exception as exc:
            return False, str(exc)

    def configure(self, phone_number_id: str, access_token: str, template_name: str = "invoice_share") -> None:
        self._save_config({
            "phone_number_id": phone_number_id,
            "access_token": access_token,
            "template_name": template_name,
        })


registry.register(WhatsAppAdapter())
