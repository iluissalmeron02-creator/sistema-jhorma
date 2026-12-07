from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, date, timedelta
from decimal import Decimal
import io
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from controllers import Application
from controllers.payments import tender
from database import Database
from models.rates import DolarVzlaClient
from utils.clock import Clock, VENEZUELA
from utils.money import cents, quantity, line_total, money, usd_to_bs, rate_value
from utils.paths import AppPaths, safe_join, project_root


class FixedClock(Clock):
    def __init__(self):
        self.value = datetime(2026, 11, 13, 10, 0, tzinfo=VENEZUELA)

    def now(self):
        return self.value

    def advance(self, days):
        self.value += timedelta(days=days)


class POSTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.paths = AppPaths(self.temporary.name)
        self.db = Database(self.paths)
        self.clock = FixedClock()
        self.app = Application(self.db, self.clock)
        self.app.open_day("100.00")
        self.product = self.app.products.save(name="Café de prueba", category="Víveres", price="2.50", stock="3", critical="1", barcode="759123")
        self.customer_id = self.app.customers.save("Ana Pérez", "V-12345678", "0412-555-0101")

    def tearDown(self):
        self.db.close()
        self.temporary.cleanup()

    def sale(self, amount="1", method="cash", value="2.50", currency="USD", customer=None):
        self.app.cart.add(self.product, amount)
        snap = self.app.cart.snapshot()
        return self.app.checkout(snap, [tender(method, currency, value, self.app.rate, customer)])

    def test_database_pragmas(self):
        self.assertEqual(self.db.conn.execute("PRAGMA journal_mode").fetchone()[0], "wal")
        self.assertEqual(self.db.conn.execute("PRAGMA synchronous").fetchone()[0], 1)
        self.assertEqual(self.db.conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_durable_option(self):
        with tempfile.TemporaryDirectory() as folder:
            other = Database(AppPaths(folder), durable=True)
            try:
                self.assertEqual(other.conn.execute("PRAGMA synchronous").fetchone()[0], 2)
            finally:
                other.close()

    def test_search_does_not_modify_inventory(self):
        self.assertEqual(len(self.app.products.search("cafe")), 1)
        self.assertEqual(self.app.products.search("759123")[0]["id"], self.product["id"])
        self.assertEqual(self.app.products.get(self.product["id"])["stock_milli"], 3000)
        self.assertEqual(self.app.products.search("' OR 1=1 --"), [])

    def test_internal_barcode_and_restock(self):
        p = self.app.products.save(name="Queso", category="Charcutería", price="5", stock="1.250", critical="0.5")
        self.assertTrue(p["barcode"].startswith("INT-"))
        self.app.products.restock_one(p["id"])
        self.assertEqual(self.app.products.get(p["id"])["stock_milli"], 2250)

    def test_duplicate_product_rolls_back(self):
        with self.assertRaises(ValueError):
            self.app.products.save(name="Otro", category="Víveres", price="2", stock="20", critical="1", barcode="759123")
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM products").fetchone()[0], 1)
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM stock_movements").fetchone()[0], 1)

    def test_cart_survives_reopen(self):
        self.app.cart.add(self.product, "1.250")
        token = self.app.cart.snapshot().token
        self.db.close()
        self.db = Database(self.paths)
        self.app = Application(self.db, self.clock)
        cart = self.app.cart.snapshot()
        self.assertEqual(cart.token, token)
        self.assertEqual(cart.items[0]["qty_milli"], 1250)
        self.assertEqual(cart.total_cents, 313)

    def test_cart_preserves_price_snapshot(self):
        self.app.cart.add(self.product, "1")
        self.app.products.save(name="Café actualizado", category="Víveres", price="8", stock="3", critical="1", barcode="759123", product_id=self.product["id"])
        self.assertEqual(self.app.cart.snapshot().total_cents, 250)

    def test_cart_quantity_and_remove(self):
        self.app.cart.add(self.product, "1")
        self.app.cart.set_quantity(self.product["id"], "0.5")
        self.assertEqual(self.app.cart.snapshot().total_cents, 125)
        self.app.cart.remove(self.product["id"])
        self.assertFalse(self.app.cart.snapshot().token)

    def test_mixed_payment_credit_and_inventory_are_atomic(self):
        self.app.cart.add(self.product, "2")
        result = self.app.checkout(self.app.cart.snapshot(), [tender("cash", "USD", "2", self.app.rate),
            tender("mobile", "Bs", "150", self.app.rate), tender("credit", "USD", "1.50", self.app.rate, self.customer_id)])
        self.assertEqual(self.app.products.get(self.product["id"])["stock_milli"], 1000)
        self.assertEqual(self.app.credits.list()[0]["balance_cents"], 150)
        self.assertEqual(self.app.credits.list()[0]["due_day"], "2026-11-20")
        self.assertEqual(len(self.app.reports.detail(result["sale_id"])["payments"]), 3)
        self.assertFalse(self.app.cart.snapshot().items)

    def test_negative_stock_is_allowed_and_notified(self):
        result = self.sale("4", value="10")
        self.assertEqual(self.app.products.get(self.product["id"])["stock_milli"], -1000)
        self.assertEqual(result["warnings"][0]["stock_milli"], -1000)
        self.assertEqual(len(self.app.products.low_stock()), 1)

    def test_zero_stock_is_notified(self):
        result = self.sale("3", value="7.50")
        self.assertEqual(result["warnings"][0]["stock_milli"], 0)

    def test_change_is_recorded_in_one_currency_and_net_accounts(self):
        self.app.cart.add(self.product, "1")
        result = self.app.checkout(self.app.cart.snapshot(), [tender("cash", "USD", "10", "100")], "Bs")
        sale = self.app.reports.detail(result["sale_id"])["sale"]
        self.assertEqual(sale["change_usd_cents"], 750)
        self.assertEqual(sale["change_bs_cents"], 75000)
        accounts = self.app.reports.summary("2026-11-13")["accounts"]
        self.assertIn({"method": "cash", "currency": "USD", "amount_cents": 1000}, accounts)
        self.assertIn({"method": "cash", "currency": "Bs", "amount_cents": -75000}, accounts)

    def test_insufficient_payment_keeps_cart_and_stock(self):
        with self.assertRaises(ValueError):
            self.sale(value="1")
        self.assertEqual(len(self.app.cart.snapshot().items), 1)
        self.assertEqual(self.app.products.get(self.product["id"])["stock_milli"], 3000)
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 0)

    def test_card_overpayment_is_rejected(self):
        with self.assertRaises(ValueError):
            self.sale(method="card", currency="Bs", value="300")
        self.assertTrue(self.app.cart.snapshot().items)

    def test_change_bs_uses_original_payment_without_double_rounding(self):
        self.clock.advance(1)
        self.app.open_day("911.6243")
        result = self.sale(method="cash", currency="Bs", value="2500")
        sale = self.app.reports.detail(result["sale_id"])["sale"]
        self.assertEqual(sale["total_bs_cents"], 227906)
        self.assertEqual(sale["change_bs_cents"], 22094)
        self.assertEqual(sale["change_usd_cents"], 24)

    def test_underpaid_bs_is_rejected_even_when_usd_rounds_to_total(self):
        self.clock.advance(1)
        self.app.open_day("911.6243")
        with self.assertRaises(ValueError):
            self.sale(method="cash", currency="Bs", value="2279.00")

    def test_mixed_fiado_cent_adjustment_is_audited(self):
        self.clock.advance(1)
        self.app.open_day("911.6243")
        self.app.cart.add(self.product, "1")
        result = self.app.checkout(self.app.cart.snapshot(), [tender("mobile", "Bs", "1000", self.app.rate),
            tender("credit", "USD", "1.40", self.app.rate, self.customer_id)])
        self.assertEqual(self.app.credits.list()[0]["balance_cents"], 140)
        self.assertEqual(self.app.reports.detail(result["sale_id"])["sale"]["rounding_bs_cents"], -279)

    def test_injected_database_failure_rolls_back_entire_sale(self):
        with self.db.transaction() as conn:
            conn.execute("CREATE TRIGGER fail_payment BEFORE INSERT ON payments BEGIN SELECT RAISE(ABORT,'simulated'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.sale()
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 0)
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM sale_items").fetchone()[0], 0)
        self.assertEqual(self.app.products.get(self.product["id"])["stock_milli"], 3000)
        self.assertTrue(self.app.cart.snapshot().items)

    def test_idempotency_after_confirming_twice(self):
        self.app.cart.add(self.product, "1")
        snapshot = self.app.cart.snapshot()
        payments = [tender("cash", "USD", "2.50", "100")]
        first = self.app.checkout(snapshot, payments)
        second = self.app.checkout(snapshot, payments)
        self.assertEqual(first["sale_id"], second["sale_id"])
        self.assertTrue(second["already_saved"])
        self.assertEqual(self.app.products.get(self.product["id"])["stock_milli"], 2000)

    def test_stale_cart_cannot_be_charged(self):
        self.app.cart.add(self.product, "1")
        snapshot = self.app.cart.snapshot()
        self.app.cart.set_quantity(self.product["id"], "2")
        with self.assertRaisesRegex(ValueError, "carrito cambió"):
            self.app.checkout(snapshot, [tender("cash", "USD", "5", "100")])

    def test_credit_revalues_without_changing_usd_principal(self):
        self.sale(method="credit", customer=self.customer_id)
        self.clock.advance(5)
        self.app.open_day("130")
        credit = self.app.credits.list()[0]
        self.assertEqual(credit["balance_cents"], 250)
        self.assertEqual(usd_to_bs(credit["balance_cents"], self.app.rate), 32500)
        self.assertEqual(self.app.credits.alert_count(), 1)
        self.assertEqual(credit["age_days"], 5)

    def test_repayment_and_reports_do_not_double_count_revenue(self):
        self.sale(method="credit", customer=self.customer_id)
        credit_id = self.app.credits.list()[0]["id"]
        self.app.repay(credit_id, "mobile", "Bs", "100")
        self.assertEqual(self.app.credits.list()[0]["balance_cents"], 150)
        summary = self.app.reports.summary("2026-11-13")
        self.assertEqual(summary["usd"], 250)
        self.assertEqual(summary["repayments_usd"], 100)
        self.assertEqual(summary["collected_usd"], 100)
        with self.assertRaises(ValueError):
            self.app.repay(credit_id, "cash", "USD", "2")
        self.assertEqual(len(self.app.credits.history(credit_id)), 1)

    def test_fully_paid_credit_is_hidden(self):
        self.sale(method="credit", customer=self.customer_id)
        credit_id = self.app.credits.list()[0]["id"]
        self.app.repay(credit_id, "cash", "USD", "2.50")
        self.assertEqual(self.app.credits.list(), [])
        self.assertEqual(self.app.credits.list(include_paid=True)[0]["balance_cents"], 0)

    def test_customer_document_is_unique_and_editable(self):
        with self.assertRaises(ValueError):
            self.app.customers.save("Otra Ana", "V12345678", "0412-555-0101")
        self.app.customers.save("Ana Editada", "12345678", "0412-555-0101", self.customer_id)
        self.assertEqual(self.app.customers.search()[0]["name"], "Ana Editada")

    def test_rate_fixed_for_day_and_rollover_seals_old_day(self):
        with self.assertRaises(ValueError):
            self.app.open_day("101")
        self.app.cart.add(self.product, "1")
        token = self.app.cart.snapshot().token
        self.clock.advance(1)
        self.assertIsNone(self.app.rates.today())
        self.app.open_day("105")
        self.assertEqual(self.app.rate, Decimal("105"))
        old = self.db.conn.execute("SELECT * FROM shifts WHERE day='2026-11-13'").fetchone()
        self.assertTrue(old["closed_at"])
        self.assertEqual(self.app.cart.snapshot().token, token)

    def test_close_rejects_pending_cart(self):
        self.app.cart.add(self.product, "1")
        with self.assertRaises(ValueError):
            self.app.close_day()
        self.assertFalse(self.app.shift()["closed_at"])

    def test_closure_backup_contains_seal_and_prevents_new_sales(self):
        self.sale()
        result = self.app.close_day()
        with closing(sqlite3.connect(result["backup"])) as backup:
            self.assertEqual(backup.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(backup.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 1)
            self.assertTrue(backup.execute("SELECT closed_at FROM shifts").fetchone()[0])
        with self.assertRaises(ValueError):
            self.sale()
        self.assertEqual(self.app.close_day()["backup"], result["backup"])

    def test_backup_can_run_on_worker_and_keeps_cart(self):
        self.app.cart.add(self.product, "1.5")
        with ThreadPoolExecutor(max_workers=1) as pool:
            path = pool.submit(self.db.backup, "2026-11-13").result(timeout=10)
        with closing(sqlite3.connect(path)) as backup:
            self.assertEqual(backup.execute("SELECT qty_milli FROM cart_items").fetchone()[0], 1500)
        self.assertFalse(any(p.endswith(".tmp") for p in os.listdir(self.paths.path("backups"))))

    def test_corrupt_daily_backup_is_replaced(self):
        target = self.paths.path("backups/database-2026-11-13-apertura.db")
        with open(target, "wb") as handle:
            handle.write(b"interrupted-copy")
        self.assertEqual(self.db.backup("2026-11-13"), target)
        connection = sqlite3.connect(target)
        try:
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM products").fetchone()[0], 1)
        finally:
            connection.close()

    def test_report_seven_days_excludes_older_sales(self):
        self.sale()
        self.clock.advance(6)
        self.app.open_day("120")
        self.sale()
        rows = self.app.reports.daily("2026-11-19")
        self.assertEqual(len(rows), 7)
        self.assertEqual(sum(r["usd"] for r in rows), 500)
        self.assertEqual(sum(r["bs"] for r in rows), 55000)
        self.assertEqual(self.app.reports.top("2026-11-19")[0]["qty_milli"], 2000)
        self.assertEqual(self.app.reports.top("2026-11-20")[0]["qty_milli"], 1000)

    def test_abrupt_process_exit_preserves_committed_cart_and_rolls_back_incomplete_write(self):
        self.db.close()
        code = """import os,sys
from database import Database
from controllers import Application
from utils.paths import AppPaths
db=Database(AppPaths(sys.argv[1])); app=Application(db)
app.cart.add(app.products.get(int(sys.argv[2])), '1.250')
db.conn.execute('BEGIN IMMEDIATE')
db.conn.execute('UPDATE products SET stock_milli=-999999')
os._exit(77)
"""
        result = subprocess.run([sys.executable, "-c", code, self.paths.root, str(self.product["id"])], cwd=project_root(), timeout=10)
        self.assertEqual(result.returncode, 77)
        self.db = Database(self.paths)
        self.app = Application(self.db, self.clock)
        self.assertEqual(self.app.cart.snapshot().items[0]["qty_milli"], 1250)
        self.assertEqual(self.app.products.get(self.product["id"])["stock_milli"], 3000)


class NumbersTest(unittest.TestCase):
    def test_decimal_comma_and_rounding(self):
        self.assertEqual(cents("1,25"), 125)
        self.assertEqual(quantity("0,125"), 125)
        self.assertEqual(line_total(250, 1250), 313)
        self.assertEqual(money(123456), "$ 1.234,56")
        self.assertEqual(usd_to_bs(100, "911.6243"), 91162)

    def test_invalid_values(self):
        for value in ("NaN", "inf", "-1", "1,2.3", "1e3", ""):
            with self.subTest(value=value), self.assertRaises(ValueError):
                cents(value, positive=True)
        with self.assertRaises(ValueError):
            quantity("0.0001")
        with self.assertRaises(ValueError):
            rate_value("0")

    def test_relative_paths_reject_escape_and_are_independent_of_cwd(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                safe_join(folder, "../outside")
            self.assertEqual(AppPaths(folder).database, os.path.realpath(os.path.join(folder, "database", "database.db")))


class RatesTest(unittest.TestCase):
    today = date(2026, 11, 13)

    def test_current_schema(self):
        quote = DolarVzlaClient.parse({"current": {"date": "2026-11-13", "usd": Decimal("911.6243")}}, self.today)
        self.assertEqual(quote.rate, Decimal("911.6243"))
        self.assertEqual(quote.effective_day, self.today)

    def test_future_rate_uses_previous_effective_rate(self):
        quote = DolarVzlaClient.parse({"current": {"date": "2026-11-16", "usd": 920},
                                      "previous": {"date": "2026-11-13", "usd": 911}}, self.today)
        self.assertEqual(quote.rate, Decimal("911"))

    def test_weekend_keeps_actual_source_date(self):
        quote = DolarVzlaClient.parse({"current": {"date": "2026-11-13", "usd": 911}}, date(2026, 11, 15))
        self.assertEqual(quote.effective_day, self.today)

    def test_stale_missing_and_invalid_rate_rejected(self):
        for payload in ({}, {"current": {"date": "2026-01-01", "usd": 100}},
                        {"current": {"date": "2026-11-14", "usd": 100}},
                        {"current": {"date": "2026-11-13", "usd": -1}}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                DolarVzlaClient.parse(payload, self.today)

    def test_fetch_preserves_precision_and_timeout(self):
        calls = []
        def opener(request, timeout):
            calls.append((request.full_url, timeout))
            return io.BytesIO(b'{"current":{"date":"2026-11-13","usd":911.6243}}')
        quote = DolarVzlaClient(opener=opener).fetch(self.today)
        self.assertEqual(quote.rate, Decimal("911.6243"))
        self.assertEqual(calls[0][1], 4)

    def test_network_failure_invalid_json_and_oversized_response_allow_manual_path(self):
        def fail(*args, **kwargs):
            raise TimeoutError("sin internet")
        for opener in (fail, lambda *a, **k: io.BytesIO(b"not json"), lambda *a, **k: io.BytesIO(b"x" * 131073)):
            with self.assertRaisesRegex(ValueError, "manualmente"):
                DolarVzlaClient(opener=opener).fetch(self.today)


if __name__ == "__main__":
    unittest.main()
