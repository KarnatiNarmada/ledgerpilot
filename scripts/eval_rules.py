"""Measure the matching rules against the answer key. No API calls, no cost.

It feeds each invoice's correct answer file (perfect extraction) into the
rules, so this measures the matching logic on its own. Later, the same
evaluation runs on Claude's extracted data to measure the whole pipeline.

Run: python -m scripts.eval_rules
In CI: python -m scripts.eval_rules --strict   (fails the build on any miss or false flag)
"""
import argparse
import csv
from collections import Counter
from pathlib import Path

from app.matching import check_invoice
from app.schemas import ExtractedInvoice


def main(invoice_dir: str, labels_path: str, strict: bool = False) -> None:
    rows = list(csv.DictReader(open(labels_path)))
    caught, planted = Counter(), Counter()
    false_flags = false_approvals = wrong = 0

    for row in rows:
        inv = ExtractedInvoice.model_validate_json(Path(invoice_dir, f"{row['invoice_file']}.json").read_text())
        found = {f.type for f in check_invoice(inv)}
        expected = row["expected_exception"]
        if expected == "none":
            if found:
                false_flags += 1
                print(f"FALSE FLAG  {row['invoice_file']}: {sorted(found)}")
        else:
            planted[expected] += 1
            if expected in found:
                caught[expected] += 1
            elif not found:
                false_approvals += 1
                print(f"MISSED      {row['invoice_file']}: expected {expected}, found nothing")
            else:
                wrong += 1
                print(f"WRONG TYPE  {row['invoice_file']}: expected {expected}, found {sorted(found)}")

    clean = sum(1 for r in rows if r["expected_exception"] == "none")
    print(f"\nInvoices: {len(rows)} ({clean} clean, {sum(planted.values())} with planted errors)")
    for t in sorted(planted):
        print(f"  {t:20s} caught {caught[t]}/{planted[t]}")
    print(f"Exception recall:  {sum(caught.values())}/{sum(planted.values())}")
    print(f"False flags on clean invoices: {false_flags}/{clean}")
    print(f"False approvals (bad invoice passed as clean): {false_approvals}")
    if strict and (false_flags or false_approvals or wrong):
        raise SystemExit("Rules regression: see the lines above.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--invoices", default="data/sample_invoices")
    ap.add_argument("--labels", default="data/labels.csv")
    ap.add_argument("--strict", action="store_true", help="exit with an error on any miss or false flag")
    a = ap.parse_args()
    main(a.invoices, a.labels, a.strict)
