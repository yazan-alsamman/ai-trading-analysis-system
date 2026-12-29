@echo off
REM GOLD APEX v5.06 Windows VPS Live Sidecar Launcher (Auto-Restart on Exit)
setlocal enabledelayedexpansion

cd /d "%~dp0\.."

if exist "apex_vps\.env" (
    for /f "usebackq tokens=1,* delims==" %%A in ("apex_vps\.env") do (
        set "line=%%A"
        if not "!line!"=="" if not "!line:~0,1!"=="#" set "%%A=%%B"
    )
)

set "PYTHON_BIN=.venv\Scripts\python.exe"
if not exist "%PYTHON_BIN%" set "PYTHON_BIN=python"

:loop
echo [%date% %time%] Starting GOLD APEX v5.06 VPS Sidecar...
"%PYTHON_BIN%" -m apex_vps.run_apex_vps
echo [%date% %time%] Sidecar exited with code %errorlevel%. Restarting in 5 seconds...
timeout /t 5 /nobreak >nul
goto loop
