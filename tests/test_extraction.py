"""Tests the extraction plumbing with a fake Claude client, so no API cost."""
import json
from types import SimpleNamespace

from app import extraction
from data_gen import make_sample_invoices


class FakeClient:
    def __init__(self, answer):
        self.answer = answer
        self.sent = None
        self.messages = self

    def create(self, **kwargs):
        self.sent = kwargs
        block = SimpleNamespace(type="tool_use", input=self.answer)
        return SimpleNamespace(content=[block], usage=SimpleNamespace(input_tokens=500, output_tokens=200))


def test_extract_invoice_validates_tool_output(tmp_path, monkeypatch):
    monkeypatch.setattr(make_sample_invoices, "OUT_DIR", tmp_path)
    make_sample_invoices.main(count=1, seed=4)
    truth = json.loads((tmp_path / "sample_001.json").read_text())
    client = FakeClient(truth)

    result = extraction.extract_invoice(tmp_path / "sample_001.pdf", client=client)

    assert result.invoice.invoice_number == truth["invoice_number"]
    assert result.used_pdf_input is False  # text PDF, so the cheap path was used
    assert client.sent["tool_choice"]["name"] == "record_invoice"
    assert "<invoice_document>" in client.sent["messages"][0]["content"]
