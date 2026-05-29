"""Load the consultancy's own company details from ``config/company.toml``.

A ``config/company.local.toml`` (gitignored) takes precedence if present, so
bank details need not be committed.
"""

from __future__ import annotations

import tomllib
from decimal import Decimal
from pathlib import Path

from .models import Company

DEFAULT_CONFIG = Path("config/company.toml")
LOCAL_CONFIG = Path("config/company.local.toml")


def resolve_config_path(path: str | Path | None = None) -> Path:
    if path is not None:
        return Path(path)
    if LOCAL_CONFIG.exists():
        return LOCAL_CONFIG
    return DEFAULT_CONFIG


def load_company(path: str | Path | None = None) -> Company:
    config_path = resolve_config_path(path)
    if not config_path.exists():
        raise FileNotFoundError(
            f"Company config not found at {config_path}. "
            "Copy config/company.toml and fill in your details."
        )
    with config_path.open("rb") as fh:
        data = tomllib.load(fh)

    company = data.get("company", {})
    bank = data.get("bank", {})
    inv = data.get("invoicing", {})

    return Company(
        name=company.get("name", ""),
        trading_as=company.get("trading_as", ""),
        address_lines=list(company.get("address_lines", [])),
        country=company.get("country", ""),
        email=company.get("email", ""),
        phone=company.get("phone", ""),
        vat_number=company.get("vat_number", ""),
        company_number=company.get("company_number", ""),
        currency=company.get("currency", "GBP"),
        currency_symbol=company.get("currency_symbol", "£"),
        bank_name=bank.get("bank_name", ""),
        bank_account_name=bank.get("account_name", ""),
        bank_sort_code=bank.get("sort_code", ""),
        bank_account_number=bank.get("account_number", ""),
        bank_iban=bank.get("iban", ""),
        number_prefix=inv.get("number_prefix", "INV-"),
        number_pad=int(inv.get("number_pad", 4)),
        payment_terms_days=int(inv.get("payment_terms_days", 30)),
        default_vat_rate=Decimal(str(inv.get("default_vat_rate", "0.20"))),
    )
