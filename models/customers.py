import re
import sqlite3


class Customers:
    def __init__(self, db, clock):
        self.db, self.clock = db, clock

    def save(self, name, document, phone, customer_id=None):
        name = name.strip()
        document = re.sub(r"[.\s]", "", document.strip().upper())
        phone = phone.strip()
        if not name or len(name) > 120:
            raise ValueError("Escriba el nombre del cliente (hasta 120 caracteres).")
        if not re.fullmatch(r"[VEJGP]?[-]?\d{4,12}", document):
            raise ValueError("Cédula inválida. Ejemplo: V-12345678.")
        # V123 y V-123 se consideran el mismo documento.
        if document[0].isdigit():
            document = "V-" + document
        elif "-" not in document:
            document = document[0] + "-" + document[1:]
        if not re.fullmatch(r"\+?[\d ()-]{7,25}", phone):
            raise ValueError("Escriba un teléfono de contacto válido.")
        try:
            with self.db.transaction() as conn:
                if customer_id:
                    if conn.execute("UPDATE customers SET name=?,document=?,phone=? WHERE id=?",
                                    (name, document, phone, customer_id)).rowcount != 1:
                        raise ValueError("El cliente no existe.")
                else:
                    customer_id = conn.execute("INSERT INTO customers(name,document,phone,created_at) VALUES(?,?,?,?)",
                                               (name, document, phone, self.clock.stamp())).lastrowid
        except sqlite3.IntegrityError as exc:
            raise ValueError("Ya existe un cliente con esa cédula.") from exc
        return customer_id

    def search(self, text="", limit=300):
        # Parámetros enlazados: los datos nunca se interpretan como SQL.
        pattern = "%" + text.strip()[:120] + "%"
        return [dict(r) for r in self.db.conn.execute("""SELECT c.*,COALESCE(SUM(cr.balance_cents),0) AS balance_cents
            FROM customers c LEFT JOIN credits cr ON cr.customer_id=c.id
            WHERE c.name LIKE ? OR c.document LIKE ? OR c.phone LIKE ?
            GROUP BY c.id ORDER BY c.name LIMIT ?""", (pattern, pattern, pattern, limit))]
