@echo off
REM Keeps one TRIAD Python service running: restarts it 30 s after any exit (crash, MT5 restart, network loss).
REM usage: run_service.bat run_live.py   |  run_service.bat run_intra5.py  |  run_service.bat run_intraf.py
cd /d "%~dp0.."
title TRIAD %1
:loop
echo [%date% %time%] starting %1 >> data\live\service_restarts.log
.venv\Scripts\python.exe scripts\%1
echo [%date% %time%] %1 exited with code %errorlevel%, restarting in 30 s >> data\live\service_restarts.log
timeout /t 30 /nobreak > nul
goto loop
