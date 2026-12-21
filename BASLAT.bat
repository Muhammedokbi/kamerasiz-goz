@echo off
chcp 65001 >nul
title Kamerasiz Goz
cd /d "%~dp0python"

set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=python"

rem Sunucu zaten calisiyorsa yalnizca tarayiciyi ac
powershell -NoProfile -Command "try { $c = New-Object Net.Sockets.TcpClient('127.0.0.1', 8765); $c.Close(); exit 0 } catch { exit 1 }" >nul 2>&1
if %errorlevel%==0 (
  start "" "http://127.0.0.1:8765/"
  exit /b 0
)

echo Kamerasiz Goz baslatiliyor... Tarayici birazdan acilir.
echo Kapatmak icin bu pencerede Ctrl+C'ye bas.
echo.
"%PY%" csi_web.py %*
echo.
echo Program kapandi. Yukaridaki mesaji oku.
pause
