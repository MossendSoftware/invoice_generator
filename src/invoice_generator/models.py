"""Domain models for client invoices.

Money is computed with :mod:`decimal` throughout. A line is either day-rate
based (``day_rate`` x ``days``), unit based (``unit_price`` x ``quantity``) or a
flat ``amount``. Display extras (``resource``, ``days_worked``) are optional and
requested by some clients.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .money import money, to_decimal


@dataclass(frozen=True)
class Company:
    name: str
    trading_as: str = ""
    address_lines: list[str] = field(default_factory=list)
    country: str = ""
    email: str = ""
    phone: str = ""
    vat_number: str = ""
    company_number: str = ""
    currency: str = "GBP"
    currency_symbol: str = "£"
    # bank
    bank_name: str = ""
    bank_account_name: str = ""
    bank_sort_code: str = ""
    bank_account_number: str = ""
    bank_iban: str = ""
    # invoicing defaults
    number_prefix: str = "INV-"
    number_pad: int = 4
    payment_terms_days: int = 30
    default_vat_rate: Decimal = Decimal("0.20")

    @property
    def display_name(self) -> str:
        """Header name, e.g. 'MOSSEND SOFTWARE LTD trading as Mossend Software'."""
        if self.trading_as:
            return f"{self.name} trading as {self.trading_as}"
        return self.name


@dataclass(frozen=True)
class Client:
    name: str
    legal_name: str = ""
    address_lines: list[str] = field(default_factory=list)
    country: str = ""
    contact: str = ""
    tax_id: str = ""   # client's own tax/company ID, shown as "Customer Tax ID"


@dataclass
class LineItem:
    description: str
    day_rate: Decimal | None = None
    days: Decimal | None = None
    unit_price: Decimal | None = None
    quantity: Decimal | None = None
    amount: Decimal | None = None
    resource: str = ""
    days_worked: list[date] = field(default_factory=list)
    person: str = ""  # who the line is for (contractor/resource); used for naming, not rendered

    def __post_init__(self) -> None:
        # If a list of worked days is supplied but a day count is not, infer it.
        if self.days is None and self.days_worked:
            self.days = to_decimal(len(self.days_worked))

    @property
    def line_total(self) -> Decimal:
        if self.day_rate is not None and self.days is not None:
            return money(to_decimal(self.day_rate) * to_decimal(self.days))
        if self.unit_price is not None and self.quantity is not None:
            return money(to_decimal(self.unit_price) * to_decimal(self.quantity))
        if self.amount is not None:
            return money(self.amount)
        raise ValueError(
            f"Line item {self.description!r} has no amount: provide "
            "(day_rate + days), (unit_price + quantity), or amount."
        )


@dataclass
class Invoice:
    company: Company
    client: Client
    invoice_number: str
    issue_date: date
    due_date: date
    line_items: list[LineItem]
    vat_rate: Decimal
    po_number: str = ""
    description: str = ""
    notes: str = ""

    @property
    def net_total(self) -> Decimal:
        return money(sum((li.line_total for li in self.line_items), Decimal("0")))

    @property
    def vat_amount(self) -> Decimal:
        return money(self.net_total * to_decimal(self.vat_rate))

    @property
    def total(self) -> Decimal:
        return money(self.net_total + self.vat_amount)

    @property
    def sole_person(self) -> str:
        """The single resource name if this invoice is for exactly one person, else ''."""
        names = {li.person for li in self.line_items if li.person}
        return next(iter(names)) if len(names) == 1 else ""
