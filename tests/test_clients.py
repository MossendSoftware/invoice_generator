"""Tests for stored clients and referencing them from an invoice TOML."""

from __future__ import annotations

from decimal import Decimal

import pytest

from invoice_generator import clients as cl
from invoice_generator.client_invoice import parse_invoice
from invoice_generator.db import connect
from invoice_generator.models import Company


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "test.db")


@pytest.fixture
def company():
    return Company(name="Test Ltd", payment_terms_days=28, default_vat_rate=Decimal("0.20"))


def _add_fibrus(conn):
    return cl.add_client(
        conn,
        key="fibrus",
        name="Fibrus Ltd",
        legal_name="Fibrus Networks Ltd",
        address_lines=["108-113 Dargan Crescent", "Belfast", "BT3 9JP"],
        country="United Kingdom",
        contact="accounts@fibrus.com",
    )


def test_add_and_get(conn):
    _add_fibrus(conn)
    row = cl.get_client_row(conn, "fibrus")
    assert row is not None
    client = cl.row_to_client(row)
    assert client.legal_name == "Fibrus Networks Ltd"
    assert client.address_lines[0] == "108-113 Dargan Crescent"


def test_duplicate_key_rejected(conn):
    _add_fibrus(conn)
    with pytest.raises(cl.DuplicateClient):
        _add_fibrus(conn)


def test_delete(conn):
    _add_fibrus(conn)
    assert cl.delete_client(conn, "fibrus") is True
    assert cl.get_client_row(conn, "fibrus") is None
    assert cl.delete_client(conn, "fibrus") is False


def test_invoice_ref_pulls_stored_client(conn, company, tmp_path):
    _add_fibrus(conn)
    toml = tmp_path / "inv.toml"
    toml.write_text(
        '[client]\nref = "fibrus"\n'
        "[invoice]\ndate = 2026-05-01\n"
        "[[line_items]]\n"
        'description = "Dev"\nunit_price = 530.00\nquantity = 4\n'
    )
    invoice = parse_invoice(toml, company, conn)
    assert invoice.client.name == "Fibrus Ltd"
    assert invoice.client.legal_name == "Fibrus Networks Ltd"
    assert invoice.net_total == Decimal("2120.00")


def test_toml_fields_override_stored(conn, company, tmp_path):
    _add_fibrus(conn)
    toml = tmp_path / "inv.toml"
    toml.write_text(
        '[client]\nref = "fibrus"\ncontact = "newcontact@fibrus.com"\n'
        "[invoice]\ndate = 2026-05-01\n"
        "[[line_items]]\ndescription = \"Dev\"\namount = 100\n"
    )
    invoice = parse_invoice(toml, company, conn)
    assert invoice.client.contact == "newcontact@fibrus.com"
    assert invoice.client.legal_name == "Fibrus Networks Ltd"  # still from store


def test_per_client_vat_rate_used(conn, company, tmp_path):
    cl.add_client(conn, key="eu", name="EU Client", vat_rate="0.0")
    toml = tmp_path / "inv.toml"
    toml.write_text(
        '[client]\nref = "eu"\n[invoice]\ndate = 2026-05-01\n'
        "[[line_items]]\ndescription = \"Dev\"\namount = 1000\n"
    )
    invoice = parse_invoice(toml, company, conn)
    assert invoice.vat_rate == Decimal("0.0")
    assert invoice.total == Decimal("1000.00")


def test_unknown_ref_raises(conn, company, tmp_path):
    toml = tmp_path / "inv.toml"
    toml.write_text(
        '[client]\nref = "nope"\n[invoice]\ndate = 2026-05-01\n'
        "[[line_items]]\ndescription = \"Dev\"\namount = 1\n"
    )
    with pytest.raises(ValueError, match="Unknown client ref"):
        parse_invoice(toml, company, conn)
