"""UPI adapter — QR generation and UTR reconciliation.

Generates UPI deep-links and QR codes for invoice payment.
Reconciles incoming UPI credits by matching UTR numbers.

Config keys:
    vpa         — your UPI VPA / QR address (e.g. shop@ybl)
    payee_name  — displayed name on payer's app
"""

from __future__ import annotations

import urllib.parse

from integrations import IntegrationBase, registry


class UPIAdapter(IntegrationBase):
    name = "upi"
    category = "payments"
    display_name = "UPI"

    def is_configured(self) -> bool:
        cfg = self._get_config()
        return bool(cfg.get("vpa"))

    def test_connection(self) -> tuple[bool, str]:
        if not self.is_configured():
            return False, "UPI VPA not configured"
        return True, f"VPA: {self._get_config()['vpa']}"

    def payment_link(self, amount: float, invoice_number: str, note: str = "") -> str:
        """Return a UPI deep-link URI (upi://pay?...) for the given invoice."""
        cfg = self._get_config()
        params = {
            "pa": cfg["vpa"],
            "pn": cfg.get("payee_name", "BIVAULT"),
            "am": f"{amount:.2f}",
            "cu": "INR",
            "tn": note or f"Invoice {invoice_number}",
        }
        return "upi://pay?" + urllib.parse.urlencode(params)

    def generate_qr(self, amount: float, invoice_number: str) -> bytes | None:
        """Return PNG bytes of a UPI QR code, or None if qrcode library missing."""
        link = self.payment_link(amount, invoice_number)
        try:
            import qrcode, io
            img = qrcode.make(link)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return buf.getvalue()
        except ImportError:
            return None

    def reconcile(self, utr: str, amount: float) -> dict | None:
        """
        Match a UTR to an open invoice.
        Returns the matched invoice dict or None.
        Stub — real implementation queries your bank statement or payment gateway webhooks.
        """
        import database as db
        # Search bank_statement_lines for this UTR
        try:
            with db.get_connection() as conn:
                row = conn.execute(
                    "SELECT * FROM bank_statement_lines WHERE reference LIKE ? AND credit=?",
                    (f"%{utr}%", amount),
                ).fetchone()
            return dict(row) if row else None
        except Exception:
            return None

    def configure(self, vpa: str, payee_name: str = "") -> None:
        self._save_config({"vpa": vpa, "payee_name": payee_name})


registry.register(UPIAdapter())
