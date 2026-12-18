"""Build the ledger around a folder of invoices, and plant errors on purpose.

Input: a folder of invoice answer files (*.json), either from the backup
generator or converted from DocILE. Each file is one invoice in the
ExtractedInvoice format.

For each invoice this script creates what a real company would already have
in its ERP before the bill arrives: the vendor, the purchase order, and the
goods receipt. For about 30% of invoices it changes the ledger so the invoice
no longer matches, which is exactly what the agent must catch.

Output: the filled database, plus data/labels.csv with the right answer for
every invoice (the exception the agent should raise, or "none").

Run: python -m data_gen.generate_ledger --invoices data/sample_invoices
"""
import argparse
import csv
import json
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from faker import Faker

from app.db import SessionLocal, engine, reset_database
from app.models import Base, GoodsReceipt, Invoice, InvoiceLine, POLine, PurchaseOrder, Vendor
from app.schemas import ExtractedInvoice

ERROR_TYPES = ["price_mismatch", "quantity_mismatch", "unknown_vendor", "missing_po", "duplicate_invoice"]
LABELS_PATH = Path("data/labels.csv")


def choose_error(rng: random.Random, inv: ExtractedInvoice, error_rate: float) -> str:
    if rng.random() >= error_rate:
        return "none"
    options = list(ERROR_TYPES)
    # a quantity mismatch needs at least one line with more than one unit
    if not any(l.quantity > 1 for l in inv.line_items):
        options.remove("quantity_mismatch")
    return rng.choice(options)


def build_for_invoice(db, rng, inv: ExtractedInvoice, error: str, n: int, used_tax_ids: set) -> tuple[str, str]:
    """Create vendor, PO, and receipt for one invoice. Returns (po_number, detail)."""
    detail = ""
    order_date = (inv.invoice_date or date.today()) - timedelta(days=rng.randint(10, 40))

    # 1. Vendor master
    vendor = None
    if error == "unknown_vendor":
        detail = f"Vendor '{inv.vendor_name}' left out of the vendor master"
    else:
        tax_id = inv.vendor_tax_id if inv.vendor_tax_id not in used_tax_ids else None
        if tax_id:
            used_tax_ids.add(tax_id)
        vendor = Vendor(name=inv.vendor_name, tax_id=tax_id, payment_terms_days=30)
        db.add(vendor)
        db.flush()

    po_number = inv.po_number or f"PO-GEN-{n:05d}"
    if error == "missing_po":
        return po_number, f"No purchase order {po_number} exists in the ledger"
    if vendor is None:  # unknown vendor: still create a PO under a placeholder so only one thing is wrong
        vendor = Vendor(name=f"{inv.vendor_name} (old record)", tax_id=None)
        db.add(vendor)
        db.flush()

    # 2. Purchase order that matches the invoice line by line
    po = PurchaseOrder(po_number=po_number, vendor_id=vendor.vendor_id, order_date=order_date)
    db.add(po)
    db.flush()
    price_line = rng.randrange(len(inv.line_items))
    qty_candidates = [i for i, l in enumerate(inv.line_items) if l.quantity > 1]
    qty_line = rng.choice(qty_candidates) if qty_candidates else -1

    for i, line in enumerate(inv.line_items):
        price = line.unit_price
        if error == "price_mismatch" and i == price_line:
            price = (line.unit_price / Decimal("1.08")).quantize(Decimal("0.01"))
            detail = f"Line {i + 1}: PO price {price}, invoice price {line.unit_price} (about 8% higher)"
        pol = POLine(po_id=po.po_id, line_no=i + 1, item=line.description,
                     quantity=line.quantity, unit_price=price)
        db.add(pol)
        db.flush()

        # 3. Goods receipt: what actually arrived
        received = line.quantity
        if error == "quantity_mismatch" and i == qty_line:
            short = max(Decimal("1"), (line.quantity / 5).quantize(Decimal("1")))
            received = line.quantity - short
            detail = f"Line {i + 1}: billed {line.quantity}, received {received}"
        db.add(GoodsReceipt(po_line_id=pol.po_line_id, quantity_received=received,
                            received_date=order_date + timedelta(days=rng.randint(3, 9))))

    # 4. Duplicate: the same invoice was already entered and posted last month
    if error == "duplicate_invoice":
        old = Invoice(vendor_id=vendor.vendor_id, invoice_number=inv.invoice_number,
                      invoice_date=inv.invoice_date, po_number=po_number, total=inv.total, status="posted")
        db.add(old)
        db.flush()
        for line in inv.line_items:
            db.add(InvoiceLine(invoice_id=old.invoice_id, description=line.description,
                               quantity=line.quantity, unit_price=line.unit_price, amount=line.amount))
        detail = f"Invoice {inv.invoice_number} was already posted"
    return po_number, detail


def main(invoice_dir: str, error_rate: float, extra_vendors: int, seed: int) -> None:
    rng = random.Random(seed)
    fake = Faker()
    Faker.seed(seed)
    reset_database()  # fresh tables, built by the Alembic migrations

    files = sorted(Path(invoice_dir).glob("*.json"))
    if not files:
        raise SystemExit(f"No invoice JSON files found in {invoice_dir}")

    rows, used_tax_ids = [], set()
    with SessionLocal() as db:
        for n, f in enumerate(files, start=1):
            inv = ExtractedInvoice.model_validate_json(f.read_text())
            error = choose_error(rng, inv, error_rate)
            po_number, detail = build_for_invoice(db, rng, inv, error, n, used_tax_ids)
            rows.append({"invoice_file": f.stem, "expected_exception": error,
                         "po_number": po_number, "detail": detail})

        # vendors that have nothing to do with these invoices, like a real vendor list
        for _ in range(extra_vendors):
            db.add(Vendor(name=fake.company(), tax_id=None))
        db.commit()

    LABELS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LABELS_PATH.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["invoice_file", "expected_exception", "po_number", "detail"])
        w.writeheader()
        w.writerows(rows)

    counts = {}
    for r in rows:
        counts[r["expected_exception"]] = counts.get(r["expected_exception"], 0) + 1
    print(f"Ledger built for {len(rows)} invoices. Planted: {counts}")
    print(f"Answer key written to {LABELS_PATH}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--invoices", default="data/sample_invoices")
    ap.add_argument("--error-rate", type=float, default=0.3)
    ap.add_argument("--extra-vendors", type=int, default=40)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    main(a.invoices, a.error_rate, a.extra_vendors, a.seed)
