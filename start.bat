@echo off
setlocal
cd /d "%~dp0"

set "PY_CMD=python"
if exist "C:\msys64\ucrt64\bin\python.exe" (
    set "PY_CMD=C:\msys64\ucrt64\bin\python.exe"
)

echo Starting Ration Shop Time Slot Server on http://localhost:3000 ...
start "" "http://localhost:3000"
"%PY_CMD%" server.py
pause
