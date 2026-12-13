"""Input parsing shared by the REST API and the agent tools.

Every helper raises DomainError (HTTP 400 with a readable message) instead of letting a bad value
reach Decimal/date/FX code and surface as a 500.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation

from .money import D
from .sandbox import fx
from .services.context import DomainError

# Far above any sandbox balance or limit; stops 1e400-style input from overflowing the maths.
MAX_AMOUNT = Decimal("1000000000000")

CURRENCY_ALIASES = {
    "POUND": "GBP", "POUNDS": "GBP", "£": "GBP", "TAKA": "BDT", "TK": "BDT", "NAIRA": "NGN",
    "RUPEE": "INR", "RUPEES": "INR", "DOLLAR": "USD", "DOLLARS": "USD", "$": "USD", "C$": "CAD",
}


def number(value: object, name: str = "amount") -> Decimal:
    """Any finite number (may be zero or negative, e.g. an FX shock percentage)."""
    try:
        out = D(str(value).strip().replace(",", "").replace("£", "").replace("$", ""))
    except (InvalidOperation, ValueError) as exc:
        raise DomainError(f"{name} must be a number") from exc
    if not out.is_finite():
        raise DomainError(f"{name} must be a number")
    if abs(out) > MAX_AMOUNT:
        raise DomainError(f"{name} is too large")
    return out


def amount(value: object, name: str = "amount") -> Decimal:
    """A positive, finite money amount."""
    out = number(value, name)
    if out <= 0:
        raise DomainError(f"{name} must be positive")
    return out


def currency(value: str, name: str = "currency") -> str:
    v = str(value).strip().upper()
    v = CURRENCY_ALIASES.get(v, v)
    if v not in fx.supported_currencies():
        raise DomainError(f"Unsupported {name} {value}")
    return v


def iso_date(value: str, name: str = "deadline") -> date:
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError as exc:
        raise DomainError(f"{name} must be YYYY-MM-DD") from exc


_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def day_label(value: object) -> str:
    """'2026-12-17T…' -> 'Thu 17 Dec'. Given to the model ready-made so it never has to work out a weekday."""
    try:
        d = date.fromisoformat(str(value)[:10])
    except ValueError:
        return str(value)
    return f"{_DAYS[d.weekday()]} {d.day} {_MONTHS[d.month - 1]}"
