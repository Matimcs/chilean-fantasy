from __future__ import annotations

import datetime as dt
import re
from typing import Any

from .db import db_session
from .models import Scores365Player, Scores365SquadsSnapshot
from .sync import upsert_team


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


_TEAM_ID_RE = re.compile(r"-(\d+)$")


def _team_id_from_url(url: str | None) -> str | None:
    if not url:
        return None
    m = _TEAM_ID_RE.search(url.rstrip("/"))
    return m.group(1) if m else None


def ingest_squads_365scores(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Guarda "tal cual" los jugadores scrapeados en `scores365_players`
    y upsertea equipos en `teams` (provider=365scores) para reutilizarlos en la app.
    """
    as_of = payload.get("as_of")
    as_of_dt = _now()
    if as_of:
        try:
            as_of_dt = dt.datetime.fromisoformat(as_of).replace(tzinfo=dt.UTC)
        except Exception:
            pass

    standings_url = str(payload.get("standings_url") or "")
    teams = payload.get("teams") or []
    players = payload.get("players") or []
    round_number: int | None = payload.get("round_number") or None

    snapshot_id: int | None = None
    teams_upserted = 0
    players_inserted = 0

    with db_session() as db:
        snapshot = Scores365SquadsSnapshot(
            standings_url=standings_url,
            as_of=as_of_dt,
            round_number=round_number,
        )
        db.add(snapshot)
        db.flush()
        snapshot_id = snapshot.id

        upserted = 0
        # Upsert teams desde los squads
        for t in teams:
            team_url = t.get("team_url")
            team_id = _team_id_from_url(team_url) or str(team_url or "")
            title = (t.get("team_title") or "").strip()
            # Title típico: "Jugadores de Audax Italiano: Plantilla de la temporada"
            name = title.replace(" | 365Scores", "").strip() if title else ""
            if name.lower().startswith("jugadores de ") and ":" in name:
                name = name[len("jugadores de ") : name.index(":")].strip()
            if not name:
                name = team_url or "Equipo"
            upsert_team(
                db,
                provider="365scores",
                provider_team_id=str(team_id),
                name=name,
                short_name=None,
                logo_url=None,
            )
            upserted += 1

        inserted_players = 0
        for p in players:
            team_url = p.get("team_url")
            team_id = _team_id_from_url(team_url) or str(team_url or "")
            name = (p.get("name") or "").strip()
            if not name:
                continue
            # Saltar staff (entrenador/asistentes), por ahora.
            pos_detail = (p.get("position_detail") or "").strip()
            low = pos_detail.lower()
            if any(k in low for k in ["entrenador", "asistente", "tecnico", "técnico", "preparador", "kinesio"]):
                continue
            # Normalizar grupo si viene vacío o incorrecto
            group = (p.get("position_group") or "").strip() or None
            if not group or group == "VOL":
                # derivar por detalle cuando viene tipo "(Portero)", etc.
                d = low.strip("() ")
                if "portero" in d or "arqu" in d:
                    group = "ARQ"
                elif "def" in d:
                    group = "DEF"
                elif "del" in d or "extremo" in d or "punta" in d:
                    group = "DEL"
                elif "medi" in d or "medio" in d or "vol" in d:
                    group = "VOL"
            # player_id: puede venir explícito o se extrae del player_url
            raw_pid = p.get("player_id")
            if raw_pid is None:
                m_pid = _TEAM_ID_RE.search((p.get("player_url") or "").rstrip("/").split("/")[-1])
                raw_pid = int(m_pid.group(1)) if m_pid else None
            db.add(
                Scores365Player(
                    snapshot_id=snapshot.id,
                    team_provider_id=str(team_id),
                    team_url=team_url,
                    squad_url=p.get("squad_url"),
                    player_url=p.get("player_url"),
                    player_id=raw_pid,
                    photo_url=p.get("photo_url"),
                    name=name,
                    nationality=p.get("nationality"),
                    position_group=group,
                    position_detail=pos_detail or None,
                    shirt_number=p.get("shirt_number"),
                )
            )
            inserted_players += 1

        db.commit()
        teams_upserted = upserted
        players_inserted = inserted_players

    return {
        "ok": True,
        "as_of": as_of_dt.isoformat(),
        "snapshotId": snapshot_id,
        "teamsUpserted": teams_upserted,
        "playersInserted": players_inserted,
    }

