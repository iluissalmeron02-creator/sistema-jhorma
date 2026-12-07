from __future__ import annotations

import logging
import os
import sqlite3
import tkinter as tk
from functools import wraps

import customtkinter as ctk

from views import theme as T
from views.dialogs import BackupDialog, Notice, RateDialog
from views.widgets import IconCache, button


class JhormaApp(ctk.CTk):
    def __init__(self, service, *, demo=False, boot=True):
        T.setup()
        super().__init__()
        self.service = service
        self.demo = demo
        self.icons = IconCache()
        self.current_view = None
        self.current_route = None
        self.ready = not boot
        self.shutting_down = False
        self.active_day = service.clock.today()
        self.backup_day = None
        self.title("SISTEMA JHORMA · Punto de venta" + (" · DEMOSTRACIÓN" if demo else ""))
        width = max(1024, min(1280, self.winfo_screenwidth() - 80))
        height = max(700, min(820, self.winfo_screenheight() - 80))
        self.geometry(f"{width}x{height}")
        self.minsize(1024, 700)
        self.configure(fg_color=T.BG)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.sidebar = ctk.CTkFrame(self, fg_color=T.NAV, width=190, corner_radius=0)
        self.sidebar.grid(row=0, column=0, rowspan=3, sticky="nsew")
        self.sidebar.grid_propagate(False)
        ctk.CTkLabel(self.sidebar, text="SISTEMA", text_color="#A9C0CD", font=T.font(13, True), anchor="w").pack(fill="x", padx=25, pady=(24, 0))
        ctk.CTkLabel(self.sidebar, text="JHORMA", text_color="white", font=T.font(33, True), anchor="w").pack(fill="x", padx=23)
        ctk.CTkLabel(self.sidebar, text="PUNTO DE VENTA", text_color="#A9C0CD", font=T.font(10, True), anchor="w").pack(fill="x", padx=25, pady=(0, 25))
        self.nav_buttons = {}
        for route, text, key, icon in (("sales", "Vender", "F1", "sell"), ("products", "Productos", "F2", "products"),
                                      ("shortages", "Faltantes", "F4", "missing"), ("reports", "Reportes", "F5", "reports"),
                                      ("credits", "Fiados", "F9", "credits")):
            b = button(self.sidebar, self, f"{text}   {key}", lambda r=route: self.navigate(r), icon,
                       fg_color="transparent", hover_color="#27495C", text_color="white", anchor="w", height=48, width=166)
            b.pack(fill="x", padx=12, pady=3)
            self.nav_buttons[route] = b
            self.bind(f"<{key}>", lambda e, r=route: self.shortcut(lambda: self.navigate(r)))
        button(self.sidebar, self, "Cerrar caja  F10", self.close_cash, "close", fg_color="#294555", hover_color="#34586C",
               anchor="w", height=46).pack(fill="x", padx=12, pady=(22, 10))
        self.bind("<F10>", lambda e: self.shortcut(self.close_cash))
        self.bind("<F6>", lambda e: self.shortcut(self.checkout_shortcut))
        self.bind("<Control-l>", lambda e: self.shortcut(self.focus_input))
        self.bind("<Control-n>", lambda e: self.shortcut(self.new_record))
        self.bind("<Control-e>", lambda e: self.shortcut(self.edit_record))
        self.bind("<Control-b>", lambda e: self.shortcut(self.repay_shortcut))
        self.bind("<FocusIn>", self._focus_window, add="+")
        bottom = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=14, pady=20)
        self.stock_alert = ctk.CTkButton(bottom, text="", command=self.guard(lambda: self.navigate("shortages")),
                                        fg_color="#294555", hover_color="#34586C", font=T.font(11), height=34, anchor="w")
        self.stock_alert.pack(fill="x", pady=3)
        self.credit_alert = ctk.CTkButton(bottom, text="", command=self.guard(lambda: self.navigate("credits")),
                                         fg_color="#294555", hover_color="#34586C", font=T.font(11), height=34, anchor="w")
        self.credit_alert.pack(fill="x", pady=3)
        button(bottom, self, "Crear respaldo", self.backup_today, "save", fg_color="transparent", hover_color="#27495C",
               text_color="#BFD3DE", font=T.font(11), height=34, anchor="w").pack(fill="x", pady=(8, 0))
        ctk.CTkLabel(bottom, text="Tus datos, en este equipo", text_color="#A9C0CD", font=T.font(10)).pack(pady=(8, 0))
        header = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=0, height=72)
        header.grid(row=0, column=1, sticky="ew")
        header.grid_columnconfigure(0, weight=1)
        self.date_label = ctk.CTkLabel(header, text="", text_color=T.INK, font=T.font(14, True), anchor="w")
        self.date_label.grid(row=0, column=0, sticky="w", padx=24, pady=(10, 0))
        self.rate_label = ctk.CTkLabel(header, text="", text_color=T.MUTED, font=T.font(11), anchor="w")
        self.rate_label.grid(row=1, column=0, sticky="w", padx=24, pady=(0, 10))
        self.shift_label = ctk.CTkLabel(header, text="", text_color=T.ACCENT, font=T.font(12, True),
                                       fg_color="#E8F4F0", corner_radius=8, height=34)
        self.shift_label.grid(row=0, column=1, rowspan=2, padx=22)
        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.grid(row=1, column=1, sticky="nsew", padx=22, pady=20)
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)
        footer = ctk.CTkFrame(self, fg_color=T.PANEL, height=32, corner_radius=0)
        footer.grid(row=2, column=1, sticky="ew")
        self.status = tk.StringVar(value="Listo · trabajo local sin conexión")
        ctk.CTkLabel(footer, textvariable=self.status, font=T.font(11), text_color=T.MUTED, anchor="w").pack(side="left", padx=22)
        ctk.CTkLabel(footer, text="Ctrl+L  Buscar", font=T.font(11), text_color=T.MUTED).pack(side="right", padx=22)
        self.navigate("sales")
        self.update_header()
        self.update_alerts()
        self.heartbeat_job = self.after(30000, self.heartbeat)
        if boot:
            self.after(120, self.guard(self.start))

    def guard(self, function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            try:
                return function(*args, **kwargs)
            except (ValueError, RuntimeError, sqlite3.Error, OSError) as exc:
                logging.exception("Operación no completada")
                self.notice("No se pudo completar", str(exc), icon="cancel")
                self.update_header()
                return None
        return wrapped

    def report_callback_exception(self, exc_type, exc_value, traceback):
        logging.error("Error de interfaz", exc_info=(exc_type, exc_value, traceback))
        if not self.shutting_down:
            self.notice("No se pudo completar", str(exc_value) or "Revise el registro de la aplicación.", icon="cancel")

    def shortcut(self, function):
        if self.ready and not self.grab_current():
            self.guard(function)()
        return "break"

    def _focus_window(self, event):
        if event.widget is self and self.ready:
            self.after(80, self.focus_input)

    def focus_input(self):
        if not self.shutting_down and not self.grab_current() and self.current_view:
            self.current_view.focus_input()

    def navigate(self, route):
        if self.grab_current():
            return
        if self.current_route == route:
            self.current_view.refresh()
            self.after(80, self.focus_input)
            return
        # Destruir la vista anterior evita mantener todos los módulos en RAM.
        from views.sales import SalesView
        from views.products import ProductsView
        from views.shortages import ShortagesView
        from views.reports import ReportsView
        from views.credits import CreditsView
        views = {"sales": SalesView, "products": ProductsView, "shortages": ShortagesView,
                 "reports": ReportsView, "credits": CreditsView}
        new_view = views[route](self.content, self)
        if self.current_view:
            self.current_view.destroy()
        self.current_view, self.current_route = new_view, route
        new_view.grid(row=0, column=0, sticky="nsew")
        for key, b in self.nav_buttons.items():
            b.configure(fg_color="#2B4A5C" if key == route else "transparent")
        self.after(100, self.focus_input)

    def start(self):
        if not self.ensure_day():
            return
        cart = self.service.cart.snapshot()
        if cart.items:
            recover = Notice(self, "¿Recuperar la venta pendiente?", f"Hay {len(cart.items)} producto(s) en el carrito guardado.\n"
                             "Confirma para continuar la venta. Cancelar descarta este carrito.", confirm=True, icon="sell").show()
            if not recover:
                self.service.cart.clear()
        self.ready = True
        self.current_view.refresh()
        self.update_header()
        self.update_alerts()
        self.focus_input()

    def ensure_day(self):
        day = self.service.clock.today().isoformat()
        if self.backup_day != day:
            backup = BackupDialog(self, day).show()
            if backup:
                self.backup_day = day
            else:
                self.status.set("Respaldo pendiente · puede reintentarlo desde Crear respaldo")
        if not self.service.rates.today():
            if not RateDialog(self).show():
                self.close(force=True)
                return False
        self.active_day = self.service.clock.today()
        self.update_header()
        return True

    def update_header(self):
        now = self.service.clock.now()
        self.date_label.configure(text=("DEMOSTRACIÓN · " if self.demo else "") + now.strftime("%d/%m/%Y  ·  %H:%M") + "  ·  Venezuela")
        daily = self.service.rates.today()
        if daily:
            self.rate_label.configure(text=f"1 $ = {daily['rate']} Bs.   ·   {daily['source']}   ·   Vigencia {daily['effective_day']}")
        else:
            self.rate_label.configure(text="Tasa diaria pendiente")
        shift = self.service.shift()
        closed = bool(shift and shift["closed_at"])
        self.shift_label.configure(text="   Caja cerrada   " if closed else ("   Caja abierta   " if shift else "   Sin apertura   "),
                                   text_color=T.MUTED if closed else T.ACCENT)

    def update_alerts(self):
        count = self.service.products.alerts_count()
        preventive = self.service.products.preventive_count()
        self.stock_alert.configure(text=f"{count} críticos · {preventive} cerca", text_color="#FFD5A6" if count or preventive else "#C6D7E0")
        count = self.service.credits.alert_count()
        self.credit_alert.configure(text=f"{count} fiado(s) por revisar", text_color="#FFD5A6" if count else "#C6D7E0")

    def changed(self, message):
        self.status.set(message + " · " + self.service.clock.now().strftime("%H:%M:%S"))
        self.update_alerts()
        self.update_header()

    def heartbeat(self):
        if self.shutting_down:
            return
        if not self.grab_current() and self.ready:
            if self.active_day != self.service.clock.today():
                if not self.guard(self.ensure_day)():
                    return
                self.current_view.refresh()
            self.update_header()
            self.update_alerts()
            if self.current_route in ("shortages", "credits"):
                self.current_view.refresh()
        self.heartbeat_job = self.after(30000, self.heartbeat)

    def notice(self, title, text, icon="accept"):
        if not self.shutting_down:
            return Notice(self, title, text, icon=icon).show()

    def checkout_shortcut(self):
        if self.current_route == "sales":
            self.current_view.checkout()

    def new_record(self):
        if self.current_route == "products":
            self.current_view.add()
        elif self.current_route == "credits":
            self.current_view.new_customer()

    def edit_record(self):
        if self.current_route in ("products", "shortages"):
            self.current_view.edit()
        elif self.current_route == "sales":
            self.current_view.edit_quantity()
        elif self.current_route == "credits" and self.current_view.mode.get() == "Clientes":
            self.current_view.edit_customer()

    def repay_shortcut(self):
        if self.current_route == "credits" and self.current_view.mode.get() == "Fiados":
            self.current_view.repay()

    def backup_today(self):
        path = BackupDialog(self, self.service.clock.today().isoformat()).show()
        if path:
            self.backup_day = self.service.clock.today().isoformat()
            self.changed("Respaldo verificado")
            self.notice("Respaldo disponible", "Copia guardada en backups/" + os.path.basename(path), icon="save")

    def close_cash(self):
        if not self.ensure_day():
            return
        from views.reports import CashCloseDialog
        result = CashCloseDialog(self).show()
        if result:
            self.current_view.refresh()
            self.changed("Caja cerrada · respaldo verificado")
            self.notice("¡Caja cerrada con éxito!", "Hasta pronto, que descanses.\n\nRespaldo: backups/" + os.path.basename(result), icon="close")
        self.update_header()

    def close(self, force=False):
        if self.shutting_down:
            return
        if not force and self.grab_current():
            return
        if not force and self.service.cart.snapshot().items:
            if not Notice(self, "¿Salir de SISTEMA JHORMA?", "La venta pendiente quedará guardada para recuperarla al volver a abrir.",
                          confirm=True, icon="save").show():
                return
        self.shutting_down = True
        self.after_cancel(self.heartbeat_job)
        self.destroy()
