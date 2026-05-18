@echo off
setlocal

REM Uso:
REM   sync_now.bat TU_ADMIN_KEY 1
REM Donde el segundo parámetro es la jornada (round) para guardar precios.

set "ADMIN_KEY=%~1"
set "ROUND=%~2"

if "%ADMIN_KEY%"=="" (
  echo Falta ADMIN_KEY. Uso: sync_now.bat TU_ADMIN_KEY 1
  exit /b 1
)

if "%ROUND%"=="" (
  echo Falta ROUND (jornada). Uso: sync_now.bat TU_ADMIN_KEY 1
  exit /b 1
)

echo Llamando sync (jornada %ROUND%)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0sync_now.ps1" -AdminKey "%ADMIN_KEY%" -Round %ROUND% -BaseUrl "http://127.0.0.1:8080"

endlocal

