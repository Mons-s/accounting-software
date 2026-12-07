"""
core/accounting.py — Pure accounting business logic for BIVAULT.

No database connections. No FastAPI. No UI.
All functions are framework-agnostic and fully testable in isolation.

The database layer (database.py) and future FastAPI endpoints (api/)
both import from here, so the rules only have to be right in one place.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# ── Types ─────────────────────────────────────────────────────────────────────

@dataclass
class GSTBreakdown:
    cgst_rate: float
    cgst_amt: float
    sgst_rate: float
    sgst_amt: float
    igst_rate: float
    igst_amt: float
    total_tax: float

    @property
    def is_intra(self) -> bool:
        return self.igst_rate == 0.0


@dataclass
class ComputedItem:
    """An invoice/purchase line item with all GST amounts filled in."""
    description: str
    hsn_code: str
    quantity: float
    unit: str
    unit_price: float
    gst_rate: float
    taxable_value: float
    cgst_rate: float
    cgst_amt: float
    sgst_rate: float
    sgst_amt: float
    igst_rate: float
    igst_amt: float
    total_amt: float
    # optional back-references
    product_id: int | str | None = None
    variant_id: int | str | None = None


@dataclass
class InvoiceTotals:
    subtotal: float
    cgst_total: float
    sgst_total: float
    igst_total: float
    pre_discount: float
    discount_pct: float
    discount_amt: float
    grand_total: float
    computed_items: list[ComputedItem] = field(default_factory=list)


# ── GST calculation ───────────────────────────────────────────────────────────

def calculate_gst(taxable_value: float, gst_rate: float, supply_type: str) -> GSTBreakdown:
    """
    Compute GST amounts for one line item.

    supply_type: "intra" → CGST + SGST (each half of gst_rate)
                 "inter" → IGST (full gst_rate)

    All amounts rounded to 2 decimal places.
    """
    taxable_value = round(float(taxable_value), 2)
    gst_rate = float(gst_rate or 0)

    if supply_type == "intra":
        half = gst_rate / 2
        cgst_amt = round(taxable_value * half / 100, 2)
        sgst_amt = round(taxable_value * half / 100, 2)
        igst_amt = 0.0
        return GSTBreakdown(
            cgst_rate=half,  cgst_amt=cgst_amt,
            sgst_rate=half,  sgst_amt=sgst_amt,
            igst_rate=0.0,   igst_amt=igst_amt,
            total_tax=round(cgst_amt + sgst_amt, 2),
        )
    else:
        igst_amt = round(taxable_value * gst_rate / 100, 2)
        return GSTBreakdown(
            cgst_rate=0.0, cgst_amt=0.0,
            sgst_rate=0.0, sgst_amt=0.0,
            igst_rate=gst_rate, igst_amt=igst_amt,
            total_tax=igst_amt,
        )


# ── Invoice total calculation ─────────────────────────────────────────────────

def calculate_invoice_totals(
    items: list[dict[str, Any]],
    supply_type: str,
    discount_pct: float = 0.0,
) -> InvoiceTotals:
    """
    Compute all totals for a sales invoice from raw line items.

    Each item dict must contain: quantity, unit_price, gst_rate.
    Optional: description, hsn_code, unit, product_id, variant_id.

    Returns InvoiceTotals with a computed_items list that has all GST
    fields filled in — ready to INSERT into invoice_items.
    """
    subtotal = cgst_total = sgst_total = igst_total = 0.0
    computed: list[ComputedItem] = []

    for it in items:
        unit_price = float(it["unit_price"])
        quantity   = float(it["quantity"])
        gst_rate   = float(it.get("gst_rate") or 0)
        taxable    = round(quantity * unit_price, 2)

        gst = calculate_gst(taxable, gst_rate, supply_type)
        total_amt = round(taxable + gst.total_tax, 2)

        subtotal    += taxable
        cgst_total  += gst.cgst_amt
        sgst_total  += gst.sgst_amt
        igst_total  += gst.igst_amt

        computed.append(ComputedItem(
            description  = str(it.get("description", "")),
            hsn_code     = str(it.get("hsn_code") or ""),
            quantity     = quantity,
            unit         = str(it.get("unit") or "pcs"),
            unit_price   = unit_price,
            gst_rate     = gst_rate,
            taxable_value= taxable,
            cgst_rate    = gst.cgst_rate,
            cgst_amt     = gst.cgst_amt,
            sgst_rate    = gst.sgst_rate,
            sgst_amt     = gst.sgst_amt,
            igst_rate    = gst.igst_rate,
            igst_amt     = gst.igst_amt,
            total_amt    = total_amt,
            product_id   = it.get("product_id"),
            variant_id   = it.get("variant_id"),
        ))

    subtotal    = round(subtotal, 2)
    cgst_total  = round(cgst_total, 2)
    sgst_total  = round(sgst_total, 2)
    igst_total  = round(igst_total, 2)
    pre_discount = round(subtotal + cgst_total + sgst_total + igst_total, 2)

    discount_pct = float(discount_pct or 0)
    discount_pct = max(0.0, min(100.0, discount_pct))
    discount_amt = round(pre_discount * discount_pct / 100, 2)
    grand_total  = round(pre_discount - discount_amt, 2)

    return InvoiceTotals(
        subtotal      = subtotal,
        cgst_total    = cgst_total,
        sgst_total    = sgst_total,
        igst_total    = igst_total,
        pre_discount  = pre_discount,
        discount_pct  = discount_pct,
        discount_amt  = discount_amt,
        grand_total   = grand_total,
        computed_items= computed,
    )


# ── Journal entry validation ──────────────────────────────────────────────────

def validate_journal_balance(lines: list[dict[str, Any]]) -> None:
    """
    Raise ValueError if the journal entry lines do not balance (Dr ≠ Cr).

    lines: list of {"account_id": ..., "debit": float, "credit": float}
    Tolerance: 0.01 to absorb floating-point rounding.
    """
    total_dr = sum(float(l.get("debit")  or 0) for l in lines)
    total_cr = sum(float(l.get("credit") or 0) for l in lines)
    if abs(total_dr - total_cr) > 0.01:
        raise ValueError(
            f"Journal not balanced: Dr {total_dr:.2f} ≠ Cr {total_cr:.2f}"
        )


# ── Journal line builders ─────────────────────────────────────────────────────
# These return raw line dicts that the DB layer can INSERT directly.
# account_lookup: callable(code: str) → account_id | None


def build_invoice_journal_lines(
    grand_total: float,
    net_sales: float,
    cgst_total: float,
    sgst_total: float,
    igst_total: float,
    cogs_total: float,
    supply_type: str,
    account_lookup,  # callable(code) → id
) -> list[dict[str, Any]]:
    """
    Return journal lines for a confirmed sales invoice.

      Dr  Accounts Receivable  (grand_total)
      Cr  Sales Revenue        (net_sales = grand_total − taxes)
      Cr  CGST/SGST Payable    (intra supply)
      Cr  IGST Payable         (inter supply)
      Dr  Cost of Goods Sold   (cogs_total, if > 0)
      Cr  Inventory            (cogs_total, if > 0)
    """
    ar    = account_lookup("1001")
    sales = account_lookup("3001")

    lines: list[dict[str, Any]] = [
        {"account_id": ar,    "debit": float(grand_total), "credit": 0.0},
        {"account_id": sales, "debit": 0.0, "credit": float(net_sales)},
    ]

    if supply_type == "intra":
        cgst = account_lookup("2101")
        sgst = account_lookup("2102")
        if cgst and cgst_total:
            lines.append({"account_id": cgst, "debit": 0.0, "credit": float(cgst_total)})
        if sgst and sgst_total:
            lines.append({"account_id": sgst, "debit": 0.0, "credit": float(sgst_total)})
    else:
        igst = account_lookup("2103")
        if igst and igst_total:
            lines.append({"account_id": igst, "debit": 0.0, "credit": float(igst_total)})

    if cogs_total > 0:
        cogs_acct = account_lookup("4010")
        inv_acct  = account_lookup("1004")
        if cogs_acct and inv_acct:
            lines.append({"account_id": cogs_acct, "debit": float(cogs_total), "credit": 0.0})
            lines.append({"account_id": inv_acct,  "debit": 0.0, "credit": float(cogs_total)})

    validate_journal_balance(lines)
    return lines


def build_payment_receipt_journal_lines(
    amount: float,
    payment_mode: str,
    account_lookup,
) -> list[dict[str, Any]]:
    """
    Return journal lines for a customer payment receipt.

      Dr  Cash / Bank
      Cr  Accounts Receivable
    """
    ar       = account_lookup("1001")
    pay_code = "1002" if payment_mode == "Cash" else "1003"
    pay_acct = account_lookup(pay_code)

    lines = [
        {"account_id": pay_acct, "debit": float(amount), "credit": 0.0},
        {"account_id": ar,       "debit": 0.0,  "credit": float(amount)},
    ]
    validate_journal_balance(lines)
    return lines


def build_purchase_journal_lines(
    subtotal: float,
    cgst_total: float,
    sgst_total: float,
    igst_total: float,
    grand_total: float,
    supply_type: str,
    payment_mode: str,
    account_lookup,
) -> list[dict[str, Any]]:
    """
    Return journal lines for a purchase bill.

      Dr  Inventory            (subtotal)
      Dr  Input CGST/SGST/IGST (ITC)
      Cr  Accounts Payable / Cash / Bank  (grand_total)
    """
    inv_acct = account_lookup("1004")
    cr_code  = "1002" if payment_mode == "Cash" else ("1003" if payment_mode == "Bank" else "2001")
    cr_acct  = account_lookup(cr_code)

    lines: list[dict[str, Any]] = [
        {"account_id": inv_acct, "debit": float(subtotal), "credit": 0.0},
    ]

    if supply_type == "intra":
        if cgst_total:
            lines.append({"account_id": account_lookup("1011"), "debit": float(cgst_total), "credit": 0.0})
        if sgst_total:
            lines.append({"account_id": account_lookup("1012"), "debit": float(sgst_total), "credit": 0.0})
    else:
        if igst_total:
            lines.append({"account_id": account_lookup("1013"), "debit": float(igst_total), "credit": 0.0})

    lines.append({"account_id": cr_acct, "debit": 0.0, "credit": float(grand_total)})
    validate_journal_balance(lines)
    return lines


# ── Convenience assertion for tests ──────────────────────────────────────────

def assert_all_entries_balanced(entries: list[dict[str, Any]]) -> None:
    """
    Given a list of {"id", "total_dr", "total_cr"} dicts (e.g. from a DB
    aggregation query), raise AssertionError for any unbalanced entry.
    Used in tests and health-check routes.
    """
    for row in entries:
        diff = abs(float(row["total_dr"]) - float(row["total_cr"]))
        assert diff <= 0.01, (
            f"Journal #{row['id']} unbalanced: "
            f"Dr={row['total_dr']:.2f} Cr={row['total_cr']:.2f}"
        )
