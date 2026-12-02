@echo off
title GSTX Launcher - Criar aplicativo
cd /d "%~dp0"
set "PY="
python --version >nul 2>nul && set "PY=python"
if not defined PY (py -3 --version >nul 2>nul && set "PY=py -3")
if not defined PY (
  echo Python nao foi encontrado neste computador.
  echo Instale em https://www.python.org/downloads/ e marque "Add python.exe to PATH".
  pause
  exit /b 1
)
if exist "venv\Scripts\python.exe" set "PY=venv\Scripts\python.exe"
%PY% build_app.py
echo.
pause
