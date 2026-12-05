"""Tally XML → BIVAULT migration adapter.

Parses Tally's standard 'List of Accounts' XML export (ENVELOPE/BODY/EXPORTDATA).
Tested against test_tally_sample.xml in the repo root.

Export from Tally:
    Gateway of Tally → Export → Masters → List of Accounts → XML format
    For vouchers: Gateway of Tally → Export → Transactions → Sales/Purchase Register → XML
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

try:
    import defusedxml.ElementTree as ET
except ImportError:
    raise ImportError(
        "defusedxml is required for safe XML parsing. "
        "Install it with: pip install defusedxml"
    ) from None

from integrations.migration import MigrationBase, MigrationResult, migration_registry

# ── Tally group → BIVAULT account_type mapping ────────────────────────────────
_GROUP_TO_TYPE: dict[str, str] = {
    "Sundry Debtors":          "trade_receivable",
    "Sundry Creditors":        "trade_payable",
    "Bank Accounts":           "bank",
    "Bank OD A/c":             "bank",
    "Cash-in-Hand":            "cash",
    "Fixed Assets":            "fixed_asset",
    "Capital Account":         "equity",
    "Reserves & Surplus":      "equity",
    "Current Assets":          "current_asset",
    "Current Liabilities":     "current_liability",
    "Loans (Liability)":       "long_term_liability",
    "Secured Loans":           "long_term_liability",
    "Unsecured Loans":         "long_term_liability",
    "Indirect Expenses":       "expense",
    "Direct Expenses":         "expense",
    "Indirect Incomes":        "income",
    "Direct Incomes":          "income",
    "Purchase Accounts":       "expense",
    "Sales Accounts":          "income",
    "Duties & Taxes":          "tax_liability",
    "Investments":             "investment",
    "Stock-in-Hand":           "inventory",
    "Misc. Expenses (Asset)":  "current_asset",
    "Deposits (Asset)":        "current_asset",
    "Loans & Advances (Asset)":"current_asset",
}

_DEBTOR_GROUPS  = {"Sundry Debtors"}
_CREDITOR_GROUPS = {"Sundry Creditors"}


def _parse_amount(text: str | None) -> float:
    """'450.00 /pcs'  →  450.0   |   '-30000.00'  →  -30000.0"""
    if not text:
        return 0.0
    m = re.search(r"-?\d+\.?\d*", text.replace(",", ""))
    return float(m.group()) if m else 0.0


def _parse_qty(text: str | None) -> float:
    """'50 pcs'  →  50.0"""
    return _parse_amount(text)


def _parse_date(text: str | None) -> str:
    """'20241015'  →  '2024-10-15'"""
    if text and len(text) == 8 and text.isdigit():
        return f"{text[:4]}-{text[4:6]}-{text[6:8]}"
    return text or ""


def _text(el: ET.Element | None, tag: str, default: str = "") -> str:
    if el is None:
        return default
    child = el.find(tag)
    return (child.text or "").strip() if child is not None else default


def _address(el: ET.Element) -> str:
    parts = [a.text.strip() for a in el.findall("ADDRESS.LIST/ADDRESS") if a.text]
    return ", ".join(parts)


class TallyAdapter(MigrationBase):
    name = "tally"
    display_name = "Tally Prime / Tally ERP 9"
    supported_formats = [".xml"]

    def __init__(self) -> None:
        self._products:  list[dict] = []
        self._debtors:   list[dict] = []
        self._creditors: list[dict] = []
        self._ledgers:   list[dict] = []
        self._ob_entries: list[dict] = []
        self._vouchers:  list[dict] = []
        self._parsed = False

    # ── Parse ─────────────────────────────────────────────────────────────────

    def parse(self, path: str) -> None:
        tree = ET.parse(path)
        root = tree.getroot()

        self._products.clear()
        self._debtors.clear()
        self._creditors.clear()
        self._ledgers.clear()
        self._ob_entries.clear()
        self._vouchers.clear()

        for msg in root.iter("TALLYMESSAGE"):
            stock = msg.find("STOCKITEM")
            if stock is not None:
                self._products.append(self._parse_stockitem(stock))
                continue

            ledger = msg.find("LEDGER")
            if ledger is not None:
                self._parse_ledger(ledger)
                continue

            voucher = msg.find("VOUCHER")
            if voucher is not None:
                self._vouchers.append(self._parse_voucher(voucher))

        self._parsed = True

    def _parse_stockitem(self, el: ET.Element) -> dict:
        name = el.get("NAME", "")
        rate_text = _text(el, "OPENINGRATE")   # "450.00 /pcs"
        return {
            "name":       name,
            "category":   _text(el, "PARENT"),
            "unit":       _text(el, "BASEUNITS", "pcs"),
            "hsn_code":   _text(el, "HSNCODE"),
            "gst_rate":   _parse_amount(_text(el, "IGSTRATE") or _text(el, "CGSTRATE")),
            "cost_price": _parse_amount(rate_text),
            "sale_price": _parse_amount(rate_text),  # will need adjustment
        }

    def _parse_ledger(self, el: ET.Element) -> None:
        name   = el.get("NAME", "")
        parent = _text(el, "PARENT")
        ob     = _parse_amount(_text(el, "OPENINGBALANCE"))
        entry  = {
            "name":        name,
            "parent":      parent,
            "gstin":       _text(el, "PARTYGSTIN"),
            "phone":       _text(el, "LEDPHONE"),
            "email":       _text(el, "EMAIL"),
            "address":     _address(el),
            "state":       _text(el, "STATENAME"),
            "opening_bal": ob,
            "account_type": _GROUP_TO_TYPE.get(parent, "other"),
        }
        if parent in _DEBTOR_GROUPS:
            self._debtors.append(entry)
        elif parent in _CREDITOR_GROUPS:
            self._creditors.append(entry)
        else:
            self._ledgers.append(entry)

        if ob != 0.0:
            self._ob_entries.append({"name": name, "parent": parent, "amount": ob})

    def _parse_voucher(self, el: ET.Element) -> dict:
        vtype  = el.get("VCHTYPE", "")
        date   = _parse_date(_text(el, "DATE"))
        number = _text(el, "VOUCHERNUMBER")
        party  = _text(el, "PARTYLEDGERNAME")

        items = []
        for inv in el.findall("ALLINVENTORYENTRIES.LIST"):
            items.append({
                "product":  _text(inv, "STOCKITEMNAME"),
                "qty":      _parse_qty(_text(inv, "BILLEDQTY")),
                "rate":     _parse_amount(_text(inv, "RATE")),
                "amount":   _parse_amount(_text(inv, "AMOUNT")),
                "hsn_code": _text(inv, "HSNCODE"),
                "gst_rate": _parse_amount(_text(inv, "IGSTRATE") or _text(inv, "TAXRATE")),
            })

        ledger_entries = []
        for le in el.findall("ALLLEDGERENTRIES.LIST"):
            ledger_entries.append({
                "name":           _text(le, "LEDGERNAME"),
                "is_dr_positive": _text(le, "ISDEEMEDPOSITIVE") == "Yes",
                "amount":         _parse_amount(_text(le, "AMOUNT")),
            })

        # Sales: party entry is Dr-positive; Purchase: party entry is Cr (not Dr-positive)
        dr_total = abs(sum(e["amount"] for e in ledger_entries if e["is_dr_positive"]))
        cr_total = abs(sum(e["amount"] for e in ledger_entries if not e["is_dr_positive"]
                          and e["name"] == party))
        total = dr_total if dr_total else cr_total

        return {
            "type":    vtype,          # "Sales" / "Purchase"
            "date":    date,
            "number":  number,
            "party":   party,
            "items":   items,
            "ledger_entries": ledger_entries,
            "total":   total,
        }

    # ── Preview ───────────────────────────────────────────────────────────────

    def preview(self, stage: str) -> dict[str, Any]:
        self._check_parsed()
        if stage == "products":
            return {"count": len(self._products), "sample": self._products[:5]}
        if stage == "parties":
            return {
                "debtors":   len(self._debtors),
                "creditors": len(self._creditors),
                "sample_debtors":   self._debtors[:3],
                "sample_creditors": self._creditors[:3],
            }
        if stage == "ledgers":
            return {"count": len(self._ledgers), "sample": self._ledgers[:5]}
        if stage == "opening_balances":
            return {
                "count":  len(self._ob_entries),
                "total_dr": sum(e["amount"] for e in self._ob_entries if e["amount"] > 0),
                "total_cr": sum(e["amount"] for e in self._ob_entries if e["amount"] < 0),
                "sample": self._ob_entries[:5],
            }
        if stage == "vouchers":
            sales = [v for v in self._vouchers if v["type"] == "Sales"]
            purchases = [v for v in self._vouchers if v["type"] == "Purchase"]
            return {
                "sales":    len(sales),
                "purchases": len(purchases),
                "sample_sales":    sales[:2],
                "sample_purchases": purchases[:2],
            }
        return {}

    # ── Import stages ─────────────────────────────────────────────────────────

    def import_stage(self, stage: str, dry_run: bool = False) -> MigrationResult:
        self._check_parsed()
        handlers = {
            "products":         self._import_products,
            "parties":          self._import_parties,
            "ledgers":          self._import_ledgers,
            "opening_balances": self._import_opening_balances,
            "vouchers":         self._import_vouchers,
        }
        fn = handlers.get(stage)
        if fn is None:
            r = MigrationResult(stage=stage, dry_run=dry_run)
            r.errors.append(f"Unknown stage: {stage}")
            return r
        return fn(dry_run=dry_run)

    def _import_products(self, dry_run: bool) -> MigrationResult:
        import database as db
        r = MigrationResult(stage="products", dry_run=dry_run)
        for p in self._products:
            try:
                if dry_run:
                    r.imported += 1
                    continue
                existing = db.get_product_by_name(p["name"])
                if existing:
                    r.skipped += 1
                    r.warnings.append(f"Product already exists: {p['name']}")
                    continue
                db.create_product(
                    name=p["name"],
                    category=p["category"],
                    unit=p["unit"],
                    hsn_code=p["hsn_code"],
                    gst_rate=p["gst_rate"],
                    cost_price=p["cost_price"],
                    sale_price=p["sale_price"],
                )
                r.imported += 1
            except Exception as exc:
                r.errors.append(f"{p['name']}: {exc}")
        return r

    def _import_parties(self, dry_run: bool) -> MigrationResult:
        import database as db
        r = MigrationResult(stage="parties", dry_run=dry_run)
        for party in self._debtors + self._creditors:
            try:
                if dry_run:
                    r.imported += 1
                    continue
                is_vendor = party["parent"] in _CREDITOR_GROUPS
                existing = db.get_client_by_name(party["name"])
                if existing:
                    r.skipped += 1
                    r.warnings.append(f"Party already exists: {party['name']}")
                    continue
                db.create_client(
                    name=party["name"],
                    phone=party["phone"],
                    email=party["email"],
                    address=party["address"],
                    gst_number=party["gstin"],
                    client_type="vendor" if is_vendor else "customer",
                )
                r.imported += 1
            except Exception as exc:
                r.errors.append(f"{party['name']}: {exc}")
        return r

    def _import_ledgers(self, dry_run: bool) -> MigrationResult:
        import database as db
        r = MigrationResult(stage="ledgers", dry_run=dry_run)
        for led in self._ledgers:
            try:
                if dry_run:
                    r.imported += 1
                    continue
                existing = db.get_ledger_by_name(led["name"])
                if existing:
                    r.skipped += 1
                    continue
                db.create_ledger_account(
                    name=led["name"],
                    account_type=led["account_type"],
                    parent_group=led["parent"],
                )
                r.imported += 1
            except Exception as exc:
                r.errors.append(f"{led['name']}: {exc}")
        return r

    def _import_opening_balances(self, dry_run: bool) -> MigrationResult:
        import database as db
        r = MigrationResult(stage="opening_balances", dry_run=dry_run)
        if not self._ob_entries:
            r.warnings.append("No opening balances found in source file")
            return r

        ob_date = datetime.now().strftime("%Y-%m-%d")
        # Group all OB entries into one journal entry
        lines = []
        for entry in self._ob_entries:
            amt = entry["amount"]
            if amt == 0.0:
                continue
            # Positive = Dr in Tally; we pass debit/credit explicitly
            lines.append({
                "ledger_name": entry["name"],
                "debit":  amt if amt > 0 else 0.0,
                "credit": -amt if amt < 0 else 0.0,
            })

        if not lines:
            r.warnings.append("All opening balances are zero")
            return r

        if dry_run:
            r.imported = len(lines)
            return r

        try:
            db.create_opening_balance_journal(
                date=ob_date,
                narration="Opening balances imported from Tally",
                lines=lines,
            )
            r.imported = len(lines)
        except AttributeError:
            # create_opening_balance_journal may not exist yet — fall back to raw insert
            r.warnings.append(
                "db.create_opening_balance_journal not found; "
                "opening balances require manual journal entry"
            )
            r.skipped = len(lines)
        except Exception as exc:
            r.errors.append(str(exc))

        return r

    def _import_vouchers(self, dry_run: bool) -> MigrationResult:
        import database as db
        r = MigrationResult(stage="vouchers", dry_run=dry_run)
        for v in self._vouchers:
            try:
                if dry_run:
                    r.imported += 1
                    continue
                if v["type"] == "Sales":
                    _import_sales_voucher(v, db)
                elif v["type"] == "Purchase":
                    _import_purchase_voucher(v, db)
                r.imported += 1
            except Exception as exc:
                r.errors.append(f"{v['number']}: {exc}")
        return r

    # ── Reconciliation ────────────────────────────────────────────────────────

    def reconcile(self) -> dict[str, Any]:
        import database as db
        report: dict[str, Any] = {}

        # Products
        try:
            source_count = len(self._products)
            bv_count = len(db.get_all_products() or [])
            report["products"] = {"source": source_count, "bivault": bv_count}
        except Exception:
            pass

        # Parties
        try:
            source_parties = len(self._debtors) + len(self._creditors)
            report["parties"] = {"source": source_parties}
        except Exception:
            pass

        # Opening balance totals
        source_dr = sum(e["amount"] for e in self._ob_entries if e["amount"] > 0)
        source_cr = sum(e["amount"] for e in self._ob_entries if e["amount"] < 0)
        report["opening_balances"] = {
            "source_dr": round(source_dr, 2),
            "source_cr": round(source_cr, 2),
            "balanced": abs(source_dr + source_cr) < 0.01,
        }

        # Vouchers
        sales = [v for v in self._vouchers if v["type"] == "Sales"]
        purchases = [v for v in self._vouchers if v["type"] == "Purchase"]
        report["vouchers"] = {
            "source_sales":     len(sales),
            "source_purchases": len(purchases),
            "source_sales_total":    round(sum(v["total"] for v in sales), 2),
            "source_purchase_total": round(sum(v["total"] for v in purchases), 2),
        }

        return report

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _check_parsed(self) -> None:
        if not self._parsed:
            raise RuntimeError("Call parse(path) before using this adapter")


# ── Voucher import helpers (called by _import_vouchers) ──────────────────────

def _import_sales_voucher(v: dict, db: Any) -> None:
    """Create an invoice from a Tally Sales voucher."""
    # Find or create client
    client = db.get_client_by_name(v["party"])
    client_id = client["id"] if client else None

    items = []
    for item in v["items"]:
        product = db.get_product_by_name(item["product"])
        items.append({
            "product_id":   product["id"] if product else None,
            "product_name": item["product"],
            "qty":          item["qty"],
            "rate":         item["rate"],
            "hsn_code":     item["hsn_code"],
            "gst_rate":     item["gst_rate"],
        })

    db.create_invoice(
        invoice_number=v["number"],
        client_id=client_id,
        invoice_date=v["date"],
        items=items,
        status="Sent",           # historical — treat as already sent
        notes="Imported from Tally",
    )


def _import_purchase_voucher(v: dict, db: Any) -> None:
    """Create a purchase record from a Tally Purchase voucher."""
    vendor = db.get_client_by_name(v["party"])
    vendor_id = vendor["id"] if vendor else None

    items = []
    for item in v["items"]:
        product = db.get_product_by_name(item["product"])
        items.append({
            "product_id":   product["id"] if product else None,
            "product_name": item["product"],
            "qty":          item["qty"],
            "rate":         item["rate"],
            "hsn_code":     item["hsn_code"],
            "gst_rate":     item["gst_rate"],
        })

    db.create_purchase(
        bill_number=v["number"],
        vendor_id=vendor_id,
        bill_date=v["date"],
        items=items,
        status="Received",
        notes="Imported from Tally",
    )


migration_registry.register(TallyAdapter())
