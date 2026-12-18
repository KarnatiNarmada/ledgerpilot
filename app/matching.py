"""The rules an AP clerk applies to every invoice, written as plain Python.

Given an extracted invoice, check it against the ledger and return a list of
findings. An empty list means the invoice is clean and can go to approval.

Checks, in the order a clerk would do them:
0. Safety: does the invoice contain instructions aimed at an AI? Always review.
1. Math: do the line totals, subtotal, tax, and total add up?
2. Vendor: is the vendor in the vendor master?
3. Duplicate: has this invoice number already been posted for this vendor?
4. Purchase order: does the PO on the invoice exist?
5. Three-way match: for each line, is the price within tolerance of the PO,
   and was at least the billed quantity actually received?

These rules never call the LLM. Later, the agent calls them as tools, so the
decision about money is always made by tested code, not by a model's guess.
"""
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import GoodsReceipt, Invoice, POLine, PurchaseOrder, Vendor
from app.schemas import ExtractedInvoice, arithmetic_issues

PRICE_TOLERANCE = Decimal("0.02")  # 2%: small rounding differences pass automatically


@dataclass
class Finding:
    type: str    # math_error, unknown_vendor, duplicate_invoice, missing_po, price_mismatch, quantity_mismatch
    reason: str  # plain English, shown to the AP clerk


def find_vendor(db, inv: ExtractedInvoice) -> Vendor | None:
    """Match by tax ID first (most reliable), then by exact name."""
    if inv.vendor_tax_id:
        v = db.scalar(select(Vendor).where(Vendor.tax_id == inv.vendor_tax_id))
        if v:
            return v
    return db.scalar(select(Vendor).where(func.lower(Vendor.name) == inv.vendor_name.strip().lower()))


def check_invoice(inv: ExtractedInvoice) -> list[Finding]:
    findings = [Finding("math_error", issue) for issue in arithmetic_issues(inv)]
    for text in inv.suspicious_text:
        findings.append(Finding("suspicious_instruction", f"The invoice contains instructions aimed at an AI: \"{text}\""))

    with SessionLocal() as db:
        vendor = find_vendor(db, inv)
        if vendor is None:
            findings.append(Finding("unknown_vendor", f"Vendor '{inv.vendor_name}' is not in the vendor master."))

        posted = db.scalars(
            select(Invoice).where(Invoice.invoice_number == inv.invoice_number, Invoice.status == "posted")
        ).all()
        if vendor is not None:
            posted = [p for p in posted if p.vendor_id == vendor.vendor_id]
        if posted:
            findings.append(Finding("duplicate_invoice",
                                    f"Invoice {inv.invoice_number} was already posted (invoice id {posted[0].invoice_id})."))

        if not inv.po_number:
            findings.append(Finding("missing_po", "The invoice has no purchase order number."))
            return findings
        po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == inv.po_number))
        if po is None:
            findings.append(Finding("missing_po", f"Purchase order {inv.po_number} does not exist in the ledger."))
            return findings

        po_lines = sorted(po.lines, key=lambda l: l.line_no)
        if len(po_lines) != len(inv.line_items):
            findings.append(Finding("quantity_mismatch",
                                    f"The invoice has {len(inv.line_items)} lines but PO {po.po_number} has {len(po_lines)}."))
            return findings

        for n, (line, pol) in enumerate(zip(inv.line_items, po_lines), start=1):
            if pol.unit_price > 0 and abs(line.unit_price - pol.unit_price) / pol.unit_price > PRICE_TOLERANCE:
                pct = (line.unit_price - pol.unit_price) / pol.unit_price * 100
                findings.append(Finding("price_mismatch",
                                        f"Line {n} ({line.description}): billed {line.unit_price} per unit, "
                                        f"PO price is {pol.unit_price} ({pct:+.1f}%)."))
            received = db.scalar(
                select(func.coalesce(func.sum(GoodsReceipt.quantity_received), 0))
                .where(GoodsReceipt.po_line_id == pol.po_line_id)
            )
            if line.quantity > Decimal(received):
                findings.append(Finding("quantity_mismatch",
                                        f"Line {n} ({line.description}): billed {line.quantity}, "
                                        f"but only {received} were received."))
    return findings
