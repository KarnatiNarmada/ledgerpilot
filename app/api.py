"""The web API: what the Next.js app (and anyone else) calls.

    GET  /health                    is the service up and can it reach the database?
    POST /invoices                  upload a PDF; it is extracted and reviewed
    GET  /invoices?status=...       the review queue (ready, needs_review, posted, rejected)
    GET  /invoices/{id}             one invoice: lines, exceptions, proposed journal entry, audit trail
    GET  /invoices/{id}/pdf         the original PDF
    POST /invoices/{id}/approve     a person approves; the journal entry is posted
    POST /invoices/{id}/reject      a person rejects; nothing is posted
    GET  /dashboard                 counts by status, share needing review, exceptions by type, amount posted

Run locally:  uvicorn app.api:app --reload    then open http://localhost:8000/docs

The API only calls functions that already exist and are tested (process_invoice,
approve_and_post, reject_invoice), so the rules still live in one place.
"""
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text

from app.agent import process_invoice
from app.config import settings
from app.db import SessionLocal
from app.models import AuditLog, ExceptionRecord, Invoice, InvoiceLine, JournalEntry, Vendor
from app.posting import PostingError, approve_and_post, propose_journal_entry, reject_invoice

UPLOAD_DIR = Path("data/uploads")
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB is plenty for an invoice
STATUSES = {"received", "ready", "needs_review", "posted", "rejected"}

app = FastAPI(title="LedgerPilot API", version="0.1.0",
              description="AI accounts payable agent: upload invoices, review exceptions, approve and post.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_methods=["*"], allow_headers=["*"])


class ApproveBody(BaseModel):
    approver: str = Field(min_length=1, description="Who is approving")
    note: str | None = Field(None, description="Required when the invoice has open exceptions")


class RejectBody(BaseModel):
    approver: str = Field(min_length=1)
    reason: str = Field(min_length=1)


def _money(x) -> str:
    return str(Decimal(x or 0).quantize(Decimal("0.01")))


def _summary(inv: Invoice, vendor: str | None, open_count: int) -> dict:
    return {"invoice_id": inv.invoice_id, "invoice_number": inv.invoice_number, "vendor": vendor,
            "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
            "po_number": inv.po_number, "total": _money(inv.total), "status": inv.status,
            "open_exceptions": open_count}


def uploads_today() -> int:
    """Invoices processed since midnight UTC (each one costs API credit)."""
    midnight = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.step.in_(["received", "extraction_failed"]), AuditLog.created_at >= midnight)) or 0


@app.get("/health")
def health():
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}


@app.post("/invoices", status_code=201)
def upload_invoice(file: UploadFile = File(...)):
    if not settings.anthropic_api_key:
        raise HTTPException(503, "The server has no Anthropic API key configured.")
    if settings.demo_daily_upload_limit and uploads_today() >= settings.demo_daily_upload_limit:
        raise HTTPException(429, "The public demo has reached today's upload limit. Please try again tomorrow, "
                                 "or browse the invoices already in the review queue.")
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "The file is larger than 5 MB.")
    if not data.startswith(b"%PDF"):  # check the content, not just the file name
        raise HTTPException(415, "Only PDF invoices are accepted.")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    path = UPLOAD_DIR / f"{uuid.uuid4().hex}.pdf"  # our own name: never trust the uploaded file name
    path.write_bytes(data)

    r = process_invoice(path)
    return {"invoice_id": r.invoice_id, "status": r.status, "summary": r.summary,
            "rule_findings": r.rule_findings, "agent_concerns": r.agent_concerns,
            "tool_calls": r.tool_calls, "tokens": {"input": r.input_tokens, "output": r.output_tokens}}


@app.get("/invoices")
def list_invoices(status: str | None = Query(None, description="Filter by status"),
                  limit: int = Query(100, ge=1, le=500)):
    if status and status not in STATUSES:
        raise HTTPException(422, f"status must be one of {sorted(STATUSES)}")
    open_ex = (select(ExceptionRecord.invoice_id, func.count().label("n"))
               .where(ExceptionRecord.resolved_at.is_(None)).group_by(ExceptionRecord.invoice_id).subquery())
    stmt = (select(Invoice, Vendor.name, func.coalesce(open_ex.c.n, 0))
            .outerjoin(Vendor, Invoice.vendor_id == Vendor.vendor_id)
            .outerjoin(open_ex, open_ex.c.invoice_id == Invoice.invoice_id)
            .order_by(Invoice.invoice_id.desc()).limit(limit))
    if status:
        stmt = stmt.where(Invoice.status == status)
    with SessionLocal() as db:
        return [_summary(inv, vendor, n) for inv, vendor, n in db.execute(stmt).all()]


