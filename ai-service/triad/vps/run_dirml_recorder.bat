@echo off
REM DIRML forward test, stage A: the ai-service lab RECORDER (never sends an order). Restarts 30 s after any exit.
REM Needs TSR_OLD_PROJECT = the ai-service folder (with lab\ideas, lab\live, lab\models and its .venv). See docs/DIRML_FORWARD.md.
if "%TSR_OLD_PROJECT%"=="" set TSR_OLD_PROJECT=C:\TRIAD\ai-service
set TRIAD_DIR=%~dp0..
title DIRML recorder
:loop
echo [%date% %time%] starting dirml recorder >> "%TRIAD_DIR%\data\live\service_restarts.log"
pushd "%TSR_OLD_PROJECT%"
.venv\Scripts\python.exe -m lab.live.dirml_live record
popd
echo [%date% %time%] dirml recorder exited with code %errorlevel%, restarting in 30 s >> "%TRIAD_DIR%\data\live\service_restarts.log"
timeout /t 30 /nobreak > nul
goto loop
