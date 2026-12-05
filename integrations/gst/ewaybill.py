"""E-Way Bill adapter — NIC API via GSP.

Generates and cancels e-way bills for consignments above ₹50,000.

Config keys: same as einvoice (can share GSP credentials).
    gstin, username, password, gsp, client_id, client_secret
"""

from __future__ import annotations

from integrations import IntegrationBase, registry


class EWayBillAdapter(IntegrationBase):
    name = "ewaybill"
    category = "gst"
    display_name = "E-Way Bill"

    def is_configured(self) -> bool:
        cfg = self._get_config()
        return bool(cfg.get("gstin") and cfg.get("username") and cfg.get("password"))

    def test_connection(self) -> tuple[bool, str]:
        if not self.is_configured():
            return False, "GSTIN, username, and password required"
        return True, "E-Way Bill credentials present (sandbox test not implemented)"

    def generate(self, invoice_data: dict) -> tuple[bool, dict]:
        """
        Generate e-way bill for the given invoice.
        Returns (success, {"ewbNo": ..., "ewbDt": ..., "validUpto": ...} | {"error": ...})
        """
        if not self.is_configured():
            return False, {"error": "E-Way Bill not configured"}
        return False, {"error": "E-Way Bill API integration not yet implemented"}

    def cancel(self, ewb_number: str, reason_code: int, remarks: str = "") -> tuple[bool, str]:
        """
        Cancel an e-way bill.
        reason_code: 1=Duplicate, 2=Order Cancelled, 3=Data Entry Mistake, 4=Other
        """
        if not self.is_configured():
            return False, "E-Way Bill not configured"
        return False, "Cancellation not yet implemented"

    def extend_validity(self, ewb_number: str, vehicle_no: str, transporter_id: str = "") -> tuple[bool, str]:
        if not self.is_configured():
            return False, "E-Way Bill not configured"
        return False, "Extension not yet implemented"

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


registry.register(EWayBillAdapter())
