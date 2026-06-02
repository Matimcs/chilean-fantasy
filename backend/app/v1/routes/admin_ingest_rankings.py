from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from ...ingest_rankings import ingest_player_rankings
from ...settings import settings

router = APIRouter(prefix="/admin/ingest")


def _require_admin(x_admin_key: str | None) -> None:
    if not settings.admin_key.strip():
        raise HTTPException(status_code=412, detail="ADMIN_KEY no configurada en backend/env.")
    if not x_admin_key or x_admin_key.strip() != settings.admin_key:
        raise HTTPException(status_code=401, detail="No autorizado.")


class PlayerRankingRow(BaseModel):
    player_name: str
    player_id: int | None = None              # ID numérico de 365scores
    pos: str | None = None
    points_total: int = 0
    market_price_usd: int = 200_000
    prev_market_price_usd: int | None = None  # si viene desde el admin, tiene prioridad sobre BD
    matches_count: int = 0


class PlayerRankingsPayload(BaseModel):
    players: list[PlayerRankingRow]
    round_number: int | None = None  # jornada a la que corresponden estos datos


@router.post("/rankings")
def ingest_rankings(
    payload: PlayerRankingsPayload,
    x_admin_key: str | None = Header(default=None),
):
    _require_admin(x_admin_key)
    try:
        return ingest_player_rankings(payload.model_dump())
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail={"error": type(e).__name__, "message": str(e)},
        ) from e
