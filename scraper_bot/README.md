# Scraper Bot (MVP) — 365Scores (solo testing)

**Aviso**: este bot es para pruebas internas. Scraping puede violar ToS del sitio. No incluye bypass de captchas/anti-bot.

## Setup (Windows)
Desde la raíz del repo:

```bash
cd scraper_bot
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium
```

## Ejecutar standings (tabla de posiciones)

```bash
python main.py standings --url "https://www.365scores.com/es-mx/football/league/first-division-135/standings" --out "..\\scraper_bot\\output\\standings.json"
```

O en Windows (recomendado): doble click `scraper_bot/run_scraper_standings.bat`.

### Enviar al backend (guardar en Supabase via backend)
Con el backend corriendo y `ADMIN_KEY` configurada en `backend/env`:

```bash
python main.py standings --push-backend true --backend-url http://127.0.0.1:8080 --admin-key TU_ADMIN_KEY
```

## Simular “día de ejecución”
El scraper no depende del día; para simular scheduling usa:

```bash
python main.py standings --simulate-date 2025-03-01
```

Esto solo cambia el nombre del archivo/salida (útil para pruebas históricas).

