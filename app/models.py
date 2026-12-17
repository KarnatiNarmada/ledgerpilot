"""The nine database tables, written as SQLAlchemy classes.

This is the ledger the agent checks invoices against. It mirrors how an ERP
like SunSystems stores purchasing and AP data: vendors, purchase orders and
their lines, goods receipts, invoices and their lines, plus tables for
exceptions, journal entries, and an audit log.
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

Money = Numeric(12, 2)


class Base(DeclarativeBase):
    pass


class Vendor(Base):
    """Vendor master: the approved list of companies we buy from."""

    __tablename__ = "vendors"
    vendor_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    tax_id: Mapped[str | None] = mapped_column(String(50), unique=True)
    payment_terms_days: Mapped[int] = mapped_column(Integer, default=30)
    status: Mapped[str] = mapped_column(String(20), default="active")


class PurchaseOrder(Base):
    """What we agreed to buy, from whom, before the invoice arrives."""

    __tablename__ = "purchase_orders"
    po_id: Mapped[int] = mapped_column(primary_key=True)
    po_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.vendor_id"))
    order_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="open")
    lines: Mapped[list["POLine"]] = relationship(back_populates="po")


class POLine(Base):
    __tablename__ = "po_lines"
    po_line_id: Mapped[int] = mapped_column(primary_key=True)
    po_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.po_id"))
    line_no: Mapped[int] = mapped_column(Integer)
    item: Mapped[str] = mapped_column(String(300))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    unit_price: Mapped[Decimal] = mapped_column(Money)
    po: Mapped[PurchaseOrder] = relationship(back_populates="lines")


class GoodsReceipt(Base):
    """What the warehouse actually received against a PO line."""

    __tablename__ = "goods_receipts"
    receipt_id: Mapped[int] = mapped_column(primary_key=True)
    po_line_id: Mapped[int] = mapped_column(ForeignKey("po_lines.po_line_id"))
    quantity_received: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    received_date: Mapped[date] = mapped_column(Date)


class Invoice(Base):
    """An invoice once it is in our system (extracted or already posted).

    No unique rule on invoice_number on purpose: catching a duplicate is the
    check_duplicate tool's job, and the database must be able to hold one.
    """

    __tablename__ = "invoices"
    invoice_id: Mapped[int] = mapped_column(primary_key=True)
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("vendors.vendor_id"))
    invoice_number: Mapped[str] = mapped_column(String(100), index=True)
    invoice_date: Mapped[date | None] = mapped_column(Date)
    po_number: Mapped[str | None] = mapped_column(String(50))
    total: Mapped[Decimal] = mapped_column(Money)
    # received -> needs_review / ready -> approved -> posted, or rejected
    status: Mapped[str] = mapped_column(String(20), default="received")
    pdf_path: Mapped[str | None] = mapped_column(String(500))
    lines: Mapped[list["InvoiceLine"]] = relationship(back_populates="invoice")


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"
    line_id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.invoice_id"))
    po_line_id: Mapped[int | None] = mapped_column(ForeignKey("po_lines.po_line_id"))
    description: Mapped[str] = mapped_column(String(300))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    unit_price: Mapped[Decimal] = mapped_column(Money)
    amount: Mapped[Decimal] = mapped_column(Money)
    invoice: Mapped[Invoice] = relationship(back_populates="lines")


class ExceptionRecord(Base):
    """A problem the agent found, waiting for a human."""

    __tablename__ = "exceptions"
    exception_id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.invoice_id"))
    type: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(Text)
    resolved_by: Mapped[str | None] = mapped_column(String(100))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)


class JournalEntry(Base):
    """One debit or credit line posted to the general ledger."""

    __tablename__ = "journal_entries"
    entry_id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.invoice_id"))
    account: Mapped[str] = mapped_column(String(50))
    debit: Mapped[Decimal] = mapped_column(Money, default=0)
    credit: Mapped[Decimal] = mapped_column(Money, default=0)
    posted_by: Mapped[str] = mapped_column(String(100))
    posted_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AuditLog(Base):
    """Every step the agent takes, so anyone can see what happened and why."""

    __tablename__ = "audit_log"
    log_id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.invoice_id"))
    step: Mapped[str] = mapped_column(String(50))
    tool: Mapped[str | None] = mapped_column(String(50))
    input_json: Mapped[dict | None] = mapped_column(JSON)
    output_json: Mapped[dict | None] = mapped_column(JSON)
    model: Mapped[str | None] = mapped_column(String(60))
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 5))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
