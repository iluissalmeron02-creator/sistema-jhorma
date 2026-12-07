from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import json
from urllib.request import Request, urlopen

from utils.money import rate_value

API_URL = "https://rates.dolarvzla.com/bcv/current.json"
API_DOCS = "https://www.dolarvzla.com/settings/api"


@dataclass(frozen=True)
class RateQuote:
    rate: Decimal
    effective_day: date
    source: str = "DolarVzla · BCV"


class DolarVzlaClient:
    """Sólo lectura HTTPS. Sin clave, sin enviar datos de la bodega."""
    def __init__(self, opener=None, timeout=4):
        self.opener = opener or urlopen
        self.timeout = timeout

    @staticmethod
    def parse(payload, today):
        candidates = []
        for key in ("current", "previous"):
            row = payload.get(key)
            if not isinstance(row, dict):
                continue
            try:
                day = date.fromisoformat(row["date"])
                rate = rate_value(row["usd"])
            except (KeyError, TypeError, ValueError):
                continue
            # No anticipar una tasa futura ni aceptar silenciosamente datos demasiado antiguos.
            if day <= today and (today - day).days <= 7:
                candidates.append(RateQuote(rate, day))
        if not candidates:
            raise ValueError("La API no tiene una tasa válida de los últimos 7 días que ya esté vigente.")
        return max(candidates, key=lambda quote: quote.effective_day)

    def fetch(self, today):
        request = Request(API_URL, headers={"User-Agent": "SistemaJhorma/1.0", "Accept": "application/json"})
        try:
            with self.opener(request, timeout=self.timeout) as response:
                body = response.read(131073)
            if len(body) > 131072:
                raise ValueError("La respuesta de la API supera el tamaño esperado.")
            payload = json.loads(body, parse_float=Decimal)
            if not isinstance(payload, dict):
                raise ValueError("Formato inesperado de la API.")
            return self.parse(payload, today)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise ValueError("No se pudo consultar DolarVzla. Puede ingresar la tasa manualmente.") from exc


class Rates:
    def __init__(self, db, clock):
        self.db, self.clock = db, clock

    def today(self):
        row = self.db.conn.execute("SELECT * FROM exchange_rates WHERE day=?", (self.clock.today().isoformat(),)).fetchone()
        return dict(row) if row else None

    def latest(self):
        row = self.db.conn.execute("SELECT * FROM exchange_rates ORDER BY day DESC LIMIT 1").fetchone()
        return dict(row) if row else None
