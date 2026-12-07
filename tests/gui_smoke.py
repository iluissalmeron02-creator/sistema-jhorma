"""Prueba real de Tk. Ejecutar con una sesión gráfica: python -m tests.gui_smoke."""
from __future__ import annotations

import argparse
from decimal import Decimal
import os
import tempfile
import time
from unittest.mock import patch

from controllers import Application
from database import Database
from models.rates import RateQuote
from scripts.demo_data import seed_demo
from tests.test_pos import FixedClock
from utils.money import amount_input
from utils.paths import AppPaths
from views.app import JhormaApp
from views.checkout import PaymentDialog, RepaymentDialog, SaleDetailDialog
from views.dialogs import CustomerDialog, Notice, ProductDialog, QuantityDialog, RateDialog, StockDialog
from views.reports import CashCloseDialog


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--preview-seconds", type=int, default=60)
    args = parser.parse_args()
    temporary = tempfile.TemporaryDirectory()
    db = Database(AppPaths(temporary.name))
    clock = FixedClock()
    service = Application(db, clock)
    seed_demo(service)
    service.open_day("911.6243", "Prueba local")
    app = JhormaApp(service, demo=True, boot=False)
    app.backup_day = clock.today().isoformat()
    errors = []
    app.report_callback_exception = lambda *error: errors.append(error)

    def pump(seconds=.12):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.update()
            time.sleep(.01)

    def modal(dialog, action, delay=500):
        layout_errors = []
        def execute():
            try:
                dialog.update_idletasks()
                assert dialog.actions.winfo_ismapped(), f"Acciones ocultas: {type(dialog).__name__}"
                assert dialog.actions.winfo_rooty() + dialog.actions.winfo_height() <= dialog.winfo_rooty() + dialog.winfo_height(), f"Acciones cortadas: {type(dialog).__name__}"
                action()
            except Exception as exc:
                layout_errors.append(exc)
                dialog.finish()
        dialog.after(delay, execute)
        timeout = app.after(10000, lambda: dialog.finish() if dialog.winfo_exists() else None)
        result = dialog.show()
        app.after_cancel(timeout)
        if layout_errors:
            raise layout_errors[0]
        assert not errors, errors
        return result

    try:
        pump()
        if args.preview:
            app.after(max(1, args.preview_seconds) * 1000, lambda: app.close(force=True))
            app.mainloop()
            return
        # Comprobar que cada ruta crea sus tablas y libera la vista anterior.
        for route in ("products", "shortages", "credits", "reports", "sales"):
            app.navigate(route)
            pump()
            assert app.current_view.winfo_ismapped(), route
        # Escáner -> modal de cantidad -> carrito persistido -> retorno al escáner.
        sales_view = app.current_view
        sales_view.search.value.set("759000000001")
        def quantity_accept():
            dialog = next(w for w in app.winfo_children() if isinstance(w, QuantityDialog))
            dialog.entry.delete(0, "end")
            dialog.entry.insert(0, "2")
            dialog.entry.event_generate("<Return>")
        app.after(160, quantity_accept)
        sales_view.scan()
        pump()
        assert service.cart.snapshot().items[0]["qty_milli"] == 2000
        assert app.focus_get() == sales_view.search.entry._entry
        # Cobro en efectivo con vuelto Bs. y confirmación final.
        def pay_action():
            payment.amount.delete(0, "end")
            payment.amount.insert(0, "5")
            payment.add_payment()
            payment.change_currency.set("Bs")
            def confirm():
                notice = next(w for w in app.winfo_children() if isinstance(w, Notice))
                notice.finish(True)
            app.after(150, confirm)
            payment.amount.event_generate("<Control-Return>")
        payment = PaymentDialog(app, service.cart.snapshot())
        result = modal(payment, pay_action)
        assert result["sale_id"] == 1
        assert not service.cart.snapshot().items
        assert service.reports.detail(1)["sale"]["change_currency"] == "Bs"
        # Alta de producto sin código y cliente desde los formularios reales.
        product = ProductDialog(app)
        def save_product():
            for entry, value in ((product.name, "Producto UI"), (product.price, "3.25"), (product.stock, "5")):
                entry.delete(0, "end")
                entry.insert(0, value)
            product.save()
        new_product = modal(product, save_product)
        assert new_product["barcode"].startswith("INT-")
        customer = CustomerDialog(app)
        def save_customer():
            for entry, value in ((customer.name, "Cliente UI"), (customer.document, "V-12340000"), (customer.phone, "0412-555-0202")):
                entry.insert(0, value)
            customer.save()
        customer_id = modal(customer, save_customer)
        assert customer_id
        modal(StockDialog(app, new_product), lambda: next(w for w in app.winfo_children() if isinstance(w, StockDialog)).finish("restock"))
        modal(SaleDetailDialog(app, 1), lambda: next(w for w in app.winfo_children() if isinstance(w, SaleDetailDialog)).finish(True))
        # Fiado y abono real a través de su formulario y confirmación.
        service.cart.add(new_product, "1")
        from controllers.payments import tender
        service.checkout(service.cart.snapshot(), [tender("credit", "USD", "3.25", service.rate, customer_id)])
        credit = service.credits.list()[0]
        repayment = RepaymentDialog(app, credit)
        def repay_action():
            app.after(150, lambda: next(w for w in app.winfo_children() if isinstance(w, Notice)).finish(True))
            repayment.save()
        assert modal(repayment, repay_action)
        assert not service.credits.list()
        # Una fecha nueva consulta y guarda la tasa API sin bloquear Tk.
        clock.advance(1)
        with patch("models.rates.DolarVzlaClient.fetch", return_value=RateQuote(Decimal("915.1234"), clock.today())):
            rate = RateDialog(app)
            assert modal(rate, rate.save, delay=400)
        assert service.rates.today()["source"] == "DolarVzla · BCV"
        # La ausencia de internet mantiene disponible el ingreso manual.
        clock.advance(1)
        with patch("models.rates.DolarVzlaClient.fetch", side_effect=ValueError("Sin conexión: ingrese manualmente")):
            rate = RateDialog(app)
            def manual_rate():
                rate.mode.set("Ingreso manual")
                rate.change_mode("Ingreso manual")
                rate.entry.delete(0, "end")
                rate.entry.insert(0, "920.50")
                rate.save()
            assert modal(rate, manual_rate, delay=400)
        assert service.rate == Decimal("920.50")
        assert service.rates.today()["source"] == "Manual"
        app.active_day = clock.today()
        app.backup_day = clock.today().isoformat()
        # Cierre con ventana de respaldo en segundo plano y verificación del archivo.
        closure = CashCloseDialog(app)
        backup = modal(closure, closure.save)
        assert backup and os.path.exists(backup)
        assert service.shift()["closed_at"]
        for route in ("credits", "reports", "products", "shortages", "sales"):
            app.navigate(route)
            pump()
        assert not errors, errors
        print("GUI OK: 5 módulos, escáner, foco, alta de productos/clientes, cobro, fiado, abono, tasa API/manual y cierre con respaldo.")
    finally:
        if not app.shutting_down:
            app.close(force=True)
        db.close()
        temporary.cleanup()


if __name__ == "__main__":
    main()
