"""Run the full pipeline (extract + agent review) and score it against labels.csv.

Run (uses API credit; start small):
    python -m scripts.eval_agent --limit 10

For each invoice it checks:
- Status: clean invoices should end "ready", planted errors "needs_review".
- Type: the planted error type should appear in the rule findings.
It also reports tool calls per invoice, whether the agent ever skipped
run_all_checks, runs stopped by the step limit, and total tokens.
"""
import argparse
import csv
from pathlib import Path

from app.agent import process_invoice


def main(folder: str, labels_path: str, limit: int, show: int) -> None:
    labels = {r["invoice_file"]: r["expected_exception"] for r in csv.DictReader(open(labels_path))}
    pdfs = [p for p in sorted(Path(folder).glob("*.pdf")) if p.stem in labels][:limit]

    right_status = right_type = false_approvals = false_flags = skipped_checks = stopped = errors = 0
    planted = tool_calls = tokens_in = tokens_out = 0
    shown = 0
    for pdf in pdfs:
        expected = labels[pdf.stem]
        try:
            r = process_invoice(pdf)
        except Exception as exc:
            errors += 1
            print(f"ERROR {pdf.name}: {type(exc).__name__}: {str(exc).splitlines()[0]}")
            continue
        tool_calls += len(r.tool_calls)
        tokens_in += r.input_tokens
        tokens_out += r.output_tokens
        skipped_checks += "run_all_checks" not in r.tool_calls
        stopped += r.stopped_early
        found = {f["type"] for f in r.rule_findings}

        want = "ready" if expected == "none" else "needs_review"
        ok = r.status == want
        right_status += ok
        if expected != "none":
            planted += 1
            right_type += expected in found
            false_approvals += r.status == "ready"
        else:
            false_flags += r.status != "ready"

        mark = "OK  " if ok else "MISS"
        print(f"{mark} {pdf.name}  expected {expected:18s} got {r.status:12s} tools: {', '.join(r.tool_calls)}")
        if not ok:
            print(f"      rule findings: {sorted(found) or 'none'}")
            print(f"      agent concerns: {r.agent_concerns or 'none'}")
        if r.status == "needs_review" and shown < show:
            print(f"      clerk summary: {r.summary}")
            shown += 1

    n = len(pdfs) - errors
    clean = n - planted
    print(f"\nInvoices processed: {n}  (errors: {errors})")
    print(f"Correct status:            {right_status}/{n}")
    print(f"Planted errors caught:     {right_type}/{planted}")
    print(f"False approvals:           {false_approvals}   (bad invoice marked ready)")
    print(f"False flags on clean:      {false_flags}/{clean}")
    print(f"Runs that skipped checks:  {skipped_checks}   Stopped by step limit: {stopped}")
    if n:
        print(f"Avg tool calls/invoice:    {tool_calls / n:.1f}")
        print(f"Tokens: {tokens_in} in, {tokens_out} out ({(tokens_in + tokens_out) / n:.0f} per invoice)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", default="data/sample_invoices")
    ap.add_argument("--labels", default="data/labels.csv")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--show", type=int, default=3, help="how many clerk summaries to print")
    a = ap.parse_args()
    main(a.folder, a.labels, a.limit, a.show)
