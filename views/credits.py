import tkinter as tk

import customtkinter as ctk

from models.reports import METHOD_NAMES
from utils.money import money, usd_to_bs
from views import theme as T
from views.checkout import RepaymentDialog, SaleDetailDialog
from views.dialogs import CustomerDialog
from views.widgets import button, heading, SearchBar, Table


class CreditsView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        heading(self, "Créditos y fiados", "Plazo de 7 días · alerta desde el día 5 · saldo en Bs. a la tasa de hoy.").pack(fill="x", pady=(0, 14))
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", pady=(0, 10))
        self.mode = ctk.CTkSegmentedButton(top, values=["Fiados", "Clientes"], selected_color=T.ACCENT, command=self.change_mode)
        self.mode.set("Fiados")
        self.mode.pack(side="left")
        button(top, app, "Registrar cliente", self.new_customer, "credits").pack(side="right")
        self.search = SearchBar(self, app, self.refresh, self.refresh, placeholder="Nombre o cédula del cliente…")
        self.search.pack(fill="x", pady=(0, 10))
        self.tables = ctk.CTkFrame(self, fg_color="transparent")
        self.tables.pack(fill="both", expand=True)
        self.tables.grid_rowconfigure(0, weight=1)
        self.tables.grid_columnconfigure(0, weight=1)
        self.credit_table = Table(self.tables, [("sale", "Venta", 78, "w"), ("name", "Cliente", 165, "w"),
                                  ("doc", "Cédula", 110, "w"), ("days", "Días", 50, "e"), ("due", "Vence", 93, "w"),
                                  ("usd", "Saldo $", 95, "e"), ("bs", "Saldo Bs. hoy", 130, "e"), ("status", "Estado", 110, "w")])
        self.customer_table = Table(self.tables, [("name", "Cliente", 240, "w"), ("doc", "Cédula", 150, "w"),
                                    ("phone", "Teléfono", 170, "w"), ("balance", "Saldo fiado $", 140, "e")])
        self.credit_table.grid(row=0, column=0, sticky="nsew")
        self.credit_table.tree.bind("<Double-1>", lambda e: self.app.guard(self.repay)())
        self.customer_table.tree.bind("<Double-1>", lambda e: self.app.guard(self.edit_customer)())
        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.pack(fill="x", pady=(10, 0))
        self.abono = button(actions, app, "Registrar abono", self.repay, "cash")
        self.abono.pack(side="left", padx=(0, 8))
        self.detail = button(actions, app, "Venta / abonos", self.details, "reports", secondary=True)
        self.detail.pack(side="left")
        self.edit = button(actions, app, "Editar cliente", self.edit_customer, "edit", secondary=True)
        self.include_paid = tk.BooleanVar(value=False)
        self.paid_switch = ctk.CTkCheckBox(actions, text="Incluir pagados", variable=self.include_paid, command=self.refresh,
                                          font=T.font(12), text_color=T.MUTED, fg_color=T.ACCENT)
        self.paid_switch.pack(side="right")
        self.note = ctk.CTkLabel(self, text="", font=T.font(12), text_color=T.MUTED, anchor="w")
        self.note.pack(fill="x", pady=(8, 0))
        self.refresh()

    def focus_input(self):
        self.search.focus_input()

    def change_mode(self, mode):
        if mode == "Fiados":
            self.customer_table.grid_remove()
            self.credit_table.grid()
            self.edit.pack_forget()
            self.abono.pack(side="left", padx=(0, 8))
            self.detail.pack(side="left")
            self.paid_switch.pack(side="right")
        else:
            self.credit_table.grid_remove()
            self.customer_table.grid(row=0, column=0, sticky="nsew")
            self.abono.pack_forget()
            self.detail.pack_forget()
            self.paid_switch.pack_forget()
            self.edit.pack(side="left")
        self.refresh()
        self.focus_input()

    def refresh(self):
        text = self.search.value.get()
        if self.mode.get() == "Clientes":
            customers = self.app.service.customers.search(text)
            self.customers = {str(c["id"]): c for c in customers}
            self.customer_table.fill([(c["id"], (c["name"], c["document"], c["phone"], money(c["balance_cents"])), "") for c in customers])
            self.note.configure(text=f"{len(customers)} cliente(s) · máximo 300 resultados")
        else:
            rows = self.app.service.credits.list(text, self.include_paid.get())
            self.rows = {str(r["id"]): r for r in rows}
            rate = self.app.service.rates.today()
            def status(c):
                if c["balance_cents"] == 0:
                    return "Pagado", ""
                if c["age_days"] >= 7:
                    return "Vencido", "danger"
                if c["age_days"] >= 5:
                    return "Por vencer", "warning"
                return "Pendiente", ""
            self.credit_table.fill([(c["id"], (f"#{c['sale_id']:06d}", c["name"], c["document"], c["age_days"], c["due_day"],
                                   money(c["balance_cents"]), money(usd_to_bs(c["balance_cents"], rate["rate"]), "Bs") if rate else "—", status(c)[0]), status(c)[1]) for c in rows])
            self.note.configure(text=f"{len(rows)} crédito(s) · máximo 300 resultados · los abonos conservan su tasa de registro")

    def new_customer(self):
        if CustomerDialog(self.app).show():
            self.refresh()
            self.app.changed("Cliente registrado")

    def edit_customer(self):
        customer = getattr(self, "customers", {}).get(self.customer_table.selected())
        if customer and CustomerDialog(self.app, customer).show():
            self.refresh()
            self.app.changed("Cliente actualizado")

    def repay(self):
        credit = self.rows.get(self.credit_table.selected())
        if not credit:
            self.app.notice("Selecciona un fiado", "Selecciona un crédito pendiente para registrar el abono.", icon="credits")
            return
        if not self.app.ensure_day():
            return
        self.app.service.require_open_shift()
        if RepaymentDialog(self.app, credit).show():
            self.refresh()
            self.app.changed("Abono guardado")
            self.app.notice("Abono registrado", "El saldo del cliente se actualizó correctamente.", icon="save")

    def details(self):
        credit = self.rows.get(self.credit_table.selected())
        if credit:
            SaleDetailDialog(self.app, credit["sale_id"]).show()
            history = self.app.service.credits.history(credit["id"])
            if history:
                lines = [f"{p['day']} · {METHOD_NAMES[p['method']]} · {money(p['amount_cents'], p['currency'])}"
                         f" = {money(p['usd_cents'])} · tasa {p['rate']}" for p in history]
                self.app.notice("Abonos registrados", "\n".join(lines), icon="credits")
