from __future__ import annotations

from contextlib import contextmanager, closing
import os
import sqlite3
import uuid

from utils.paths import AppPaths, resource_path


class Database:
    def __init__(self, paths: AppPaths | None = None, *, durable=False):
        self.paths = paths or AppPaths()
        self.paths.prepare()
        self.conn = sqlite3.connect(self.paths.database, timeout=5, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        try:
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.conn.execute("PRAGMA busy_timeout=5000")
            if self.conn.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower() != "wal":
                raise RuntimeError("No se pudo activar WAL. Guarde la aplicación en un disco local.")
            self.conn.execute("PRAGMA synchronous=NORMAL")
            if durable:
                self.conn.execute("PRAGMA synchronous=FULL")
            self.conn.execute("PRAGMA cache_size=-4096")
            self.conn.execute("PRAGMA wal_autocheckpoint=1000")
            version = self.conn.execute("PRAGMA user_version").fetchone()[0]
            if version > 1:
                raise RuntimeError("Esta base pertenece a una versión más reciente de SISTEMA JHORMA.")
            if version == 0:
                with open(resource_path("database/schema.sql"), encoding="utf-8") as schema:
                    try:
                        self.conn.executescript(schema.read())
                    except Exception:
                        self.conn.rollback()
                        raise
            result = self.conn.execute("PRAGMA quick_check").fetchone()[0]
            if result != "ok":
                raise RuntimeError("La base requiere revisión. Conserve los archivos y restaure un respaldo.")
        except Exception:
            self.conn.close()
            raise

    @contextmanager
    def transaction(self):
        if self.conn.in_transaction:
            raise RuntimeError("No se permiten transacciones anidadas.")
        try:
            self.conn.execute("BEGIN IMMEDIATE")
            yield self.conn
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise

    def backup(self, day: str, kind="apertura", shift_id: int | None = None) -> str:
        """Snapshot consistente del WAL. Publicación atómica después de verificarlo."""
        from datetime import date
        date.fromisoformat(day)
        if kind not in ("apertura", "cierre"):
            raise ValueError("Tipo de respaldo desconocido.")
        name = f"database-{day}-{kind}{'-' + str(shift_id) if shift_id else ''}.db"
        target = self.paths.path("backups/" + name)
        if os.path.exists(target):
            try:
                with closing(sqlite3.connect(target)) as existing:
                    if existing.execute("PRAGMA quick_check").fetchone()[0] == "ok":
                        return target
            except sqlite3.DatabaseError:
                pass  # Sustituir una copia dañada por un snapshot nuevo y verificado.
        temporary = target + "." + uuid.uuid4().hex + ".tmp"
        try:
            # Conexiones independientes: este método también puede ejecutarse en un hilo.
            with closing(sqlite3.connect(self.paths.database, timeout=5)) as source, closing(sqlite3.connect(temporary)) as destination:
                source.backup(destination, pages=128, sleep=0.01)
                if destination.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise RuntimeError("No se pudo verificar el respaldo.")
                destination.commit()
            fd = os.open(temporary, os.O_RDWR)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            os.replace(temporary, target)
        finally:
            if os.path.exists(temporary):
                os.remove(temporary)
        return target

    def close(self):
        try:
            self.conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
        finally:
            self.conn.close()
