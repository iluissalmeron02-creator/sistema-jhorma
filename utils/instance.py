"""Bloqueo de proceso liberado por el sistema incluso después de un apagón."""
import os


class InstanceLock:
    def __init__(self, paths):
        self.file = open(paths.path("database/.app.lock"), "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                self.file.seek(0, 2)
                if self.file.tell() == 0:
                    self.file.write(b"0")
                    self.file.flush()
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.file.close()
            raise RuntimeError("SISTEMA JHORMA ya está abierto en esta carpeta. Revise la otra ventana.") from exc

    def close(self):
        if not self.file.closed:
            self.file.close()
