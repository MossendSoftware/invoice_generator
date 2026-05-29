"""Command-line interface.

  invoice generate <client.toml> [--db FILE] [--config FILE] [--out DIR] [--no-record]
  invoice sub add --contractor NAME --ref REF --total AMOUNT [...]
  invoice sub list [--unpaid|--paid]
  invoice sub pay <id> [--ref REF] [--date YYYY-MM-DD]
  invoice sub reconcile
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from . import clients as cl
from . import contractors as ct
from . import subcontractor as sub
from .client_invoice import parse_invoice, record_invoice
from .config import load_company
from .db import connect
from .money import format_money, money


def _parse_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


# --------------------------------------------------------------------------- #
# client invoice generation
# --------------------------------------------------------------------------- #
def _safe_filename(text: str) -> str:
    """Make a string safe for a filename: drop path separators and control chars."""
    cleaned = "".join(c for c in text if c.isprintable() and c not in '/\\:*?"<>|')
    return " ".join(cleaned.split()).strip()


def _invoice_filename(invoice) -> str:
    """Build a descriptive stem: '<number> <client>[ - <person>] - <date>'."""
    parts = [f"{invoice.invoice_number} {invoice.client.name}"]
    if invoice.sole_person:
        parts.append(invoice.sole_person)
    parts.append(invoice.issue_date.isoformat())
    return _safe_filename(" - ".join(parts))


def cmd_generate(args: argparse.Namespace) -> int:
    company = load_company(args.config)
    conn = connect(args.db)
    invoice = parse_invoice(args.toml, company, conn)

    sym = company.currency_symbol
    out_dir = Path(args.out)
    pdf_path = out_dir / f"{_invoice_filename(invoice)}.pdf"

    from .render import render_pdf  # lazy: avoid importing weasyprint for sub commands

    render_pdf(invoice, pdf_path)

    if not args.no_record:
        record_invoice(conn, invoice, pdf_path)

    print(f"Invoice {invoice.invoice_number} for {invoice.client.name}")
    print(f"  Net:   {format_money(invoice.net_total, sym)}")
    print(f"  VAT:   {format_money(invoice.vat_amount, sym)}")
    print(f"  Total: {format_money(invoice.total, sym)}")
    print(f"  PDF:   {pdf_path}")
    if args.no_record:
        print("  (not recorded in DB: --no-record)")
    return 0


# --------------------------------------------------------------------------- #
# stored clients
# --------------------------------------------------------------------------- #
def cmd_client_add(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    try:
        cl.add_client(
            conn,
            key=args.key,
            name=args.name,
            legal_name=args.legal_name or "",
            address_lines=args.address or [],
            country=args.country or "",
            contact=args.contact or "",
            tax_id=args.tax_id or "",
            vat_rate=args.vat_rate,
            payment_terms_days=args.terms,
        )
    except cl.DuplicateClient as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Added client {args.key!r} ({args.name})")
    return 0


def cmd_client_list(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    rows = cl.list_clients(conn)
    if not rows:
        print("(no clients stored yet)")
        return 0
    header = f"{'Key':<16} {'Name':<28} {'Legal name':<28} {'VAT':>6}"
    print(header)
    print("-" * len(header))
    for r in rows:
        vat = f"{float(r['vat_rate'])*100:g}%" if r["vat_rate"] is not None else "dflt"
        print(f"{r['key']:<16} {r['name'][:28]:<28} {(r['legal_name'] or '-')[:28]:<28} {vat:>6}")
    return 0


def cmd_client_show(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    row = cl.get_client_row(conn, args.key)
    if row is None:
        print(f"error: no client with key {args.key!r}", file=sys.stderr)
        return 1
    client = cl.row_to_client(row)
    print(f"key:         {row['key']}")
    print(f"name:        {client.name}")
    print(f"legal_name:  {client.legal_name or '-'}")
    print(f"address:     {', '.join(client.address_lines) or '-'}")
    print(f"country:     {client.country or '-'}")
    print(f"contact:     {client.contact or '-'}")
    print(f"tax_id:      {client.tax_id or '-'}")
    print(f"vat_rate:    {row['vat_rate'] if row['vat_rate'] is not None else 'company default'}")
    print(f"terms_days:  {row['payment_terms_days'] if row['payment_terms_days'] is not None else 'company default'}")
    return 0


def cmd_client_rm(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    if not cl.delete_client(conn, args.key):
        print(f"error: no client with key {args.key!r}", file=sys.stderr)
        return 1
    print(f"Deleted client {args.key!r}")
    return 0


# --------------------------------------------------------------------------- #
# stored contractors (resources with billing rates)
# --------------------------------------------------------------------------- #
def cmd_contractor_add(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    try:
        ct.add_contractor(
            conn,
            key=args.key,
            name=args.name,
            role=args.role or "",
            day_rate=args.day_rate,
        )
    except ct.DuplicateContractor as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Added contractor {args.key!r} ({args.name})")
    return 0


def cmd_contractor_list(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    rows = ct.list_contractors(conn)
    if not rows:
        print("(no contractors stored yet)")
        return 0
    header = f"{'Key':<12} {'Name':<22} {'Role':<24} {'Day rate':>10}"
    print(header)
    print("-" * len(header))
    for r in rows:
        rate = format_money(r["day_rate"], "£") if r["day_rate"] is not None else "-"
        print(f"{r['key']:<12} {r['name'][:22]:<22} {(r['role'] or '-')[:24]:<24} {rate:>10}")
    return 0


def cmd_contractor_rm(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    if not ct.delete_contractor(conn, args.key):
        print(f"error: no contractor with key {args.key!r}", file=sys.stderr)
        return 1
    print(f"Deleted contractor {args.key!r}")
    return 0


# --------------------------------------------------------------------------- #
# subcontractor invoices
# --------------------------------------------------------------------------- #
def cmd_sub_add(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    try:
        invoice_id = sub.add_invoice(
            conn,
            contractor_name=args.contractor,
            invoice_reference=args.ref,
            total_amount=args.total,
            net_amount=args.net,
            vat_amount=args.vat,
            invoice_date=_parse_date(args.date),
            due_date=_parse_date(args.due),
            currency=args.currency,
            description=args.description or "",
            file_path=args.file,
        )
    except sub.DuplicateInvoice as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Recorded subcontractor invoice #{invoice_id}: {args.contractor} / {args.ref}")
    return 0


def _print_sub_table(rows) -> None:
    if not rows:
        print("(none)")
        return
    header = f"{'ID':>3}  {'Contractor':<22} {'Reference':<16} {'Total':>12}  {'Status':<7} {'Due':<10}"
    print(header)
    print("-" * len(header))
    for r in rows:
        print(
            f"{r['id']:>3}  {r['contractor_name'][:22]:<22} "
            f"{r['invoice_reference'][:16]:<16} "
            f"{format_money(r['total_amount'], ''):>12}  "
            f"{r['status']:<7} {r['due_date'] or '-':<10}"
        )


def cmd_sub_list(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    status = "unpaid" if args.unpaid else "paid" if args.paid else None
    _print_sub_table(sub.list_invoices(conn, status))
    return 0


def cmd_sub_pay(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    ok = sub.mark_paid(conn, args.id, _parse_date(args.date), args.ref or "")
    if not ok:
        print(f"error: no subcontractor invoice with id {args.id}", file=sys.stderr)
        return 1
    print(f"Marked invoice #{args.id} as paid.")
    return 0


def cmd_sub_reconcile(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    totals = sub.totals_by_status(conn)
    unpaid = totals.get("unpaid", money(0))
    paid = totals.get("paid", money(0))
    print("Subcontractor invoice reconciliation")
    print(f"  Unpaid (owed): {format_money(unpaid, '')}  ({len(sub.list_invoices(conn, 'unpaid'))} invoice(s))")
    print(f"  Paid:          {format_money(paid, '')}")
    print(f"  Total tracked: {format_money(unpaid + paid, '')}")
    print()
    print("Outstanding:")
    _print_sub_table(sub.list_invoices(conn, "unpaid"))
    return 0


# --------------------------------------------------------------------------- #
# parser
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="invoice", description=__doc__)
    parser.add_argument("--db", default=None, help="SQLite DB path (default: data/invoices.db)")
    sub_parsers = parser.add_subparsers(dest="command", required=True)

    gen = sub_parsers.add_parser("generate", help="Generate a client invoice PDF from TOML")
    gen.add_argument("toml", help="Path to the client invoice TOML file")
    gen.add_argument("--config", default=None, help="Company config TOML (default: config/company.toml)")
    gen.add_argument("--out", default="output", help="Output directory for the PDF")
    gen.add_argument("--no-record", action="store_true", help="Do not record the invoice in the DB")
    gen.set_defaults(func=cmd_generate)

    client = sub_parsers.add_parser("client", help="Manage stored client records")
    client_sub = client.add_subparsers(dest="client_command", required=True)

    cadd = client_sub.add_parser("add", help="Store a client for reuse")
    cadd.add_argument("key", help="Short slug to reference this client, e.g. 'fibrus'")
    cadd.add_argument("--name", required=True, help="Short / account name")
    cadd.add_argument("--legal-name", default=None)
    cadd.add_argument("--address", action="append", help="Address line (repeatable)")
    cadd.add_argument("--country", default=None)
    cadd.add_argument("--contact", default=None, help="Accounts email/contact")
    cadd.add_argument("--tax-id", default=None, help="Client's own tax/company ID (Customer Tax ID)")
    cadd.add_argument("--vat-rate", default=None, help="Per-client VAT rate, e.g. 0.0 for zero-rated")
    cadd.add_argument("--terms", type=int, default=None, help="Per-client payment terms (days)")
    cadd.set_defaults(func=cmd_client_add)

    clist = client_sub.add_parser("list", help="List stored clients")
    clist.set_defaults(func=cmd_client_list)

    cshow = client_sub.add_parser("show", help="Show one stored client")
    cshow.add_argument("key")
    cshow.set_defaults(func=cmd_client_show)

    crm = client_sub.add_parser("rm", help="Delete a stored client")
    crm.add_argument("key")
    crm.set_defaults(func=cmd_client_rm)

    contractor = sub_parsers.add_parser("contractor", help="Manage stored contractors (resources)")
    ct_sub = contractor.add_subparsers(dest="contractor_command", required=True)

    ctadd = ct_sub.add_parser("add", help="Store a contractor with their billing day rate")
    ctadd.add_argument("key", help="Short slug, e.g. 'abbey'")
    ctadd.add_argument("--name", required=True, help="Full name, e.g. 'Abbey McKee'")
    ctadd.add_argument("--role", default=None, help="e.g. 'Python Developer'")
    ctadd.add_argument("--day-rate", default=None, help="Client-billing day rate, e.g. 400")
    ctadd.set_defaults(func=cmd_contractor_add)

    ctlist = ct_sub.add_parser("list", help="List stored contractors")
    ctlist.set_defaults(func=cmd_contractor_list)

    ctrm = ct_sub.add_parser("rm", help="Delete a stored contractor")
    ctrm.add_argument("key")
    ctrm.set_defaults(func=cmd_contractor_rm)

    subc = sub_parsers.add_parser("sub", help="Manage subcontractor invoices")
    sub_sub = subc.add_subparsers(dest="sub_command", required=True)

    add = sub_sub.add_parser("add", help="Record a received subcontractor invoice")
    add.add_argument("--contractor", required=True)
    add.add_argument("--ref", required=True, help="Contractor's invoice reference")
    add.add_argument("--total", required=True, help="Gross total amount")
    add.add_argument("--net", default=None, help="Net amount (optional)")
    add.add_argument("--vat", default=None, help="VAT amount (optional)")
    add.add_argument("--date", default=None, help="Invoice date YYYY-MM-DD")
    add.add_argument("--due", default=None, help="Due date YYYY-MM-DD")
    add.add_argument("--currency", default="GBP")
    add.add_argument("--description", default=None)
    add.add_argument("--file", default=None, help="Path to a PDF/scan to store")
    add.set_defaults(func=cmd_sub_add)

    lst = sub_sub.add_parser("list", help="List subcontractor invoices")
    group = lst.add_mutually_exclusive_group()
    group.add_argument("--unpaid", action="store_true")
    group.add_argument("--paid", action="store_true")
    lst.set_defaults(func=cmd_sub_list)

    pay = sub_sub.add_parser("pay", help="Mark a subcontractor invoice as paid")
    pay.add_argument("id", type=int)
    pay.add_argument("--ref", default=None, help="Payment reference")
    pay.add_argument("--date", default=None, help="Paid date YYYY-MM-DD")
    pay.set_defaults(func=cmd_sub_pay)

    rec = sub_sub.add_parser("reconcile", help="Show paid/unpaid totals and outstanding")
    rec.set_defaults(func=cmd_sub_reconcile)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
