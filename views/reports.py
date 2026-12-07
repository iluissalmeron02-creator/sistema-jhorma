from __future__ import annotations

from datetime import date
import tkinter as tk

import customtkinter as ctk

from models.reports import METHOD_NAMES
from utils.money import money, qty, usd_to_bs
from views import theme as T
from views.checkout import SaleDetailDialog
from views.dialogs import Dialog, BackupDialog
from views.widgets import button, heading, Table


def accounts_text(summary):
    if not summary["accounts"]:
        return "Sin cobros registrados."
    text = "   ·   ".join(f"{METHOD_NAMES[p['method']]} {p['currency']}: {money(p['amount_cents'], p['currency'])}" for p in summary["accounts"])
    if summary.get("rounding_bs"):
        text += f"   ·   Ajuste fiados: {money(summary['rounding_bs'], 'Bs')}"
    return text


class ReportsView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        heading(top, "Reportes", "Ventas del día, historial y productos más vendidos en los últimos 7 días.").pack(side="left", fill="x", expand=True)
        self.currency = ctk.CTkSegmentedButton(top, values=["$", "Bs."], selected_color=T.ACCENT, command=lambda _: self.refresh())
        self.currency.set("$")
        self.currency.pack(side="right")
        controls = ctk.CTkFrame(self, fg_color="transparent")
        controls.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        ctk.CTkLabel(controls, text="Fecha (AAAA-MM-DD)", font=T.font(12), text_color=T.MUTED).pack(side="left", padx=(0, 8))
        self.day_entry = ctk.CTkEntry(controls, width=130, height=36)
        self.day_entry.insert(0, app.service.clock.today().isoformat())
        self.day_entry.pack(side="left", padx=(0, 8))
        self.day_entry.bind("<Return>", lambda e: app.guard(self.refresh)())
        button(controls, app, "Consultar", self.refresh, "search", secondary=True, height=36, width=115).pack(side="left")
        button(controls, app, "Cerrar caja · F10", app.close_cash, "close", height=36).pack(side="right")
        self.metrics = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=10)
        self.metrics.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        self.labels = []
        for i, title in enumerate(("VENTAS", "TOTAL VENDIDO", "FIADO DEL DÍA", "ABONOS RECIBIDOS")):
            self.metrics.grid_columnconfigure(i, weight=1)
            panel = ctk.CTkFrame(self.metrics, fg_color="transparent")
            panel.grid(row=0, column=i, sticky="ew", padx=15, pady=10)
            ctk.CTkLabel(panel, text=title, font=T.font(10, True), text_color=T.MUTED, anchor="w").pack(fill="x")
            label = ctk.CTkLabel(panel, text="0", font=T.font(22, True), text_color=T.INK, anchor="w")
            label.pack(fill="x")
            self.labels.append(label)
        self.accounts = ctk.CTkLabel(self, text="", font=T.font(11), text_color=T.MUTED, anchor="w", wraplength=900, justify="left")
        self.accounts.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        tabs = ctk.CTkTabview(self, fg_color=T.PANEL, segmented_button_selected_color=T.ACCENT)
        tabs.grid(row=4, column=0, sticky="nsew")
        history = tabs.add("Historial del día")
        analytics = tabs.add("Últimos 7 días")
        self.history = Table(history, [("id", "Venta", 100, "w"), ("hour", "Hora", 100, "w"),
                                      ("total", "Total", 180, "e"), ("change", "Vuelto entregado", 180, "e")])
        self.history.pack(fill="both", expand=True)
        self.history.tree.bind("<Double-1>", lambda e: self.app.guard(self.detail)())
        self.history.tree.bind("<Return>", lambda e: self.app.guard(self.detail)())
        button(history, app, "Ver detalle de venta", self.detail, "reports", secondary=True, height=36).pack(anchor="e", pady=(6, 0))
        self.canvas = tk.Canvas(analytics, height=190, background=T.PANEL, highlightthickness=0)
        self.canvas.pack(fill="x", pady=(0, 8))
        self.canvas.bind("<Configure>", lambda e: self.draw_chart())
        self.top = Table(analytics, [("rank", "#", 45, "e"), ("name", "Más vendidos", 330, "w"),
                                    ("qty", "Cantidad", 100, "e"), ("total", "Vendido", 150, "e")], height=3)
        self.top.pack(fill="both", expand=True)
        self.daily_rows = []
        self.refresh()

    def focus_input(self):
        self.day_entry.focus_set()

    def refresh(self):
        day = date.fromisoformat(self.day_entry.get().strip()).isoformat()
        currency = "USD" if self.currency.get() == "$" else "Bs"
        key = "usd" if currency == "USD" else "bs"
        summary = self.app.service.reports.summary(day)
        row = self.app.service.db.conn.execute("SELECT rate FROM exchange_rates WHERE day=?", (day,)).fetchone()
        rate = row["rate"] if row else "1"
        def convert(value):
            return value if currency == "USD" else usd_to_bs(value, rate)
        self.labels[0].configure(text=str(summary["count"]))
        self.labels[1].configure(text=money(summary[key], currency))
        self.labels[2].configure(text=money(convert(summary["credit_usd"]), currency))
        self.labels[3].configure(text=money(convert(summary["repayments_usd"]), currency))
        shift = self.app.service.db.conn.execute("SELECT closed_at FROM shifts WHERE day=?", (day,)).fetchone()
        state = "Caja cerrada" if shift and shift["closed_at"] else ("Caja abierta" if shift else "Sin jornada")
        self.accounts.configure(text=f"{state} · Flujo neto por moneda (ventas + abonos − vuelto):\n{accounts_text(summary)}")
        sales = self.app.service.reports.sales(day)
        self.history.fill([(s["id"], (f"#{s['id']:06d}", s["created_at"][11:19], money(s[f'total_{key}_cents'], currency),
                                  money(s["change_usd_cents"] if s["change_currency"] == "USD" else s["change_bs_cents"], s["change_currency"])), "") for s in sales])
        self.daily_rows = self.app.service.reports.daily(day)
        top = self.app.service.reports.top(day)
        self.top.fill([(p["product_id"], (i, p["name"], qty(p["qty_milli"]), money(p[key], currency)), "") for i, p in enumerate(top, 1)])
        self.draw_chart()

    def draw_chart(self):
        if not self.daily_rows:
            return
        canvas = self.canvas
        canvas.delete("all")
        width, height = max(canvas.winfo_width(), 500), 190
        currency = "USD" if self.currency.get() == "$" else "Bs"
        key = "usd" if currency == "USD" else "bs"
        maximum = max(1, *(r[key] for r in self.daily_rows))
        canvas.create_text(12, 12, text="VENTAS DIARIAS", anchor="nw", fill=T.MUTED, font=("Segoe UI", 10, "bold"))
        slot = (width - 32) / 7
        baseline = height - 28
        canvas.create_line(16, baseline, width - 16, baseline, fill=T.LINE)
        for i, row in enumerate(self.daily_rows):
            center = 16 + slot * (i + 0.5)
            bar_height = (row[key] / maximum) * (height - 86)
            canvas.create_rectangle(center - slot * .26, baseline - bar_height, center + slot * .26, baseline,
                                    fill=T.ACCENT if row[key] else "#E2EAEF", outline="")
            canvas.create_text(center, baseline - bar_height - 12, text=money(row[key], currency), fill=T.INK,
                               font=("Segoe UI", 9))
            canvas.create_text(center, baseline + 15, text=date.fromisoformat(row["day"]).strftime("%d/%m"),
                               fill=T.MUTED, font=("Segoe UI", 10))

    def detail(self):
        selected = self.history.selected()
        if selected:
            SaleDetailDialog(self.app, int(selected)).show()


class CashCloseDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, "Cierre de caja", 600, 540)
        shift = app.service.shift()
        self.day = shift["day"]
        self.closed = bool(shift["closed_at"])
        summary = app.service.reports.summary(self.day)
        heading(self.body, "Cierre de caja", f"Jornada del {date.fromisoformat(self.day):%d/%m/%Y}").pack(fill="x")
        ctk.CTkLabel(self.body, text="", image=app.icons.get("close", 42)).pack(pady=(12, 4))
        text = (f"Ventas registradas: {summary['count']}\nTotal vendido: {money(summary['usd'])}\n"
                f"Total en bolívares: {money(summary['bs'], 'Bs')}\nFiado del día: {money(summary['credit_usd'])}\n"
                f"Abonos recibidos: {money(summary['repayments_usd'])}\n\n{accounts_text(summary)}\n\n" +
                ("La jornada ya está sellada. Puede volver a generar su respaldo." if self.closed else
                 "Al confirmar se sellará esta jornada y se guardará un respaldo. Podrá vender nuevamente el próximo día."))
        info = ctk.CTkTextbox(self.body, font=T.font(14), fg_color=T.PANEL, text_color=T.INK, wrap="word", height=245)
        info.pack(fill="both", expand=True, pady=(4, 0))
        info.insert("1.0", text)
        info.configure(state="disabled")
        button(self.actions, app, "Volver", self.cancel, "cancel", secondary=True).pack(side="left")
        self.close_button = button(self.actions, app, "Respaldar cierre" if self.closed else "Cerrar y respaldar", self.save, "close")
        self.close_button.pack(side="right")
        self.bind("<Return>", lambda e: self.save())

    def save(self):
        def action():
            self.close_button.configure(state="disabled")
            try:
                shift = self.app.service.seal_day()
                self.closed = True
                self.app.changed("Caja cerrada · generando respaldo")
                backup = BackupDialog(self.app, shift["day"], "cierre", shift["id"]).show()
                if not backup:
                    self.error.set("La caja quedó sellada. Pulse Respaldar cierre para reintentar la copia.")
                    self.close_button.configure(text="Respaldar cierre", state="normal")
                    return
                self.finish(backup)
            except Exception:
                self.close_button.configure(state="normal")
                raise
        self.submit(action)
