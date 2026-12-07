"""Carga datos ficticios exclusivamente en la base real de Jhorma para demostración."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from controllers import Application
from database import Database
from utils.money import usd_to_bs
from utils.paths import AppPaths, project_root


RATES = {
    "2026-12-01": "910.2500",
    "2026-12-02": "912.1000",
    "2026-12-03": "915.5000",
    "2026-12-04": "918.7500",
    "2026-12-05": "920.4000",
    "2026-12-06": "932.3518",
    "2026-12-07": "936.3518",
}

PRODUCTS = [
    ("759000000101", "Harina PAN 1 kg", "Víveres", "2.00", "42", "8"),
    ("759000000102", "Arroz Mary 1 kg", "Víveres", "1.85", "36", "8"),
    ("759000000103", "Aceite Primor 1 L", "Víveres", "3.75", "18", "5"),
    ("759000000104", "Café Fama 200 g", "Víveres", "3.20", "24", "6"),
    ("759000000105", "Refresco Cola 1,5 L", "Bebidas", "2.10", "28", "8"),
    ("759000000106", "Agua Minalba 600 ml", "Bebidas", "0.75", "50", "10"),
    ("759000000107", "Queso blanco · kg", "Charcutería", "5.50", "6.500", "1.500"),
    ("759000000108", "Jamón ahumado · kg", "Charcutería", "6.80", "4.750", "1.000"),
    ("759000000109", "Jabón de baño", "Limpieza", "1.35", "0", "6"),
    ("759000000110", "Detergente 1 kg", "Limpieza", "4.25", "14", "4"),
    ("759000000111", "Galletas dulces", "Snacks", "1.10", "32", "8"),
    ("759000000112", "Atún en lata", "Enlatados", "2.40", "22", "5"),
]

CUSTOMERS = [
    ("María Pérez", "V-12345678", "0412-555-0101"),
    ("José Rodríguez", "V-87654321", "0414-555-0102"),
    ("Ana González", "V-11223344", "0424-555-0103"),
    ("Carlos Martínez", "V-55667788", "0416-555-0104"),
]


def main():
    paths = AppPaths(project_root())
    db = Database(paths)
    app = Application(db)

    tables = (
        "stock_movements", "credit_payments", "credits", "payments", "sale_items",
        "sales", "cart_items", "active_cart", "shifts", "exchange_rates",
        "customers", "products",
    )
    try:
        with db.transaction() as conn:
            for table in tables:
                conn.execute(f"DELETE FROM {table}")

        product_ids = {}
        for barcode, name, category, price, stock, critical in PRODUCTS:
            product = app.products.save(barcode=barcode, name=name, category=category,
                                        price=price, stock=stock, critical=critical)
            product_ids[barcode] = product["id"]

        customer_ids = []
        for name, document, phone in CUSTOMERS:
            customer_ids.append(app.customers.save(name, document, phone))

        shift_ids = {}
        with db.transaction() as conn:
            for day, rate in RATES.items():
                stamp = f"{day}T09:00:00-04:00"
                conn.execute("""INSERT INTO exchange_rates(day,rate,source,effective_day,fetched_at)
                    VALUES(?,?,?,?,?)""", (day, rate, "DolarVzla - Demostración", day, stamp))
                closed = None if day == "2026-12-07" else f"{day}T18:00:00-04:00"
                cur = conn.execute("""INSERT INTO shifts(day,opened_at,closed_at,close_reason)
                    VALUES(?,?,?,?)""", (day, stamp, closed,
                                         None if closed is None else "Cierre de demostración"))
                shift_ids[day] = cur.lastrowid

        carts = [
            ("2026-12-01", "759000000101", 3, "cash", "USD", 600),
            ("2026-12-01", "759000000105", 2, "cash", "Bs", 420000),
            ("2026-12-02", "759000000103", 2, "card", "Bs", 685125),
            ("2026-12-02", "759000000112", 4, "mobile", "Bs", 876576),
            ("2026-12-03", "759000000107", 1, "credit", "USD", 550),
            ("2026-12-03", "759000000104", 3, "cash", "USD", 960),
            ("2026-12-04", "759000000101", 5, "cash", "USD", 1000),
            ("2026-12-04", "759000000110", 2, "mobile", "Bs", 781238),
            ("2026-12-05", "759000000108", 2, "credit", "USD", 1360),
            ("2026-12-05", "759000000106", 10, "cash", "USD", 750),
            ("2026-12-06", "759000000105", 6, "card", "Bs", 1192812),
            ("2026-12-06", "759000000111", 8, "cash", "USD", 880),
            ("2026-12-07", "759000000101", 7, "cash", "USD", 1400),
            ("2026-12-07", "759000000103", 2, "mobile", "Bs", 700000),
            ("2026-12-07", "759000000107", 1, "credit", "USD", 550),
        ]

        for index, (day, barcode, qty, method, currency, amount) in enumerate(carts, 1):
            product = app.products.search(barcode)[0]
            price = product["price_cents"]
            total = price * qty
            rate = Decimal(RATES[day])
            total_bs = usd_to_bs(total, rate)

            with db.transaction() as conn:
                cart_token = str(uuid4())
                cur = conn.execute("""INSERT INTO sales(cart_token,shift_id,day,created_at,rate,total_usd_cents,
                    total_bs_cents,tendered_usd_cents,change_usd_cents,change_bs_cents,change_currency,rounding_bs_cents,customer_id)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                        cart_token, shift_ids[day], day, f"{day}T{10 + index % 7:02d}:{index % 60:02d}:00-04:00",
                        RATES[day], total, total_bs, total if method != "credit" else 0,
                        0, 0, "USD", 0, customer_ids[(index - 1) % len(customer_ids)] if method == "credit" else None,
                    ))
                sale_id = cur.lastrowid
                conn.execute("""INSERT INTO sale_items(sale_id,product_id,barcode,name,qty_milli,price_cents,subtotal_cents)
                    VALUES(?,?,?,?,?,?,?)""", (sale_id, product["id"], barcode, product["name"], qty * 1000,
                                                 price, total))
                conn.execute("UPDATE products SET stock_milli=stock_milli-?,updated_at=? WHERE id=?",
                             (qty * 1000, f"{day}T12:00:00-04:00", product["id"]))
                conn.execute("INSERT INTO stock_movements(product_id,sale_id,delta_milli,reason,created_at) VALUES(?,?,?,?,?)",
                             (product["id"], sale_id, -qty * 1000, "Venta demostrativa", f"{day}T12:00:00-04:00"))

                usd_amount = total if method == "credit" else (total if currency == "USD" else int(total_bs / rate * 100))
                conn.execute("INSERT INTO payments(sale_id,method,currency,amount_cents,usd_cents) VALUES(?,?,?,?,?)",
                             (sale_id, method, currency, amount if method != "credit" else total,
                              usd_amount if method != "credit" else total))

                if method == "credit":
                    customer_id = customer_ids[(index - 1) % len(customer_ids)]
                    due = (date.fromisoformat(day) + timedelta(days=7)).isoformat()
                    conn.execute("""INSERT INTO credits(sale_id,customer_id,principal_cents,balance_cents,opened_day,due_day)
                        VALUES(?,?,?,?,?,?)""", (sale_id, customer_id, total, total, day, due))

        # Abonos demostrativos sobre dos fiados.
        credit_rows = db.conn.execute("SELECT id,balance_cents FROM credits ORDER BY id").fetchall()
        if credit_rows:
            first = dict(credit_rows[0])
            paid = min(100, first["balance_cents"])
            with db.transaction() as conn:
                conn.execute("""INSERT INTO credit_payments(credit_id,shift_id,day,created_at,method,currency,
                    amount_cents,usd_cents,rate) VALUES(?,?,?,?,?,?,?,?,?)""",
                    (first["id"], shift_ids["2026-12-07"], "2026-12-07", "2026-12-07T13:20:00-04:00",
                     "cash", "USD", paid, paid, RATES["2026-12-07"]))
                conn.execute("UPDATE credits SET balance_cents=balance_cents-? WHERE id=?", (paid, first["id"]))
        if len(credit_rows) > 1:
            second = dict(credit_rows[1])
            paid = min(200, second["balance_cents"])
            with db.transaction() as conn:
                conn.execute("""INSERT INTO credit_payments(credit_id,shift_id,day,created_at,method,currency,
                    amount_cents,usd_cents,rate) VALUES(?,?,?,?,?,?,?,?,?)""",
                    (second["id"], shift_ids["2026-12-07"], "2026-12-07", "2026-12-07T14:10:00-04:00",
                     "mobile", "Bs", usd_to_bs(paid, RATES["2026-12-07"]), paid, RATES["2026-12-07"]))
                conn.execute("UPDATE credits SET balance_cents=balance_cents-? WHERE id=?", (paid, second["id"]))

        db.backup("2026-12-07", "apertura")
        print("Datos demostrativos cargados en la base real de SISTEMA JHORMA.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
