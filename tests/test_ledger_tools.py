"""Builds a small ledger, then checks the tools and the MCP server on it."""
import asyncio
import csv
import json

import pytest

from app import ledger_tools
from data_gen import generate_ledger, make_sample_invoices


@pytest.fixture(scope="module")
def ledger(tmp_path_factory):
    folder = tmp_path_factory.mktemp("inv")
    make_sample_invoices.OUT_DIR = folder
    make_sample_invoices.main(count=25, seed=11)
    generate_ledger.LABELS_PATH = folder / "labels.csv"
    generate_ledger.main(str(folder), error_rate=0.6, extra_vendors=3, seed=12)
    rows = list(csv.DictReader((folder / "labels.csv").open()))
    return folder, rows


def test_quantity_gap_is_found(ledger):
    _, rows = ledger
    row = next(r for r in rows if r["expected_exception"] == "quantity_mismatch")
    result = ledger_tools.compare_po_to_receipts(row["po_number"])
    assert result["fully_received"] is False and len(result["gaps"]) == 1


def test_clean_po_is_fully_received(ledger):
    _, rows = ledger
    row = next(r for r in rows if r["expected_exception"] == "none")
    assert ledger_tools.compare_po_to_receipts(row["po_number"])["fully_received"] is True


def test_missing_po_returns_none(ledger):
    _, rows = ledger
    row = next(r for r in rows if r["expected_exception"] == "missing_po")
    assert ledger_tools.get_purchase_order(row["po_number"]) is None


def test_duplicate_is_found(ledger):
    folder, rows = ledger
    row = next(r for r in rows if r["expected_exception"] == "duplicate_invoice")
    number = json.loads((folder / f"{row['invoice_file']}.json").read_text())["invoice_number"]
    assert ledger_tools.find_posted_invoice(number)[0]["status"] == "posted"


def test_mcp_server_lists_and_calls_tools(ledger):
    from app.mcp_server import server

    tools = asyncio.run(server.list_tools())
    names = {t.name for t in tools}
    assert {"get_purchase_order", "compare_po_to_receipts", "vendor_spend"} <= names
    result = asyncio.run(server.call_tool("largest_purchase_orders", {"limit": 3}))
    assert result is not None
