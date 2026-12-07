"""Fecha comercial de Venezuela, independiente de la zona del PC."""
from datetime import datetime, timedelta, timezone

VENEZUELA = timezone(timedelta(hours=-4), "America/Caracas")


class Clock:
    def now(self):
        return datetime.now(VENEZUELA)

    def today(self):
        return self.now().date()

    def stamp(self):
        return self.now().isoformat(timespec="seconds")
