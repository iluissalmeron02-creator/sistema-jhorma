from __future__ import annotations

import sqlite3
import uuid

from utils.money import cents, quantity, normalize


class Products:
    def __init__(self, db, clock):
        self.db, self.clock = db, clock

    def get(self, product_id):
        row = self.db.conn.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
        if not row:
            raise ValueError("El producto ya no existe.")
        return dict(row)

    def by_barcode(self, barcode):
        row = self.db.conn.execute("SELECT * FROM products WHERE barcode=?", (barcode.strip(),)).fetchone()
        return dict(row) if row else None

    def search(self, text="", limit=200):
        text = text.strip()[:120]
        if not text:
            rows = self.db.conn.execute("SELECT * FROM products ORDER BY search_name LIMIT ?", (limit,))
        else:
            pattern = "%" + normalize(text).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            rows = self.db.conn.execute("""SELECT * FROM products WHERE barcode=? OR search_name LIKE ? ESCAPE '\\'
                OR category LIKE ? ESCAPE '\\' ORDER BY (barcode=?) DESC, search_name LIMIT ?""",
                (text, pattern, pattern, text, limit))
        return [dict(r) for r in rows]

    def save(self, *, name, category, price, stock, critical, barcode="", image_path="", product_id=None):
        name, category = name.strip(), category.strip()
        barcode = barcode.strip() or "INT-" + uuid.uuid4().hex[:12].upper()
        if not name or len(name) > 120:
            raise ValueError("El nombre es obligatorio y admite hasta 120 caracteres.")
        if not category or len(category) > 60:
            raise ValueError("Escriba una categoría de hasta 60 caracteres.")
        if len(barcode) > 80 or any(ord(c) < 32 for c in barcode):
            raise ValueError("Código de barras inválido (máximo 80 caracteres).")
        price_cents = cents(price, "Precio", positive=True)
        stock_milli = quantity(stock, signed=product_id is not None)
        critical_milli = quantity(critical)
        if image_path:
            self.db.paths.path(image_path)
        values = (barcode, name, normalize(name), category, price_cents, stock_milli,
                  critical_milli, image_path, self.clock.stamp())
        try:
            with self.db.transaction() as conn:
                old_stock = 0
                if product_id is not None:
                    old_stock = self.get(product_id)["stock_milli"]
                    conn.execute("""UPDATE products SET barcode=?,name=?,search_name=?,category=?,price_cents=?,
                        stock_milli=?,critical_milli=?,image_path=?,updated_at=? WHERE id=?""", (*values, product_id))
                else:
                    cur = conn.execute("""INSERT INTO products(barcode,name,search_name,category,price_cents,
                        stock_milli,critical_milli,image_path,updated_at,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                        (*values, self.clock.stamp()))
                    product_id = cur.lastrowid
                delta = stock_milli - old_stock
                if delta:
                    conn.execute("""INSERT INTO stock_movements(product_id,delta_milli,reason,created_at)
                        VALUES(?,?,?,?)""", (product_id, delta, "Ajuste de inventario", self.clock.stamp()))
        except sqlite3.IntegrityError as exc:
            raise ValueError("Ese código ya está registrado. Busque el producto para editarlo.") from exc
        return self.get(product_id)

    def restock_one(self, product_id):
        with self.db.transaction() as conn:
            self.get(product_id)
            conn.execute("UPDATE products SET stock_milli=stock_milli+1000,updated_at=? WHERE id=?",
                         (self.clock.stamp(), product_id))
            conn.execute("INSERT INTO stock_movements(product_id,delta_milli,reason,created_at) VALUES(?,1000,?,?)",
                         (product_id, "Entrada por escáner +1", self.clock.stamp()))

    def low_stock(self, *, preventive=False):
        condition = "stock_milli<=critical_milli"
        if preventive:
            condition = "stock_milli<=critical_milli+MAX(1000,critical_milli/5)"
        return [dict(r) for r in self.db.conn.execute(
            f"SELECT * FROM products WHERE {condition} ORDER BY stock_milli-critical_milli,search_name")]

    def alerts_count(self):
        return self.db.conn.execute("SELECT COUNT(*) FROM products WHERE stock_milli<=critical_milli").fetchone()[0]

    def preventive_count(self):
        return self.db.conn.execute("""SELECT COUNT(*) FROM products WHERE stock_milli>critical_milli
            AND stock_milli<=critical_milli+MAX(1000,critical_milli/5)""").fetchone()[0]
