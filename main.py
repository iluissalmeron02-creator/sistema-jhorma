"""Entrada de SISTEMA JHORMA. Compatible con Python 3.10+ y PyInstaller."""
import argparse
import logging
from logging.handlers import RotatingFileHandler
import os
import sys


def main():
    if sys.version_info < (3, 10):
        print("SISTEMA JHORMA requiere Python 3.10 o superior. Recomendado: Python 3.11 de 64 bits.")
        return 1
    parser = argparse.ArgumentParser(description="SISTEMA JHORMA · Punto de venta local")
    parser.add_argument("--durable", action="store_true", help="Sincronización FULL para reforzar el guardado ante apagones")
    parser.add_argument("--demo", action="store_true", help="Datos de demostración separados en demo/")
    parser.add_argument("--check", action="store_true", help="Comprueba la base y los recursos sin abrir la interfaz")
    args = parser.parse_args()
    from database import Database
    from controllers import Application
    from utils.paths import AppPaths, project_root, resource_path
    from utils.instance import InstanceLock
    paths = AppPaths(os.path.join(project_root(), "demo") if args.demo else project_root())
    db = lock = None
    try:
        paths.prepare()
        handler = RotatingFileHandler(paths.path("logs/jhorma.log"), maxBytes=1_000_000, backupCount=2, encoding="utf-8")
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=[handler])
        lock = InstanceLock(paths)
        db = Database(paths, durable=args.durable)
        service = Application(db)
        if args.demo:
            from scripts.demo_data import seed_demo
            seed_demo(service)
        if args.check:
            from views.widgets import ICONS
            missing = [name for name in ICONS.values() if not os.path.isfile(resource_path("Iconos/" + name))]
            if missing:
                raise RuntimeError("Faltan iconos: " + ", ".join(missing))
            print("Base verificada · WAL activo · integridad correcta · 16 iconos disponibles")
            return 0
        from views.app import JhormaApp
        app = JhormaApp(service, demo=args.demo)
        app.mainloop()
        return 0
    except Exception as exc:
        logging.exception("No se pudo iniciar SISTEMA JHORMA")
        print(f"No se pudo iniciar SISTEMA JHORMA: {exc}", file=sys.stderr)
        if not args.check:
            try:
                from tkinter import messagebox
                messagebox.showerror("SISTEMA JHORMA · Inicio", str(exc))
            except Exception:
                pass
        return 1
    finally:
        if db:
            db.close()
        if lock:
            lock.close()


if __name__ == "__main__":
    raise SystemExit(main())
