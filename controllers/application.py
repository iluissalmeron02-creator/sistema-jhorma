from __future__ import annotations

from datetime import date, timedelta
import json

from controllers.payments import tender, validate_tenders, settlement
from models.cart import Cart
from models.credits import Credits
from models.customers import Customers
from models.products import Products
from models.rates import Rates
from models.reports import Reports
from utils.clock import Clock
from utils.money import rate_value, usd_to_bs


class Application:
    """Reglas de negocio independientes de Tk; transacciones completas por operación."""
    def __init__(self, db, clock=None):
        self.db = db
        self.clock = clock or Clock()
        self.products = Products(db, self.clock)
        self.cart = Cart(db, self.clock)
        self.rates = Rates(db, self.clock)
        self.customers = Customers(db, self.clock)
        self.credits = Credits(db, self.clock)
        self.reports = Reports(db)

    def shift(self):
        row = self.db.conn.execute("SELECT * FROM shifts WHERE day=?", (self.clock.today().isoformat(),)).fetchone()
        return dict(row) if row else None

    @property
    def rate(self):
        today = self.rates.today()
        if not today:
            raise ValueError("Registre la tasa de hoy antes de continuar.")
        return rate_value(today["rate"])

    def require_open_shift(self):
        shift = self.shift()
        if not shift:
            raise ValueError("Debe registrar la tasa y abrir la caja del día.")
        if shift["closed_at"]:
            raise ValueError("La caja de hoy ya está cerrada. Las ventas se habilitan el próximo día.")
        return shift

    def open_day(self, rate, source="Manual", effective_day=None):
        day = self.clock.today().isoformat()
        rate = rate_value(rate)
        effective_day = effective_day or day
        effective = date.fromisoformat(effective_day)
        if effective > self.clock.today():
            raise ValueError("La tasa no puede tener una fecha de vigencia futura.")
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT * FROM exchange_rates WHERE day=?", (day,)).fetchone()
            if existing and rate_value(existing["rate"]) != rate:
                raise ValueError("La tasa de hoy ya está fijada. El historial no se modifica.")
            # Sellar jornadas antiguas al cambiar el día, conservando su resumen original.
            old = conn.execute("SELECT id,day FROM shifts WHERE day<? AND closed_at IS NULL", (day,)).fetchall()
            for shift in old:
                summary = self.reports.summary(shift["day"])
                conn.execute("UPDATE shifts SET closed_at=?,close_reason=?,summary_json=? WHERE id=?",
                             (self.clock.stamp(), "Cambio de día", json.dumps(summary, ensure_ascii=False), shift["id"]))
            conn.execute("""INSERT OR IGNORE INTO exchange_rates(day,rate,source,effective_day,fetched_at)
                VALUES(?,?,?,?,?)""", (day, format(rate, "f"), source[:120], effective_day, self.clock.stamp()))
            conn.execute("INSERT OR IGNORE INTO shifts(day,opened_at) VALUES(?,?)", (day, self.clock.stamp()))
        return self.shift()

    def checkout(self, snapshot, payments, change_currency="USD"):
        if change_currency not in ("USD", "Bs"):
            raise ValueError("Seleccione la moneda del vuelto.")
        with self.db.transaction() as conn:
            # El token de carrito impide duplicar ventas tras doble clic o reintento.
            existing = conn.execute("SELECT id FROM sales WHERE cart_token=?", (snapshot.token,)).fetchone()
            if existing:
                return {"sale_id": existing["id"], "warnings": [], "already_saved": True}
            shift = self.require_open_shift()
            current = self.cart.snapshot()
            if not current.token or not current.items:
                raise ValueError("El carrito está vacío.")
            if current.token != snapshot.token or current.version != snapshot.version:
                raise ValueError("El carrito cambió. Cierre el cobro y revise sus productos.")
            if current.total_cents > 100_000_000_000 or any(i["subtotal_cents"] <= 0 for i in current.items):
                raise ValueError("Revise los subtotales: deben ser mayores que cero y el total no puede superar mil millones de dólares.")
            rate = self.rate
            payments, change, credit = validate_tenders(payments, current.total_cents, rate)
            state = settlement(payments, current.total_cents, rate)
            if credit and not conn.execute("SELECT 1 FROM customers WHERE id=?", (credit.customer_id,)).fetchone():
                raise ValueError("El cliente seleccionado no existe.")
            stamp, day = self.clock.stamp(), self.clock.today().isoformat()
            cur = conn.execute("""INSERT INTO sales(cart_token,shift_id,day,created_at,rate,total_usd_cents,
                total_bs_cents,tendered_usd_cents,change_usd_cents,change_bs_cents,change_currency,rounding_bs_cents,customer_id)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""", (current.token, shift["id"], day, stamp, format(rate, "f"),
                current.total_cents, usd_to_bs(current.total_cents, rate), state["paid_usd"],
                change, state["change_bs"], change_currency, state["adjustment_bs"], credit.customer_id if credit else None))
            sale_id = cur.lastrowid
            warnings = []
            for item in current.items:
                conn.execute("""INSERT INTO sale_items(sale_id,product_id,barcode,name,qty_milli,price_cents,subtotal_cents)
                    VALUES(?,?,?,?,?,?,?)""", (sale_id, item["product_id"], item["barcode"], item["name"],
                    item["qty_milli"], item["price_cents"], item["subtotal_cents"]))
                conn.execute("UPDATE products SET stock_milli=stock_milli-?,updated_at=? WHERE id=?",
                             (item["qty_milli"], stamp, item["product_id"]))
                conn.execute("INSERT INTO stock_movements(product_id,sale_id,delta_milli,reason,created_at) VALUES(?,?,?,?,?)",
                             (item["product_id"], sale_id, -item["qty_milli"], "Venta", stamp))
                stock = conn.execute("SELECT stock_milli,critical_milli FROM products WHERE id=?", (item["product_id"],)).fetchone()
                if stock["stock_milli"] <= 0:
                    warnings.append({"name": item["name"], "stock_milli": stock["stock_milli"]})
            for payment in payments:
                conn.execute("INSERT INTO payments(sale_id,method,currency,amount_cents,usd_cents) VALUES(?,?,?,?,?)",
                             (sale_id, payment.method, payment.currency, payment.amount_cents, payment.usd_cents))
            if credit:
                conn.execute("""INSERT INTO credits(sale_id,customer_id,principal_cents,balance_cents,opened_day,due_day)
                    VALUES(?,?,?,?,?,?)""", (sale_id, credit.customer_id, credit.usd_cents, credit.usd_cents, day,
                    (self.clock.today() + timedelta(days=7)).isoformat()))
            conn.execute("DELETE FROM active_cart WHERE id=1")
        return {"sale_id": sale_id, "warnings": warnings, "already_saved": False}

    def repay(self, credit_id, method, currency, amount):
        with self.db.transaction() as conn:
            shift = self.require_open_shift()
            if method == "credit":
                raise ValueError("Un abono debe ser efectivo, pago móvil o tarjeta.")
            payment = tender(method, currency, amount, self.rate)
            credit = conn.execute("SELECT * FROM credits WHERE id=?", (credit_id,)).fetchone()
            if not credit or credit["balance_cents"] == 0:
                raise ValueError("El crédito ya está pagado o no existe.")
            if payment.usd_cents > credit["balance_cents"]:
                raise ValueError("El abono excede el saldo pendiente. Ajuste el monto.")
            cur = conn.execute("""INSERT INTO credit_payments(credit_id,shift_id,day,created_at,method,currency,
                amount_cents,usd_cents,rate) VALUES(?,?,?,?,?,?,?,?,?)""", (credit_id, shift["id"],
                self.clock.today().isoformat(), self.clock.stamp(), method, currency, payment.amount_cents,
                payment.usd_cents, format(self.rate, "f")))
            conn.execute("UPDATE credits SET balance_cents=balance_cents-? WHERE id=?", (payment.usd_cents, credit_id))
        return cur.lastrowid

    def seal_day(self):
        with self.db.transaction() as conn:
            shift = self.shift()
            if not shift:
                raise ValueError("La caja del día no está abierta.")
            if shift["closed_at"]:
                return shift
            if self.cart.snapshot().items:
                raise ValueError("Hay una venta pendiente. Cóbrela o cancele el carrito antes de cerrar caja.")
            summary = self.reports.summary(shift["day"])
            conn.execute("UPDATE shifts SET closed_at=?,close_reason='Cierre de caja',summary_json=? WHERE id=?",
                         (self.clock.stamp(), json.dumps(summary, ensure_ascii=False), shift["id"]))
        return self.shift()

    def close_day(self):
        shift = self.seal_day()
        backup = self.db.backup(shift["day"], "cierre", shift["id"])
        return {"shift": shift, "backup": backup}
