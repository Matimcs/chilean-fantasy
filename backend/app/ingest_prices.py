from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import select

from .db import db_session
from .models import Scores365PlayerPrice, Scores365SquadsSnapshot


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def _player_key(team_provider_id: str, name: str, shirt_number: str | None) -> str:
    sn = (shirt_number or "").strip()
    return f"{team_provider_id}|{name.strip()}|{sn}"


def ingest_transfermarkt_prices(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Payload esperado:
      {
        "source": "transfermarkt",
        "round": 1,
        "snapshot_id": 9,
        "prices": [
           {"team_provider_id":"1229","name":"...","shirt_number":"9", "market_value_text":"225 mil €", "market_value_eur":225000, "tm_club":"Audax Italiano", "tm_player_url":"..."}
        ]
      }
    """
    if payload.get("source") != "transfermarkt":
        raise ValueError("source inválido (esperado transfermarkt)")

    round_n = int(payload.get("round") or 1)
    snapshot_id = int(payload.get("snapshot_id") or 0)
    prices = payload.get("prices") or []
    if snapshot_id <= 0:
        raise ValueError("snapshot_id requerido")

    inserted = 0
    updated = 0

    with db_session() as db:
        snap = db.execute(
            select(Scores365SquadsSnapshot).where(Scores365SquadsSnapshot.id == snapshot_id)
        ).scalar_one_or_none()
        if snap is None:
            raise ValueError("snapshot_id no existe")

        for row in prices:
            team_pid = str(row.get("team_provider_id") or "").strip()
            name = str(row.get("name") or "").strip()
            if not team_pid or not name:
                continue

            sn = row.get("shirt_number")
            sn = str(sn).strip() if sn is not None else None
            key = _player_key(team_pid, name, sn)

            existing = db.execute(
                select(Scores365PlayerPrice).where(
                    Scores365PlayerPrice.snapshot_id == snapshot_id,
                    Scores365PlayerPrice.round == round_n,
                    Scores365PlayerPrice.player_key == key,
                )
            ).scalar_one_or_none()

            if existing is None:
                db.add(
                    Scores365PlayerPrice(
                        snapshot_id=snapshot_id,
                        round=round_n,
                        player_key=key,
                        team_provider_id=team_pid,
                        name=name,
                        shirt_number=sn,
                        source="transfermarkt",
                        market_value_text=row.get("market_value_text"),
                        market_value_eur=(int(row["market_value_eur"]) if row.get("market_value_eur") is not None else None),
                        tm_club=row.get("tm_club"),
                        tm_player_url=row.get("tm_player_url"),
                        created_at=_now(),
                    )
                )
                inserted += 1
            else:
                existing.market_value_text = row.get("market_value_text")
                existing.market_value_eur = (
                    int(row["market_value_eur"]) if row.get("market_value_eur") is not None else None
                )
                existing.tm_club = row.get("tm_club")
                existing.tm_player_url = row.get("tm_player_url")
                updated += 1

        db.commit()

    return {"ok": True, "inserted": inserted, "updated": updated, "snapshot_id": snapshot_id, "round": round_n}

