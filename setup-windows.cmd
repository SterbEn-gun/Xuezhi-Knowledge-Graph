@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv
    if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m pip install -r requirements-local.txt
if errorlevel 1 goto fail
call start-local.cmd
exit /b 0
:fail
echo Install Python 3.12 with the Windows Python Launcher and check the network.
pause
exit /b 1
