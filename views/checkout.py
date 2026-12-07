from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

from controllers.payments import tender, validate_tenders, settlement, received_bs
from models.reports import METHOD_NAMES
from utils.money import amount_input, money, qty, usd_to_bs, bs_to_usd, rounded
from views import theme as T
from views.dialogs import Dialog, CustomerDialog, Notice
from views.widgets import button, heading, Table


class PaymentDialog(Dialog):
    def __init__(self, app, snapshot):
        self.snapshot = snapshot
        self.rate = app.service.rate
        self.payments = []
        super().__init__(app, "Cobrar venta", 730, 700)
        self.method = "cash"
        heading(self.body, "Cobrar venta", "Ctrl+1…4: método · Ctrl+M: moneda · Ctrl+Enter: confirmar").pack(fill="x")
        total = money(snapshot.total_cents) + "   /   " + money(usd_to_bs(snapshot.total_cents, self.rate), "Bs")
        ctk.CTkLabel(self.body, text=total, text_color=T.ACCENT, font=T.font(25, True), anchor="w").pack(fill="x", pady=(4, 10))
        methods = ctk.CTkFrame(self.body, fg_color="transparent")
        methods.pack(fill="x")
        self.method_buttons = {}
        for i, method in enumerate(("cash", "mobile", "card", "credit")):
            methods.grid_columnconfigure(i, weight=1)
            b = button(methods, app, METHOD_NAMES[method], lambda m=method: self.set_method(m), method,
                       secondary=method != "cash", width=120, border_spacing=5)
            b.grid(row=0, column=i, padx=(0 if i == 0 else 4, 0), sticky="ew")
            self.method_buttons[method] = b
        fields = ctk.CTkFrame(self.body, fg_color="transparent")
        fields.pack(fill="x", pady=(10, 0))
        fields.grid_columnconfigure(1, weight=1)
        self.currency = ctk.CTkOptionMenu(fields, values=["USD", "Bs"], command=self.currency_changed,
                                         width=100, height=38, fg_color=T.NAV, button_color=T.NAV)
        self.currency.grid(row=0, column=0, padx=(0, 8))
        self.amount = ctk.CTkEntry(fields, height=38, placeholder_text="Monto recibido", font=T.font(16))
        self.amount.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        button(fields, app, "Agregar pago", self.add_payment, "add", width=146).grid(row=0, column=2)
        self.amount.bind("<Return>", lambda e: None if e.state & 4 else self.add_payment())
        self.customer_frame = ctk.CTkFrame(self.body, fg_color="transparent")
        self.customer_frame.pack(fill="x", pady=8)
        self.customer_frame.grid_columnconfigure(0, weight=1)
        self.customer = ttk.Combobox(self.customer_frame, values=["Seleccione cliente para fiado"],
                                     state="disabled", font=("Segoe UI", 11), height=10)
        self.customer.grid(row=0, column=0, sticky="ew", padx=(0, 6), ipady=5)
        button(self.customer_frame, app, "Nuevo cliente", self.new_customer, "credits", secondary=True,
               width=145, height=34).grid(row=0, column=1)
        self.reload_customers()
        self.table = Table(self.body, [("method", "Método", 150, "w"), ("original", "Monto", 160, "e"),
                                      ("usd", "Equivalente $", 140, "e")], height=3)
        self.table.pack(fill="both", expand=True, pady=(0, 6))
        remove = ctk.CTkFrame(self.body, fg_color="transparent")
        remove.pack(fill="x")
        button(remove, app, "Quitar pago", self.remove_payment, "cancel", secondary=True,
               width=135, height=32).pack(side="left")
        button(remove, app, "Monto pendiente", self.fill_remaining, "cash", secondary=True,
               width=164, height=32).pack(side="right")
        self.balance = tk.StringVar()
        ctk.CTkLabel(self.body, textvariable=self.balance, font=T.font(16, True), text_color=T.INK,
                     anchor="w", justify="left").pack(fill="x", pady=(8, 0))
        change = ctk.CTkFrame(self.body, fg_color="transparent")
        change.pack(fill="x", pady=4)
        ctk.CTkLabel(change, text="Entregar vuelto en", font=T.font(12), text_color=T.MUTED).pack(side="left", padx=(0, 8))
        self.change_currency = ctk.CTkSegmentedButton(change, values=["USD", "Bs"], selected_color=T.ACCENT)
        self.change_currency.set("USD")
        self.change_currency.pack(side="left")
        button(self.actions, app, "Volver al carrito", self.cancel, "cancel", secondary=True).pack(side="left")
        self.accept = button(self.actions, app, "Confirmar venta", self.save, "accept", width=200)
        self.accept.pack(side="right")
        self.focus_widget = self.amount
        for number, method in enumerate(("cash", "mobile", "card", "credit"), 1):
            self.bind(f"<Control-Key-{number}>", lambda e, m=method: self.set_method(m))
        self.bind("<Control-m>", lambda e: self.toggle_currency())
        self.bind("<Control-n>", lambda e: self.new_customer())
        self.bind("<Control-Return>", lambda e: self.save())
        self.bind("<Delete>", lambda e: self.remove_payment())
        self.fill_remaining()
        self.refresh()

    def reload_customers(self, selected_id=None):
        customers = self.app.service.customers.search()
        self.customer_map = {f"{c['name']} · {c['document']}": c["id"] for c in customers}
        options = ["Seleccione cliente para fiado", *self.customer_map]
        self.customer.configure(values=options)
        self.customer.set(next((k for k, v in self.customer_map.items() if v == selected_id), options[0]))

    def new_customer(self):
        customer_id = CustomerDialog(self.app).show()
        self.reload_customers(customer_id)
        self.amount.focus_set()

    def remaining(self):
        return bs_to_usd(self.settlement_state()["pending_bs"], self.rate)

    def settlement_state(self):
        return settlement(self.payments, self.snapshot.total_cents, self.rate)

    def set_method(self, method):
        self.method = method
        for key, b in self.method_buttons.items():
            b.configure(fg_color=T.ACCENT if key == method else "#E7EEF2",
                        text_color="white" if key == method else T.INK,
                        hover_color=T.HOVER if key == method else "#D9E4EA")
        choices = ["USD", "Bs"] if method == "cash" else (["USD"] if method == "credit" else ["Bs"])
        self.currency.configure(values=choices)
        self.currency.set(choices[0])
        self.customer.configure(state="readonly" if method == "credit" else "disabled")
        self.fill_remaining()
        self.amount.focus_set()

    def currency_changed(self, _):
        self.fill_remaining()

    def toggle_currency(self):
        if self.method == "cash":
            self.currency.set("Bs" if self.currency.get() == "USD" else "USD")
            self.fill_remaining()
        self.amount.focus_set()

    def fill_remaining(self):
        value = self.remaining()
        if self.currency.get() == "Bs":
            value = self.settlement_state()["pending_bs"]
        elif value == 0 and self.settlement_state()["pending_bs"] and self.method == "cash":
            self.currency.set("Bs")
            value = self.settlement_state()["pending_bs"]
        self.amount.delete(0, "end")
        self.amount.insert(0, amount_input(value))
        self.amount.select_range(0, "end")

    def add_payment(self):
        def action():
            payment = tender(self.method, self.currency.get(), self.amount.get(), self.rate,
                             self.customer_map.get(self.customer.get()))
            candidate = [*self.payments, payment]
            if len(candidate) > 50:
                raise ValueError("Se admiten hasta 50 partes de pago.")
            tolerance = rounded(self.rate / 2) if any(p.method == "credit" for p in candidate) else 0
            if received_bs([p for p in candidate if p.method != "cash"], self.rate) > usd_to_bs(self.snapshot.total_cents, self.rate) + tolerance:
                raise ValueError("Tarjeta, pago móvil y fiado no pueden exceder el total de la compra.")
            if sum(p.method == "credit" for p in candidate) > 1:
                raise ValueError("Use un único pago fiado por venta.")
            self.payments.append(payment)
            self.error.set("")
            self.refresh()
            self.fill_remaining()
            self.amount.focus_set()
        self.submit(action)

    def remove_payment(self):
        selected = self.table.selected()
        if selected is not None:
            self.payments.pop(int(selected))
            self.refresh()
            self.fill_remaining()

    def refresh(self):
        self.table.fill([(i, (METHOD_NAMES[p.method], money(p.amount_cents, p.currency), money(p.usd_cents)), "")
                         for i, p in enumerate(self.payments)])
        state = self.settlement_state()
        adjustment = f" · Ajuste fiado: {money(state['adjustment_bs'], 'Bs')}" if state["adjustment_bs"] else ""
        self.balance.set(f"Pendiente: {money(state['pending_bs'], 'Bs')}    ·    Recibido: {money(state['paid_usd'])}\n"
                         f"Vuelto: {money(state['change_bs'], 'Bs')} / {money(state['change_usd'])} (redondeado){adjustment}")
        self.accept.configure(state="normal" if self.payments and state["pending_bs"] == 0 else "disabled")

    def save(self):
        def action():
            verified, change, _ = validate_tenders(self.payments, self.snapshot.total_cents, self.rate)
            currency = self.change_currency.get()
            state = self.settlement_state()
            change_amount = change if currency == "USD" else state["change_bs"]
            summary = f"Total: {money(self.snapshot.total_cents)}\nVuelto a entregar: {money(change_amount, currency)}\n\n"
            if state["adjustment_bs"]:
                summary += f"Ajuste por centavos del fiado: {money(state['adjustment_bs'], 'Bs')}\n"
            summary += "Al confirmar se registrará la venta y se descontará la existencia."
            if not Notice(self.app, "¿Concretar esta venta?", summary, confirm=True, icon="sell").show():
                self.amount.focus_set()
                return
            self.accept.configure(state="disabled")
            try:
                result = self.app.service.checkout(self.snapshot, verified, currency)
            except Exception:
                self.accept.configure(state="normal")
                raise
            self.finish(result)
        self.submit(action)


