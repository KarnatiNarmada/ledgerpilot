import csv
import json
from pathlib import Path

from data_gen import generate_ledger, make_sample_invoices
from app.db import SessionLocal
from app.models import GoodsReceipt, Invoice, PurchaseOrder, Vendor
from app.schemas import ExtractedInvoice, arithmetic_issues


def test_sample_invoices_are_valid_and_add_up(tmp_path, monkeypatch):
    monkeypatch.setattr(make_sample_invoices, "OUT_DIR", tmp_path)
    make_sample_invoices.main(count=10, seed=1)
    files = list(tmp_path.glob("*.json"))
    assert len(files) == 10 and len(list(tmp_path.glob("*.pdf"))) == 10
    for f in files:
        inv = ExtractedInvoice.model_validate_json(f.read_text())
        assert arithmetic_issues(inv) == []


def test_ledger_plants_errors_and_writes_labels(tmp_path, monkeypatch):
    monkeypatch.setattr(make_sample_invoices, "OUT_DIR", tmp_path)
    make_sample_invoices.main(count=30, seed=2)
    labels = tmp_path / "labels.csv"
    monkeypatch.setattr(generate_ledger, "LABELS_PATH", labels)
    generate_ledger.main(str(tmp_path), error_rate=1.0, extra_vendors=5, seed=3)

    rows = list(csv.DictReader(labels.open()))
    assert len(rows) == 30
    assert all(r["expected_exception"] != "none" for r in rows)  # error_rate=1.0

    with SessionLocal() as db:
        po_numbers = {p.po_number for p in db.query(PurchaseOrder)}
        posted = {i.invoice_number for i in db.query(Invoice).filter_by(status="posted")}
        vendor_names = {v.name for v in db.query(Vendor)}
        assert db.query(GoodsReceipt).count() > 0
    for r in rows:
        truth = json.loads((tmp_path / f"{r['invoice_file']}.json").read_text())
        if r["expected_exception"] == "missing_po":
            assert r["po_number"] not in po_numbers
        if r["expected_exception"] == "duplicate_invoice":
            assert truth["invoice_number"] in posted
        if r["expected_exception"] == "unknown_vendor":
            assert truth["vendor_name"] not in vendor_names
