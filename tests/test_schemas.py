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


def test_currency_symbols_are_cleaned():
    inv = ExtractedInvoice(
        vendor_name="Acme", invoice_number="INV-2",
        line_items=[LineItem(description="Desk", quantity="2", unit_price="$1,050.00", amount="$2,100.00")],
        subtotal="$2,100.00", tax="USD 168.00", total="$2,268.00",
    )
    assert inv.total == Decimal("2268.00") and inv.line_items[0].unit_price == Decimal("1050.00")
    assert arithmetic_issues(inv) == []


def test_non_numbers_still_fail():
    import pytest
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        LineItem(description="Desk", quantity="two", unit_price="10", amount="20")
