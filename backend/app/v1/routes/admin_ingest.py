from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from ...ingest import ingest_standings_365scores, ingest_fixtures_365scores
from ...settings import settings

router = APIRouter(prefix="/admin/ingest")


def _require_admin(x_admin_key: str | None) -> None:
    if not settings.admin_key.strip():
        raise HTTPException(status_code=412, detail="ADMIN_KEY no configurada en backend/env.")
    if not x_admin_key or x_admin_key.strip() != settings.admin_key:
        raise HTTPException(status_code=401, detail="No autorizado.")


class StandingsPayload(BaseModel):
    source: str
    url: str
    as_of: str | None = None
    standings: list[dict[str, Any]]
    count: int | None = None


@router.post("/standings")
def ingest_standings(payload: StandingsPayload, x_admin_key: str | None = Header(default=None)):
    _require_admin(x_admin_key)
    if payload.source != "365scores":
        raise HTTPException(status_code=400, detail="source inválido (esperado: 365scores).")
    try:
        return ingest_standings_365scores(payload.model_dump())
    except Exception as e:
        # En dev, devolvemos el mensaje para diagnóstico rápido (sin incluir secretos).
        # El stacktrace queda en consola del backend.
        import traceback

        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail={"error": type(e).__name__, "message": str(e)},
        ) from e


class FixturesPayload(BaseModel):
    fixtures: list[dict[str, Any]]


@router.post("/fixtures")
def ingest_fixtures(payload: FixturesPayload, x_admin_key: str | None = Header(default=None)):
    _require_admin(x_admin_key)
    try:
        return ingest_fixtures_365scores(payload.model_dump())
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail={"error": type(e).__name__, "message": str(e)},
        ) from e

