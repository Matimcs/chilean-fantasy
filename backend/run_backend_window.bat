@echo off
setlocal

REM Abre el backend en una ventana nueva (recomendado si lo ejecutas desde PowerShell).
pushd "%~dp0"

start "Chilean Fantasy Backend" cmd /k call "%~dp0run_backend.bat"

popd
endlocal

