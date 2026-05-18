@echo off
title Chilean Fantasy Admin
cd /d "C:\Users\Matias\Documents\Chilean Fantasy\scraper_bot"

echo Cerrando servidores anteriores en puerto 5050...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":5050 " ^| findstr "LISTENING"') do (
    taskkill /F /PID %%a >nul 2>&1
)
timeout /t 1 /nobreak > nul

echo Iniciando servidor...
start "Chilean Fantasy Admin Server" .\.venv\Scripts\python.exe admin_server.py

echo Esperando que el servidor levante...
timeout /t 3 /nobreak > nul

echo Abriendo Chrome...
start chrome "http://localhost:5050"
