@echo off
setlocal
cd /d "%~dp0"
title Instalar SISTEMA JHORMA
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if errorlevel 1 (
  echo Instale Python 3.11 o superior de 64 bits desde python.org.
  echo Active las opciones de pip, Tcl/Tk y el lanzador de Python durante la instalacion.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv
  if errorlevel 1 goto :error
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :error
".venv\Scripts\python.exe" main.py --check
if errorlevel 1 goto :error
echo.
echo SISTEMA JHORMA esta listo. Abra iniciar_windows.bat para comenzar.
pause
exit /b 0
:error
echo.
echo No se completo la instalacion. Revise el mensaje anterior y su conexion.
pause
exit /b 1