class RepaymentDialog(Dialog):
    def __init__(self, app, credit):
        super().__init__(app, "Abonar a un fiado", 500, 480)
        self.credit = credit
        heading(self.body, "Registrar abono", f"{credit['name']} · Venta #{credit['sale_id']:06d}").pack(fill="x")
        ctk.CTkLabel(self.body, text=f"Saldo: {money(credit['balance_cents'])}\n"
                     f"Hoy: {money(usd_to_bs(credit['balance_cents'], app.service.rate), 'Bs')}",
                     font=T.font(21, True), text_color=T.ACCENT, anchor="w", justify="left").pack(fill="x", pady=14)
        self.method = ctk.CTkOptionMenu(self.body, values=["Efectivo", "Pago móvil", "Tarjeta"], command=self.change_method,
                                       fg_color=T.NAV, button_color=T.NAV, height=36)
        self.method.pack(fill="x")
        self.currency = ctk.CTkOptionMenu(self.body, values=["USD", "Bs"], command=self.fill,
                                         fg_color=T.NAV, button_color=T.NAV, height=36)
        self.currency.pack(fill="x", pady=8)
        self.amount = self.field(self.body, "Monto del abono", amount_input(credit["balance_cents"]))
        self.focus_widget = self.amount
        button(self.actions, app, "Cancelar", self.cancel, "cancel", secondary=True).pack(side="left")
        button(self.actions, app, "Guardar abono", self.save, "save").pack(side="right")
        self.bind("<Return>", lambda e: self.save())

    def change_method(self, value):
        options = ["USD", "Bs"] if value == "Efectivo" else ["Bs"]
        self.currency.configure(values=options)
        self.currency.set(options[0])
        self.fill()

    def fill(self, *_):
        amount = self.credit["balance_cents"]
        if self.currency.get() == "Bs":
            amount = usd_to_bs(amount, self.app.service.rate)
        self.amount.delete(0, "end")
        self.amount.insert(0, amount_input(amount))

    def save(self):
        def action():
            method = {"Efectivo": "cash", "Pago móvil": "mobile", "Tarjeta": "card"}[self.method.get()]
            if Notice(self.app, "¿Registrar este abono?", f"Cliente: {self.credit['name']}\n"
                      f"Monto: {self.amount.get()} {self.currency.get()}", confirm=True, icon="credits").show():
                self.finish(self.app.service.repay(self.credit["id"], method, self.currency.get(), self.amount.get()))
        self.submit(action)


