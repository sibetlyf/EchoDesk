@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\pythonw.exe" goto missing
if not exist "workspace.js" goto missing
if not exist "CallProbe.exe" goto missing
if not exist "build\native\EchoDeskWindow.exe" goto missing
if "%~1"=="--test-tray" (
    ".venv\Scripts\python.exe" -X utf8 desktop.py --test-tray
    exit /b
)
start "" ".venv\Scripts\pythonw.exe" -X utf8 desktop.py
exit /b 0
:missing
echo Missing development files. See README.md for setup instructions.
pause
exit /b 1
