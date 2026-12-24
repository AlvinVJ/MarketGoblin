@echo off
rem Double-click to open market-goblin (Windows). The first time, it sets itself up.
setlocal
title market-goblin
cd /d "%~dp0"

".venv\Scripts\python.exe" -c "import duckdb" >nul 2>&1
if not errorlevel 1 goto open

set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if defined PY goto setup
python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto setup

echo Python 3.11 or newer is needed. The download page will open now.
echo Install it, then double-click this file again.
start "" https://www.python.org/downloads/
pause
exit /b 1

:setup
echo Setting up. This happens once and takes about a minute.
%PY% -m venv --clear .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
if errorlevel 1 goto failed

:open
start "" ".venv\Scripts\pythonw.exe" -m market_goblin gui
exit /b 0

:failed
echo.
echo Setup did not finish. Check the internet connection, then double-click this file again.
pause
exit /b 1