class SaleDetailDialog(Dialog):
    def __init__(self, app, sale_id):
        super().__init__(app, "Detalle de venta", 650, 620)
        data = app.service.reports.detail(sale_id)
        sale = data["sale"]
        heading(self.body, f"Venta #{sale_id:06d}", sale["created_at"].replace("T", " ")).pack(fill="x")
        text = ctk.CTkTextbox(self.body, font=T.font(14), fg_color=T.PANEL, text_color=T.INK, wrap="word")
        text.pack(fill="both", expand=True, pady=12)
        lines = [f"Tasa de esta venta: {sale['rate']} Bs. por $", "", "PRODUCTOS"]
        for item in data["items"]:
            lines += [item["name"], f"  {qty(item['qty_milli'])} × {money(item['price_cents'])} = {money(item['subtotal_cents'])}"]
        lines += ["", f"TOTAL: {money(sale['total_usd_cents'])} / {money(sale['total_bs_cents'], 'Bs')}", "", "PAGOS"]
        for payment in data["payments"]:
            lines.append(f"{METHOD_NAMES[payment['method']]}: {money(payment['amount_cents'], payment['currency'])}")
        change = sale["change_usd_cents"] if sale["change_currency"] == "USD" else sale["change_bs_cents"]
        lines += ["", f"Vuelto entregado: {money(change, sale['change_currency'])}"]
        if sale["rounding_bs_cents"]:
            lines.append(f"Ajuste por centavos del fiado: {money(sale['rounding_bs_cents'], 'Bs')}")
        if sale["customer_id"]:
            customer = app.service.db.conn.execute("SELECT name,document FROM customers WHERE id=?", (sale["customer_id"],)).fetchone()
            lines.append(f"Cliente del fiado: {customer['name']} · {customer['document']}")
        text.insert("1.0", "\n".join(lines))
        text.configure(state="disabled")
        button(self.actions, app, "Cerrar", lambda: self.finish(True), "accept").pack(side="right")
