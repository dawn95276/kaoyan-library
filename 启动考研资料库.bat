@echo off
cd /d "%~dp0"
title Kaoyan Library

echo.
echo   ============================================
echo       Kaoyan Library - Local Server
echo       URL: http://127.0.0.1:5000
echo       Close this window to stop the server
echo   ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo   [ERROR] Python was not found in PATH.
  echo   Please install Python 3.10+ and enable "Add python.exe to PATH".
  echo.
  pause
  exit /b 1
)

python app.py
if errorlevel 1 (
  echo.
  echo   [ERROR] Failed to start the server.
  echo   Try: python -m pip install -r requirements.txt
  echo   Then run this file again.
  echo.
  pause
)
