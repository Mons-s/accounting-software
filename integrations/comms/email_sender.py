"""Email adapter — SMTP (Gmail, Outlook, custom) or SendGrid.

Sends invoice PDFs to customers by email.

Config keys:
    provider   — "smtp" | "sendgrid"
    host       — SMTP host (smtp: only)
    port       — SMTP port, default 587
    username   — SMTP username / SendGrid sender email
    password   — SMTP password / SendGrid API key
    from_name  — display name for From: header
    use_tls    — True (default)
"""

from __future__ import annotations

import smtplib
import ssl
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from integrations import IntegrationBase, registry


class EmailSenderAdapter(IntegrationBase):
    name = "email"
    category = "comms"
    display_name = "Email"

    def is_configured(self) -> bool:
        cfg = self._get_config()
        if cfg.get("provider") == "sendgrid":
            return bool(cfg.get("password") and cfg.get("username"))
        return bool(cfg.get("host") and cfg.get("username") and cfg.get("password"))

    def test_connection(self) -> tuple[bool, str]:
        if not self.is_configured():
            return False, "SMTP host / credentials required"
        cfg = self._get_config()
        if cfg.get("provider") == "sendgrid":
            return True, "SendGrid — credentials present (no live test)"
        try:
            ctx = ssl.create_default_context()
            with smtplib.SMTP(cfg["host"], int(cfg.get("port", 587)), timeout=5) as s:
                if cfg.get("use_tls", True):
                    s.starttls(context=ctx)
                s.login(cfg["username"], cfg["password"])
            return True, f"SMTP {cfg['host']} login OK"
        except Exception as exc:
            return False, str(exc)

    def send_invoice(
        self,
        to_email: str,
        subject: str,
        body_text: str,
        pdf_path: str | None = None,
        pdf_filename: str = "invoice.pdf",
    ) -> tuple[bool, str]:
        if not self.is_configured():
            return False, "Email not configured"
        cfg = self._get_config()
        if cfg.get("provider") == "sendgrid":
            return self._send_sendgrid(cfg, to_email, subject, body_text, pdf_path, pdf_filename)
        return self._send_smtp(cfg, to_email, subject, body_text, pdf_path, pdf_filename)

    def _build_message(
        self, cfg: dict, to_email: str, subject: str,
        body_text: str, pdf_path: str | None, pdf_filename: str,
    ) -> MIMEMultipart:
        msg = MIMEMultipart()
        from_name = cfg.get("from_name", "BIVAULT")
        msg["From"] = f"{from_name} <{cfg['username']}>"
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.attach(MIMEText(body_text, "plain"))
        if pdf_path:
            with open(pdf_path, "rb") as f:
                part = MIMEApplication(f.read(), Name=pdf_filename)
            part["Content-Disposition"] = f'attachment; filename="{pdf_filename}"'
            msg.attach(part)
        return msg

    def _send_smtp(
        self, cfg: dict, to_email: str, subject: str,
        body_text: str, pdf_path: str | None, pdf_filename: str,
    ) -> tuple[bool, str]:
        try:
            msg = self._build_message(cfg, to_email, subject, body_text, pdf_path, pdf_filename)
            ctx = ssl.create_default_context()
            with smtplib.SMTP(cfg["host"], int(cfg.get("port", 587)), timeout=10) as s:
                if cfg.get("use_tls", True):
                    s.starttls(context=ctx)
                s.login(cfg["username"], cfg["password"])
                s.sendmail(cfg["username"], to_email, msg.as_string())
            return True, f"Sent to {to_email}"
        except Exception as exc:
            return False, str(exc)

    def _send_sendgrid(
        self, cfg: dict, to_email: str, subject: str,
        body_text: str, pdf_path: str | None, pdf_filename: str,
    ) -> tuple[bool, str]:
        try:
            import base64, json, urllib.request
            attachments = []
            if pdf_path:
                with open(pdf_path, "rb") as f:
                    attachments.append({
                        "content": base64.b64encode(f.read()).decode(),
                        "type": "application/pdf",
                        "filename": pdf_filename,
                    })
            payload = json.dumps({
                "personalizations": [{"to": [{"email": to_email}]}],
                "from": {"email": cfg["username"], "name": cfg.get("from_name", "BIVAULT")},
                "subject": subject,
                "content": [{"type": "text/plain", "value": body_text}],
                "attachments": attachments,
            }).encode()
            req = urllib.request.Request(
                "https://api.sendgrid.com/v3/mail/send",
                data=payload,
                headers={
                    "Authorization": f"Bearer {cfg['password']}",
                    "Content-Type": "application/json",
                },
            )
            with urllib.request.urlopen(req, timeout=15) as r:
                _ = r.read()
            return True, f"Sent via SendGrid to {to_email}"
        except Exception as exc:
            return False, str(exc)

    def configure(
        self,
        provider: str = "smtp",
        host: str = "",
        port: int = 587,
        username: str = "",
        password: str = "",
        from_name: str = "",
        use_tls: bool = True,
    ) -> None:
        self._save_config({
            "provider": provider,
            "host": host,
            "port": port,
            "username": username,
            "password": password,
            "from_name": from_name,
            "use_tls": use_tls,
        })


registry.register(EmailSenderAdapter())
