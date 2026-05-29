"""Allocate sequential, unique client-invoice numbers from the DB.

The next number is derived from the highest existing sequence for the given
prefix, so numbers never collide and never need to be tracked by hand.
"""

from __future__ import annotations

import re
import sqlite3


def next_invoice_number(conn: sqlite3.Connection, prefix: str, pad: int) -> str:
    """Return the next free invoice number, e.g. ``INV-0001`` then ``INV-0002``.

    Looks at all existing ``invoice_number`` values that start with ``prefix``,
    parses the trailing integer, and returns prefix + (max + 1) zero-padded.
    """
    rows = conn.execute(
        "SELECT invoice_number FROM client_invoices WHERE invoice_number LIKE ?",
        (f"{prefix}%",),
    ).fetchall()

    highest = 0
    pattern = re.compile(rf"^{re.escape(prefix)}(\d+)$")
    for row in rows:
        match = pattern.match(row["invoice_number"])
        if match:
            highest = max(highest, int(match.group(1)))

    return f"{prefix}{highest + 1:0{pad}d}"
