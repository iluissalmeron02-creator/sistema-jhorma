@echo off
setlocal
cd /d "%~dp0"
title SISTEMA JHORMA - Guardado reforzado
if not exist ".venv\Scripts\python.exe" (
  echo Ejecute instalar_windows.bat una vez antes de iniciar.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" main.py --durable
if errorlevel 1 pause
