"""Human approval and posting: the only code that writes to the general ledger.

The agent can never call anything in this file. A person approves (or rejects)
an invoice, and only then is the journal entry created.

The journal entry for a vendor invoice (what a SunSystems AP posting does):

    Debit   6000 Purchases expense     sum of the invoice lines
    Debit   6050 Sales tax and charges total minus the lines (tax, shipping)
    Credit  2000 Accounts payable      invoice total (what we now owe the vendor)

Debits must equal credits, or nothing is posted.

approve_and_post does everything in ONE database transaction: check the
invoice, write the journal lines, resolve the exceptions, set the status to
"posted", and write the audit log. If any step fails, the database rolls back
and nothing is half-posted.
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select

from app.db import SessionLocal
from app.models import AuditLog, ExceptionRecord, Invoice, InvoiceLine, JournalEntry

EXPENSE = "6000 Purchases expense"
TAX = "6050 Sales tax and charges"
PAYABLE = "2000 Accounts payable"
CENT = Decimal("0.01")

# Problems a note cannot override. Paying the same invoice twice is the classic
# AP loss, and an unreadable invoice has no trustworthy numbers to post.
HARD_BLOCKS = {
    "duplicate_invoice": "it is a duplicate of an invoice that is already posted; reject it instead",
    "extraction_failed": "it could not be read; enter it by hand first",
}


class PostingError(Exception):
    """The invoice cannot be posted; the message says why, in plain English."""


@dataclass
class JournalLine:
    account: str
    debit: Decimal
    credit: Decimal


def build_journal_lines(lines_total: Decimal, invoice_total: Decimal) -> list[JournalLine]:
    lines_total, invoice_total = Decimal(lines_total).quantize(CENT), Decimal(invoice_total).quantize(CENT)
    if invoice_total <= 0:
        raise PostingError("The invoice total is zero or negative; enter the invoice by hand before posting.")
    charges = invoice_total - lines_total
    if charges < 0:
        raise PostingError(f"The line items ({lines_total}) add up to more than the invoice total "
                           f"({invoice_total}); correct the invoice before posting.")
    entry = [JournalLine(EXPENSE, lines_total, Decimal("0"))]
    if charges > 0:
        entry.append(JournalLine(TAX, charges, Decimal("0")))
    entry.append(JournalLine(PAYABLE, Decimal("0"), invoice_total))
    if sum(l.debit for l in entry) != sum(l.credit for l in entry):  # cannot happen, but never post unbalanced
        raise PostingError("The journal entry does not balance.")
    return entry


def propose_journal_entry(invoice_id: int) -> dict:
    """Show the entry that WOULD be posted. Writes nothing."""
    with SessionLocal() as db:
        inv = db.get(Invoice, invoice_id)
        if inv is None:
            raise PostingError(f"Invoice {invoice_id} does not exist.")
        lines_total = sum((l.amount for l in inv.lines), Decimal("0"))
        entry = build_journal_lines(lines_total, inv.total)
    return {"invoice_id": invoice_id, "balanced": True,
            "lines": [{"account": l.account, "debit": str(l.debit), "credit": str(l.credit)} for l in entry]}


def approve_and_post(invoice_id: int, approver: str, note: str | None = None) -> dict:
    """A person approves the invoice; the journal entry is posted in one transaction."""
    approver = (approver or "").strip()
    if not approver:
        raise PostingError("An approver name is required.")

    with SessionLocal.begin() as db:  # commits at the end, rolls back on any error
        inv = db.scalar(select(Invoice).where(Invoice.invoice_id == invoice_id).with_for_update())
        if inv is None:
            raise PostingError(f"Invoice {invoice_id} does not exist.")
        if inv.status == "posted":
            raise PostingError("This invoice is already posted.")
        if inv.status not in ("ready", "needs_review"):
            raise PostingError(f"Only reviewed invoices can be posted; this one is '{inv.status}'.")
        if inv.vendor_id is None:
            raise PostingError("The vendor is not in the vendor master; add the vendor before posting.")

        # Checked live, not just from saved exceptions: two copies of one invoice may both be waiting.
        already_paid = db.scalar(select(Invoice).where(
            Invoice.invoice_number == inv.invoice_number, Invoice.vendor_id == inv.vendor_id,
            Invoice.status == "posted", Invoice.invoice_id != invoice_id))
        if already_paid is not None:
            raise PostingError(f"Cannot post: invoice {inv.invoice_number} from this vendor is already posted "
                               f"(invoice id {already_paid.invoice_id}); reject this copy instead.")

        open_exceptions = list(db.scalars(select(ExceptionRecord).where(
            ExceptionRecord.invoice_id == invoice_id, ExceptionRecord.resolved_at.is_(None))))
        for ex in open_exceptions:
            if ex.type in HARD_BLOCKS:
                raise PostingError(f"Cannot post: {HARD_BLOCKS[ex.type]}. A note cannot override this.")
        if open_exceptions and not (note or "").strip():
            raise PostingError(f"This invoice has {len(open_exceptions)} open exception(s); "
                               "approving it anyway needs a note explaining why.")

        lines_total = sum((l.amount for l in db.scalars(select(InvoiceLine).where(
            InvoiceLine.invoice_id == invoice_id))), Decimal("0"))
        entry = build_journal_lines(lines_total, inv.total)

        now = datetime.now()
        for l in entry:
            db.add(JournalEntry(invoice_id=invoice_id, account=l.account, debit=l.debit, credit=l.credit,
                                posted_by=approver, posted_at=now))
        for ex in open_exceptions:
            ex.resolved_by, ex.resolved_at = approver, now
        previous = inv.status
        inv.status = "posted"
        db.add(AuditLog(invoice_id=invoice_id, step="approved_and_posted", output_json={
            "approver": approver, "note": note, "previous_status": previous,
            "exceptions_resolved": len(open_exceptions),
            "journal": [{"account": l.account, "debit": str(l.debit), "credit": str(l.credit)} for l in entry]}))

    return {"invoice_id": invoice_id, "status": "posted", "approver": approver,
            "journal": [{"account": l.account, "debit": str(l.debit), "credit": str(l.credit)} for l in entry]}


def reject_invoice(invoice_id: int, approver: str, reason: str) -> dict:
    """A person rejects the invoice (for example, to send it back to the vendor). Nothing is posted."""
    approver, reason = (approver or "").strip(), (reason or "").strip()
    if not approver or not reason:
        raise PostingError("Rejecting an invoice needs an approver name and a reason.")
    with SessionLocal.begin() as db:
        inv = db.get(Invoice, invoice_id)
        if inv is None:
            raise PostingError(f"Invoice {invoice_id} does not exist.")
        if inv.status == "posted":
            raise PostingError("A posted invoice cannot be rejected; it would need a reversing entry.")
        previous = inv.status
        inv.status = "rejected"
        db.add(AuditLog(invoice_id=invoice_id, step="rejected",
                        output_json={"approver": approver, "reason": reason, "previous_status": previous}))
    return {"invoice_id": invoice_id, "status": "rejected", "approver": approver, "reason": reason}
