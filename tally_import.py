"""
Tally XML import parser.
Supports Tally ERP 9 and Tally Prime export formats.
"""
try:
    import defusedxml.ElementTree as ET
except ImportError:
    import xml.etree.ElementTree as ET  # local files only — XXE risk is acceptable
from datetime import datetime


def _text(el, tag, default=""):
    child = el.find(tag)
    return (child.text or "").strip() if child is not None else default


def _find_text(el, *tags):
    for tag in tags:
        val = el.findtext(f".//{tag}", "")
        if val and val.strip():
            return val.strip()
    return ""


def _parse_tally_date(date_str):
    date_str = (date_str or "").strip()
    if len(date_str) == 8:
        try:
            return datetime.strptime(date_str, "%Y%m%d").strftime("%Y-%m-%d")
        except ValueError:
            pass
    if "-" in date_str or "/" in date_str:
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
            try:
                return datetime.strptime(date_str, fmt).strftime("%Y-%m-%d")
            except ValueError:
                pass
    return ""


def _parse_rate(rate_text):
    """Parse Tally rate strings like '420.00 /Nos' or '420.00/Nos'."""
    rate_text = (rate_text or "").strip()
    if not rate_text:
        return 0.0
    part = rate_text.split("/")[0].strip()
    try:
        return float(part)
    except ValueError:
        return 0.0


def _parse_qty(qty_text):
    """Parse Tally qty strings like ' 1 Nos' or '1.00 Nos'."""
    qty_text = (qty_text or "").strip()
    if not qty_text:
        return 0.0
    parts = qty_text.split()
    try:
        return float(parts[0])
    except (ValueError, IndexError):
        return 0.0


def _parse_amount(amt_text):
    try:
        return abs(float((amt_text or "").strip()))
    except (ValueError, TypeError):
        return 0.0


def _parse_signed_amount(amt_text):
    """Return signed float; Tally uses negative for credit."""
    try:
        return float((amt_text or "").strip())
    except (ValueError, TypeError):
        return 0.0


# ── Tally group → account_type mapping ───────────────────────────────────────

_INCOME_GROUPS = {
    "sales accounts", "direct incomes", "indirect incomes",
    "other income", "income", "revenue",
}
_EXPENSE_GROUPS = {
    "purchase accounts", "direct expenses", "indirect expenses",
    "expenses", "manufacturing expenses", "selling expenses",
}
_ASSET_GROUPS = {
    "fixed assets", "current assets", "cash-in-hand", "bank accounts",
    "loans & advances (asset)", "deposits (asset)", "stock-in-hand",
    "sundry debtors", "investments",
}
_LIABILITY_GROUPS = {
    "current liabilities", "sundry creditors", "loans (liability)",
    "duties & taxes", "provisions", "bank od accounts",
}
_EQUITY_GROUPS = {
    "capital account", "reserves & surplus", "equity", "retained earnings",
}


def _group_to_account_type(parent_grp):
    g = parent_grp.lower().strip()
    for grp in _INCOME_GROUPS:
        if grp in g:
            return "Income"
    for grp in _EXPENSE_GROUPS:
        if grp in g:
            return "Expense"
    for grp in _ASSET_GROUPS:
        if grp in g:
            return "Asset"
    for grp in _LIABILITY_GROUPS:
        if grp in g:
            return "Liability"
    for grp in _EQUITY_GROUPS:
        if grp in g:
            return "Equity"
    return None


# ── Ledger (Client + Vendor) parser ──────────────────────────────────────────

def _parse_ledgers(root):
    """
    Returns (clients, vendors) — each a list of dicts.
    Sundry Debtors → clients; Sundry Creditors → vendors.
    """
    clients = []
    vendors = []
    seen = set()

    for ledger in root.iter("LEDGER"):
        name = (ledger.get("NAME") or _text(ledger, "NAME") or "").strip()
        if not name or name in seen:
            continue

        parent_grp = (_text(ledger, "PARENT") or _find_text(ledger, "PARENT")).lower()

        is_debtor   = "debtor" in parent_grp
        is_creditor = "creditor" in parent_grp

        # Skip non-party ledgers (no group match and no GSTIN)
        if not is_debtor and not is_creditor:
            gstin = _find_text(ledger, "PARTYGSTIN", "GSTIN")
            if not gstin:
                continue

        address_els = ledger.findall(".//ADDRESS")
        address = ", ".join(
            el.text.strip() for el in address_els if el.text and el.text.strip()
        )
        gstin  = _find_text(ledger, "PARTYGSTIN", "GSTIN")
        state  = _text(ledger, "STATENAME")
        email  = _text(ledger, "EMAIL")
        phone  = _find_text(ledger, "LEDPHONE", "PHONE", "MOBILE")

        seen.add(name)
        record = {
            "name": name, "address": address, "gstin": gstin,
            "state": state, "email": email, "phone": phone,
        }
        if is_creditor:
            vendors.append(record)
        else:
            clients.append(record)

    return clients, vendors


