from decimal import Decimal

from app.schemas import ExtractedInvoice, LineItem, arithmetic_issues


def make(total="110.00", amount="100.00"):
    return ExtractedInvoice(
        vendor_name="Acme", invoice_number="INV-1",
        line_items=[LineItem(description="Chair", quantity=Decimal("2"), unit_price=Decimal("50"), amount=Decimal(amount))],
        subtotal=Decimal("100.00"), tax=Decimal("10.00"), total=Decimal(total),
    )


def test_clean_invoice_has_no_issues():
    assert arithmetic_issues(make()) == []


def test_wrong_total_is_caught():
    issues = arithmetic_issues(make(total="120.00"))
    assert any("total" in i for i in issues)


def test_wrong_line_amount_is_caught():
    issues = arithmetic_issues(make(amount="90.00"))
    assert any("Line 1" in i for i in issues)
