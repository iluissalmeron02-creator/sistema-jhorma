"""Dinero en centavos y cantidades en milésimas; sin aritmética float."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
import unicodedata

HUNDRED = Decimal(100)
THOUSAND = Decimal(1000)
MAX_VALUE = Decimal("1000000000")


def decimal_value(value, label="Valor") -> Decimal:
    text = str(value).strip().replace(" ", "")
    if not re.fullmatch(r"[+-]?\d+(?:[.,]\d+)?", text):
        raise ValueError(f"{label}: escriba un número sin separadores de miles.")
    try:
        result = Decimal(text.replace(",", "."))
    except InvalidOperation as exc:
        raise ValueError(f"{label} inválido.") from exc
    if not result.is_finite() or abs(result) > MAX_VALUE:
        raise ValueError(f"{label} está fuera del rango permitido.")
    return result


def scaled(value, factor: Decimal, label: str, *, positive=False, signed=False) -> int:
    amount = decimal_value(value, label)
    if (positive and amount <= 0) or (not signed and amount < 0):
        raise ValueError(f"{label} debe ser {'mayor que cero' if positive else 'positivo o cero'}.")
    units = amount * factor
    if units != units.to_integral_value():
        digits = 2 if factor == HUNDRED else 3
        raise ValueError(f"{label} admite hasta {digits} decimales.")
    return int(units)


def cents(value, label="Monto", *, positive=False) -> int:
    return scaled(value, HUNDRED, label, positive=positive)


def quantity(value, *, positive=False, signed=False) -> int:
    return scaled(value, THOUSAND, "Cantidad", positive=positive, signed=signed)


def rate_value(value) -> Decimal:
    rate = decimal_value(value, "Tasa")
    if rate <= 0 or rate.as_tuple().exponent < -8:
        raise ValueError("La tasa debe ser mayor que cero y tener hasta 8 decimales.")
    return rate


def rounded(value: Decimal) -> int:
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def usd_to_bs(usd_cents: int, rate) -> int:
    return rounded(Decimal(usd_cents) * rate_value(rate))


def bs_to_usd(bs_cents: int, rate) -> int:
    return rounded(Decimal(bs_cents) / rate_value(rate))


def line_total(price_cents: int, qty_milli: int) -> int:
    return rounded(Decimal(price_cents) * Decimal(qty_milli) / THOUSAND)


def money(value: int, currency="USD") -> str:
    value_text = f"{Decimal(value) / HUNDRED:,.2f}"
    value_text = value_text.replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{'$' if currency == 'USD' else 'Bs.'} {value_text}"


def qty(value: int) -> str:
    return format(Decimal(value) / THOUSAND, ".3f").rstrip("0").rstrip(".").replace(".", ",")


def amount_input(value: int, factor=100) -> str:
    return format(Decimal(value) / Decimal(factor), "f")


def normalize(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))