# ── Stock Item (Product) parser ───────────────────────────────────────────────

def _parse_stock_items(root):
    items = []
    seen = set()
    for item in root.iter("STOCKITEM"):
        name = (item.get("NAME") or _text(item, "NAME") or "").strip()
        if not name or name in seen:
            continue

        unit = _find_text(item, "BASEUNITS", "ADDITIONALUNITS")
        hsn  = _find_text(item, "HSNCODE")

        gst_rate = 0.0
        for tag in ["IGSTRATE", "TAXRATE", "GSTRATE"]:
            val = item.findtext(f".//{tag}", "")
            if val and val.strip():
                try:
                    gst_rate = float(val.strip())
                    break
                except ValueError:
                    pass

        rate = _parse_rate(_text(item, "OPENINGRATE"))

        seen.add(name)
        items.append({
            "name": name,
            "unit": unit or "pcs",
            "hsn_code": hsn,
            "gst_rate": gst_rate,
            "selling_price": rate,
        })
    return items


# ── Voucher helpers ───────────────────────────────────────────────────────────

def _voucher_type(voucher):
    vtype = (voucher.get("VCHTYPE") or _text(voucher, "VOUCHERTYPENAME") or "").strip()
    return vtype.lower()


def _build_line_items(voucher):
    line_items = []
    for entry in voucher.findall(".//ALLINVENTORYENTRIES.LIST"):
        stock_name = _text(entry, "STOCKITEMNAME")
        if not stock_name:
            continue
        qty   = _parse_qty(_text(entry, "BILLEDQTY") or _text(entry, "ACTUALQTY"))
        rate  = _parse_rate(_text(entry, "RATE"))
        amount = _parse_amount(_text(entry, "AMOUNT"))
        if rate == 0.0 and qty:
            rate = round(amount / qty, 2) if qty else 0.0
        hsn = _find_text(entry, "HSNCODE")

        gst_rate = 18.0
        for tag in ["IGSTRATE", "TAXRATE", "GSTRATE"]:
            val = entry.findtext(f".//{tag}", "")
            if val:
                try:
                    gst_rate = float(val.strip())
                    break
                except ValueError:
                    pass

        unit = ""
        qty_text = _text(entry, "BILLEDQTY") or _text(entry, "ACTUALQTY")
        parts = qty_text.strip().split()
        if len(parts) >= 2:
            unit = parts[-1]

        line_items.append({
            "description": stock_name,
            "hsn_code": hsn,
            "quantity": qty if qty else 1.0,
            "unit": unit or "pcs",
            "unit_price": rate,
            "gst_rate": gst_rate,
        })
    return line_items


def _supply_type_from_ledger_entries(voucher):
    for entry in voucher.findall(".//ALLLEDGERENTRIES.LIST"):
        led = _text(entry, "LEDGERNAME").lower()
        if "cgst" in led or "sgst" in led:
            return "intra"
    return "inter"


def _grand_total_from_ledger(voucher, party_name):
    for entry in voucher.findall(".//ALLLEDGERENTRIES.LIST"):
        led = _text(entry, "LEDGERNAME")
        positive = _text(entry, "ISDEEMEDPOSITIVE")
        if led == party_name or positive == "Yes":
            return _parse_amount(_text(entry, "AMOUNT"))
    return 0.0


# ── Sales Voucher parser ──────────────────────────────────────────────────────

