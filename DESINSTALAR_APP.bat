@echo off
title GSTX Launcher - Desinstalar
set "DEST=%LOCALAPPDATA%\Programs\GSTX Launcher"
echo Isto remove o aplicativo e os atalhos. Suas informacoes (favoritos, chaves, estatisticas, cache) NAO sao apagadas.
pause
taskkill /im GSTXLauncher.exe /f >nul 2>nul
if exist "%DEST%" rmdir /s /q "%DEST%"
powershell -NoProfile -Command "Remove-Item (Join-Path ([Environment]::GetFolderPath('Desktop')) 'GSTX Launcher.lnk') -ErrorAction SilentlyContinue; Remove-Item (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\GSTX Launcher.lnk') -ErrorAction SilentlyContinue"
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v GSTXLauncher /f >nul 2>nul
echo.
echo Pronto. Seus dados continuam em %USERPROFILE%\.gamelauncher
pause
