import customtkinter as ctk

from utils.money import money, qty, usd_to_bs
from views import theme as T
from views.dialogs import ProductDialog, StockDialog, Notice
from views.widgets import button, heading, SearchBar, Table


class ProductsView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        heading(self, "Productos", "Consulta de precios · escribir filtra; Enter sobre un código abre las opciones de inventario.").pack(fill="x", pady=(0, 14))
        self.search = SearchBar(self, app, self.refresh, self.scan)
        self.search.pack(fill="x", pady=(0, 12))
        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.pack(fill="x", pady=(0, 12))
        button(actions, app, "Agregar producto", self.add, "add").pack(side="left", padx=(0, 8))
        button(actions, app, "Editar seleccionado", self.edit, "edit", secondary=True).pack(side="left")
        self.count = ctk.CTkLabel(actions, text="", font=T.font(12), text_color=T.MUTED)
        self.count.pack(side="right")
        self.table = Table(self, [("code", "Código", 140, "w"), ("name", "Producto", 220, "w"),
                                 ("category", "Categoría", 105, "w"), ("usd", "Precio $", 98, "e"),
                                 ("bs", "Precio Bs.", 125, "e"), ("stock", "Existencia", 94, "e"),
                                 ("critical", "Crítica", 65, "e")])
        self.table.pack(fill="both", expand=True)
        self.table.tree.bind("<Double-1>", lambda e: self.app.guard(self.consult)())
        self.table.tree.bind("<Return>", lambda e: self.app.guard(self.consult)())
        self.search.entry.bind("<Down>", lambda e: self.table.first())
        self.refresh()

    def focus_input(self):
        self.search.focus_input()

    def refresh(self):
        products = self.app.service.products.search(self.search.value.get())
        self.products_by_id = {str(p["id"]): p for p in products}
        daily = self.app.service.rates.today()
        self.table.fill([(p["id"], (p["barcode"], p["name"], p["category"], money(p["price_cents"]),
                                  money(usd_to_bs(p["price_cents"], daily["rate"]), "Bs") if daily else "—",
                                  qty(p["stock_milli"]), qty(p["critical_milli"])),
                          "danger" if p["stock_milli"] <= 0 else ("warning" if p["stock_milli"] <= p["critical_milli"] else "")) for p in products])
        self.count.configure(text=f"{len(products)} resultado(s) · máximo 200")

    def add(self, barcode=""):
        if ProductDialog(self.app, barcode=barcode).show():
            self.refresh()
            self.app.changed("Producto guardado")
        self.focus_input()

    def edit(self):
        product = self.products_by_id.get(self.table.selected())
        if not product:
            self.app.notice("Selecciona un producto", "Selecciona la fila del producto que deseas editar.", icon="edit")
            return
        self.edit_product(product)

    def edit_product(self, product):
        if ProductDialog(self.app, product).show():
            self.refresh()
            self.app.changed("Producto actualizado")
        self.focus_input()

    def consult(self):
        p = self.products_by_id.get(self.table.selected())
        if p:
            daily = self.app.service.rates.today()
            text = f"{p['name']}\nPrecio: {money(p['price_cents'])}"
            if daily:
                text += f" / {money(usd_to_bs(p['price_cents'], daily['rate']), 'Bs')}"
            self.app.notice("Consulta de precio", text + f"\nExistencia: {qty(p['stock_milli'])}", icon="products")

    def scan(self):
        code = self.search.value.get().strip()
        p = self.app.service.products.by_barcode(code) if code else None
        if p:
            choice = StockDialog(self.app, p).show()
            if choice == "restock":
                self.app.service.products.restock_one(p["id"])
                self.app.changed("Entrada de +1 unidad registrada")
            elif choice == "edit":
                self.edit_product(p)
            self.search.value.set("")
            self.refresh()
            self.focus_input()
        else:
            self.refresh()
            if self.products_by_id:
                self.table.first()
            elif code and Notice(self.app, "Código no registrado", "¿Deseas crear un producto con este código?", confirm=True, icon="add").show():
                self.add(code)