def _parse_vouchers(root):
    vouchers = []
    seen = set()
    for voucher in root.iter("VOUCHER"):
        vtype = _voucher_type(voucher)
        if "sales" not in vtype:
            continue

        inv_no = _text(voucher, "VOUCHERNUMBER")
        if not inv_no or inv_no in seen:
            continue

        date_str  = _text(voucher, "DATE") or _text(voucher, "EFFECTIVEDATE")
        inv_date  = _parse_tally_date(date_str)
        party     = _text(voucher, "PARTYLEDGERNAME")
        line_items = _build_line_items(voucher)

        grand_total = _grand_total_from_ledger(voucher, party)
        if not grand_total:
            grand_total = sum(it["quantity"] * it["unit_price"] for it in line_items)

        supply_type = _supply_type_from_ledger_entries(voucher)

        seen.add(inv_no)
        vouchers.append({
            "invoice_number": inv_no,
            "invoice_date": inv_date,
            "party_name": party,
            "supply_type": supply_type,
            "items": line_items,
            "grand_total": grand_total,
        })
    return vouchers


# ── Purchase Voucher parser ───────────────────────────────────────────────────

def _parse_purchase_vouchers(root):
    purchases = []
    seen = set()
    for voucher in root.iter("VOUCHER"):
        vtype = _voucher_type(voucher)
        if "purchase" not in vtype:
            continue

        bill_no = _text(voucher, "VOUCHERNUMBER")
        if not bill_no or bill_no in seen:
            continue

        date_str  = _text(voucher, "DATE") or _text(voucher, "EFFECTIVEDATE")
        bill_date = _parse_tally_date(date_str)
        party     = _text(voucher, "PARTYLEDGERNAME")
        line_items = _build_line_items(voucher)

        grand_total = _grand_total_from_ledger(voucher, party)
        if not grand_total:
            grand_total = sum(it["quantity"] * it["unit_price"] for it in line_items)

        supply_type = _supply_type_from_ledger_entries(voucher)

        seen.add(bill_no)
        purchases.append({
            "bill_number": bill_no,
            "bill_date": bill_date,
            "party_name": party,
            "supply_type": supply_type,
            "items": line_items,
            "grand_total": grand_total,
        })
    return purchases


# ── Ledger Accounts (Chart of Accounts) parser ───────────────────────────────

def _parse_ledger_accounts(root):
    """
    Parse non-party Tally ledgers (income, expense, asset, liability, equity)
    into ledger_account records with opening balances.
    """
    accounts = []
    seen = set()
    for ledger in root.iter("LEDGER"):
        name = (ledger.get("NAME") or _text(ledger, "NAME") or "").strip()
        if not name or name in seen:
            continue

        parent_grp = (_text(ledger, "PARENT") or _find_text(ledger, "PARENT"))
        account_type = _group_to_account_type(parent_grp)
        if not account_type:
            continue

        # Skip party ledgers (they're handled as clients/vendors)
        if "debtor" in parent_grp.lower() or "creditor" in parent_grp.lower():
            continue

        # Opening balance — Tally stores signed: positive = Dr, negative = Cr
        ob_text = _find_text(ledger, "OPENINGBALANCE")
        ob_amount = _parse_signed_amount(ob_text) if ob_text else 0.0
        # Positive = debit side, negative = credit side
        ob_debit  = max(ob_amount, 0.0)
        ob_credit = max(-ob_amount, 0.0)

        seen.add(name)
        accounts.append({
            "name": name,
            "account_type": account_type,
            "parent_group": parent_grp,
            "ob_debit": ob_debit,
            "ob_credit": ob_credit,
        })
    return accounts


# ── Main entry point ──────────────────────────────────────────────────────────

def parse_tally_xml(filepath):
    """
    Parse a Tally XML export file.
    Returns dict with keys:
      ledgers      - clients (Sundry Debtors)       [list of dicts]
      vendors      - vendors (Sundry Creditors)      [list of dicts]
      stock_items  - products                        [list of dicts]
      vouchers     - sales invoices                  [list of dicts]
      purchases    - purchase bills                  [list of dicts]
      ledger_accounts - chart of accounts            [list of dicts]
    """
    try:
        tree = ET.parse(filepath)
        root = tree.getroot()
    except ET.ParseError as e:
        raise ValueError(f"Invalid XML file: {e}")

    clients, vendors = _parse_ledgers(root)

    return {
        "ledgers":         clients,
        "vendors":         vendors,
        "stock_items":     _parse_stock_items(root),
        "vouchers":        _parse_vouchers(root),
        "purchases":       _parse_purchase_vouchers(root),
        "ledger_accounts": _parse_ledger_accounts(root),
    }
