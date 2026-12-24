@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto deps
py -3 -m venv .venv || python -m venv .venv || goto fail
:deps
".venv\Scripts\python.exe" -c "import flask" 2>nul || ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto fail
set KSHOP_OPEN=1
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto fail
exit /b
:fail
echo Install Python 3.11+ and check your internet connection.
pause
