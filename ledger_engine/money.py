"""Money is stored as whole cents (int). Floats are never accepted."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation


def parse_amount(text: str) -> int:
    """Parse a decimal string like '12.34' into cents (1234).

    Rejects floats, non-numbers, NaN/Infinity and more than 2 decimal places.
    """
    if not isinstance(text, str):
        raise TypeError("amount must be a string like '12.34', never a float")
    try:
        d = Decimal(text.strip())
    except InvalidOperation:
        raise ValueError(f"not a number: {text!r}") from None
    if not d.is_finite():
        raise ValueError(f"not a finite number: {text!r}")
    cents = d * 100
    if cents != cents.to_integral_value():
        raise ValueError(f"more than 2 decimal places: {text!r}")
    return int(cents)


def format_cents(cents: int) -> str:
    """1234 -> '12.34', -5 -> '-0.05'."""
    if isinstance(cents, bool) or not isinstance(cents, int):
        raise TypeError("cents must be an int")
    sign = "-" if cents < 0 else ""
    c = abs(cents)
    return f"{sign}{c // 100}.{c % 100:02d}"
