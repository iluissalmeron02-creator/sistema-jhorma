from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import uuid

from utils.money import line_total, quantity


@dataclass(frozen=True)
class CartSnapshot:
    token: str
    version: str
    items: tuple
    total_cents: int


class Cart:
    def __init__(self, db, clock):
        self.db, self.clock = db, clock

    def snapshot(self):
        session = self.db.conn.execute("SELECT * FROM active_cart WHERE id=1").fetchone()
        rows = [dict(r) for r in self.db.conn.execute("SELECT * FROM cart_items ORDER BY rowid")]
        for row in rows:
            row["subtotal_cents"] = line_total(row["price_cents"], row["qty_milli"])
        digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
        return CartSnapshot(session["token"] if session else "", digest, tuple(rows),
                            sum(r["subtotal_cents"] for r in rows))

    def add(self, product, amount):
        milli = quantity(amount, positive=True)
        with self.db.transaction() as conn:
            stamp = self.clock.stamp()
            conn.execute("INSERT OR IGNORE INTO active_cart(id,token,created_at,updated_at) VALUES(1,?,?,?)",
                         (uuid.uuid4().hex, stamp, stamp))
            existing = conn.execute("SELECT qty_milli FROM cart_items WHERE product_id=?", (product["id"],)).fetchone()
            if existing:
                if existing[0] + milli > 10**12:
                    raise ValueError("La cantidad del carrito excede el límite permitido.")
                conn.execute("UPDATE cart_items SET qty_milli=qty_milli+? WHERE product_id=?", (milli, product["id"]))
            else:
                conn.execute("""INSERT INTO cart_items(product_id,barcode,name,price_cents,qty_milli)
                    VALUES(?,?,?,?,?)""", (product["id"], product["barcode"], product["name"], product["price_cents"], milli))
            conn.execute("UPDATE active_cart SET updated_at=? WHERE id=1", (stamp,))

    def set_quantity(self, product_id, amount):
        milli = quantity(amount, positive=True)
        with self.db.transaction() as conn:
            if conn.execute("UPDATE cart_items SET qty_milli=? WHERE product_id=?", (milli, product_id)).rowcount != 1:
                raise ValueError("El producto ya no está en el carrito.")
            conn.execute("UPDATE active_cart SET updated_at=? WHERE id=1", (self.clock.stamp(),))

    def remove(self, product_id):
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM cart_items WHERE product_id=?", (product_id,))
            if not conn.execute("SELECT 1 FROM cart_items LIMIT 1").fetchone():
                conn.execute("DELETE FROM active_cart")
            else:
                conn.execute("UPDATE active_cart SET updated_at=?", (self.clock.stamp(),))

    def clear(self):
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM active_cart")
