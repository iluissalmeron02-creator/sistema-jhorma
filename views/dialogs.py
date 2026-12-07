from __future__ import annotations

import tkinter as tk
from tkinter import filedialog
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import customtkinter as ctk

from models.rates import DolarVzlaClient
from utils.money import amount_input, quantity, qty, rate_value, money, usd_to_bs
from views import theme as T
from views.widgets import button, heading, import_product_image


class Dialog(ctk.CTkToplevel):
    def __init__(self, app, title, width=480, height=320, parent=None):
        super().__init__(app)
        self.withdraw()
        self.app, self.result = app, None
        self.parent_dialog = parent or app.grab_current()
        self.title(title)
        self.configure(fg_color=T.BG)
        self.transient(parent or app)
        self.resizable(False, False)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        app.update_idletasks()
        x = max(0, app.winfo_rootx() + (app.winfo_width() - width) // 2)
        y = max(0, app.winfo_rooty() + (app.winfo_height() - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda e: self.cancel())
        self.error = tk.StringVar()
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid(row=0, column=0, sticky="nsew", padx=24, pady=(20, 8))
        ctk.CTkLabel(self, textvariable=self.error, text_color=T.DANGER, wraplength=width - 40,
                     font=T.font(12)).grid(row=1, column=0, sticky="ew", padx=20)
        self.actions = ctk.CTkFrame(self, fg_color="transparent")
        self.actions.grid(row=2, column=0, sticky="ew", padx=24, pady=(4, 20))
        self.focus_widget = None
        self._poll_jobs = []

    def show(self):
        self.deiconify()
        self.wait_visibility()
        self.grab_set()
        self.lift()
        self._poll_jobs.append(self.after(70, lambda: self.focus_widget.focus_set() if self.focus_widget and self.winfo_exists() else None))
        self.wait_window()
        return self.result

    def finish(self, result=None):
        self.result = result
        for job in self._poll_jobs:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        self.grab_release()
        self.destroy()
        if self.parent_dialog and self.parent_dialog.winfo_exists():
            self.parent_dialog.grab_set()
            self.parent_dialog.focus_set()
        else:
            self.app.after(70, self.app.focus_input)

    def cancel(self):
        self.finish()

    def submit(self, function):
        try:
            function()
        except (ValueError, OSError) as exc:
            self.error.set(str(exc))

    def field(self, parent, label, value="", *, row=None):
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        if row is None:
            frame.pack(fill="x", pady=5)
        else:
            frame.grid(row=row, column=0, sticky="ew", pady=5)
        ctk.CTkLabel(frame, text=label, font=T.font(12, True), text_color=T.MUTED, anchor="w").pack(fill="x")
        entry = ctk.CTkEntry(frame, height=38, font=T.font(14), border_color=T.LINE)
        entry.insert(0, str(value))
        entry.pack(fill="x")
        return entry


class Notice(Dialog):
    def __init__(self, app, title, text, *, confirm=False, icon="accept"):
        super().__init__(app, title, 520, 350)
        ctk.CTkLabel(self.body, text="", image=app.icons.get(icon, 44)).pack(pady=(0, 10))
        ctk.CTkLabel(self.body, text=title, font=T.font(20, True), text_color=T.INK).pack()
        box = ctk.CTkTextbox(self.body, height=135, fg_color="transparent", text_color=T.INK,
                            font=T.font(14), wrap="word", activate_scrollbars=True)
        box.pack(fill="both", expand=True, pady=(8, 0))
        box.insert("1.0", text)
        box.configure(state="disabled")
        if confirm:
            button(self.actions, app, "Cancelar", self.cancel, "cancel", secondary=True).pack(side="left")
        self.focus_widget = button(self.actions, app, "Confirmar" if confirm else "Entendido", lambda: self.finish(True), "accept")
        self.focus_widget.pack(side="right")
        self.bind("<Return>", lambda e: self.finish(True))


class QuantityDialog(Dialog):
    def __init__(self, app, name, current="1"):
        super().__init__(app, "Cantidad", 440, 300)
        heading(self.body, "¿Cuánto llevas?", name[:70]).pack(fill="x")
        self.entry = self.field(self.body, "Cantidad exacta · hasta 3 decimales", current)
        self.entry.select_range(0, "end")
        self.focus_widget = self.entry
        button(self.actions, app, "Cancelar", self.cancel, "cancel", secondary=True).pack(side="left")
        button(self.actions, app, "Aceptar", self.save, "accept").pack(side="right")
        self.bind("<Return>", lambda e: self.save())

    def save(self):
        def action():
            quantity(self.entry.get(), positive=True)
            self.finish(self.entry.get())
        self.submit(action)


class RateDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, "Tasa del dólar · Apertura del día", 560, 530)
        self.day = app.service.clock.today()
        heading(self.body, "Abramos un nuevo día", f"{self.day:%d/%m/%Y} · 1 dólar en bolívares").pack(fill="x")
        self.status = tk.StringVar(value="Consultando la tasa BCV en DolarVzla…")
        ctk.CTkLabel(self.body, textvariable=self.status, text_color=T.MUTED, font=T.font(13),
                     wraplength=505, justify="left").pack(fill="x", pady=(16, 8))
        self.entry = self.field(self.body, "Tasa Bs. por $ · Ctrl+M cambia a ingreso manual", "")
        self.mode = ctk.CTkSegmentedButton(self.body, values=["BCV de la API", "Ingreso manual"], command=self.change_mode,
                                          selected_color=T.ACCENT, font=T.font(13))
        self.mode.pack(fill="x", pady=10)
        self.mode.set("BCV de la API")
        self.entry.configure(state="disabled")
        self.quote = None
        self.fetching = False
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bcv")
        button(self.body, app, "Volver a consultar", self.fetch, "search", secondary=True).pack(anchor="w", pady=4)
        latest = app.service.rates.latest()
        if latest:
            ctk.CTkLabel(self.body, text=f"Última tasa guardada: {latest['rate']} Bs. · {latest['day']}\n"
                         "Para reutilizarla, escríbala en ingreso manual.", font=T.font(12),
                         text_color=T.MUTED, justify="left").pack(fill="x", pady=6)
        button(self.actions, app, "Salir", self.cancel, "cancel", secondary=True).pack(side="left")
        button(self.actions, app, "Abrir caja", self.save, "accept").pack(side="right")
        self.focus_widget = self.entry
        self.bind("<Return>", lambda e: self.save())
        self.bind("<Control-m>", lambda e: self.toggle_manual())
        self.bind("<Control-r>", lambda e: self.fetch())
        self._poll_jobs.append(self.after(60, self.fetch))

    def toggle_manual(self):
        mode = "Ingreso manual" if self.mode.get() == "BCV de la API" else "BCV de la API"
        self.mode.set(mode)
        self.change_mode(mode)

    def change_mode(self, mode):
        self.entry.configure(state="normal" if mode == "Ingreso manual" else "disabled")
        if mode == "BCV de la API" and self.quote:
            self.entry.configure(state="normal")
            self.entry.delete(0, "end")
            self.entry.insert(0, format(self.quote.rate, "f"))
            self.entry.configure(state="disabled")
        elif mode == "Ingreso manual":
            self.entry.focus_set()

    def fetch(self):
        if self.fetching:
            return
        self.fetching = True
        self.status.set("Consultando DolarVzla… Puede elegir ingreso manual sin esperar.")
        future = self.pool.submit(DolarVzlaClient().fetch, self.day)
        def poll():
            if not future.done():
                self._poll_jobs.append(self.after(100, poll))
                return
            self.fetching = False
            try:
                self.quote = future.result()
                age = (self.day - self.quote.effective_day).days
                self.status.set(f"DolarVzla · BCV · Vigente desde {self.quote.effective_day:%d/%m/%Y}.\n" +
                                ("La publicación es de hoy." if age == 0 else
                                 f"Última publicación disponible, hace {age} día(s). Confirme su uso para hoy."))
                if self.mode.get() == "BCV de la API":
                    self.change_mode("BCV de la API")
            except ValueError as exc:
                self.status.set(str(exc))
                if not self.quote:
                    self.mode.set("Ingreso manual")
                    self.change_mode("Ingreso manual")
        poll()

    def save(self):
        def action():
            if self.day != self.app.service.clock.today():
                raise ValueError("Cambió la fecha. Cierre y abra de nuevo la aplicación.")
            if self.mode.get() == "BCV de la API":
                if not self.quote:
                    raise ValueError("Espere la consulta o seleccione ingreso manual.")
                rate, source, effective = self.quote.rate, self.quote.source, self.quote.effective_day.isoformat()
            else:
                rate, source, effective = rate_value(self.entry.get()), "Manual", self.day.isoformat()
            self.app.service.open_day(rate, source, effective)
            self.finish(True)
        self.submit(action)

    def finish(self, result=None):
        self.pool.shutdown(wait=False, cancel_futures=True)
        super().finish(result)


class CustomerDialog(Dialog):
    def __init__(self, app, customer=None):
        super().__init__(app, "Cliente", 460, 440)
        self.customer = customer or {}
        heading(self.body, "Datos del cliente", "Para registrar sus compras fiadas").pack(fill="x")
        self.name = self.field(self.body, "Nombre y apellido", self.customer.get("name", ""))
        self.document = self.field(self.body, "Cédula", self.customer.get("document", ""))
        self.phone = self.field(self.body, "Teléfono", self.customer.get("phone", ""))
        self.focus_widget = self.name
        button(self.actions, app, "Cancelar", self.cancel, "cancel", secondary=True).pack(side="left")
        button(self.actions, app, "Guardar", self.save, "save").pack(side="right")
        self.bind("<Return>", lambda e: self.save())

    def save(self):
        self.submit(lambda: self.finish(self.app.service.customers.save(self.name.get(), self.document.get(),
                                                                        self.phone.get(), self.customer.get("id"))))


class ProductDialog(Dialog):
    def __init__(self, app, product=None, barcode=""):
        super().__init__(app, "Producto", 580, 690)
        self.product = product or {}
        self.selected_image = None
        p = self.product
        heading(self.body, "Editar producto" if product else "Agregar producto", "Precio base en dólares · Ctrl+Enter para guardar").pack(fill="x")
        form = ctk.CTkScrollableFrame(self.body, fg_color="transparent", height=430)
        form.pack(fill="both", expand=True, pady=(8, 0))
        self.code = self.field(form, "Código de barras · vacío genera código interno", p.get("barcode", barcode))
        self.name = self.field(form, "Nombre", p.get("name", ""))
        ctk.CTkLabel(form, text="Categoría", font=T.font(12, True), text_color=T.MUTED, anchor="w").pack(fill="x", pady=(7, 0))
        self.category = ctk.CTkComboBox(form, values=["Víveres", "Bebidas", "Helados", "Limpieza", "Charcutería", "Otros"], height=38)
        self.category.set(p.get("category", "Víveres"))
        self.category.pack(fill="x", pady=(0, 5))
        self.price = self.field(form, "Precio de venta ($) · hasta 2 decimales", amount_input(p["price_cents"]) if p else "")
        self.stock = self.field(form, "Existencia actual" if p else "Cantidad inicial", amount_input(p.get("stock_milli", 0), 1000))
        self.critical = self.field(form, "Cantidad crítica", amount_input(p.get("critical_milli", 3000), 1000))
        self.image_text = tk.StringVar(value=p.get("image_path") or "Sin imagen de producto")
        button(form, app, "Elegir imagen", self.pick_image, "products", secondary=True).pack(anchor="w", pady=(12, 4))
        ctk.CTkLabel(form, textvariable=self.image_text, font=T.font(11), text_color=T.MUTED, wraplength=450).pack(anchor="w")
        self.focus_widget = self.name
        button(self.actions, app, "Cancelar", self.cancel, "cancel", secondary=True).pack(side="left")
        button(self.actions, app, "Guardar", self.save, "save").pack(side="right")
        self.bind("<Control-Return>", lambda e: self.save())

    def pick_image(self):
        path = filedialog.askopenfilename(parent=self, title="Imagen del producto", filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.webp")])
        if path:
            self.selected_image = path
            self.image_text.set("Se copiará a la carpeta de imágenes de SISTEMA JHORMA al guardar.")
        self.name.focus_set()

    def save(self):
        def action():
            image = self.product.get("image_path", "")
            if self.selected_image:
                image = import_product_image(self.app.service.db.paths, self.selected_image)
                self.selected_image = None
                self.product["image_path"] = image
            result = self.app.service.products.save(name=self.name.get(), category=self.category.get(), price=self.price.get(),
                stock=self.stock.get(), critical=self.critical.get(), barcode=self.code.get(), image_path=image,
                product_id=self.product.get("id"))
            self.finish(result)
        self.submit(action)


class StockDialog(Dialog):
    def __init__(self, app, product):
        super().__init__(app, "Código registrado", 490, 330)
        heading(self.body, "Este producto ya existe", product["name"]).pack(fill="x")
        ctk.CTkLabel(self.body, text=f"Existencia: {qty(product['stock_milli'])}  ·  Precio: {money(product['price_cents'])}",
                     text_color=T.MUTED, font=T.font(14)).pack(pady=20)
        button(self.body, app, "Sumar +1 a la existencia · Enter", lambda: self.finish("restock"), "add").pack(fill="x", pady=4)
        button(self.body, app, "Actualizar precio / datos · Ctrl+E", lambda: self.finish("edit"), "edit", secondary=True).pack(fill="x", pady=4)
        button(self.actions, app, "Cancelar", self.cancel, "cancel", secondary=True).pack(side="right")
        self.bind("<Return>", lambda e: self.finish("restock"))
        self.bind("<Control-e>", lambda e: self.finish("edit"))


class BackupDialog(Dialog):
    def __init__(self, app, day, kind="apertura", shift_id=None):
        super().__init__(app, "Respaldo local", 460, 260)
        heading(self.body, "Guardando un respaldo", "Espere un momento. Estamos verificando la copia.").pack(fill="x")
        progress = ctk.CTkProgressBar(self.body, mode="indeterminate", progress_color=T.ACCENT)
        progress.pack(fill="x", pady=28)
        progress.start()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="backup")
        self.future = self.pool.submit(app.service.db.backup, day, kind, shift_id)
        self._poll_jobs.append(self.after(80, self.poll))

    def cancel(self):
        if not self.future.done():
            return
        self.finish()

    def poll(self):
        if not self.future.done():
            self._poll_jobs.append(self.after(80, self.poll))
            return
        try:
            path = self.future.result()
            self.pool.shutdown(wait=False)
            self.finish(path)
        except Exception as exc:
            self.error.set(f"No se pudo completar el respaldo: {exc}")
            button(self.actions, self.app, "Cerrar aviso", lambda: self.finish(None), "cancel", secondary=True).pack(side="right")
            self.pool.shutdown(wait=False)
