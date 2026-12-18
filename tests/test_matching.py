"""Every planted error must be caught, and clean invoices must pass."""
import csv
from pathlib import Path

from app.matching import check_invoice
from app.schemas import ExtractedInvoice
from data_gen import generate_ledger, make_sample_invoices


def test_rules_match_answer_key(tmp_path, monkeypatch):
    monkeypatch.setattr(make_sample_invoices, "OUT_DIR", tmp_path)
    make_sample_invoices.main(count=60, seed=21)
    monkeypatch.setattr(generate_ledger, "LABELS_PATH", tmp_path / "labels.csv")
    generate_ledger.main(str(tmp_path), error_rate=0.5, extra_vendors=5, seed=22)

    for row in csv.DictReader((tmp_path / "labels.csv").open()):
        inv = ExtractedInvoice.model_validate_json(Path(tmp_path, f"{row['invoice_file']}.json").read_text())
        found = {f.type for f in check_invoice(inv)}
        if row["expected_exception"] == "none":
            assert found == set(), f"{row['invoice_file']} falsely flagged: {found}"
        else:
            assert row["expected_exception"] in found, f"{row['invoice_file']} missed {row['expected_exception']}"
