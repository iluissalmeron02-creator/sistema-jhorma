from __future__ import annotations

from collections import OrderedDict
import logging
import os
import uuid
import tkinter as tk
from tkinter import ttk

import customtkinter as ctk
from PIL import Image, ImageOps

from utils.paths import resource_path
from views import theme as T

ICONS = {"accept": "Aceptar.png", "add": "Agregar-producto.png", "search": "Buscar.png",
         "cancel": "Cancelar-Borrar.png", "close": "Cerrar-Caja.png", "credits": "Creditos.png",
         "edit": "Editar.png", "cash": "Efectivo.png", "missing": "Faltantes.png", "credit": "Fiado.png",
         "save": "Guardar.png", "mobile": "Pago-movil.png", "products": "Productos.png",
         "reports": "Reportes.png", "card": "Tarjeta.png", "sell": "Vender.png"}


class IconCache:
    def __init__(self):
        self.icons = {}
        self.photos = OrderedDict()

    def get(self, name, size=24):
        key = (name, size)
        if key not in self.icons:
            try:
                with Image.open(resource_path("Iconos/" + ICONS[name])) as source:
                    img = source.convert("RGBA")
                    img.thumbnail((size * 2, size * 2), Image.Resampling.LANCZOS)
                self.icons[key] = ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))
            except (OSError, KeyError):
                logging.exception("No se pudo cargar el icono %s", name)
                self.icons[key] = None
        return self.icons[key]

    def product(self, paths, relative):
        if not relative:
            return None
        if relative in self.photos:
            self.photos.move_to_end(relative)
            return self.photos[relative]
        try:
            with Image.open(paths.path(relative)) as source:
                img = ImageOps.exif_transpose(source).convert("RGBA")
                img.thumbnail((160, 160))
            result = ctk.CTkImage(light_image=img, size=(80, 80))
        except (OSError, ValueError):
            return None
        self.photos[relative] = result
        if len(self.photos) > 24:
            self.photos.popitem(last=False)
        return result


def import_product_image(paths, source):
    relative = "images/products/" + uuid.uuid4().hex + ".png"
    with Image.open(source) as image:
        if image.width * image.height > 25_000_000:
            raise ValueError("La imagen es demasiado grande. Use una de hasta 25 megapíxeles.")
        image = ImageOps.exif_transpose(image).convert("RGBA")
        image.thumbnail((600, 600), Image.Resampling.LANCZOS)
        image.save(paths.path(relative), "PNG", optimize=True)
    return relative


def button(parent, app, text, command, icon=None, *, secondary=False, danger=False, **kwargs):
    options = {"text": text, "command": app.guard(command), "height": 40, "corner_radius": 8,
               "font": T.font(13, True), "fg_color": T.DANGER if danger else ("#E7EEF2" if secondary else T.ACCENT),
               "hover_color": "#93302E" if danger else ("#D9E4EA" if secondary else T.HOVER),
               "text_color": T.INK if secondary else "white", "border_spacing": 10}
    if icon:
        options["image"] = app.icons.get(icon)
        options["compound"] = "left"
    options.update(kwargs)
    return ctk.CTkButton(parent, **options)


def heading(parent, title, subtitle=""):
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    ctk.CTkLabel(frame, text=title, font=T.font(25, True), text_color=T.INK, anchor="w").pack(fill="x")
    if subtitle:
        ctk.CTkLabel(frame, text=subtitle, font=T.font(12), text_color=T.MUTED, anchor="w").pack(fill="x")
    return frame


class Table(ctk.CTkFrame):
    """Treeview nativo: una sola tabla, sin un widget pesado por celda."""
    def __init__(self, parent, columns, *, height=10, **kwargs):
        super().__init__(parent, fg_color=T.PANEL, corner_radius=10, **kwargs)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Jhorma.Treeview", background=T.PANEL, fieldbackground=T.PANEL, foreground=T.INK,
                        rowheight=36, borderwidth=0, font=("Segoe UI", 11))
        style.configure("Jhorma.Treeview.Heading", background="#E8EEF2", foreground=T.INK,
                        font=("Segoe UI", 10, "bold"), padding=(8, 10), relief="flat")
        style.map("Jhorma.Treeview", background=[("selected", "#D1EDE6")], foreground=[("selected", T.INK)])
        self.tree = ttk.Treeview(self, columns=[c[0] for c in columns], show="headings", height=height,
                                 selectmode="browse", style="Jhorma.Treeview")
        for key, label, width, anchor in columns:
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, minwidth=45, anchor=anchor, stretch=True)
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(4, 0), pady=4)
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        scroll.grid(row=0, column=1, sticky="ns", pady=4)
        horizontal = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        horizontal.grid(row=1, column=0, sticky="ew", padx=4)
        self.tree.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        self.tree.tag_configure("alternate", background="#F7F9FA")
        self.tree.tag_configure("warning", foreground=T.WARNING, background="#FFF4DE")
        self.tree.tag_configure("danger", foreground=T.DANGER, background="#FFF0EF")

    def fill(self, rows):
        selected = self.selected()
        self.tree.delete(*self.tree.get_children())
        for i, (key, values, tag) in enumerate(rows):
            self.tree.insert("", "end", iid=str(key), values=values, tags=(tag or ("alternate" if i % 2 else ""),))
        if selected and self.tree.exists(selected):
            self.tree.selection_set(selected)

    def selected(self):
        selection = self.tree.selection()
        return selection[0] if selection else None

    def first(self):
        children = self.tree.get_children()
        if children:
            self.tree.selection_set(children[0])
            self.tree.focus(children[0])
            self.tree.focus_set()


class SearchBar(ctk.CTkFrame):
    def __init__(self, parent, app, on_change, on_enter, placeholder="Nombre o código de barras…"):
        super().__init__(parent, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        self.value = tk.StringVar()
        self.entry = ctk.CTkEntry(self, textvariable=self.value, placeholder_text=placeholder, height=44,
                                 font=T.font(15), border_color=T.LINE, fg_color=T.PANEL, text_color=T.INK)
        self.entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        button(self, app, "Buscar", on_enter, "search", secondary=True, width=108).grid(row=0, column=1)
        self.job = None
        self.on_change = app.guard(on_change)
        self.value.trace_add("write", self._changed)
        self.entry.bind("<Return>", lambda e: self._enter(app.guard(on_enter)))
        self.bind("<Destroy>", self._cleanup, add="+")

    def _enter(self, callback):
        if self.job:
            self.after_cancel(self.job)
            self.job = None
        callback()
        return "break"

    def _changed(self, *_):
        if self.job:
            self.after_cancel(self.job)
        self.job = self.after(140, self._refresh)

    def _refresh(self):
        self.job = None
        self.on_change()

    def _cleanup(self, event):
        if event.widget is self and self.job:
            self.after_cancel(self.job)
            self.job = None

    def focus_input(self):
        self.entry.focus_set()
        self.entry.select_range(0, "end")
