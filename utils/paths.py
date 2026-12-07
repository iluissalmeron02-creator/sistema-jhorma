"""Rutas ancladas a la aplicación; nunca al directorio desde donde se ejecuta."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass


def project_root() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def safe_join(base: str, relative: str) -> str:
    if os.path.isabs(relative):
        raise ValueError("La ruta debe ser relativa a la aplicación.")
    base = os.path.realpath(base)
    target = os.path.realpath(os.path.join(base, relative))
    if os.path.commonpath([base, target]) != base:
        raise ValueError("La ruta no puede salir de la carpeta de la aplicación.")
    return target


def resource_path(relative: str) -> str:
    return safe_join(getattr(sys, "_MEIPASS", project_root()), relative)


@dataclass(frozen=True)
class AppPaths:
    root: str = ""

    def __post_init__(self):
        object.__setattr__(self, "root", os.path.abspath(self.root or project_root()))

    def path(self, relative: str) -> str:
        return safe_join(self.root, relative)

    @property
    def database(self) -> str:
        return self.path("database/database.db")

    def prepare(self) -> None:
        for folder in ("database", "backups", "images/products", "logs"):
            os.makedirs(self.path(folder), exist_ok=True)
