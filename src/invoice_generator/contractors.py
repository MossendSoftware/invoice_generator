"""Stored contractors (resources) with their client-billing day rate.

An invoice line can reference a contractor by key instead of repeating the
name, role and rate every month:

    [[line_items]]
    contractor = "abbey"
    days = 24
    # optional: note = "(MINUS 6 DAYS FROM MARCH)"  -> appended to description
    # optional: day_rate = 450   -> overrides the stored rate for this line

The rendered description is ``"<role> - <name>"`` (e.g. "Python Developer -
Abbey McKee"), with the note appended after " - " when given.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from decimal import Decimal


class DuplicateContractor(Exception):
    """Raised when a contractor key already exists."""


def add_contractor(
    conn: sqlite3.Connection,
    *,
    key: str,
    name: str,
    role: str = "",
    day_rate: Decimal | str | None = None,
) -> int:
    try:
        cur = conn.execute(
            """
            INSERT INTO contractors (key, name, role, day_rate, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                key,
                name,
                role or None,
                str(day_rate) if day_rate is not None else None,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise DuplicateContractor(f"Contractor key {key!r} already exists.") from exc
    conn.commit()
    return cur.lastrowid


def get_contractor_row(conn: sqlite3.Connection, key: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM contractors WHERE key = ?", (key,)).fetchone()


def list_contractors(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM contractors ORDER BY key").fetchall()


def delete_contractor(conn: sqlite3.Connection, key: str) -> bool:
    cur = conn.execute("DELETE FROM contractors WHERE key = ?", (key,))
    conn.commit()
    return cur.rowcount > 0