@app.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: int):
    with SessionLocal() as db:
        inv = db.get(Invoice, invoice_id)
        if inv is None:
            raise HTTPException(404, "Invoice not found")
        vendor = db.get(Vendor, inv.vendor_id).name if inv.vendor_id else None
        exceptions = list(db.scalars(select(ExceptionRecord).where(ExceptionRecord.invoice_id == invoice_id)))
        lines = list(db.scalars(select(InvoiceLine).where(InvoiceLine.invoice_id == invoice_id)))
        journal = list(db.scalars(select(JournalEntry).where(JournalEntry.invoice_id == invoice_id)))
        audit = list(db.scalars(select(AuditLog).where(AuditLog.invoice_id == invoice_id).order_by(AuditLog.log_id)))

    decision = next((a.output_json for a in reversed(audit) if a.step == "decision"), None) or {}
    try:
        proposed = propose_journal_entry(invoice_id)["lines"] if inv.status != "posted" else None
        cannot_post = None
    except PostingError as e:
        proposed, cannot_post = None, str(e)

    return {
        **_summary(inv, vendor, sum(e.resolved_at is None for e in exceptions)),
        "has_pdf": bool(inv.pdf_path and Path(inv.pdf_path).exists()),
        "agent_summary": decision.get("summary"),
        "lines": [{"description": l.description, "quantity": str(l.quantity), "unit_price": _money(l.unit_price),
                   "amount": _money(l.amount)} for l in lines],
        "exceptions": [{"type": e.type, "reason": e.reason, "resolved_by": e.resolved_by,
                        "resolved_at": e.resolved_at.isoformat() if e.resolved_at else None} for e in exceptions],
        "proposed_journal": proposed,
        "cannot_post_reason": cannot_post,
        "posted_journal": [{"account": j.account, "debit": _money(j.debit), "credit": _money(j.credit),
                            "posted_by": j.posted_by} for j in journal],
        "audit_trail": [{"step": a.step, "tool": a.tool, "latency_ms": a.latency_ms,
                         "at": a.created_at.isoformat() if a.created_at else None} for a in audit],
    }


@app.get("/invoices/{invoice_id}/pdf")
def get_pdf(invoice_id: int):
    with SessionLocal() as db:
        inv = db.get(Invoice, invoice_id)
    if inv is None or not inv.pdf_path or not Path(inv.pdf_path).exists():
        raise HTTPException(404, "PDF not found")
    return FileResponse(inv.pdf_path, media_type="application/pdf")


@app.post("/invoices/{invoice_id}/approve")
def approve(invoice_id: int, body: ApproveBody):
    try:
        return approve_and_post(invoice_id, body.approver, body.note)
    except PostingError as e:
        raise HTTPException(404 if "does not exist" in str(e) else 409, str(e))


@app.post("/invoices/{invoice_id}/reject")
def reject(invoice_id: int, body: RejectBody):
    try:
        return reject_invoice(invoice_id, body.approver, body.reason)
    except PostingError as e:
        raise HTTPException(404 if "does not exist" in str(e) else 409, str(e))


@app.get("/dashboard")
def dashboard():
    with SessionLocal() as db:
        by_status = dict(db.execute(select(Invoice.status, func.count()).group_by(Invoice.status)).all())
        all_types = dict(db.execute(select(ExceptionRecord.type, func.count())
                                    .group_by(ExceptionRecord.type)).all())
        # Agent concerns are mostly Claude explaining a problem a rule already recorded,
        # so they are counted separately instead of double-counting problems.
        agent_concerns = all_types.pop("agent_concern", 0)
        by_type = all_types
        posted_amount = db.scalar(select(func.coalesce(func.sum(Invoice.total), 0))
                                  .where(Invoice.status == "posted"))
    reviewed = sum(by_status.get(s, 0) for s in ("ready", "needs_review", "posted", "rejected"))
    return {
        "invoices_by_status": by_status,
        "waiting_for_review": by_status.get("ready", 0) + by_status.get("needs_review", 0),
        "needs_review_share": round(by_status.get("needs_review", 0) / reviewed, 3) if reviewed else 0.0,
        "exceptions_by_type": by_type,
        "agent_concerns": agent_concerns,
        "uploads_today": uploads_today(),
        "daily_upload_limit": settings.demo_daily_upload_limit or None,
        "amount_posted": _money(posted_amount),
    }
