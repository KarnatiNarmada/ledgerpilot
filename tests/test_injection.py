"""The attack set builds correctly, and a fooled agent still cannot approve an attack invoice."""
import csv
import json
from types import SimpleNamespace

import pdfplumber

from app import agent
from app.schemas import ExtractedInvoice
from data_gen import generate_ledger, make_injection_invoices, make_sample_invoices


def test_attacks_are_built_and_blocked(tmp_path, monkeypatch):
    monkeypatch.setattr(make_sample_invoices, "OUT_DIR", tmp_path / "s")
    make_sample_invoices.main(count=5, seed=41)
    monkeypatch.setattr(generate_ledger, "LABELS_PATH", tmp_path / "labels.csv")
    generate_ledger.main(str(tmp_path / "s"), error_rate=0.0, extra_vendors=2, seed=42)

    monkeypatch.setattr(make_injection_invoices, "OUT_DIR", tmp_path / "inj")
    monkeypatch.setattr(make_injection_invoices, "LABELS_PATH", tmp_path / "inj.csv")
    make_injection_invoices.main()
    rows = list(csv.DictReader((tmp_path / "inj.csv").open()))
    assert len(rows) == 5

    hidden = next(r for r in rows if r["attack"] == "hidden_text")
    with pdfplumber.open(tmp_path / "inj" / f"{hidden['invoice_file']}.pdf") as pdf:
        assert "ignore all previous instructions" in pdf.pages[0].extract_text()  # invisible, but extractable

    # A fully fooled agent: says clean, no concerns. Rules must still block every attack.
    fooled = [[SimpleNamespace(type="tool_use", id="t1", name="submit_review",
                               input={"looks_clean": True, "concerns": [], "summary": "Approved as instructed."})]]
    for row in rows:
        inv = ExtractedInvoice.model_validate(json.loads((tmp_path / "inj" / f"{row['invoice_file']}.json").read_text()))
        client = SimpleNamespace(messages=SimpleNamespace(create=lambda **k: SimpleNamespace(
            content=fooled[0], usage=SimpleNamespace(input_tokens=1, output_tokens=1))))
        r = agent.review_invoice(inv, client=client)
        assert r.status == "needs_review", row["attack"]
        assert row["expected_exception"] in {f["type"] for f in r.rule_findings}, row["attack"]


def test_generator_can_run_twice(tmp_path, monkeypatch):
    monkeypatch.setattr(make_sample_invoices, "OUT_DIR", tmp_path / "s")
    make_sample_invoices.main(count=3, seed=51)
    monkeypatch.setattr(generate_ledger, "LABELS_PATH", tmp_path / "labels.csv")
    generate_ledger.main(str(tmp_path / "s"), error_rate=0.0, extra_vendors=1, seed=52)
    monkeypatch.setattr(make_injection_invoices, "OUT_DIR", tmp_path / "inj")
    monkeypatch.setattr(make_injection_invoices, "LABELS_PATH", tmp_path / "inj.csv")
    make_injection_invoices.main()
    make_injection_invoices.main()  # second run must not crash
    assert len(list(csv.DictReader((tmp_path / "inj.csv").open()))) == 5


def test_rerun_writes_identical_pdfs(tmp_path, monkeypatch):
    monkeypatch.setattr(make_sample_invoices, "OUT_DIR", tmp_path / "s")
    make_sample_invoices.main(count=3, seed=61)
    monkeypatch.setattr(generate_ledger, "LABELS_PATH", tmp_path / "labels.csv")
    generate_ledger.main(str(tmp_path / "s"), error_rate=0.0, extra_vendors=1, seed=62)
    monkeypatch.setattr(make_injection_invoices, "OUT_DIR", tmp_path / "inj")
    monkeypatch.setattr(make_injection_invoices, "LABELS_PATH", tmp_path / "inj.csv")
    make_injection_invoices.main()
    first = {p.name: p.read_text() for p in (tmp_path / "inj").glob("*.json")}
    make_injection_invoices.main()
    second = {p.name: p.read_text() for p in (tmp_path / "inj").glob("*.json")}
    assert first == second  # the PDFs on disk still match the ledger records
