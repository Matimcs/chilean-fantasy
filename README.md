# Chilean Fantasy (Flutter)

App de fantasy league para la **Primera División de Chile** (demo inicial con datos mock).

## Cómo ir checkeando la app (rápido)

### 1) Instala Flutter en tu PC
- Sigue la guía oficial de Flutter (Windows): `https://docs.flutter.dev/get-started/install/windows`
- Luego ejecuta:

```bash
flutter doctor
```

### 2) Crea un proyecto Flutter y copia este código
Este repo contiene el **código de `lib/` + dependencias**, pero **no** incluye las carpetas nativas (`android/`, `ios/`, etc.).

Opción recomendada:
1. Crea un proyecto nuevo:

```bash
flutter create chilean_fantasy
cd chilean_fantasy
```

2. Copia desde este repo hacia el proyecto recién creado:
- `lib/` (reemplazar)
- `pubspec.yaml` (o mergear dependencias)
- `analysis_options.yaml`

3. Descarga dependencias:

```bash
flutter pub get
```

### 3) Corre en Android (Windows)
- Abre un emulador en Android Studio **o** conecta tu teléfono con depuración USB.
- Verifica dispositivos:

```bash
flutter devices
```

- Ejecuta:

```bash
flutter run
```

Hot Reload:
- En la consola donde está `flutter run`, presiona `r` para recargar.

### iOS (solo macOS)
En macOS con Xcode instalado:

```bash
flutter run
```

## Qué trae esta demo
- Navegación por tabs: Inicio / Tabla / Fechas / Jugadores / Mi Equipo
- Datos mock (equipos, tabla, fixtures y jugadores)
- Selección simple de jugadores (presupuesto + hasta 11)

## Próximos pasos sugeridos
- Persistencia local (Hive/SQLite) para guardar el equipo
- Login (Firebase Auth o backend propio)
- API real (fixtures, planteles, stats) + sincronización
- Reglas fantasy (cupos por posición, límites por club, capitán, etc.)

