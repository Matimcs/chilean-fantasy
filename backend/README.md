# Backend (FastAPI) — Chilean Fantasy

Este backend sirve para:
- Consumir datos “oficiales” desde un proveedor (p. ej. API-Sports) **sin exponer API keys en la app**.
- Cachear/normalizar datos (equipos, jugadores, fixtures, standings).
- Manejar lógica de fantasy (puntajes, ligas privadas, plantillas, etc.).
- Verificar **compras in-app** (Android/iOS) para monetización.

## Requisitos
- Python 3.12+ (tú tienes 3.13)

## Setup (Windows / PowerShell)
Desde la raíz del repo:

```bash
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Variables de entorno
Por una restricción del repo, usamos un archivo llamado `env` (sin punto).

1) Copia `env.example` a `env` y edítalo:
- `backend/env.example` → `backend/env`

2) Opcional: agrega tu key de API-Sports en `APISPORTS_KEY`.

### Nota Postgres (Supabase)
Si usas Supabase/Postgres, usa este formato en `DATABASE_URL` para Python 3.13:
- `postgresql+psycopg://...`

Ejemplo:
- `DATABASE_URL=postgresql+psycopg://postgres:<PASSWORD>@db.<tu-proyecto>.supabase.co:5432/postgres`

## Ejecutar

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8080
```

O en Windows: doble click a `backend/run_backend.bat`.
Si quieres que se abra en una ventana aparte (y no “bloquee” tu PowerShell): `backend/run_backend_window.bat`.

Probar:
- `GET http://127.0.0.1:8080/health`
- `GET http://127.0.0.1:8080/v1/data/teams`
- `GET http://127.0.0.1:8080/v1/config` (opcional header `X-User-Id`)

## Próximo paso (para que sea usable)
Los endpoints de `/v1/data/*` ya están conectados a API-Sports **si** configuras `APISPORTS_KEY` en `backend/env`.
Si no hay key, responden `412 Precondition Failed`.

Lo siguiente es implementar:
- Auth real (reemplazar `X-User-Id` por JWT/Firebase Auth, etc.)
- Verificación real de compras:
  - Android: Google Play Developer API (server-side)
  - iOS: App Store Server API (server-side)

## Endpoints (MVP)
### Datos (requiere `APISPORTS_KEY`)
- `GET /v1/data/teams`
- `GET /v1/data/players?page=1`
- `GET /v1/data/standings`
- `GET /v1/data/fixtures?next=20`

## Sync job (histórico por jornada)
La idea es **no** pegarle a la API externa por cada usuario. En vez de eso:
1) Corres un sync (manual o programado)
2) Guardas en tu DB (Supabase)
3) La app consulta tu backend y tu backend responde desde DB

### Configurar
En `backend/env`:
- `DATABASE_URL=...` (tu Postgres de Supabase)
- `APISPORTS_KEY=...`
- `ADMIN_KEY=...` (un string largo)

### Ejecutar sync manual (recomendado para empezar)
1) Levanta el backend: `backend/run_backend_window.bat`
2) Corre:

```bat
cd backend
sync_now.bat TU_ADMIN_KEY 1
```

- El `1` es la **jornada** para guardar un snapshot de precios (histórico).
- Puedes repetirlo en cada jornada: 2, 3, 4, ...

### Programarlo (Windows Task Scheduler)
Cuando ya te funcione manual:
- Crea una tarea que ejecute diariamente (o antes/después de partidos):
  - Programa: `C:\Users\Matias\Documents\Chilean Fantasy\backend\sync_now.bat`
  - Argumentos: `TU_ADMIN_KEY 1`

### Ligas (MVP; auth temporal con header `X-User-Id`)
- `POST /v1/leagues` body: `{ "name": "Mi liga" }`
- `GET /v1/leagues`

### Monetización (MVP)
- `GET /v1/config` → devuelve flags como `adsEnabled`, `iapEnabled`
- `POST /v1/purchases/verify`
  - Header `X-User-Id`
  - Para pruebas: `purchase_token=TEST_OK` otorga `premium` (sin ads).

