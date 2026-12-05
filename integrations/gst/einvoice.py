"""E-Invoice (IRN) adapter — NIC IRP API via GSP.

Generates Invoice Reference Numbers (IRN) and signed QR codes as mandated
by GST for businesses above the e-invoice threshold.

Config keys:
    gsp         — GSP provider name (e.g. "karvy", "masters_india", "cygnet")
    username    — GSP portal username
    password    — GSP portal password
    gstin       — your business GSTIN
    client_id   — GSP API client_id (if applicable)
    client_secret
"""

from __future__ import annotations

from integrations import IntegrationBase, registry


class EInvoiceAdapter(IntegrationBase):
    name = "einvoice"
    category = "gst"
    display_name = "E-Invoice (IRN)"

    def is_configured(self) -> bool:
        cfg = self._get_config()
        return bool(cfg.get("gstin") and cfg.get("username") and cfg.get("password"))

    def test_connection(self) -> tuple[bool, str]:
        if not self.is_configured():
            return False, "GSTIN, username, and password required"
        return True, "E-Invoice credentials present (sandbox test not implemented)"

    def generate_irn(self, invoice_data: dict) -> tuple[bool, dict]:
        """
        Generate IRN for the given invoice.

        invoice_data keys expected (IRP format):
            Version, TranDtls, DocDtls, SellerDtls, BuyerDtls, ItemList, ValDtls

        Returns (success, {"irn": ..., "SignedQRCode": ..., "AckNo": ...} | {"error": ...})
        """
        if not self.is_configured():
            return False, {"error": "E-Invoice not configured"}
        # Stub — real implementation calls GSP's /eicore/v1.03/Invoice endpoint
        return False, {"error": "E-Invoice API integration not yet implemented. Configure GSP credentials and implement GSP-specific auth flow."}

    def cancel_irn(self, irn: str, reason_code: int, remarks: str = "") -> tuple[bool, str]:
        """
        Cancel an IRN.
        reason_code: 1=Duplicate, 2=Data Entry Mistake, 3=Order Cancelled, 4=Other
        """
        if not self.is_configured():
            return False, "E-Invoice not configured"
        return False, "IRN cancellation not yet implemented"

    def configure(
        self,
        gstin: str,
        username: str,
        password: str,
        gsp: str = "",
        client_id: str = "",
        client_secret: str = "",
    ) -> None:
        self._save_config({
            "gstin": gstin,
            "username": username,
            "password": password,
            "gsp": gsp,
            "client_id": client_id,
            "client_secret": client_secret,
        })


registry.register(EInvoiceAdapter())
