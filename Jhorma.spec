# Compilar en Windows: .venv\Scripts\python.exe -m PyInstaller --clean --noconfirm Jhorma.spec
from PyInstaller.utils.hooks import collect_data_files

datas = collect_data_files("customtkinter") + [
    ("Iconos", "Iconos"),
    ("database/schema.sql", "database"),
]
a = Analysis(["main.py"], pathex=[SPECPATH], binaries=[], datas=datas,
             hiddenimports=[], hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=["matplotlib", "numpy", "pandas"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="SISTEMA JHORMA",
          debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
          console=False, disable_windowed_traceback=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="SISTEMA JHORMA")
