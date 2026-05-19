from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import select

from .db import db_session
from .models import Scores365PlayerRanking


def ingest_player_rankings(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Guarda/actualiza puntos y precio calculado por el scraper de minutos.
    Clave de upsert: player_name.
    """
    players = payload.get("players") or []

    upserted = 0
    with db_session() as db:
        for p in players:
            name = (p.get("player_name") or "").strip()
            if not name:
                continue
            pos = (p.get("pos") or "").strip() or None
            pts = int(p.get("points_total") or 0)
            price = int(p.get("market_price_usd") or 200_000)
            matches = int(p.get("matches_count") or 0)

            existing = db.execute(
                select(Scores365PlayerRanking).where(
                    Scores365PlayerRanking.player_name == name
                )
            ).scalar_one_or_none()

            if existing:
                existing.pos = pos
                existing.points_total = pts
                existing.market_price_usd = price
                existing.matches_count = matches
                existing.updated_at = dt.datetime.now(dt.UTC)
            else:
                db.add(Scores365PlayerRanking(
                    player_name=name,
                    pos=pos,
                    points_total=pts,
                    market_price_usd=price,
                    matches_count=matches,
                ))
            upserted += 1

        db.commit()

    return {"ok": True, "upserted": upserted}
