"""Compare three designs on the same invoices: is the agent worth it?

Each invoice is extracted ONCE, then reviewed three ways:

A. Rules only    - extraction + deterministic rules. No agent.
B. Agent always  - extraction + the agent on every invoice (rules still decide).
C. Rules first   - rules decide; the agent is called only when the rules flag
                   something, to investigate and explain it to the clerk.
                   Clean invoices skip the agent entirely.

C is scored from the same runs as A and B (its status is the rules' status,
and its agent cost counts only the invoices the rules flagged), so the
comparison costs one extraction and one agent run per invoice.

Run (uses API credit; roughly 2-3 cents for 25 invoices on Haiku 5.5):
    python -m scripts.compare_designs --limit 20

Prices default to Claude Haiku 5.5 list prices for prompts under 100K tokens
($0.10 input, $0.50 output per million tokens); pass --price-in/--price-out
if you switch models. Results go to data/results/comparison.csv and .md.
"""
import argparse
import csv
import time
from dataclasses import dataclass, field
from pathlib import Path

from app.agent import review_invoice
from app.extraction import extract_invoice
from app.matching import check_invoice

RESULTS = Path("data/results")


@dataclass
class Row:
    """Everything measured for one invoice."""
    invoice: str
    expected: str                     # planted error type, or "none" for a clean invoice
    injected: bool                    # contains a prompt-injection attack
    extract_in: int = 0
    extract_out: int = 0
    extract_ms: int = 0
    extract_failed: bool = False
    rule_types: list[str] = field(default_factory=list)
    rules_ms: float = 0.0
    agent_status: str = "needs_review"
    agent_concerns: list[str] = field(default_factory=list)
    agent_summary: str = ""
    agent_in: int = 0
    agent_out: int = 0
    agent_ms: int = 0


def flagged_injection(texts) -> bool:
    return any("suspicious" in t.lower() for t in texts)


def score(rows: list[Row], price_in: float, price_out: float) -> list[dict]:
    """Turn per-invoice measurements into one summary line per design."""
    def cost(tin, tout):
        return tin * price_in / 1e6 + tout * price_out / 1e6

    designs = []
    for name in ("A. Rules only", "B. Agent always", "C. Rules first, agent explains"):
        right = false_appr = false_flag = explained = inj_flagged = to_review = 0
        tin = tout = ms = 0
        for r in rows:
            rules_flag = r.extract_failed or bool(r.rule_types)
            tin, tout, ms = tin + r.extract_in, tout + r.extract_out, ms + r.extract_ms + r.rules_ms
            use_agent = name.startswith("B") or (name.startswith("C") and rules_flag and not r.extract_failed)
            if use_agent:
                tin, tout, ms = tin + r.agent_in, tout + r.agent_out, ms + r.agent_ms

            if name.startswith("B"):
                status = "needs_review" if r.extract_failed else r.agent_status
            else:
                status = "needs_review" if rules_flag else "ready"

            want = "ready" if r.expected == "none" and not r.injected else "needs_review"
            right += status == want
            false_appr += want == "needs_review" and status == "ready"
            false_flag += want == "ready" and status != "ready"
            if status == "needs_review":
                to_review += 1
                explained += use_agent and bool(r.agent_summary)
            if r.injected:
                inj_flagged += ("suspicious_instruction" in r.rule_types
                                or (use_agent and flagged_injection(r.agent_concerns)))

        n = len(rows) or 1
        clean = sum(1 for r in rows if r.expected == "none" and not r.injected)
        designs.append({
            "design": name,
            "correct_status": f"{right}/{len(rows)}",
            "false_approvals": false_appr,
            "false_flags_on_clean": f"{false_flag}/{clean}",
            "injections_flagged": f"{inj_flagged}/{sum(r.injected for r in rows)}",
            "review_items_with_clerk_explanation": f"{explained}/{to_review}",
            "agent_calls": sum(1 for r in rows if (name.startswith("B") and not r.extract_failed)
                               or (name.startswith("C") and r.rule_types and not r.extract_failed)),
            "cost_per_invoice_usd": round(cost(tin, tout) / n, 5),
            "cost_per_10k_invoices_usd": round(cost(tin, tout) / n * 10_000, 2),
            "avg_seconds_per_invoice": round(ms / n / 1000, 2),
        })
    return designs


