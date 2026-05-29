"""Stored client records for reuse across invoices.

A client is keyed by a short slug (e.g. ``fibrus``). An invoice TOML can then
reference ``ref = "fibrus"`` instead of repeating the address/legal name every
month; explicit TOML fields still override the stored record.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from decimal import Decimal

from .models import Client


class DuplicateClient(Exception):
    """Raised when a client key already exists."""


def add_client(
    conn: sqlite3.Connection,
    *,
    key: str,
    name: str,
    legal_name: str = "",
    address_lines: list[str] | None = None,
    country: str = "",
    contact: str = "",
    tax_id: str = "",
    vat_rate: Decimal | str | None = None,
    payment_terms_days: int | None = None,
) -> int:
    """Insert a client record. Returns its row id; raises on duplicate key."""
    try:
        cur = conn.execute(
            """
            INSERT INTO clients (
                key, name, legal_name, address_lines, country, contact, tax_id,
                vat_rate, payment_terms_days, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                key,
                name,
                legal_name or None,
                json.dumps(list(address_lines or [])),
                country or None,
                contact or None,
                tax_id or None,
                str(vat_rate) if vat_rate is not None else None,
                payment_terms_days,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise DuplicateClient(f"Client key {key!r} already exists.") from exc
    conn.commit()
    return cur.lastrowid


def get_client_row(conn: sqlite3.Connection, key: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM clients WHERE key = ?", (key,)).fetchone()


def list_clients(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM clients ORDER BY key").fetchall()


def delete_client(conn: sqlite3.Connection, key: str) -> bool:
    cur = conn.execute("DELETE FROM clients WHERE key = ?", (key,))
    conn.commit()
    return cur.rowcount > 0


def row_to_client(row: sqlite3.Row) -> Client:
    return Client(
        name=row["name"],
        legal_name=row["legal_name"] or "",
        address_lines=json.loads(row["address_lines"]) if row["address_lines"] else [],
        country=row["country"] or "",
        contact=row["contact"] or "",
        tax_id=row["tax_id"] or "",
    )
