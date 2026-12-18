"""A small command-line review queue, until the web app exists.

    python -m scripts.review_queue list                       # invoices waiting for a person
    python -m scripts.review_queue show 12                    # exceptions + the journal entry it would post
    python -m scripts.review_queue approve 12 --by narmada    # post it (flagged ones also need --note)
    python -m scripts.review_queue reject 12 --by narmada --reason "Wrong price, sent back to vendor"
"""
import argparse

from sqlalchemy import select

from app.db import SessionLocal
from app.models import ExceptionRecord, Invoice, Vendor
from app.posting import PostingError, approve_and_post, propose_journal_entry, reject_invoice


def list_queue():
    with SessionLocal() as db:
        rows = db.execute(select(Invoice, Vendor.name).outerjoin(Vendor, Invoice.vendor_id == Vendor.vendor_id)
                          .where(Invoice.status.in_(["ready", "needs_review"])).order_by(Invoice.invoice_id)).all()
    for inv, vendor in rows:
        print(f"{inv.invoice_id:5d}  {inv.status:12s}  {inv.invoice_number:14s}  {str(inv.total):>10s}  "
              f"{vendor or '(vendor not in master)'}")
    print(f"\n{len(rows)} invoice(s) waiting")


def show(invoice_id):
    with SessionLocal() as db:
        inv = db.get(Invoice, invoice_id)
        if inv is None:
            print("No such invoice"); return
        print(f"Invoice {inv.invoice_number}  status {inv.status}  total {inv.total}  PO {inv.po_number}")
        for ex in db.scalars(select(ExceptionRecord).where(ExceptionRecord.invoice_id == invoice_id)):
            done = f"  (resolved by {ex.resolved_by})" if ex.resolved_at else ""
            print(f"  - {ex.type}: {ex.reason}{done}")
        if inv.status == "posted":
            print("\nAlready posted."); return
    try:
        print("\nJournal entry it would post:")
        for l in propose_journal_entry(invoice_id)["lines"]:
            print(f"  {l['account']:28s} debit {l['debit']:>10s}  credit {l['credit']:>10s}")
    except PostingError as e:
        print(f"  Cannot post: {e}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["list", "show", "approve", "reject"])
    ap.add_argument("invoice_id", type=int, nargs="?")
    ap.add_argument("--by", default="")
    ap.add_argument("--note")
    ap.add_argument("--reason", default="")
    a = ap.parse_args()
    try:
        if a.action == "list":
            list_queue()
        elif a.action == "show":
            show(a.invoice_id)
        elif a.action == "approve":
            print(approve_and_post(a.invoice_id, a.by, a.note))
        else:
            print(reject_invoice(a.invoice_id, a.by, a.reason))
    except PostingError as e:
        print(f"Not done: {e}")
