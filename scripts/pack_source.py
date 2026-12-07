"""Empaqueta únicamente este POS, sin bases, fotos de clientes ni otros proyectos."""
from pathlib import Path
import zipfile


def main():
    root = Path(__file__).resolve().parent.parent
    output = root / "entrega"
    output.mkdir(exist_ok=True)
    target = output / "SISTEMA_JHORMA_codigo_fuente.zip"
    folders = ("database", "models", "controllers", "views", "utils", "scripts", "tests", "Iconos")
    files = [root / f for f in ("main.py", "requirements.txt", "requirements-build.txt", "Jhorma.spec", "README.md", ".gitignore")]
    files += list(root.glob("*.bat"))
    for folder in folders:
        files += [p for p in (root / folder).rglob("*") if p.is_file() and p.suffix in (".py", ".sql", ".png") and "__pycache__" not in p.parts]
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(set(files)):
            archive.write(path, "SISTEMA_JHORMA/" + path.relative_to(root).as_posix())
        archive.writestr("SISTEMA_JHORMA/backups/.gitkeep", "")
        archive.writestr("SISTEMA_JHORMA/images/products/.gitkeep", "")
    print(f"Entregable: {target.name} ({target.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
