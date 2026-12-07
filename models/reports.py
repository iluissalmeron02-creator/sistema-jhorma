from __future__ import annotations

from datetime import date, timedelta
from utils.money import usd_to_bs


METHOD_NAMES = {"cash": "Efectivo", "mobile": "Pago móvil", "card": "Tarjeta", "credit": "Fiado"}


class Reports:
    def __init__(self, db):
        self.db = db

    def summary(self, day):
        day = date.fromisoformat(day).isoformat()
        sales = self.db.conn.execute("""SELECT COUNT(*) AS count,COALESCE(SUM(total_usd_cents),0) AS usd,
            COALESCE(SUM(total_bs_cents),0) AS bs,COALESCE(SUM(change_usd_cents),0) AS change_usd,
            COALESCE(SUM(rounding_bs_cents),0) AS rounding_bs
            FROM sales WHERE day=?""", (day,)).fetchone()
        credit = self.db.conn.execute("""SELECT COALESCE(SUM(p.usd_cents),0) FROM payments p
            JOIN sales s ON s.id=p.sale_id WHERE s.day=? AND p.method='credit'""", (day,)).fetchone()[0]
        repayments = self.db.conn.execute("SELECT COALESCE(SUM(usd_cents),0) FROM credit_payments WHERE day=?", (day,)).fetchone()[0]
        # Flujo por moneda original, incluyendo abonos y descontando el vuelto que se entregó.
        accounts = {}
        rows = self.db.conn.execute("""SELECT p.method,p.currency,SUM(p.amount_cents) AS amount
            FROM payments p JOIN sales s ON s.id=p.sale_id WHERE s.day=? AND p.method!='credit'
            GROUP BY p.method,p.currency UNION ALL
            SELECT method,currency,SUM(amount_cents) FROM credit_payments WHERE day=? GROUP BY method,currency""", (day, day))
        for row in rows:
            key = (row["method"], row["currency"])
            accounts[key] = accounts.get(key, 0) + row["amount"]
        for row in self.db.conn.execute("""SELECT change_currency,SUM(CASE WHEN change_currency='USD'
            THEN change_usd_cents ELSE change_bs_cents END) AS amount FROM sales WHERE day=? GROUP BY change_currency""", (day,)):
            key = ("cash", row["change_currency"])
            accounts[key] = accounts.get(key, 0) - row["amount"]
        return {"day": day, "count": sales["count"], "usd": sales["usd"], "bs": sales["bs"],
                "credit_usd": credit, "repayments_usd": repayments,
                "rounding_bs": sales["rounding_bs"],
                "collected_usd": sales["usd"] - credit + repayments,
                "accounts": [{"method": k[0], "currency": k[1], "amount_cents": v}
                             for k, v in sorted(accounts.items()) if v]}

    def daily(self, end_day, days=7):
        end = date.fromisoformat(end_day)
        start = end - timedelta(days=days - 1)
        data = {r["day"]: dict(r) for r in self.db.conn.execute("""SELECT day,COUNT(*) AS count,
            SUM(total_usd_cents) AS usd,SUM(total_bs_cents) AS bs FROM sales
            WHERE day BETWEEN ? AND ? GROUP BY day""", (start.isoformat(), end.isoformat()))}
        return [data.get((start + timedelta(days=i)).isoformat(),
                         {"day": (start + timedelta(days=i)).isoformat(), "count": 0, "usd": 0, "bs": 0})
                for i in range(days)]

    def top(self, end_day, limit=10):
        start = (date.fromisoformat(end_day) - timedelta(days=6)).isoformat()
        totals = {}
        for row in self.db.conn.execute("""SELECT si.product_id,si.name,si.qty_milli,si.subtotal_cents,s.rate
            FROM sale_items si JOIN sales s ON s.id=si.sale_id WHERE s.day BETWEEN ? AND ?""", (start, end_day)):
            item = totals.setdefault(row["product_id"], {"product_id": row["product_id"], "name": row["name"],
                                                        "qty_milli": 0, "usd": 0, "bs": 0})
            item["qty_milli"] += row["qty_milli"]
            item["usd"] += row["subtotal_cents"]
            item["bs"] += usd_to_bs(row["subtotal_cents"], row["rate"])
        return sorted(totals.values(), key=lambda x: (x["qty_milli"], x["usd"]), reverse=True)[:limit]

    def sales(self, day, limit=150):
        return [dict(r) for r in self.db.conn.execute("SELECT * FROM sales WHERE day=? ORDER BY id DESC LIMIT ?", (day, limit))]

    def detail(self, sale_id):
        row = self.db.conn.execute("SELECT * FROM sales WHERE id=?", (sale_id,)).fetchone()
        if not row:
            raise ValueError("La venta no existe.")
        return {"sale": dict(row), "items": [dict(r) for r in self.db.conn.execute("SELECT * FROM sale_items WHERE sale_id=?", (sale_id,))],
                "payments": [dict(r) for r in self.db.conn.execute("SELECT * FROM payments WHERE sale_id=?", (sale_id,))]}
