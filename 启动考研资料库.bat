@echo off
cd /d "%~dp0"
rem Start the server in background with pythonw: no console window is left open.
rem The batch file exits immediately; logs go to logs\server.log
rem The server exits automatically after the last browser tab is closed.
rem For debugging with a console: python app.py --console

where pythonw >nul 2>nul
if not errorlevel 1 (
  start "" pythonw "%~dp0app.py"
  exit /b 0
)

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo   [ERROR] Python was not found in PATH.
  echo   Please install Python 3.10+ and enable "Add python.exe to PATH".
  echo.
  pause
  exit /b 1
)

echo   [WARN] pythonw.exe not found, falling back to python ^(a minimized window may appear^).
start "" /min python "%~dp0app.py"
exit /b 0
