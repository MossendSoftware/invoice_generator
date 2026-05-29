"""Store and reconcile subcontractor invoices (outbound payments we must make).

Each invoice we receive from a contractor is recorded with its reference,
amounts and an optional copy of the original file, kept under
``data/subcontractor_files/``. Reconciliation = list what's unpaid, mark paid,
and total by status/contractor.
"""

from __future__ import annotations

import shutil
import sqlite3
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from .money import money

FILES_DIR = Path("data/subcontractor_files")


class DuplicateInvoice(Exception):
    """Raised when (contractor, reference) already exists."""


def _store_file(source: str | Path, contractor: str, reference: str) -> str:
    """Copy a received invoice file into the managed store, return its path."""
    source = Path(source)
    if not source.exists():
        raise FileNotFoundError(f"Attached file not found: {source}")
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in f"{contractor}_{reference}")
    dest = FILES_DIR / f"{safe}{source.suffix}"
    shutil.copy2(source, dest)
    return str(dest)


def add_invoice(
    conn: sqlite3.Connection,
    *,
    contractor_name: str,
    invoice_reference: str,
    total_amount,
    net_amount=None,
    vat_amount=None,
    invoice_date: date | None = None,
    received_date: date | None = None,
    due_date: date | None = None,
    currency: str = "GBP",
    description: str = "",
    file_path: str | Path | None = None,
) -> int:
    """Record a subcontractor invoice. Returns its row id.

    If ``net_amount``/``vat_amount`` are omitted they default to the total and
    zero respectively (many contractor invoices are not VAT registered).
    """
    total = money(total_amount)
    if net_amount is None and vat_amount is None:
        net = total
        vat = money(0)
    elif net_amount is None:
        vat = money(vat_amount)
        net = money(total - vat)
    elif vat_amount is None:
        net = money(net_amount)
        vat = money(total - net)
    else:
        net = money(net_amount)
        vat = money(vat_amount)

    stored = _store_file(file_path, contractor_name, invoice_reference) if file_path else None
    received = (received_date or date.today()).isoformat()

    try:
        cur = conn.execute(
            """
            INSERT INTO subcontractor_invoices (
                contractor_name, invoice_reference, invoice_date, received_date,
                due_date, currency, net_amount, vat_amount, total_amount,
                description, file_path, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'unpaid', ?)
            """,
            (
                contractor_name,
                invoice_reference,
                invoice_date.isoformat() if invoice_date else None,
                received,
                due_date.isoformat() if due_date else None,
                currency,
                str(net),
                str(vat),
                str(total),
                description or None,
                stored,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise DuplicateInvoice(
            f"{contractor_name} / {invoice_reference} is already recorded."
        ) from exc
    conn.commit()
    return cur.lastrowid


def mark_paid(
    conn: sqlite3.Connection,
    invoice_id: int,
    paid_date: date | None = None,
    payment_reference: str = "",
) -> bool:
    """Mark an invoice paid. Returns False if no such id."""
    cur = conn.execute(
        """
        UPDATE subcontractor_invoices
        SET status = 'paid', paid_date = ?, payment_reference = ?
        WHERE id = ?
        """,
        (
            (paid_date or date.today()).isoformat(),
            payment_reference or None,
            invoice_id,
        ),
    )
    conn.commit()
    return cur.rowcount > 0


def list_invoices(
    conn: sqlite3.Connection, status: str | None = None
) -> list[sqlite3.Row]:
    if status:
        return conn.execute(
            "SELECT * FROM subcontractor_invoices WHERE status = ? ORDER BY received_date, id",
            (status,),
        ).fetchall()
    return conn.execute(
        "SELECT * FROM subcontractor_invoices ORDER BY received_date, id"
    ).fetchall()


def totals_by_status(conn: sqlite3.Connection) -> dict[str, Decimal]:
    rows = conn.execute(
        "SELECT status, total_amount FROM subcontractor_invoices"
    ).fetchall()
    out: dict[str, Decimal] = {}
    for row in rows:
        out[row["status"]] = out.get(row["status"], money(0)) + money(row["total_amount"])
    return out
