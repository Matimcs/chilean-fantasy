from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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

    # Dev-friendly CORS (ajustar en producción)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost",
            "http://localhost:3000",
            "http://127.0.0.1",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health():
        return {"ok": True, "env": settings.app_env}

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

        # MVP: crear tablas automáticamente.
        Base.metadata.create_all(bind=engine)

    app.include_router(v1_router, prefix="/v1")
    return app


app = create_app()

