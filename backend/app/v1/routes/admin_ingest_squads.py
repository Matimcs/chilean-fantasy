from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from ...settings import settings
from ...ingest_squads import ingest_squads_365scores

router = APIRouter(prefix="/admin/ingest")


def _require_admin(x_admin_key: str | None) -> None:
    if not settings.admin_key.strip():
        raise HTTPException(status_code=412, detail="ADMIN_KEY no configurada en backend/env.")
    if not x_admin_key or x_admin_key.strip() != settings.admin_key:
        raise HTTPException(status_code=401, detail="No autorizado.")


class SquadsPayload(BaseModel):
    source: str
    kind: str
    standings_url: str
    as_of: str | None = None
    teams: list[dict[str, Any]]
    players: list[dict[str, Any]]
    teams_count: int | None = None
    players_count: int | None = None


@router.post("/squads")
def ingest_squads(payload: SquadsPayload, x_admin_key: str | None = Header(default=None)):
    _require_admin(x_admin_key)
    if payload.source != "365scores" or payload.kind != "squads":
        raise HTTPException(status_code=400, detail="payload inválido para squads.")
    try:
        return ingest_squads_365scores(payload.model_dump())
    except Exception as e:
        import traceback

        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail={"error": type(e).__name__, "message": str(e)},
        ) from e