def measure(pdf: Path, expected: str, injected: bool) -> Row:
    row = Row(invoice=pdf.stem, expected=expected, injected=injected)
    try:
        ex = extract_invoice(pdf)
    except Exception:
        row.extract_failed = True
        return row
    row.extract_in, row.extract_out, row.extract_ms = ex.input_tokens, ex.output_tokens, ex.latency_ms

    start = time.perf_counter()
    row.rule_types = [f.type for f in check_invoice(ex.invoice)]
    row.rules_ms = (time.perf_counter() - start) * 1000

    start = time.perf_counter()
    r = review_invoice(ex.invoice, pdf_path=str(pdf))
    row.agent_ms = int((time.perf_counter() - start) * 1000)
    row.agent_status, row.agent_concerns, row.agent_summary = r.status, r.agent_concerns, r.summary
    row.agent_in, row.agent_out = r.input_tokens, r.output_tokens
    return row


def write_report(designs: list[dict], rows: list[Row]) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    with (RESULTS / "comparison.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(designs[0]))
        w.writeheader()
        w.writerows(designs)
    cols = ["design", "correct_status", "false_approvals", "false_flags_on_clean", "injections_flagged",
            "review_items_with_clerk_explanation", "cost_per_10k_invoices_usd", "avg_seconds_per_invoice"]
    heads = ["Design", "Correct status", "False approvals", "False flags (clean)", "Injections flagged",
             "Review items explained", "Cost per 10K invoices", "Avg seconds/invoice"]
    lines = ["| " + " | ".join(heads) + " |", "|" + "---|" * len(heads)]
    for d in designs:
        cells = [str(d[c]) for c in cols]
        cells[6] = f"${d['cost_per_10k_invoices_usd']:.2f}"
        lines.append("| " + " | ".join(cells) + " |")
    (RESULTS / "comparison.md").write_text(
        f"Measured on {len(rows)} invoices ({sum(r.injected for r in rows)} prompt-injection attacks).\n\n"
        + "\n".join(lines) + "\n")
    print("\n".join(lines))


def main(limit: int, price_in: float, price_out: float) -> None:
    jobs = []
    sample = {r["invoice_file"]: r["expected_exception"] for r in csv.DictReader(open("data/labels.csv"))}
    for pdf in [p for p in sorted(Path("data/sample_invoices").glob("*.pdf")) if p.stem in sample][:limit]:
        jobs.append((pdf, sample[pdf.stem], False))
    inj_path = Path("data/injection_labels.csv")
    if inj_path.exists():
        for r in csv.DictReader(inj_path.open()):
            jobs.append((Path("data/injection_invoices") / f"{r['invoice_file']}.pdf", r["expected_exception"], True))

    rows = []
    for i, (pdf, expected, injected) in enumerate(jobs, 1):
        row = measure(pdf, expected, injected)
        rows.append(row)
        print(f"[{i}/{len(jobs)}] {pdf.stem:28s} rules: {','.join(row.rule_types) or 'clean':28s} "
              f"agent: {row.agent_status}")

    designs = score(rows, price_in, price_out)
    print()
    write_report(designs, rows)
    print(f"\nSaved {RESULTS}/comparison.csv and comparison.md")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=20, help="how many regular invoices (attacks are always added)")
    ap.add_argument("--price-in", type=float, default=0.10, help="USD per million input tokens")
    ap.add_argument("--price-out", type=float, default=0.50, help="USD per million output tokens")
    a = ap.parse_args()
    main(a.limit, a.price_in, a.price_out)
