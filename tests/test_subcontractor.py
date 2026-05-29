"""Tests for the subcontractor invoice store and reconciliation."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from invoice_generator import subcontractor as sub
from invoice_generator.db import connect


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "test.db")


def test_add_and_list(conn):
    inv_id = sub.add_invoice(
        conn,
        contractor_name="Contractor A",
        invoice_reference="A-001",
        total_amount="1200.00",
    )
    assert inv_id == 1
    rows = sub.list_invoices(conn)
    assert len(rows) == 1
    assert rows[0]["status"] == "unpaid"
    assert rows[0]["total_amount"] == "1200.00"
    # net defaults to total, vat to zero
    assert rows[0]["net_amount"] == "1200.00"
    assert rows[0]["vat_amount"] == "0.00"


def test_net_inferred_from_total_and_vat(conn):
    sub.add_invoice(
        conn,
        contractor_name="C",
        invoice_reference="V-1",
        total_amount="1200.00",
        vat_amount="200.00",
    )
    row = sub.list_invoices(conn)[0]
    assert row["net_amount"] == "1000.00"
    assert row["vat_amount"] == "200.00"


def test_duplicate_rejected(conn):
    sub.add_invoice(conn, contractor_name="C", invoice_reference="R1", total_amount="100")
    with pytest.raises(sub.DuplicateInvoice):
        sub.add_invoice(conn, contractor_name="C", invoice_reference="R1", total_amount="100")


def test_mark_paid(conn):
    inv_id = sub.add_invoice(conn, contractor_name="C", invoice_reference="R1", total_amount="100")
    assert sub.mark_paid(conn, inv_id, date(2026, 5, 29), "FPS-123") is True
    row = sub.list_invoices(conn, "paid")[0]
    assert row["status"] == "paid"
    assert row["paid_date"] == "2026-05-29"
    assert row["payment_reference"] == "FPS-123"


def test_mark_paid_missing_id(conn):
    assert sub.mark_paid(conn, 999) is False


def test_reconcile_totals(conn):
    a = sub.add_invoice(conn, contractor_name="A", invoice_reference="1", total_amount="1000.00")
    sub.add_invoice(conn, contractor_name="B", invoice_reference="2", total_amount="500.50")
    sub.mark_paid(conn, a)
    totals = sub.totals_by_status(conn)
    assert totals["paid"] == Decimal("1000.00")
    assert totals["unpaid"] == Decimal("500.50")


def test_stores_attached_file(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(sub, "FILES_DIR", tmp_path / "files")
    src = tmp_path / "contractor_invoice.pdf"
    src.write_bytes(b"%PDF-1.4 fake")
    sub.add_invoice(
        conn,
        contractor_name="C",
        invoice_reference="R1",
        total_amount="100",
        file_path=src,
    )
    row = sub.list_invoices(conn)[0]
    assert row["file_path"] is not None
    from pathlib import Path

    assert Path(row["file_path"]).exists()
