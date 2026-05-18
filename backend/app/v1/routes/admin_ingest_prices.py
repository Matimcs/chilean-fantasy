from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from ...ingest_prices import ingest_transfermarkt_prices
from ...settings import settings

router = APIRouter(prefix="/admin/ingest")


def _require_admin(x_admin_key: str | None) -> None:
    if not settings.admin_key.strip():
        raise HTTPException(status_code=412, detail="ADMIN_KEY no configurada en backend/env.")
    if not x_admin_key or x_admin_key.strip() != settings.admin_key:
        raise HTTPException(status_code=401, detail="No autorizado.")


class TransfermarktPriceRow(BaseModel):
    team_provider_id: str
    name: str
    shirt_number: str | None = None
    market_value_text: str | None = None
    market_value_eur: int | None = None
    tm_club: str | None = None
    tm_player_url: str | None = None


class TransfermarktPricesPayload(BaseModel):
    source: str = "transfermarkt"
    round: int = 1
    snapshot_id: int
    prices: list[TransfermarktPriceRow]


@router.post("/prices/transfermarkt")
def ingest_prices_transfermarkt(
    payload: TransfermarktPricesPayload, x_admin_key: str | None = Header(default=None)
):
    _require_admin(x_admin_key)
    try:
        return ingest_transfermarkt_prices(payload.model_dump())
    except Exception as e:
        import traceback

        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail={"error": type(e).__name__, "message": str(e)},
        ) from e

