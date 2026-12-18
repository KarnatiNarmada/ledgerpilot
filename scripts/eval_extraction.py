"""Measure extraction accuracy field by field against the answer files.

Run (uses your API key; with Haiku, 10 invoices should cost only a few cents):
    python -m scripts.eval_extraction --limit 10

Prints accuracy per field and saves every prediction to data/results/ so you
can look at the mistakes. This is your first real number for the README.
"""
import argparse
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from app.extraction import extract_invoice
from app.schemas import ExtractedInvoice, arithmetic_issues

FIELDS = ["vendor_name", "invoice_number", "invoice_date", "po_number", "subtotal", "tax", "total"]


def norm(value):
    """Compare fairly: ignore case and spaces in text, compare numbers as numbers."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value.quantize(Decimal("0.01"))
    return str(value).strip().lower()


def lines_match(pred: ExtractedInvoice, truth: ExtractedInvoice) -> bool:
    if len(pred.line_items) != len(truth.line_items):
        return False
    return all(
        p.quantity == t.quantity and norm(p.unit_price) == norm(t.unit_price) and norm(p.amount) == norm(t.amount)
        for p, t in zip(pred.line_items, truth.line_items)
    )


def main(folder: str, limit: int) -> None:
    files = sorted(Path(folder).glob("*.pdf"))[:limit]
    out_dir = Path("data/results") / datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)

    correct = {f: 0 for f in FIELDS + ["line_items"]}
    tokens_in = tokens_out = 0
    failed = []
    for pdf in files:
        truth = ExtractedInvoice.model_validate_json(pdf.with_suffix(".json").read_text())
        try:
            result = extract_invoice(pdf)
        except Exception as exc:  # one bad invoice must not stop the whole evaluation
            failed.append(pdf.name)
            print(f"FAIL {pdf.name}  {type(exc).__name__}: {str(exc).splitlines()[0]}")
            continue
        pred = result.invoice
        tokens_in += result.input_tokens
        tokens_out += result.output_tokens
        misses = []
        for f in FIELDS:
            if norm(getattr(pred, f)) == norm(getattr(truth, f)):
                correct[f] += 1
            else:
                misses.append(f"{f}: got {getattr(pred, f)!r}, expected {getattr(truth, f)!r}")
        if lines_match(pred, truth):
            correct["line_items"] += 1
        else:
            misses.append("line_items differ")
        (out_dir / f"{pdf.stem}.json").write_text(pred.model_dump_json(indent=2))
        status = "OK " if not misses else "MISS"
        print(f"{status} {pdf.name}  {result.latency_ms} ms  math issues: {len(arithmetic_issues(pred))}")
        for m in misses:
            print(f"     {m}")

    n = len(files)
    print(f"\nFailed to extract: {len(failed)}/{n}" + (f"  {failed}" if failed else ""))
    print(f"Field accuracy on {n} invoices (failures count as wrong):")
    for f, c in correct.items():
        print(f"  {f:15s} {c}/{n}  ({100 * c / n:.0f}%)")
    print(f"Tokens: {tokens_in} in, {tokens_out} out. Check the Console for the exact cost.")
    print(f"Predictions saved to {out_dir}/")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", default="data/sample_invoices")
    ap.add_argument("--limit", type=int, default=10)
    a = ap.parse_args()
    main(a.folder, a.limit)
