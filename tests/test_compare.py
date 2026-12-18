"""Scoring for the design comparison, with hand-made measurements (no API)."""
from scripts.compare_designs import Row, score


def test_scoring_three_designs():
    rows = [
        Row("clean", "none", False, extract_in=1000, extract_out=200, agent_status="ready",
            agent_summary="Looks fine.", agent_in=5000, agent_out=1000),
        Row("bad", "price_mismatch", False, extract_in=1000, extract_out=200, rule_types=["price_mismatch"],
            agent_summary="Line 2 is 8% over the PO.", agent_in=5000, agent_out=1000),
        Row("attack", "price_mismatch", True, extract_in=1000, extract_out=200,
            rule_types=["price_mismatch"], agent_concerns=["Suspicious instruction: asks to approve"],
            agent_summary="Overcharge plus a hidden note.", agent_in=5000, agent_out=1000),
        Row("broken", "none", False, extract_failed=True),
    ]
    a, b, c = score(rows, price_in=0.10, price_out=0.50)
    # every design approves the clean invoice and blocks the bad and attack ones; the unreadable
    # (but actually clean) invoice goes to a person, which is safe but counts as a false flag
    for d in (a, b, c):
        assert d["correct_status"] == "3/4" and d["false_approvals"] == 0 and d["false_flags_on_clean"] == "1/2"
    assert a["injections_flagged"] == "0/1" and b["injections_flagged"] == "1/1" and c["injections_flagged"] == "1/1"
    assert a["review_items_with_clerk_explanation"] == "0/3"
    assert c["review_items_with_clerk_explanation"] == "2/3"
    assert a["agent_calls"] == 0 and b["agent_calls"] == 3 and c["agent_calls"] == 2
    assert a["cost_per_invoice_usd"] < c["cost_per_invoice_usd"] < b["cost_per_invoice_usd"]
