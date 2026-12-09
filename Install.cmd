@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv .venv
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" beacon.py install
if errorlevel 1 goto failed
call Start.cmd
exit /b 0
:failed
echo Installation failed. Check Python and network access.
pause
exit /b 1
