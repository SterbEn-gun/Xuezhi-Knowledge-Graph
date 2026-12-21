@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
echo Xuezhi - http://127.0.0.1:5174/
echo Keep this window open. Press Ctrl+C to stop.
".venv\Scripts\python.exe" "scripts\local.py" --open
if errorlevel 1 pause
