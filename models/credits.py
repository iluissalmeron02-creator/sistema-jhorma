from datetime import date


class Credits:
    def __init__(self, db, clock):
        self.db, self.clock = db, clock

    def list(self, text="", include_paid=False, limit=300):
        pattern = "%" + text.strip()[:120] + "%"
        rows = self.db.conn.execute("""SELECT cr.*,c.name,c.document,c.phone FROM credits cr
            JOIN customers c ON c.id=cr.customer_id WHERE (? OR cr.balance_cents>0)
            AND (c.name LIKE ? OR c.document LIKE ?) ORDER BY cr.balance_cents=0,cr.opened_day,cr.id LIMIT ?""",
            (int(include_paid), pattern, pattern, limit))
        result = []
        for row in rows:
            item = dict(row)
            item["age_days"] = max(0, (self.clock.today() - date.fromisoformat(item["opened_day"])).days)
            result.append(item)
        return result

    def alert_count(self):
        from datetime import timedelta
        threshold = (self.clock.today() - timedelta(days=5)).isoformat()
        return self.db.conn.execute("SELECT COUNT(*) FROM credits WHERE balance_cents>0 AND opened_day<=?", (threshold,)).fetchone()[0]

    def history(self, credit_id):
        return [dict(r) for r in self.db.conn.execute(
            "SELECT * FROM credit_payments WHERE credit_id=? ORDER BY id", (credit_id,))]
