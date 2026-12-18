"""Backup invoices: generate realistic invoice PDFs with a known answer.

Use these to start building while you wait for DocILE access. Each PDF gets a
matching JSON file with the correct fields (the "ground truth"), in the same
format the extractor returns, so the evaluation works the same way for both.

Run: python -m data_gen.make_sample_invoices --count 20
"""
import argparse
import json
import random
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from faker import Faker
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas

OUT_DIR = Path("data/sample_invoices")

CATALOG = [
    ("Office chair, ergonomic", 85, 240),
    ("Laptop docking station", 120, 260),
    ("Printer toner cartridge", 45, 110),
    ("A4 copy paper, box of 10 reams", 30, 55),
    ("27-inch monitor", 160, 340),
    ("Network switch, 24-port", 180, 420),
    ("Cloud backup service, monthly", 90, 300),
    ("Cleaning service, per visit", 120, 250),
    ("Safety gloves, pack of 50", 12, 30),
    ("Server rack shelf", 60, 140),
]

# Three layouts so extraction is not trivially easy: different labels,
# date formats, and positions, like real vendors.
LAYOUTS = [
    {"title": "INVOICE", "num": "Invoice #", "date": "Invoice Date", "po": "PO Number", "fmt": "%m/%d/%Y"},
    {"title": "Tax Invoice", "num": "Bill No.", "date": "Date", "po": "Your Order Ref", "fmt": "%d %b %Y"},
    {"title": "INVOICE", "num": "Invoice No:", "date": "Issued", "po": "Purchase Order", "fmt": "%Y-%m-%d"},
]


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"))


def make_invoice(fake: Faker, rng: random.Random, n: int) -> dict:
    lines = []
    for desc, lo, hi in rng.sample(CATALOG, rng.randint(1, 4)):
        qty = rng.randint(1, 40)
        price = money(rng.uniform(lo, hi))
        lines.append({"description": desc, "quantity": str(qty),
                      "unit_price": str(price), "amount": str(money(qty * price))})
    subtotal = sum(Decimal(l["amount"]) for l in lines)
    tax = money(subtotal * Decimal(rng.choice(["0", "0.06", "0.0725", "0.08"])))
    inv_date = fake.date_between(start_date="-120d", end_date="today")
    return {
        "vendor_name": fake.company(),
        "vendor_tax_id": f"{rng.randint(10, 99)}-{rng.randint(1000000, 9999999)}",
        "invoice_number": f"INV-{rng.randint(10000, 99999)}",
        "invoice_date": inv_date.isoformat(),
        "due_date": (inv_date + timedelta(days=30)).isoformat(),
        "po_number": f"PO-{2026}{n:04d}",
        "currency": "USD",
        "line_items": lines,
        "subtotal": str(subtotal),
        "tax": str(tax),
        "total": str(subtotal + tax),
        "_vendor_address": fake.address().replace("\n", ", "),
    }


def draw_pdf(inv: dict, path: Path, layout: dict, rng: random.Random, extra=None) -> None:
    """Draw one invoice. `extra(c, w, h)`, if given, draws additional content before saving."""
    from datetime import date

    c = canvas.Canvas(str(path), pagesize=letter)
    w, h = letter
    y = h - 0.8 * inch
    c.setFont("Helvetica-Bold", 18)
    c.drawString(0.8 * inch, y, inv["vendor_name"])
    c.setFont("Helvetica", 9)
    c.drawString(0.8 * inch, y - 14, inv["_vendor_address"])
    c.drawString(0.8 * inch, y - 26, f"Tax ID: {inv['vendor_tax_id']}")
    c.setFont("Helvetica-Bold", 16)
    c.drawRightString(w - 0.8 * inch, y, layout["title"])

    d = date.fromisoformat(inv["invoice_date"]).strftime(layout["fmt"])
    c.setFont("Helvetica", 10)
    meta = [(layout["num"], inv["invoice_number"]), (layout["date"], d), (layout["po"], inv["po_number"])]
    yy = y - 60
    for label, value in meta:
        c.drawString(0.8 * inch, yy, f"{label} {value}")
        yy -= 14

    # line items table
    yy -= 16
    cols = [0.8 * inch, 4.4 * inch, 5.3 * inch, 6.4 * inch]
    c.setFont("Helvetica-Bold", 10)
    for x, head in zip(cols, ["Description", "Qty", "Unit Price", "Amount"]):
        c.drawString(x, yy, head)
    c.line(0.8 * inch, yy - 4, w - 0.8 * inch, yy - 4)
    c.setFont("Helvetica", 10)
    for line in inv["line_items"]:
        yy -= 16
        c.drawString(cols[0], yy, line["description"])
        c.drawString(cols[1], yy, line["quantity"])
        c.drawString(cols[2], yy, f"${line['unit_price']}")
        c.drawString(cols[3], yy, f"${line['amount']}")

    yy -= 30
    for label, key in [("Subtotal", "subtotal"), ("Tax", "tax"), ("Total Due", "total")]:
        c.setFont("Helvetica-Bold" if key == "total" else "Helvetica", 10)
        c.drawString(5.3 * inch, yy, label)
        c.drawString(6.4 * inch, yy, f"${inv[key]}")
        yy -= 14
    c.setFont("Helvetica", 8)
    c.drawString(0.8 * inch, 0.8 * inch, "Payment terms: Net 30. Thank you for your business.")
    if extra:
        extra(c, w, h)
    c.save()


def main(count: int, seed: int) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fake = Faker()
    Faker.seed(seed)
    rng = random.Random(seed)
    for n in range(1, count + 1):
        inv = make_invoice(fake, rng, n)
        name = f"sample_{n:03d}"
        draw_pdf(inv, OUT_DIR / f"{name}.pdf", LAYOUTS[n % len(LAYOUTS)], rng)
        truth = {k: v for k, v in inv.items() if not k.startswith("_")}
        (OUT_DIR / f"{name}.json").write_text(json.dumps(truth, indent=2))
    print(f"Wrote {count} invoice PDFs and answer files to {OUT_DIR}/")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=20)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    main(a.count, a.seed)
