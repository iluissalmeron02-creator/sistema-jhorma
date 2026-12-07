import customtkinter as ctk

from utils.money import qty
from views import theme as T
from views.dialogs import ProductDialog
from views.widgets import button, heading, Table


class ShortagesView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        heading(self, "Productos faltantes", "Revisa las existencias críticas y recibe avisos antes de llegar al límite.").pack(fill="x", pady=(0, 14))
        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.pack(fill="x", pady=(0, 12))
        self.mode = ctk.CTkSegmentedButton(toolbar, values=["Críticos", "Incluir preventivos"], selected_color=T.ACCENT,
                                          command=lambda _: self.refresh())
        self.mode.set("Críticos")
        self.mode.pack(side="left")
        button(toolbar, app, "Revisar producto", self.edit, "edit", secondary=True).pack(side="right")
        self.table = Table(self, [("name", "Producto", 260, "w"), ("code", "Código", 145, "w"),
                                 ("stock", "Existencia", 100, "e"), ("critical", "Crítica", 90, "e"),
                                 ("status", "Estado", 160, "w")])
        self.table.pack(fill="both", expand=True)
        self.table.tree.bind("<Double-1>", lambda e: self.app.guard(self.edit)())
        self.note = ctk.CTkLabel(self, text="", font=T.font(12), text_color=T.MUTED, anchor="w")
        self.note.pack(fill="x", pady=(10, 0))
        self.refresh()

    def refresh(self):
        data = self.app.service.products.low_stock(preventive=self.mode.get() == "Incluir preventivos")
        self.rows = {str(p["id"]): p for p in data}
        def state(p):
            if p["stock_milli"] <= 0:
                return "Sin existencia", "danger"
            if p["stock_milli"] <= p["critical_milli"]:
                return "Existencia crítica", "warning"
            return "Cerca del límite", ""
        self.table.fill([(p["id"], (p["name"], p["barcode"], qty(p["stock_milli"]), qty(p["critical_milli"]), state(p)[0]), state(p)[1]) for p in data])
        self.note.configure(text=f"{len(data)} producto(s). Aviso preventivo: crítica + 20 % o 1 unidad, el valor mayor.")

    def edit(self):
        product = self.rows.get(self.table.selected())
        if product and ProductDialog(self.app, product).show():
            self.refresh()
            self.app.changed("Inventario actualizado")

    def focus_input(self):
        self.table.tree.focus_set()
