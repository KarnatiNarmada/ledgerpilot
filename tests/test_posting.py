"""Approval and posting: one transaction, balanced entries, no posting without a person."""
from decimal import Decimal

import pytest

from app import agent
from app.db import SessionLocal
from app.matching import check_invoice
from app.models import AuditLog, ExceptionRecord, Invoice, JournalEntry
from app.posting import PostingError, approve_and_post, build_journal_lines, propose_journal_entry, reject_invoice
from tests.test_agent import ScriptedClient, build, honest_script


def reviewed(tmp_path, monkeypatch, kind):
    rows, load = build(tmp_path, monkeypatch)
    row = next(r for r in rows if r["expected_exception"] == kind)
    inv = load(row)
    r = agent.review_invoice(inv, client=ScriptedClient(honest_script(kind == "none")))
    return r, inv


def journal(invoice_id):
    with SessionLocal() as db:
        return list(db.query(JournalEntry).filter_by(invoice_id=invoice_id))


def test_entry_balances_and_splits_tax():
    lines = build_journal_lines(Decimal("100.00"), Decimal("108.25"))
    assert [(l.account[:4], l.debit, l.credit) for l in lines] == [
        ("6000", Decimal("100.00"), 0), ("6050", Decimal("8.25"), 0), ("2000", 0, Decimal("108.25"))]
    with pytest.raises(PostingError):
        build_journal_lines(Decimal("120"), Decimal("100"))  # lines more than the total
    with pytest.raises(PostingError):
        build_journal_lines(Decimal("0"), Decimal("0"))      # unreadable invoice


def test_clean_invoice_posts_once(tmp_path, monkeypatch):
    r, inv = reviewed(tmp_path, monkeypatch, "none")
    assert propose_journal_entry(r.invoice_id)["balanced"]
    assert journal(r.invoice_id) == []  # proposing writes nothing

    out = approve_and_post(r.invoice_id, "narmada")
    entries = journal(r.invoice_id)
    assert out["status"] == "posted"
    assert sum(e.debit for e in entries) == sum(e.credit for e in entries) == inv.total
    with pytest.raises(PostingError, match="already posted"):
        approve_and_post(r.invoice_id, "narmada")
    assert len(journal(r.invoice_id)) == len(entries)  # no double posting

    # once posted, the same invoice arriving again is caught as a duplicate
    assert "duplicate_invoice" in {f.type for f in check_invoice(inv)}


def test_flagged_invoice_needs_a_note(tmp_path, monkeypatch):
    r, _ = reviewed(tmp_path, monkeypatch, "price_mismatch")
    with pytest.raises(PostingError, match="needs a note"):
        approve_and_post(r.invoice_id, "narmada")
    assert journal(r.invoice_id) == []

    approve_and_post(r.invoice_id, "narmada", note="Vendor confirmed the new price by email")
    with SessionLocal() as db:
        assert db.get(Invoice, r.invoice_id).status == "posted"
        open_ex = db.query(ExceptionRecord).filter_by(invoice_id=r.invoice_id, resolved_at=None).count()
        log = db.query(AuditLog).filter_by(invoice_id=r.invoice_id, step="approved_and_posted").one()
    assert open_ex == 0 and log.output_json["note"].startswith("Vendor confirmed")


def test_unknown_vendor_cannot_post(tmp_path, monkeypatch):
    r, _ = reviewed(tmp_path, monkeypatch, "unknown_vendor")
    with SessionLocal() as db:
        vendor_id = db.get(Invoice, r.invoice_id).vendor_id
    assert vendor_id is None  # the vendor is not in the vendor master
    with pytest.raises(PostingError, match="vendor master"):
        approve_and_post(r.invoice_id, "narmada", note="looks fine")
    assert journal(r.invoice_id) == []


def test_reject_and_approver_required(tmp_path, monkeypatch):
    r, _ = reviewed(tmp_path, monkeypatch, "none")
    with pytest.raises(PostingError, match="approver"):
        approve_and_post(r.invoice_id, "  ")
    reject_invoice(r.invoice_id, "narmada", "Wrong cost center, sent back to vendor")
    with pytest.raises(PostingError, match="'rejected'"):
        approve_and_post(r.invoice_id, "narmada")
    assert journal(r.invoice_id) == []


def test_duplicate_can_never_be_posted(tmp_path, monkeypatch):
    r, _ = reviewed(tmp_path, monkeypatch, "duplicate_invoice")
    with pytest.raises(PostingError, match="already posted"):
        approve_and_post(r.invoice_id, "narmada", note="Vendor confirmed price")
    assert journal(r.invoice_id) == []


def test_two_waiting_copies_only_one_posts(tmp_path, monkeypatch):
    rows, load = build(tmp_path, monkeypatch)
    inv = load(next(r for r in rows if r["expected_exception"] == "none"))
    first = agent.review_invoice(inv, client=ScriptedClient(honest_script(True)))
    second = agent.review_invoice(inv, client=ScriptedClient(honest_script(True)))  # same invoice, both "ready"
    approve_and_post(first.invoice_id, "narmada")
    with pytest.raises(PostingError, match="already posted"):
        approve_and_post(second.invoice_id, "narmada")
    assert journal(second.invoice_id) == []
