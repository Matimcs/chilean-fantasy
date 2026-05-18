@echo off
setlocal

pushd "%~dp0"

if not exist ".venv\\Scripts\\python.exe" (
  python -m venv .venv
)

call ".venv\\Scripts\\python.exe" -m pip install -r requirements.txt

if not exist "env" (
  copy /Y "env.example" "env" >nul
)

echo Backend en: http://127.0.0.1:8080
echo (Deja esta ventana abierta mientras lo uses. Para detener: Ctrl+C y luego S.)
call ".venv\\Scripts\\uvicorn.exe" app.main:app --reload --host 127.0.0.1 --port 8080

popd
endlocal

