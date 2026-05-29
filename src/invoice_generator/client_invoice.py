"""Parse a client-invoice TOML file into a computed :class:`Invoice`.

The TOML carries the *inputs* (client, line items, rates). Totals, VAT and the
invoice number are computed here so they are consistent every time.
"""

from __future__ import annotations

import sqlite3
import tomllib
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from .clients import get_client_row, row_to_client
from .contractors import get_contractor_row
from .models import Client, Company, Invoice, LineItem
from .money import to_decimal
from .numbering import next_invoice_number


def _as_date(value, field_name: str) -> date:
    if isinstance(value, date):
        return value
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise ValueError(f"{field_name!r} must be a date (got {value!r})")


OVERTIME_MULTIPLIER = Decimal("1.5")


def _parse_line_item(raw: dict, conn: sqlite3.Connection) -> list[LineItem]:
    """Parse one TOML line block into one or more :class:`LineItem`.

    A block with ``overtime_days`` expands into the normal line plus a second
    line billed at ``overtime_multiplier`` (default 1.5) times the day rate.
    """
    day_rate = to_decimal(raw["day_rate"]) if "day_rate" in raw else None
    description = raw.get("description", "")
    contractor_name = ""

    # A line can reference a stored contractor, pulling name/role/day_rate.
    if "contractor" in raw:
        row = get_contractor_row(conn, raw["contractor"])
        if row is None:
            raise ValueError(
                f"Unknown contractor {raw['contractor']!r}. "
                "Add it with: invoice contractor add ..."
            )
        contractor_name = row["name"]
        if day_rate is None and row["day_rate"] is not None:
            day_rate = to_decimal(row["day_rate"])
        if not description:
            role = raw.get("role", row["role"] or "")
            description = f"{role} - {row['name']}" if role else row["name"]
            if raw.get("note"):
                description = f"{description} - {raw['note']}"

    if not description:
        raise ValueError(
            "Every [[line_items]] needs a 'description' (or a 'contractor' to derive one)."
        )

    days_worked = [_as_date(d, "days_worked") for d in raw.get("days_worked", [])]
    base = LineItem(
        description=description,
        day_rate=day_rate,
        days=to_decimal(raw["days"]) if "days" in raw else None,
        unit_price=to_decimal(raw["unit_price"]) if "unit_price" in raw else None,
        quantity=to_decimal(raw["quantity"]) if "quantity" in raw else None,
        amount=to_decimal(raw["amount"]) if "amount" in raw else None,
        resource=raw.get("resource", ""),
        days_worked=days_worked,
        person=contractor_name or raw.get("resource", ""),
    )
    items = [base]

    # Overtime: extra days billed at 1.5x the day rate, on its own line.
    if "overtime_days" in raw:
        if day_rate is None:
            raise ValueError(
                f"Line {description!r} has overtime_days but no day_rate "
                "(set day_rate or reference a contractor with a rate)."
            )
        multiplier = (
            to_decimal(raw["overtime_multiplier"])
            if "overtime_multiplier" in raw
            else OVERTIME_MULTIPLIER
        )
        ot_rate = day_rate * multiplier
        ot_who = contractor_name or description
        items.append(
            LineItem(
                description=f"{ot_who} - Overtime ({multiplier:g}x)",
                day_rate=ot_rate,
                days=to_decimal(raw["overtime_days"]),
                person=contractor_name,
            )
        )

    return items


def parse_invoice(
    toml_path: str | Path,
    company: Company,
    conn: sqlite3.Connection,
) -> Invoice:
    """Build an :class:`Invoice` from a TOML file, allocating a number if absent."""
    toml_path = Path(toml_path)
    with toml_path.open("rb") as fh:
        data = tomllib.load(fh)

    client_raw = data.get("client", {})

    # A stored client can be referenced by key; explicit TOML fields override it,
    # and a per-client vat_rate / payment_terms_days act as defaults below.
    stored = None
    client_vat_rate: Decimal | None = None
    client_terms_days: int | None = None
    if "ref" in client_raw:
        row = get_client_row(conn, client_raw["ref"])
        if row is None:
            raise ValueError(
                f"Unknown client ref {client_raw['ref']!r}. "
                "Add it with: invoice client add ..."
            )
        stored = row_to_client(row)
        if row["vat_rate"] is not None:
            client_vat_rate = Decimal(row["vat_rate"])
        client_terms_days = row["payment_terms_days"]

    def field(name: str, default: str = "") -> str:
        if name in client_raw:
            return client_raw[name]
        return getattr(stored, name) if stored else default

    name = field("name")
    if not name:
        raise ValueError("[client] needs a 'name' (or a 'ref' to a stored client).")
    client = Client(
        name=name,
        legal_name=field("legal_name"),
        address_lines=list(client_raw.get("address_lines"))
        if "address_lines" in client_raw
        else (stored.address_lines if stored else []),
        country=field("country"),
        contact=field("contact"),
        tax_id=field("tax_id"),
    )

    inv_raw = data.get("invoice", {})
    issue_date = (
        _as_date(inv_raw["date"], "date") if "date" in inv_raw else date.today()
    )
    terms_days = client_terms_days or company.payment_terms_days
    if "due_date" in inv_raw:
        due_date = _as_date(inv_raw["due_date"], "due_date")
    else:
        due_date = issue_date + timedelta(days=terms_days)

    if "vat_rate" in inv_raw:
        vat_rate = Decimal(str(inv_raw["vat_rate"]))
    elif client_vat_rate is not None:
        vat_rate = client_vat_rate
    else:
        vat_rate = company.default_vat_rate

    line_items = [
        item
        for li in data.get("line_items", [])
        for item in _parse_line_item(li, conn)
    ]
    if not line_items:
        raise ValueError("Invoice has no [[line_items]].")

    invoice_number = inv_raw.get("invoice_number") or next_invoice_number(
        conn, company.number_prefix, company.number_pad
    )

    return Invoice(
        company=company,
        client=client,
        invoice_number=invoice_number,
        issue_date=issue_date,
        due_date=due_date,
        line_items=line_items,
        vat_rate=vat_rate,
        po_number=inv_raw.get("po_number", ""),
        description=inv_raw.get("description", ""),
        notes=inv_raw.get("notes", ""),
    )


def record_invoice(
    conn: sqlite3.Connection, invoice: Invoice, pdf_path: str | Path | None
) -> None:
    """Persist an issued invoice so its number is reserved and reconcilable."""
    conn.execute(
        """
        INSERT INTO client_invoices (
            invoice_number, client_name, issue_date, due_date, currency,
            net_amount, vat_rate, vat_amount, total_amount, pdf_path,
            status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'issued', ?)
        ON CONFLICT(invoice_number) DO UPDATE SET
            client_name  = excluded.client_name,
            issue_date   = excluded.issue_date,
            due_date     = excluded.due_date,
            currency     = excluded.currency,
            net_amount   = excluded.net_amount,
            vat_rate     = excluded.vat_rate,
            vat_amount   = excluded.vat_amount,
            total_amount = excluded.total_amount,
            pdf_path     = excluded.pdf_path
        """,
        (
            invoice.invoice_number,
            invoice.client.name,
            invoice.issue_date.isoformat(),
            invoice.due_date.isoformat(),
            invoice.company.currency,
            str(invoice.net_total),
            str(invoice.vat_rate),
            str(invoice.vat_amount),
            str(invoice.total),
            str(pdf_path) if pdf_path else None,
            datetime.now().isoformat(timespec="seconds"),
        ),
    )
    conn.commit()
