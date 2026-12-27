@echo off
REM Starts MT5, the three TRIAD signal services and the backend push (each in its own window, auto-restart).
REM Put a shortcut to this file in Task Scheduler "At log on" (see docs/VPS_SETUP.md).
cd /d "%~dp0.."
start "" "C:\Program Files\FxPro Markets MT5\terminal64.exe"
REM give MT5 time to log in and load history before the services connect
timeout /t 90 /nobreak > nul
start "TRIAD LEVELS (v1.2)" cmd /c vps\run_service.bat run_live.py
timeout /t 20 /nobreak > nul
start "TRIAD TREND (INTRA-5)" cmd /c vps\run_service.bat run_intra5.py
timeout /t 20 /nobreak > nul
start "TRIAD SWARM (INTRA-F)" cmd /c vps\run_service.bat run_intraf.py
timeout /t 10 /nobreak > nul
REM reports signals, trades and health to the backend (docs/BACKEND_PUSH.md); never touches orders.
REM Without TSR_BACKEND_URL / TSR_BACKEND_KEY in .env it only collects events in data\live\outbox.
start "TRIAD PUSH (backend)" cmd /c vps\run_service.bat triad_push.py
timeout /t 10 /nobreak > nul
REM answers the backend's chart analyses (docs/TRIAD_EXPLAIN.md); read-only, one request at a time.
REM Without TSR_EXPLAIN_KEY / TSR_EXPLAIN_ALLOW in .env it refuses to start (and run_service retries every 30 s).
start "TRIAD EXPLAIN (/explain)" cmd /c vps\run_service.bat triad_explain_server.py
REM DIRML forward test stage A (recorder only, never trades) - see docs/DIRML_FORWARD.md. Remove this block to stop it.
set "DIRML_AI=%TSR_OLD_PROJECT%"
if "%DIRML_AI%"=="" set "DIRML_AI=C:\TRIAD\ai-service"
if exist "%DIRML_AI%\lab\live\dirml_live.py" (
  timeout /t 20 /nobreak > nul
  start "DIRML recorder" cmd /c vps\run_dirml_recorder.bat
)
