"""Tests for stored contractors, line references, and overtime expansion."""

from __future__ import annotations

from decimal import Decimal

import pytest

from invoice_generator import contractors as ct
from invoice_generator.client_invoice import parse_invoice
from invoice_generator.db import connect
from invoice_generator.models import Company


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "test.db")


@pytest.fixture
def company():
    return Company(name="Mossend", default_vat_rate=Decimal("0.20"))


def _seed(conn):
    ct.add_contractor(conn, key="abbey", name="Abbey McKee", role="Python Developer", day_rate="400")
    ct.add_contractor(conn, key="george", name="George Patterson", role="Python Developer", day_rate="450")


def test_add_and_list(conn):
    _seed(conn)
    rows = ct.list_contractors(conn)
    assert [r["key"] for r in rows] == ["abbey", "george"]


def test_contractor_line_builds_description_and_rate(conn, company, tmp_path):
    _seed(conn)
    toml = tmp_path / "inv.toml"
    toml.write_text(
        '[client]\nname = "X"\n[invoice]\ndate = 2026-05-01\n'
        '[[line_items]]\ncontractor = "abbey"\ndays = 24\n'
    )
    inv = parse_invoice(toml, company, conn)
    assert len(inv.line_items) == 1
    li = inv.line_items[0]
    assert li.description == "Python Developer - Abbey McKee"
    assert li.line_total == Decimal("9600.00")  # 24 * 400


def test_note_appended_to_description(conn, company, tmp_path):
    _seed(conn)
    toml = tmp_path / "inv.toml"
    toml.write_text(
        '[client]\nname = "X"\n[invoice]\ndate = 2026-05-01\n'
        '[[line_items]]\ncontractor = "george"\ndays = 8\nnote = "(MINUS 6 DAYS FROM MARCH)"\n'
    )
    inv = parse_invoice(toml, company, conn)
    assert inv.line_items[0].description == "Python Developer - George Patterson - (MINUS 6 DAYS FROM MARCH)"


def test_overtime_expands_to_second_line_at_1_5x(conn, company, tmp_path):
    _seed(conn)
    toml = tmp_path / "inv.toml"
    toml.write_text(
        '[client]\nname = "X"\n[invoice]\ndate = 2026-05-01\n'
        '[[line_items]]\ncontractor = "abbey"\ndays = 20\novertime_days = 3\n'
    )
    inv = parse_invoice(toml, company, conn)
    assert len(inv.line_items) == 2
    normal, ot = inv.line_items
    assert normal.line_total == Decimal("8000.00")          # 20 * 400
    assert ot.description == "Abbey McKee - Overtime (1.5x)"
    assert ot.day_rate == Decimal("600")                    # 400 * 1.5
    assert ot.line_total == Decimal("1800.00")              # 3 * 600
    assert inv.net_total == Decimal("9800.00")


def test_per_line_rate_override(conn, company, tmp_path):
    _seed(conn)
    toml = tmp_path / "inv.toml"
    toml.write_text(
        '[client]\nname = "X"\n[invoice]\ndate = 2026-05-01\n'
        '[[line_items]]\ncontractor = "abbey"\nday_rate = 500\ndays = 10\n'
    )
    inv = parse_invoice(toml, company, conn)
    assert inv.line_items[0].line_total == Decimal("5000.00")  # override 500, not stored 400


def test_overtime_without_rate_errors(conn, company, tmp_path):
    toml = tmp_path / "inv.toml"
    toml.write_text(
        '[client]\nname = "X"\n[invoice]\ndate = 2026-05-01\n'
        '[[line_items]]\ndescription = "Flat"\namount = 100\novertime_days = 2\n'
    )
    with pytest.raises(ValueError, match="overtime_days but no day_rate"):
        parse_invoice(toml, company, conn)


def test_unknown_contractor_errors(conn, company, tmp_path):
    toml = tmp_path / "inv.toml"
    toml.write_text(
        '[client]\nname = "X"\n[invoice]\ndate = 2026-05-01\n'
        '[[line_items]]\ncontractor = "ghost"\ndays = 1\n'
    )
    with pytest.raises(ValueError, match="Unknown contractor"):
        parse_invoice(toml, company, conn)
