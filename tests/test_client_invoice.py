"""Tests for client invoice parsing, computation and numbering."""

from __future__ import annotations

from decimal import Decimal

import pytest

from invoice_generator.client_invoice import parse_invoice, record_invoice
from invoice_generator.config import load_company
from invoice_generator.db import connect
from invoice_generator.models import Company, LineItem


@pytest.fixture
def company():
    return Company(
        name="Test Consultancy Ltd",
        currency="GBP",
        currency_symbol="£",
        number_prefix="INV-",
        number_pad=4,
        payment_terms_days=30,
        default_vat_rate=Decimal("0.20"),
    )


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "test.db")


def test_line_total_day_rate():
    li = LineItem(description="x", day_rate=Decimal("650"), days=Decimal("8"))
    assert li.line_total == Decimal("5200.00")


def test_line_total_unit_price():
    li = LineItem(description="x", unit_price=Decimal("100"), quantity=Decimal("3"))
    assert li.line_total == Decimal("300.00")


def test_line_total_flat_amount():
    li = LineItem(description="x", amount=Decimal("312.40"))
    assert li.line_total == Decimal("312.40")


def test_days_inferred_from_days_worked():
    from datetime import date

    li = LineItem(
        description="x",
        day_rate=Decimal("500"),
        days_worked=[date(2026, 5, 1), date(2026, 5, 2)],
    )
    assert li.days == Decimal("2")
    assert li.line_total == Decimal("1000.00")


def test_line_total_requires_an_amount():
    with pytest.raises(ValueError):
        LineItem(description="x").line_total


def test_parse_example_invoice(company, conn):
    invoice = parse_invoice("invoices/example.toml", company, conn)
    # 8 days @ 650 = 5200; 5 days @ 550 = 2750; flat 312.40 => 8262.40 net
    assert invoice.net_total == Decimal("8262.40")
    assert invoice.vat_amount == Decimal("1652.48")  # 20%
    assert invoice.total == Decimal("9914.88")
    assert invoice.invoice_number == "INV-0001"


def test_invoice_numbers_increment_and_are_unique(company, conn):
    inv1 = parse_invoice("invoices/example.toml", company, conn)
    record_invoice(conn, inv1, None)
    inv2 = parse_invoice("invoices/example.toml", company, conn)
    assert inv1.invoice_number == "INV-0001"
    assert inv2.invoice_number == "INV-0002"


def test_explicit_vat_rate_override(company, conn, tmp_path):
    toml = tmp_path / "zero_vat.toml"
    toml.write_text(
        "[client]\n"
        'name = "EU Client"\n'
        "[invoice]\n"
        "date = 2026-05-29\n"
        "vat_rate = 0.0\n"
        "[[line_items]]\n"
        'description = "Consultancy"\n'
        "amount = 1000.00\n"
    )
    invoice = parse_invoice(toml, company, conn)
    assert invoice.vat_amount == Decimal("0.00")
    assert invoice.total == Decimal("1000.00")


def test_load_company_config():
    company = load_company("config/company.toml")
    assert company.number_prefix == "INVOICE-"
    assert company.default_vat_rate == Decimal("0.20")
