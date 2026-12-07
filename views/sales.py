from __future__ import annotations

import customtkinter as ctk

from utils.money import amount_input, money, qty, usd_to_bs
from views import theme as T
from views.checkout import PaymentDialog
from views.dialogs import Notice, QuantityDialog
from views.widgets import button, heading, SearchBar, Table


class SalesView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.grid_columnconfigure(0, weight=3, uniform="sale")
        self.grid_columnconfigure(1, weight=4, uniform="sale")
        self.grid_rowconfigure(2, weight=1)
        heading(self, "Vender", "Escanea, elige la cantidad y continúa con el siguiente producto.").grid(
            row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        self.search = SearchBar(self, app, self.search_products, self.scan)
        self.search.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 14))
        self.search.entry.bind("<Down>", lambda e: self.catalog.first())
        left = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=12)
        left.grid(row=2, column=0, sticky="nsew", padx=(0, 10))
        ctk.CTkLabel(left, text="PRODUCTOS", font=T.font(12, True), text_color=T.MUTED, anchor="w").pack(fill="x", padx=14, pady=(10, 2))
        self.catalog = Table(left, [("name", "Producto", 190, "w"), ("price", "$", 85, "e"), ("stock", "Disp.", 70, "e")], height=6)
        self.catalog.pack(fill="both", expand=True, padx=5, pady=(0, 5))
        self.catalog.tree.bind("<Double-1>", lambda e: self.app.guard(self.choose)())
        self.catalog.tree.bind("<Return>", lambda e: self.app.guard(self.choose)())
        self.catalog.tree.bind("<<TreeviewSelect>>", self.preview)
        bottom = ctk.CTkFrame(left, fg_color="transparent", height=92)
        bottom.pack(fill="x", padx=14, pady=(0, 8))
        bottom.pack_propagate(False)
        self.preview_label = ctk.CTkLabel(bottom, text="", width=80, height=80)
        self.preview_label.pack(side="left", padx=(0, 10))
        self.preview_text = ctk.CTkLabel(bottom, text="Selecciona un producto\npara agregarlo a la venta.", font=T.font(12),
                                          text_color=T.MUTED, wraplength=220, justify="left", anchor="w")
        self.preview_text.pack(side="left", fill="x", expand=True)
        button(left, app, "Agregar a la venta  ↵", self.choose, "add", height=42, anchor="center").pack(fill="x", padx=14, pady=(0, 10))
        right = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=12)
        right.grid(row=2, column=1, sticky="nsew")
        self.cart_label = ctk.CTkLabel(right, text="TU VENTA", font=T.font(12, True), text_color=T.MUTED, anchor="w")
        self.cart_label.pack(fill="x", padx=14, pady=(10, 2))
        self.cart_table = Table(right, [("name", "Producto", 165, "w"), ("qty", "Cant.", 65, "e"),
                                       ("price", "Precio $", 88, "e"), ("total", "Subtotal $", 95, "e")], height=5)
        self.cart_table.pack(fill="both", expand=True, padx=5, pady=(0, 4))
        self.cart_table.tree.bind("<Double-1>", lambda e: self.app.guard(self.edit_quantity)())
        self.cart_table.tree.bind("<Delete>", lambda e: self.app.guard(self.remove)())
        row = ctk.CTkFrame(right, fg_color="transparent", height=42)
        row.pack(fill="x", padx=14, pady=(2, 4))
        row.pack_propagate(False)
        button(row, app, "Cantidad", self.edit_quantity, "edit", secondary=True, height=34).pack(side="left", fill="x", expand=True)
        button(row, app, "Quitar", self.remove, "cancel", secondary=True, height=34).pack(side="left", fill="x", expand=True, padx=(6, 0))
        totals = ctk.CTkFrame(right, fg_color="#E8F4F0", corner_radius=10, height=72)
        totals.pack(fill="x", padx=14, pady=(2, 4))
        totals.pack_propagate(False)
        self.total_usd = ctk.CTkLabel(totals, text="$ 0,00", font=T.font(27, True), text_color=T.ACCENT, anchor="w")
        self.total_usd.pack(fill="x", padx=16, pady=(5, 0))
        self.total_bs = ctk.CTkLabel(totals, text="Bs. 0,00", font=T.font(15), text_color=T.INK, anchor="w")
        self.total_bs.pack(fill="x", padx=16, pady=(0, 6))
        actions = ctk.CTkFrame(right, fg_color="transparent", height=92)
        actions.pack(fill="x", padx=14, pady=(4, 8))
        actions.pack_propagate(False)
        self.pay = button(actions, app, "Cobrar venta · F6", self.checkout, "accept", height=46, font=T.font(16, True), anchor="center")
        self.pay.pack(fill="x", pady=(0, 6))
        button(actions, app, "Cancelar venta", self.cancel_sale, "cancel", secondary=True, height=36, anchor="center").pack(fill="x")
        self.products_by_id = {}
        self.refresh()

    def focus_input(self):
        self.search.focus_input()

    def refresh(self):
        self.search_products()
        self.refresh_cart()

    def search_products(self):
        rows = self.app.service.products.search(self.search.value.get())
        self.products_by_id = {str(p["id"]): p for p in rows}
        self.catalog.fill([(p["id"], (p["name"], money(p["price_cents"]), qty(p["stock_milli"])),
                            "danger" if p["stock_milli"] <= 0 else ("warning" if p["stock_milli"] <= p["critical_milli"] else "")) for p in rows])
        if not rows:
            self.preview_text.configure(text="Sin resultados. Agrega productos desde F2.")

    def preview(self, _=None):
        p = self.products_by_id.get(self.catalog.selected())
        if p:
            image = self.app.icons.product(self.app.service.db.paths, p["image_path"])
            self.preview_label.configure(image=image, text="" if image else "Sin foto")
            self.preview_text.configure(text=f"{p['barcode']}\n{p['category']} · {money(usd_to_bs(p['price_cents'], self.app.service.rate), 'Bs')}"
                                        if self.app.service.rates.today() else p["barcode"])

    def scan(self):
        code = self.search.value.get().strip()
        product = self.app.service.products.by_barcode(code) if code else None
        if product:
            self.add(product)
        else:
            self.search_products()
            if len(self.products_by_id) == 1 and code:
                self.add(next(iter(self.products_by_id.values())))
            elif self.products_by_id:
                self.catalog.first()
            else:
                self.app.notice("Producto no encontrado", "No hay coincidencias. Use F2 para registrar un producto nuevo.", icon="search")

    def choose(self):
        product = self.products_by_id.get(self.catalog.selected())
        if product:
            self.add(product)

    def add(self, product):
        if not self.app.ensure_day():
            return
        self.app.service.require_open_shift()
        amount = QuantityDialog(self.app, product["name"]).show()
        if amount is not None:
            self.app.service.cart.add(product, amount)
            self.search.value.set("")
            self.refresh()
            self.app.changed("Producto agregado · carrito guardado")
        self.focus_input()

    def refresh_cart(self):
        snap = self.app.service.cart.snapshot()
        self.cart_table.fill([(p["product_id"], (p["name"], qty(p["qty_milli"]), money(p["price_cents"]), money(p["subtotal_cents"])), "") for p in snap.items])
        self.cart_label.configure(text=f"TU VENTA · {len(snap.items)} producto(s)")
        self.total_usd.configure(text=money(snap.total_cents))
        daily = self.app.service.rates.today()
        self.total_bs.configure(text=money(usd_to_bs(snap.total_cents, daily["rate"]), "Bs") if daily else "Registra la tasa del día")
        shift = self.app.service.shift()
        self.pay.configure(state="normal" if snap.items and shift and not shift["closed_at"] else "disabled")

    def edit_quantity(self):
        selected = self.cart_table.selected()
        item = next((p for p in self.app.service.cart.snapshot().items if str(p["product_id"]) == selected), None)
        if item:
            amount = QuantityDialog(self.app, item["name"], amount_input(item["qty_milli"], 1000)).show()
            if amount is not None:
                self.app.service.cart.set_quantity(item["product_id"], amount)
                self.refresh_cart()
                self.app.changed("Cantidad actualizada · carrito guardado")
        self.focus_input()

    def remove(self):
        selected = self.cart_table.selected()
        if selected:
            self.app.service.cart.remove(int(selected))
            self.refresh_cart()
            self.app.changed("Producto retirado del carrito")
        self.focus_input()

    def cancel_sale(self):
        if self.app.service.cart.snapshot().items and Notice(self.app, "¿Cancelar la venta?", "Se vaciará el carrito de productos.",
                                                            confirm=True, icon="cancel").show():
            self.app.service.cart.clear()
            self.refresh_cart()
            self.search.value.set("")
            self.app.changed("Venta cancelada")
        self.focus_input()

    def checkout(self):
        if not self.app.ensure_day():
            return
        self.app.service.require_open_shift()
        snapshot = self.app.service.cart.snapshot()
        if not snapshot.items:
            return
        result = PaymentDialog(self.app, snapshot).show()
        if result:
            self.refresh()
            self.search.value.set("")
            self.app.changed(f"Venta #{result['sale_id']:06d} guardada")
            sale = self.app.service.reports.detail(result["sale_id"])["sale"]
            currency = sale["change_currency"]
            change = sale["change_usd_cents"] if currency == "USD" else sale["change_bs_cents"]
            text = f"Venta #{result['sale_id']:06d} registrada.\nVuelto a entregar: {money(change, currency)}"
            if result["warnings"]:
                text += "\n\nRevise las existencias de:\n" + "\n".join(f"• {p['name']}: {qty(p['stock_milli'])}" for p in result["warnings"])
            self.app.notice("¡Venta concretada!", text, icon="missing" if result["warnings"] else "accept")
        self.focus_input()
