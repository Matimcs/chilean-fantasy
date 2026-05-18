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
  --dart-define=BACKEND_URL=http://127.0.0.1:8080

popd
endlocal

