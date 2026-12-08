"""api/utils/invoice_pdf.py — GST Tax Invoice PDF generator (ReportLab).

Returns bytes; never touches the filesystem.
"""
from __future__ import annotations

import io
from typing import Any
from xml.sax.saxutils import escape as _xe

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# ── Colour palette ─────────────────────────────────────────────────────────────
_DARK  = colors.HexColor("#0F3460")
_MID   = colors.HexColor("#16213E")
_LIGHT = colors.HexColor("#E8F4F8")
_GREY  = colors.HexColor("#64748B")
_RED   = colors.HexColor("#DC2626")
_WHITE = colors.white
_BLACK = colors.black

# ── Re-usable paragraph styles ─────────────────────────────────────────────────
def _style(name: str, **kw) -> ParagraphStyle:
    return ParagraphStyle(name, **kw)


_S_TITLE  = _style("title",  fontSize=14, leading=16, textColor=_DARK,  spaceAfter=0)
_S_BODY   = _style("body",   fontSize=8,  leading=11, textColor=_BLACK)
_S_SMALL  = _style("small",  fontSize=7,  leading=10, textColor=_GREY)
_S_BOLD   = _style("bold",   fontSize=8,  leading=11, textColor=_BLACK,  fontName="Helvetica-Bold")
_S_RIGHT  = _style("right",  fontSize=8,  leading=11, textColor=_BLACK,  alignment=TA_RIGHT)
_S_RBOLD  = _style("rbold",  fontSize=8,  leading=11, textColor=_BLACK,  fontName="Helvetica-Bold", alignment=TA_RIGHT)
_S_CENTER = _style("center", fontSize=8,  leading=11, textColor=_BLACK,  alignment=TA_CENTER)
_S_HDR    = _style("hdr",    fontSize=16, leading=18, textColor=_DARK,   fontName="Helvetica-Bold", alignment=TA_RIGHT)
_S_TAG    = _style("tag",    fontSize=9,  leading=11, textColor=_WHITE,  fontName="Helvetica-Bold", alignment=TA_CENTER)


def _p(text: str, style: ParagraphStyle = _S_BODY) -> Paragraph:
    """Plain text paragraph — user data is XML-escaped before entering ReportLab."""
    return Paragraph(_xe(str(text or "")), style)


def _pr(markup: str, style: ParagraphStyle = _S_BODY) -> Paragraph:
    """Raw markup paragraph — ONLY for trusted literal strings, never user data."""
    return Paragraph(markup, style)


def _fmt(n: float) -> str:
    return f"₹{n:,.2f}"


