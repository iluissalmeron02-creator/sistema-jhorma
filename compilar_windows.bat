@echo off
setlocal
cd /d "%~dp0"
title Compilar SISTEMA JHORMA
if not exist ".venv\Scripts\python.exe" (
  echo Ejecute instalar_windows.bat antes de compilar.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements-build.txt
if errorlevel 1 goto :error
".venv\Scripts\python.exe" -m unittest discover -s tests -q
if errorlevel 1 goto :error
".venv\Scripts\python.exe" -m PyInstaller --clean --noconfirm Jhorma.spec
if errorlevel 1 goto :error
echo.
echo Listo: dist\SISTEMA JHORMA\SISTEMA JHORMA.exe
echo Distribuya la carpeta SISTEMA JHORMA completa, incluyendo _internal.
pause
exit /b 0
:error
echo No se completo la compilacion. Revise los mensajes anteriores.
pause
exit /b 1
