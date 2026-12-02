@echo off
cd /d "%~dp0"
if exist venv\Scripts\pythonw.exe (
  start "" venv\Scripts\pythonw.exe game_launcher.py
) else (
  start "" pythonw game_launcher.py
)
