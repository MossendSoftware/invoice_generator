"""Money handling. All amounts are Decimal, never float, rounded HALF_UP to 2dp."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

_CENTS = Decimal("0.01")


def to_decimal(value) -> Decimal:
    """Coerce ints/floats/strings/Decimals to Decimal without float artefacts.

    Floats are routed through ``str`` so that ``650.10`` does not become
    ``650.0999999...``. TOML numeric values arrive as int or float.
    """
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def money(value) -> Decimal:
    """Quantize a value to 2 decimal places using banker-safe HALF_UP rounding."""
    return to_decimal(value).quantize(_CENTS, rounding=ROUND_HALF_UP)


def format_money(value, symbol: str = "") -> str:
    """Format a Decimal as a thousands-separated 2dp string, e.g. ``£1,234.50``."""
    return f"{symbol}{money(value):,.2f}"
