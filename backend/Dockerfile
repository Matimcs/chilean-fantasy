FROM python:3.12-slim

WORKDIR /app

# Instalar dependencias del sistema (psycopg necesita libpq)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copiar e instalar dependencias Python primero (capa cacheada)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiar el código fuente
COPY app/ ./app/
COPY docs/ ./docs/

# Railway inyecta PORT como variable de entorno
ENV APP_HOST=0.0.0.0
ENV APP_PORT=8080

EXPOSE 8080

# Usar gunicorn con worker uvicorn para producción
CMD ["sh", "-c", "gunicorn app.main:app -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:${PORT:-8080} --workers 2 --timeout 120"]
