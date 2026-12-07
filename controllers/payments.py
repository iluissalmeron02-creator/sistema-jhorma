from dataclasses import dataclass
from decimal import Decimal

from utils.money import cents, bs_to_usd, rate_value, rounded, usd_to_bs


@dataclass(frozen=True)
class Tender:
    method: str
    currency: str
    amount_cents: int
    usd_cents: int
    customer_id: int | None = None


def tender(method, currency, amount, rate, customer_id=None):
    if method not in ("cash", "mobile", "card", "credit"):
        raise ValueError("Método de pago desconocido.")
    if currency not in ("USD", "Bs"):
        raise ValueError("Moneda desconocida.")
    if method in ("mobile", "card") and currency != "Bs":
        raise ValueError("Pago móvil y tarjeta se registran en bolívares.")
    if method == "credit" and (currency != "USD" or not customer_id):
        raise ValueError("Seleccione un cliente para el fiado y exprese el saldo en dólares.")
    amount_cents = cents(amount, positive=True)
    converted = amount_cents if currency == "USD" else bs_to_usd(amount_cents, rate)
    if converted <= 0:
        raise ValueError("El monto equivale a menos de un centavo de dólar.")
    if converted > 100_000_000_000:
        raise ValueError("El equivalente del pago excede el límite de mil millones de dólares.")
    return Tender(method, currency, amount_cents, converted, customer_id if method == "credit" else None)


def validate_tenders(payments, total, rate):
    if not payments or total <= 0:
        raise ValueError("Agregue productos y al menos un pago.")
    if len(payments) > 50:
        raise ValueError("Se admiten hasta 50 partes de pago por venta.")
    # Revalidar las estructuras recibidas: no confiar en los totales calculados por una ventana.
    verified = [tender(p.method, p.currency, format(Decimal(p.amount_cents) / 100, "f"), rate, p.customer_id)
                for p in payments]
    credit = [p for p in verified if p.method == "credit"]
    if len(credit) > 1:
        raise ValueError("Asocie el fiado a un solo cliente por venta.")
    state = settlement(verified, total, rate)
    if any(abs(state[k]) > 9_223_372_036_854_775_807 for k in ("received_bs", "change_bs", "paid_usd")):
        raise ValueError("El monto convertido está fuera del rango de almacenamiento. Revise la tasa.")
    if state["pending_bs"] > 0:
        raise ValueError("El pago no cubre el total de la venta. Complete el pendiente en bolívares.")
    noncash = received_bs([p for p in verified if p.method != "cash"], rate)
    tolerance = rounded(rate_value(rate) / 2) if credit else 0
    if noncash > usd_to_bs(total, rate) + tolerance:
        raise ValueError("El excedente debe provenir de efectivo; revise tarjeta, pago móvil y fiado.")
    return verified, state["change_usd"], credit[0] if credit else None


def received_bs(payments, rate):
    rate = rate_value(rate)
    return rounded(sum((Decimal(p.amount_cents) * (rate if p.currency == "USD" else 1)
                        for p in payments), Decimal(0)))


def settlement(payments, total, rate):
    """Liquidar en centavos Bs. evita reconvertir un vuelto USD previamente redondeado."""
    rate = rate_value(rate)
    paid_bs = received_bs(payments, rate)
    total_bs = usd_to_bs(total, rate)
    delta = paid_bs - total_bs
    adjustment = 0
    # El principal de un fiado se registra en centavos USD. Su ajuste máximo
    # es medio centavo USD, queda auditado y se muestra antes de confirmar.
    credit = any(p.method == "credit" for p in payments)
    tolerance = rounded(rate / 2) if credit else 0
    noncash_excess = max(0, received_bs([p for p in payments if p.method != "cash"], rate) - total_bs)
    if credit and abs(delta) <= tolerance:
        adjustment, delta = delta, 0
    elif credit and 0 < noncash_excess <= tolerance:
        adjustment, delta = noncash_excess, delta - noncash_excess
    change_bs = max(0, delta)
    return {"received_bs": paid_bs, "pending_bs": max(0, -delta), "change_bs": change_bs,
            "change_usd": bs_to_usd(change_bs, rate), "paid_usd": bs_to_usd(paid_bs, rate),
            "adjustment_bs": adjustment}
