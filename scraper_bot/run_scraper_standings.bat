@echo off
setlocal

pushd "%~dp0"

if not exist ".venv\\Scripts\\python.exe" (
  python -m venv .venv
)

call ".venv\\Scripts\\python.exe" -m pip install -r requirements.txt
call ".venv\\Scripts\\python.exe" -m playwright install chromium

REM Ejecuta standings y guarda output
REM Si quieres subir al backend, setea estas variables antes de ejecutar:
REM   set BACKEND_URL=http://127.0.0.1:8080
REM   set ADMIN_KEY=TU_ADMIN_KEY

if "%BACKEND_URL%"=="" (
  call ".venv\\Scripts\\python.exe" main.py standings --out output\\standings.json
) else (
  if "%ADMIN_KEY%"=="" (
    echo Falta ADMIN_KEY para subir al backend.
    exit /b 1
  )
  call ".venv\\Scripts\\python.exe" main.py standings --out output\\standings.json --push-backend true --backend-url "%BACKEND_URL%" --admin-key "%ADMIN_KEY%"
)

popd
endlocal

