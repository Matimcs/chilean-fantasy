from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy.dialects.postgresql import insert

from .db import db_session
from .models import Scores365PlayerRanking


def ingest_player_rankings(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Upsert puntos y precio calculado por el scraper de minutos.
    Clave de upsert: player_name (unique constraint).
    Duplicados en el payload se dedupen conservando el mayor points_total.
    """
    players = payload.get("players") or []

    # Deduplicar por nombre conservando el de mayor puntaje
    seen: dict[str, dict] = {}
    for p in players:
        name = (p.get("player_name") or "").strip()
        if not name:
            continue
        if name not in seen or int(p.get("points_total") or 0) > int(seen[name].get("points_total") or 0):
            seen[name] = p

    rows = [
        {
            "player_name": name,
            "pos": (p.get("pos") or "").strip() or None,
            "points_total": int(p.get("points_total") or 0),
            "market_price_usd": int(p.get("market_price_usd") or 200_000),
            "matches_count": int(p.get("matches_count") or 0),
            "updated_at": dt.datetime.now(dt.UTC),
        }
        for name, p in seen.items()
    ]

    if not rows:
        return {"ok": True, "upserted": 0}

    with db_session() as db:
        stmt = insert(Scores365PlayerRanking).values(rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=["player_name"],
            set_={
                "pos": stmt.excluded.pos,
                "points_total": stmt.excluded.points_total,
                "market_price_usd": stmt.excluded.market_price_usd,
                "matches_count": stmt.excluded.matches_count,
                "updated_at": stmt.excluded.updated_at,
            },
        )
        db.execute(stmt)
        db.commit()

    return {"ok": True, "upserted": len(rows)}
