@echo off
setlocal

REM Ejecuta la app en Windows Desktop.
REM Si tienes Flutter en otra ruta, cambia FLUTTER_HOME.
set "FLUTTER_HOME=C:\Users\Matias\develop\flutter"

REM Ir a la carpeta del proyecto (donde está este .bat)
pushd "%~dp0"

REM Asegurar dependencias
call "%FLUTTER_HOME%\bin\flutter.bat" pub get

REM Ejecutar (Hot Reload con 'r' en esta consola)
call "%FLUTTER_HOME%\bin\flutter.bat" run -d windows ^
  --dart-define=WINDOW_W=430 ^
  --dart-define=WINDOW_H=860 ^
  --dart-define=BACKEND_URL=https://chilean-fantasy.onrender.com ^
  --dart-define=SUPABASE_URL=https://saqlpxfcwxmnqdvvpwqp.supabase.co ^
  --dart-define=SUPABASE_ANON_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InNhcWxweGZjd3htbnFkdnZwd3FwIiwicm9sZSI6ImFub24iLCJpYXQiOjE3NzkxMzY1MDcsImV4cCI6MjA5NDcxMjUwN30.1khhkKTTUIHgyZMIQ9sHkLNnH3LDrf0ZWB5Q2f2ghPI

popd
endlocal

