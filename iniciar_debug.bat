@echo off
cd /d "%~dp0"
echo Abrindo o GSTX Launcher (erros aparecem aqui)...
if exist venv\Scripts\python.exe (
  venv\Scripts\python.exe game_launcher.py
) else (
  python game_launcher.py
)
echo.
echo O app foi encerrado. Log: %~dp0logs\launcher.log
pause
