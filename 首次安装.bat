@echo off
setlocal
cd /d "%~dp0"
title Kaoyan Library - First Setup

echo.
echo   ============================================
echo       Kaoyan Library - First Time Setup
echo   ============================================
echo.

rem ---------------------------------------------------------------- 1) python
where python >nul 2>nul
if errorlevel 1 goto no_python

python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 goto old_python

rem ---------------------------------------------------- 2) dependencies
echo   [1/2] Installing dependencies, this may take a few minutes...
echo.
python -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 goto pip_failed

rem ---------------------------------------------------- 3) start the app
echo.
echo   [2/2] Starting Kaoyan Library...
if exist "%~dp0app.py" goto start_app
echo   [ERROR] app.py was not found next to this script.
echo   Please extract the whole zip and run this file again.
echo.
pause
exit /b 1

:start_app
where pythonw >nul 2>nul
if errorlevel 1 goto start_console
start "" pythonw "%~dp0app.py"
goto started

:start_console
echo   [WARN] pythonw.exe not found, a console window will stay open.
start "" /min python "%~dp0app.py"

:started
echo.
echo   Done. The browser should open http://127.0.0.1:5000 in a few seconds.
echo   Data is stored in the data folder next to this script.
echo   Next time, double click the start batch file in this folder.
echo.
timeout /t 5 >nul
exit /b 0

:no_python
echo   [ERROR] Python was not found in PATH.
echo   Install Python 3.10 or newer from https://www.python.org/downloads/
echo   and tick "Add python.exe to PATH" during the installation,
echo   then run this file again.
echo.
pause
exit /b 1

:old_python
echo   [ERROR] Python 3.10 or newer is required.
python --version
echo   Upgrade Python from https://www.python.org/downloads/ and run this file again.
echo.
pause
exit /b 1

:pip_failed
echo.
echo   [ERROR] Failed to install dependencies.
echo   Check the network connection and run this command again:
echo       python -m pip install -r requirements.txt
echo   If downloads keep failing, retry later or use a pip mirror of your choice.
echo.
pause
exit /b 1
