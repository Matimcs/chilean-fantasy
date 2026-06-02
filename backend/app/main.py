from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from sqlalchemy import text

from .db import engine
from .models import Base
from .settings import settings
from .v1.router import router as v1_router


def create_app() -> FastAPI:
    app = FastAPI(
        title="Chilean Fantasy Backend",
        version="0.1.0",
    )

    # CORS: en dev acepta cualquier origen (Flutter local, emulador, etc.)
    # En producción (app_env != "dev") solo acepta el dominio del frontend.
    if settings.app_env == "dev":
        cors_origins = ["*"]
    else:
        cors_origins = [
            o.strip()
            for o in getattr(settings, "cors_origins", "").split(",")
            if o.strip()
        ] or ["*"]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=cors_origins != ["*"],  # credentials no se puede con wildcard
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.api_route("/health", methods=["GET", "HEAD"])
    def health():
        return {"ok": True, "env": settings.app_env}

    @app.get("/privacy", response_class=HTMLResponse, include_in_schema=False)
    def privacy():
        from pathlib import Path
        html = (Path(__file__).parent.parent / "docs" / "privacy.html").read_text(encoding="utf-8")
        return HTMLResponse(content=html)

    @app.get("/terms", response_class=HTMLResponse, include_in_schema=False)
    def terms():
        from pathlib import Path
        html = (Path(__file__).parent.parent / "docs" / "terms.html").read_text(encoding="utf-8")
        return HTMLResponse(content=html)

    @app.on_event("startup")
    def _startup():
        # Asegurar enum data_provider (para Postgres/Supabase)
        # - Si existe, agregar '365scores'
        # - Si no existe, crearlo con ambos valores
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_type WHERE typname = 'data_provider') THEN
    BEGIN
      ALTER TYPE data_provider ADD VALUE IF NOT EXISTS '365scores';
    EXCEPTION WHEN duplicate_object THEN
      NULL;
    END;
  ELSE
    CREATE TYPE data_provider AS ENUM ('apisports', '365scores');
  END IF;
END $$;
"""
                    )
                )
        except Exception:
            # SQLite u otras DB: ignorar
            pass

        # Asegurar columna teams.logo_url (create_all no altera tablas existentes)
        try:
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE teams ADD COLUMN IF NOT EXISTS logo_url VARCHAR(800);")
                )
        except Exception:
            pass

        # Asegurar columna scores365_players.player_url (create_all no altera tablas existentes)
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "ALTER TABLE scores365_players ADD COLUMN IF NOT EXISTS player_url VARCHAR(520);"
                    )
                )
        except Exception:
            pass

        # Asegurar columna scores365_players.player_id (ID numérico de 365scores)
        try:
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE scores365_players ADD COLUMN IF NOT EXISTS player_id INTEGER;")
                )
        except Exception:
            pass

        # Asegurar columna scores365_player_rankings.player_id
        try:
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE scores365_player_rankings ADD COLUMN IF NOT EXISTS player_id INTEGER;")
                )
        except Exception:
            pass

        # Asegurar columna scores365_player_rankings.prev_market_price_usd
        try:
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE scores365_player_rankings ADD COLUMN IF NOT EXISTS prev_market_price_usd INTEGER;")
                )
        except Exception:
            pass

        # Asegurar columna scores365_player_rankings.round_number
        try:
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE scores365_player_rankings ADD COLUMN IF NOT EXISTS round_number INTEGER;")
                )
        except Exception:
            pass

        # MVP: crear tablas automáticamente.
        Base.metadata.create_all(bind=engine)

    app.include_router(v1_router, prefix="/v1")
    return app


app = create_app()

