"""Read-only ledger tools, written once and shared.

The MCP server exposes these to Claude Desktop now, and the agent loop will
call the same functions in Week 2. One set of rules, two ways to reach them.

Every function returns plain dicts and lists (numbers as strings), so the
results can be sent as JSON without losing cents to floating point.
"""
from decimal import Decimal

from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import GoodsReceipt, Invoice, POLine, PurchaseOrder, Vendor


def _money(x) -> str:
    return str(Decimal(x or 0).quantize(Decimal("0.01")))


def search_vendors(name: str, limit: int = 10) -> list[dict]:
    """Find vendors whose name contains the given text (case-insensitive)."""
    with SessionLocal() as db:
        rows = db.scalars(
            select(Vendor).where(Vendor.name.ilike(f"%{name}%")).order_by(Vendor.name).limit(limit)
        ).all()
        return [{"vendor_id": v.vendor_id, "name": v.name, "tax_id": v.tax_id,
                 "payment_terms_days": v.payment_terms_days, "status": v.status} for v in rows]


def get_purchase_order(po_number: str) -> dict | None:
    """A purchase order with each line's ordered and received quantities."""
    with SessionLocal() as db:
        po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == po_number))
        if po is None:
            return None
        vendor = db.get(Vendor, po.vendor_id)
        lines = []
        for line in sorted(po.lines, key=lambda l: l.line_no):
            received = db.scalar(
                select(func.coalesce(func.sum(GoodsReceipt.quantity_received), 0))
                .where(GoodsReceipt.po_line_id == line.po_line_id)
            )
            lines.append({
                "line_no": line.line_no,
                "item": line.item,
                "quantity_ordered": str(line.quantity),
                "quantity_received": str(received),
                "unit_price": _money(line.unit_price),
                "line_total": _money(line.quantity * line.unit_price),
            })
        total = sum((Decimal(l["line_total"]) for l in lines), Decimal("0"))
        return {"po_number": po.po_number, "vendor": vendor.name, "order_date": po.order_date.isoformat(),
                "status": po.status, "total": _money(total), "lines": lines}


def compare_po_to_receipts(po_number: str) -> dict | None:
    """Lines where what arrived differs from what was ordered."""
    po = get_purchase_order(po_number)
    if po is None:
        return None
    gaps = [
        {**l, "difference": str(Decimal(l["quantity_received"]) - Decimal(l["quantity_ordered"]))}
        for l in po["lines"]
        if Decimal(l["quantity_received"]) != Decimal(l["quantity_ordered"])
    ]
    return {"po_number": po_number, "vendor": po["vendor"], "fully_received": not gaps, "gaps": gaps}


def vendor_spend(vendor_name: str) -> dict:
    """Total value and number of purchase orders for vendors matching a name."""
    with SessionLocal() as db:
        stmt = (
            select(Vendor.name, func.count(func.distinct(PurchaseOrder.po_id)),
                   func.coalesce(func.sum(POLine.quantity * POLine.unit_price), 0))
            .join(PurchaseOrder, PurchaseOrder.vendor_id == Vendor.vendor_id)
            .join(POLine, POLine.po_id == PurchaseOrder.po_id)
            .where(Vendor.name.ilike(f"%{vendor_name}%"))
            .group_by(Vendor.name)
            .order_by(Vendor.name)
        )
        rows = db.execute(stmt).all()
        return {"query": vendor_name,
                "vendors": [{"vendor": n, "purchase_orders": c, "total_ordered": _money(t)} for n, c, t in rows]}


def find_posted_invoice(invoice_number: str, vendor_name: str | None = None) -> list[dict]:
    """Invoices already POSTED with this number: the duplicate check.

    Only posted invoices count. Invoices still in review (including the one
    being reviewed right now) are not duplicates of themselves.
    """
    with SessionLocal() as db:
        stmt = select(Invoice, Vendor.name).outerjoin(Vendor, Vendor.vendor_id == Invoice.vendor_id).where(
            Invoice.invoice_number == invoice_number, Invoice.status == "posted"
        )
        if vendor_name:
            stmt = stmt.where(Vendor.name.ilike(f"%{vendor_name}%"))
        return [{"invoice_id": i.invoice_id, "invoice_number": i.invoice_number, "vendor": v,
                 "invoice_date": i.invoice_date.isoformat() if i.invoice_date else None,
                 "total": _money(i.total), "status": i.status} for i, v in db.execute(stmt).all()]


def largest_purchase_orders(limit: int = 10) -> list[dict]:
    """The highest-value purchase orders, for quick overviews."""
    with SessionLocal() as db:
        total = func.sum(POLine.quantity * POLine.unit_price)
        stmt = (
            select(PurchaseOrder.po_number, Vendor.name, total.label("total"))
            .join(Vendor, Vendor.vendor_id == PurchaseOrder.vendor_id)
            .join(POLine, POLine.po_id == PurchaseOrder.po_id)
            .group_by(PurchaseOrder.po_number, Vendor.name)
            .order_by(total.desc())
            .limit(limit)
        )
        return [{"po_number": p, "vendor": v, "total": _money(t)} for p, v, t in db.execute(stmt).all()]