_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
         "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
         "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _amount_words(amount: float) -> str:
    n = int(round(amount))
    if n == 0:
        return "Zero Rupees Only"

    def _chunk(x: int) -> str:
        if x == 0:
            return ""
        elif x < 20:
            return _ONES[x]
        elif x < 100:
            return _TENS[x // 10] + (" " + _ONES[x % 10] if x % 10 else "")
        else:
            return _ONES[x // 100] + " Hundred" + (" " + _chunk(x % 100) if x % 100 else "")

    parts = []
    crore = n // 10_000_000;  n %= 10_000_000
    lakh  = n // 100_000;     n %= 100_000
    thous = n // 1_000;       n %= 1_000
    hunds = n

    if crore: parts.append(_chunk(crore) + " Crore")
    if lakh:  parts.append(_chunk(lakh)  + " Lakh")
    if thous: parts.append(_chunk(thous) + " Thousand")
    if hunds: parts.append(_chunk(hunds))

    return " ".join(parts) + " Rupees Only"


def generate_invoice_pdf(invoice: dict[str, Any], items: list[dict[str, Any]], firm: dict[str, Any]) -> bytes:
    """Return PDF bytes for a GST Tax Invoice.

    invoice keys: invoice_number, invoice_date, due_date, status, supply_type,
                  subtotal, taxable_value, cgst_amount, sgst_amount, igst_amount,
                  total_amount, notes, client_name, client_address, client_gstin,
                  client_state, client_email, client_phone
    items keys:   description, hsn_code, quantity, unit, unit_price, taxable_value,
                  cgst_rate, cgst_amount, sgst_rate, sgst_amount, igst_rate, igst_amount, total_amount
    firm keys:    firm_name, gstin, address, state, phone, email, trade_name,
                  bank_name, bank_account, bank_ifsc, bank_branch, upi_id, terms
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        rightMargin=12 * mm,
        leftMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
    )
    W = A4[0] - 24 * mm  # usable width

    story: list[Any] = []

    # ── Header: firm info (left) | TAX INVOICE (right) ─────────────────────────
    firm_name  = firm.get("firm_name") or firm.get("trade_name") or "BIVAULT Business"
    firm_gstin = firm.get("gstin") or ""
    firm_addr  = firm.get("address") or ""
    firm_state = firm.get("state") or ""
    firm_phone = firm.get("phone") or ""
    firm_email = firm.get("email") or ""

    left_lines = [
        _p(firm_name, _style("fn", fontSize=13, leading=16, fontName="Helvetica-Bold", textColor=_DARK)),
    ]
    if firm.get("trade_name") and firm["trade_name"] != firm_name:
        left_lines.append(_p(firm["trade_name"], _S_SMALL))
    if firm_addr:
        left_lines.append(_p(firm_addr, _S_SMALL))
    if firm_state:
        left_lines.append(_p(f"State: {firm_state}", _S_SMALL))
    if firm_gstin:
        left_lines.append(_pr(f"GSTIN: <b>{_xe(firm_gstin)}</b>", _S_SMALL))
    if firm_phone:
        left_lines.append(_p(f"Ph: {firm_phone}", _S_SMALL))
    if firm_email:
        left_lines.append(_p(firm_email, _S_SMALL))

    hdr_tbl = Table(
        [[left_lines, _pr("TAX INVOICE", _S_HDR)]],
        colWidths=[W * 0.6, W * 0.4],
    )
    hdr_tbl.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING",  (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING",   (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 0),
    ]))
    story.append(hdr_tbl)
    story.append(Spacer(1, 2 * mm))
    story.append(HRFlowable(width="100%", thickness=1.5, color=_DARK))
    story.append(Spacer(1, 3 * mm))

    # ── Invoice meta + Bill To ─────────────────────────────────────────────────
    inv_no   = invoice.get("invoice_number") or "DRAFT"
    inv_date = invoice.get("invoice_date") or ""
    due_date = invoice.get("due_date") or ""
    status   = (invoice.get("status") or "").upper()

    meta_data = [
        [_p("Invoice No.", _S_BOLD), _p(inv_no, _S_BODY)],
        [_p("Invoice Date", _S_BOLD), _p(inv_date, _S_BODY)],
    ]
    if due_date:
        meta_data.append([_p("Due Date", _S_BOLD), _p(due_date, _S_BODY)])
    if status and status not in ("CONFIRMED", "PAID"):
        meta_data.append([_p("Status", _S_BOLD), _p(status, _S_BODY)])

    client_name  = invoice.get("client_name") or "Walk-in Customer"
    client_addr  = invoice.get("client_address") or ""
    client_gstin = invoice.get("client_gstin") or ""
    client_state = invoice.get("client_state") or ""
    client_email = invoice.get("client_email") or ""
    client_phone = invoice.get("client_phone") or ""

    bill_lines = [_pr("<b>Bill To:</b>", _S_BODY), _pr(f"<b>{_xe(client_name)}</b>", _S_BODY)]
    if client_addr:
        bill_lines.append(_p(client_addr, _S_SMALL))
    if client_state:
        bill_lines.append(_p(f"State: {client_state}", _S_SMALL))
    if client_gstin:
        bill_lines.append(_p(f"GSTIN: {client_gstin}", _S_SMALL))
    if client_phone:
        bill_lines.append(_p(f"Ph: {client_phone}", _S_SMALL))
    if client_email:
        bill_lines.append(_p(client_email, _S_SMALL))

    meta_tbl = Table(
        [[bill_lines, Table(meta_data, colWidths=[W * 0.18, W * 0.27])]],
        colWidths=[W * 0.5, W * 0.5],
    )
    meta_tbl.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING",  (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING",   (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 2),
    ]))
    story.append(meta_tbl)
    story.append(Spacer(1, 4 * mm))

    # ── Items table ────────────────────────────────────────────────────────────
    use_igst = (invoice.get("igst_amount") or 0) > 0

    if use_igst:
        col_headers = ["#", "Description", "HSN", "Qty", "Unit", "Rate",
                       "Taxable", f"IGST", "Total"]
        col_w = [W*0.04, W*0.26, W*0.07, W*0.06, W*0.06, W*0.09, W*0.1, W*0.12, W*0.1]
    else:
        col_headers = ["#", "Description", "HSN", "Qty", "Unit", "Rate",
                       "Taxable", "CGST", "SGST", "Total"]
        col_w = [W*0.04, W*0.22, W*0.07, W*0.05, W*0.06, W*0.09, W*0.1, W*0.1, W*0.1, W*0.08]

    tbl_data = [[_p(h, _style(f"th{i}", fontSize=7, leading=9, fontName="Helvetica-Bold",
                               textColor=_WHITE, alignment=TA_CENTER))
                 for i, h in enumerate(col_headers)]]

    for idx, item in enumerate(items, 1):
        desc    = item.get("description") or ""
        hsn     = item.get("hsn_code") or ""
        qty     = item.get("quantity") or 0
        unit    = item.get("unit") or "pcs"
        rate    = item.get("unit_price") or 0
        taxable = item.get("taxable_value") or 0
        total   = item.get("total_amount") or 0

        if use_igst:
            igst_rate = item.get("igst_rate") or 0
            igst_amt  = item.get("igst_amount") or 0
            row = [
                _p(str(idx), _S_CENTER),
                _p(desc, _S_BODY),
                _p(hsn, _S_CENTER),
                _p(f"{qty:g}", _S_CENTER),
                _p(unit, _S_CENTER),
                _p(f"{rate:,.2f}", _S_RIGHT),
                _p(f"{taxable:,.2f}", _S_RIGHT),
                _p(f"{igst_rate:.0f}%\n{igst_amt:,.2f}", _S_CENTER),
                _p(f"{total:,.2f}", _S_RIGHT),
            ]
        else:
            cgst_rate = item.get("cgst_rate") or 0
            cgst_amt  = item.get("cgst_amount") or 0
            sgst_rate = item.get("sgst_rate") or 0
            sgst_amt  = item.get("sgst_amount") or 0
            row = [
                _p(str(idx), _S_CENTER),
                _p(desc, _S_BODY),
                _p(hsn, _S_CENTER),
                _p(f"{qty:g}", _S_CENTER),
                _p(unit, _S_CENTER),
                _p(f"{rate:,.2f}", _S_RIGHT),
                _p(f"{taxable:,.2f}", _S_RIGHT),
                _p(f"{cgst_rate:.0f}%\n{cgst_amt:,.2f}", _S_CENTER),
                _p(f"{sgst_rate:.0f}%\n{sgst_amt:,.2f}", _S_CENTER),
                _p(f"{total:,.2f}", _S_RIGHT),
            ]
        tbl_data.append(row)

    item_tbl = Table(tbl_data, colWidths=col_w, repeatRows=1)
    item_tbl.setStyle(TableStyle([
        ("BACKGROUND",   (0, 0), (-1, 0), _DARK),
        ("ROWBACKGROUNDS",(0, 1), (-1, -1), [_WHITE, _LIGHT]),
        ("GRID",         (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
        ("LINEBELOW",    (0, 0), (-1, 0), 0.5, _DARK),
        ("VALIGN",       (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING",  (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING",   (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 3),
    ]))
    story.append(item_tbl)
    story.append(Spacer(1, 4 * mm))

    # ── Tax summary + Grand total ──────────────────────────────────────────────
    subtotal   = invoice.get("subtotal") or 0
    taxable_v  = invoice.get("taxable_value") or 0
    cgst_tot   = invoice.get("cgst_amount") or 0
    sgst_tot   = invoice.get("sgst_amount") or 0
    igst_tot   = invoice.get("igst_amount") or 0
    round_off  = invoice.get("round_off") or 0
    grand_tot  = invoice.get("total_amount") or 0

    summary_rows: list[list[Any]] = []
    summary_rows.append([_p("Subtotal", _S_BODY),    _p(_fmt(subtotal), _S_RIGHT)])
    if subtotal != taxable_v:
        disc = subtotal - taxable_v
        summary_rows.append([_p("Discount", _S_BODY), _p(f"–{_fmt(disc)}", _S_RIGHT)])
        summary_rows.append([_p("Taxable", _S_BOLD),  _p(_fmt(taxable_v), _S_RBOLD)])

    if use_igst:
        summary_rows.append([_p("IGST", _S_BODY), _p(_fmt(igst_tot), _S_RIGHT)])
    else:
        summary_rows.append([_p("CGST", _S_BODY),  _p(_fmt(cgst_tot), _S_RIGHT)])
        summary_rows.append([_p("SGST", _S_BODY),  _p(_fmt(sgst_tot), _S_RIGHT)])

    if round_off:
        summary_rows.append([_p("Round Off", _S_BODY), _p(f"{round_off:+.2f}", _S_RIGHT)])

    summary_rows.append([_p("Grand Total", _style("gt", fontSize=10, fontName="Helvetica-Bold",
                                                    textColor=_DARK)),
                          _p(_fmt(grand_tot), _style("gtr", fontSize=10, fontName="Helvetica-Bold",
                                                      textColor=_DARK, alignment=TA_RIGHT))])

    sum_tbl = Table(summary_rows, colWidths=[W * 0.25, W * 0.2])
    sum_tbl.setStyle(TableStyle([
        ("ALIGN",        (0, 0), (-1, -1), "RIGHT"),
        ("VALIGN",       (0, 0), (-1, -1), "MIDDLE"),
        ("LINEABOVE",    (0, -1), (-1, -1), 1.0, _DARK),
        ("LINEBELOW",    (0, -1), (-1, -1), 1.0, _DARK),
        ("BACKGROUND",   (0, -1), (-1, -1), _LIGHT),
        ("LEFTPADDING",  (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING",   (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 2),
    ]))

    words_tbl = Table(
        [[_pr(f"<b>Amount in Words:</b> {_xe(_amount_words(grand_tot))}", _S_BODY)]],
        colWidths=[W * 0.55],
    )
    words_tbl.setStyle(TableStyle([
        ("LEFTPADDING",  (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING",   (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 0),
    ]))

    totals_row = Table(
        [[words_tbl, sum_tbl]],
        colWidths=[W * 0.55, W * 0.45],
    )
    totals_row.setStyle(TableStyle([
        ("VALIGN",       (0, 0), (-1, -1), "TOP"),
        ("ALIGN",        (1, 0), (1, 0),   "RIGHT"),
        ("LEFTPADDING",  (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING",   (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 0),
    ]))
    story.append(totals_row)
    story.append(Spacer(1, 4 * mm))

    # ── Bank details + Notes + Signature ──────────────────────────────────────
    bank_name    = firm.get("bank_name") or ""
    bank_account = firm.get("bank_account") or ""
    bank_ifsc    = firm.get("bank_ifsc") or ""
    bank_branch  = firm.get("bank_branch") or ""
    upi_id       = firm.get("upi_id") or ""
    terms        = firm.get("terms") or ""
    notes        = invoice.get("notes") or ""

    bank_lines: list[Any] = []
    if any([bank_name, bank_account, bank_ifsc]):
        bank_lines.append(_pr("<b>Bank Details:</b>", _S_BODY))
        if bank_name:    bank_lines.append(_p(f"Bank: {bank_name}", _S_SMALL))
        if bank_account: bank_lines.append(_p(f"Account: {bank_account}", _S_SMALL))
        if bank_ifsc:    bank_lines.append(_p(f"IFSC: {bank_ifsc}", _S_SMALL))
        if bank_branch:  bank_lines.append(_p(f"Branch: {bank_branch}", _S_SMALL))
        if upi_id:       bank_lines.append(_p(f"UPI: {upi_id}", _S_SMALL))

    note_lines: list[Any] = []
    if terms:
        note_lines.append(_pr("<b>Terms &amp; Conditions:</b>", _S_BODY))
        note_lines.append(_p(terms, _S_SMALL))
    if notes:
        note_lines.append(_pr("<b>Notes:</b>", _S_BODY))
        note_lines.append(_p(notes, _S_SMALL))

    sig_lines: list[Any] = [
        Spacer(1, 10 * mm),
        HRFlowable(width="80%", thickness=0.5, color=_GREY),
        _pr(f"Authorised Signatory<br/>{_xe(firm_name)}", _S_SMALL),
    ]

    footer_tbl = Table(
        [[bank_lines or [_p("", _S_BODY)], note_lines or [_p("", _S_BODY)], sig_lines]],
        colWidths=[W * 0.33, W * 0.37, W * 0.3],
    )
    footer_tbl.setStyle(TableStyle([
        ("VALIGN",       (0, 0), (-1, -1), "TOP"),
        ("ALIGN",        (2, 0), (2, 0),   "RIGHT"),
        ("LEFTPADDING",  (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING",   (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 0),
    ]))
    story.append(footer_tbl)
    story.append(Spacer(1, 4 * mm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=_GREY))
    story.append(_p("This is a computer-generated invoice.", _style("footer_note",
                     fontSize=7, textColor=_GREY, alignment=TA_CENTER)))

    doc.build(story)
    return buf.getvalue()
