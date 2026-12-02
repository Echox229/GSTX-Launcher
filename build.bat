@echo off
cd /d "%~dp0"
if exist venv\Scripts\activate.bat call venv\Scripts\activate.bat
pip install -r requirements.txt
if not exist icon.ico python make_icon.py
set ICON=
if exist icon.ico set ICON=--icon icon.ico
set DATA=
if exist logo.png set DATA=%DATA% --add-data "logo.png;."
if exist icon.ico set DATA=%DATA% --add-data "icon.ico;."
python -m PyInstaller --noconfirm --onedir --windowed --name GSTXLauncher --hidden-import yt_dlp %ICON% %DATA% game_launcher.py
echo.
echo Pronto: dist\GSTXLauncher\GSTXLauncher.exe
pause
