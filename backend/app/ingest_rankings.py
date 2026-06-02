from __future__ import annotations

import datetime as dt
import unicodedata
from typing import Any

from sqlalchemy import delete, select

from .db import db_session
from .models import Scores365PlayerRanking, Scores365RoundSnapshot


def _norm(s: str) -> str:
    """Normaliza: minúsculas, sin tildes, sin espacios dobles."""
    nfkd = unicodedata.normalize("NFKD", s)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower().strip()


def ingest_player_rankings(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Reemplaza TODOS los rankings con los del payload (DELETE + INSERT).
    Esto evita que queden filas stale de ingestas anteriores con nombres
    distintos (ej. 'Matias Zaldivia' vs 'Matías Zaldivia').
    Duplicados en el payload se dedupen por nombre normalizado, conservando
    el de mayor points_total.
    Guarda prev_market_price_usd con el precio de la jornada anterior para
    que la app pueda mostrar varianzas reales.
    Si round_number está presente, también guarda un snapshot permanente en
    scores365_round_snapshots (no se borra nunca, es histórico).
    """
    players = payload.get("players") or []
    round_number: int | None = payload.get("round_number") or None

    # Deduplicar por nombre normalizado conservando el de mayor puntaje
    seen: dict[str, dict] = {}
    for p in players:
        name = (p.get("player_name") or "").strip()
        if not name:
            continue
        key = _norm(name)
        if key not in seen or int(p.get("points_total") or 0) > int(seen[key].get("points_total") or 0):
            seen[key] = p

    now = dt.datetime.now(dt.UTC)

    with db_session() as db:
        # Leer precios actuales para guardarlos como "prev" antes de reemplazar
        existing = db.execute(select(Scores365PlayerRanking)).scalars().all()
        prev_prices: dict[str, int] = {_norm(r.player_name): r.market_price_usd for r in existing}

        # Borrar todos los rankings anteriores para evitar stale data
        db.execute(delete(Scores365PlayerRanking))

        rows = [
            {
                "player_name": p.get("player_name", "").strip(),
                "player_id": int(p["player_id"]) if p.get("player_id") is not None else None,
                "pos": (p.get("pos") or "").strip() or None,
                "points_total": int(p.get("points_total") or 0),
                "market_price_usd": int(p.get("market_price_usd") or 200_000),
                # Si el payload ya trae prev_market_price_usd (calculado desde snapshot local),
                # úsalo; si no, caer en el valor que tenía la BD antes del DELETE.
                "prev_market_price_usd": (
                    int(p["prev_market_price_usd"])
                    if p.get("prev_market_price_usd") is not None
                    else prev_prices.get(_norm(p.get("player_name", "")), None)
                ),
                "matches_count": int(p.get("matches_count") or 0),
                "round_number": round_number,
                "updated_at": now,
            }
            for p in seen.values()
        ]

        if not rows:
            db.commit()
            return {"ok": True, "inserted": 0}

        db.bulk_insert_mappings(Scores365PlayerRanking, rows)  # type: ignore[arg-type]

        # ── Snapshot permanente por jornada ───────────────────────────────────
        # Si viene round_number, guardar foto en scores365_round_snapshots.
        # Primero borrar el snapshot previo de este round (si se re-publica la misma jornada),
        # luego insertar el nuevo.
        if round_number is not None:
            db.execute(
                delete(Scores365RoundSnapshot).where(
                    Scores365RoundSnapshot.round_number == round_number
                )
            )
            snap_rows = [
                {
                    "round_number": round_number,
                    "player_name": r["player_name"],
                    "pos": r["pos"],
                    "points_total": r["points_total"],
                    "market_price_usd": r["market_price_usd"],
                    "created_at": now,
                }
                for r in rows
            ]
            db.bulk_insert_mappings(Scores365RoundSnapshot, snap_rows)  # type: ignore[arg-type]

        db.commit()

    snap_saved = round_number is not None
    return {
        "ok": True,
        "inserted": len(rows),
        "round_number": round_number,
        "snapshot_saved": snap_saved,
    }
