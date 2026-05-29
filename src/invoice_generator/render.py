"""Render an :class:`Invoice` to HTML (Jinja2) and then PDF (WeasyPrint)."""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .models import Invoice
from .money import format_money

_TEMPLATE_DIR = Path(__file__).parent / "templates"

_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATE_DIR)),
    autoescape=select_autoescape(["html"]),
)


def _build_context(invoice: Invoice) -> dict:
    sym = invoice.company.currency_symbol
    vat_pct = float(invoice.vat_rate * 100)
    tax_label = f"{vat_pct:g}% VAT" if invoice.vat_rate > 0 else "No VAT"

    lines = []
    for li in invoice.line_items:
        # Map the line onto Qty / Unit price columns: day-rate lines show
        # days @ day_rate, unit lines show quantity @ unit_price, flat lines
        # leave both blank and show only the total.
        if li.day_rate is not None and li.days is not None:
            qty = f"{li.days:g}"
            unit_price = format_money(li.day_rate, sym)
        elif li.unit_price is not None and li.quantity is not None:
            qty = f"{li.quantity:g}"
            unit_price = format_money(li.unit_price, sym)
        else:
            qty = ""
            unit_price = ""
        lines.append(
            {
                "description": li.description,
                "qty": qty,
                "unit_price": unit_price,
                "tax": tax_label,
                "resource": li.resource,
                "days_worked": [d.strftime("%d %b %Y") for d in li.days_worked],
                "total": format_money(li.line_total, sym),
            }
        )

    return {
        "company": invoice.company,
        "client": invoice.client,
        "invoice_number": invoice.invoice_number,
        "issue_date": invoice.issue_date.strftime("%d %b %Y"),
        "due_date": invoice.due_date.strftime("%d %b %Y"),
        "po_number": invoice.po_number,
        "description": invoice.description,
        "notes": invoice.notes,
        "currency": invoice.company.currency,
        "lines": lines,
        "net_total": format_money(invoice.net_total, sym),
        "vat_amount": format_money(invoice.vat_amount, sym),
        "total": format_money(invoice.total, sym),
        "total_due": format_money(invoice.total, sym),
    }


def render_html(invoice: Invoice) -> str:
    template = _env.get_template("invoice.html")
    return template.render(**_build_context(invoice))


def render_pdf(invoice: Invoice, output_path: str | Path) -> Path:
    from weasyprint import HTML  # imported lazily; pulls in native libs

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    html = render_html(invoice)
    HTML(string=html, base_url=str(_TEMPLATE_DIR)).write_pdf(str(output_path))
    return output_path
