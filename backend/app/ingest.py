from __future__ import annotations

import datetime as dt
import re
from typing import Any

from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .db import db_session
from .models import Scores365StandingsRow, Scores365StandingsSnapshot, Scores365FixtureRow
from .sync import upsert_team


_COMPETITOR_RE = re.compile(r"/Competitors/(\\d+)")


def _extract_competitor_id(logo_url: str | None) -> str | None:
    if not logo_url:
        return None
    m = _COMPETITOR_RE.search(logo_url)
    return m.group(1) if m else None


def _parse_as_of(s: str | None) -> dt.datetime:
    if not s:
        return dt.datetime.now(dt.UTC)
    try:
        # soporta "YYYY-MM-DD"
        if len(s) == 10:
            y, m, d = [int(x) for x in s.split("-")]
            return dt.datetime(y, m, d, tzinfo=dt.UTC)
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(dt.UTC)
    except Exception:
        return dt.datetime.now(dt.UTC)


def ingest_standings_365scores(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Inserta un snapshot de tabla de posiciones (standings) basado en el JSON del scraper.
    - Guarda EXACTAMENTE los mismos campos del scraper en tablas stand-alone:
      standings_365scores_snapshots + standings_365scores_rows
    """
    as_of = _parse_as_of(payload.get("as_of"))
    rows_in = payload.get("standings") or []

    with db_session() as db:
        snapshot = Scores365StandingsSnapshot(
            url=str(payload.get("url") or ""),
            as_of=as_of,
        )
        db.add(snapshot)
        db.flush()

        inserted = 0
        teams_upserted = 0
        for r in rows_in:
            name = (r.get("name") or "").strip()
            if not name:
                continue

            # Upsert team en tabla principal `teams` (para reutilizar en otras pantallas)
            # Usamos el competitor id del logo_url si existe; si no, fallback por nombre.
            logo_url = r.get("logo_url")
            competitor_id = _extract_competitor_id(logo_url) or f"name:{name}"
            upsert_team(
                db,
                provider="365scores",
                provider_team_id=str(competitor_id),
                name=name,
                short_name=None,
                logo_url=logo_url,
            )
            teams_upserted += 1

            db.add(
                Scores365StandingsRow(
                    snapshot_id=snapshot.id,
                    rank=int(r.get("rank") or 0) or (inserted + 1),
                    name=name,
                    logo_url=logo_url,
                    played=r.get("played"),
                    goals=r.get("goals"),
                    goal_diff=r.get("goal_diff"),
                    points=r.get("points"),
                    wins=r.get("wins"),
                    draws=r.get("draws"),
                    losses=r.get("losses"),
                    next_opponent_logo_url=r.get("next_opponent_logo_url"),
                )
            )
            inserted += 1

        db.commit()

        return {
            "ok": True,
            "snapshotId": snapshot.id,
            "rowsInserted": inserted,
            "teamsUpserted": teams_upserted,
        }


def ingest_fixtures_365scores(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Upsertea los partidos de Primera Division (365scores) en scores365_fixture_rows.
    La clave de unicidad es game_id. Se actualiza el partido si ya existe.
    """
    fixtures_in = payload.get("fixtures") or []
    upserted = 0

    with db_session() as db:
        for f in fixtures_in:
            game_id = str(f.get("game_id") or "").strip()
            if not game_id:
                continue

            kickoff_raw = f.get("kickoff")
            kickoff: dt.datetime | None = None
            if kickoff_raw:
                try:
                    kickoff = dt.datetime.fromisoformat(
                        str(kickoff_raw).replace("Z", "+00:00")
                    ).astimezone(dt.UTC)
                except Exception:
                    pass

            now = dt.datetime.now(dt.UTC)
            # Try update existing row first
            existing = db.execute(
                __import__("sqlalchemy", fromlist=["select"]).select(Scores365FixtureRow)
                .where(Scores365FixtureRow.game_id == game_id)
            ).scalar_one_or_none()

            if existing is not None:
                existing.round_num   = f.get("round_num")
                existing.kickoff     = kickoff
                existing.status      = f.get("status")
                existing.home_id     = str(f.get("home_id") or "")
                existing.home_name   = str(f.get("home_name") or "")
                existing.away_id     = str(f.get("away_id") or "")
                existing.away_name   = str(f.get("away_name") or "")
                existing.home_goals  = f.get("home_goals")
                existing.away_goals  = f.get("away_goals")
                existing.updated_at  = now
            else:
                db.add(Scores365FixtureRow(
                    game_id    = game_id,
                    round_num  = f.get("round_num"),
                    kickoff    = kickoff,
                    status     = f.get("status"),
                    home_id    = str(f.get("home_id") or ""),
                    home_name  = str(f.get("home_name") or ""),
                    away_id    = str(f.get("away_id") or ""),
                    away_name  = str(f.get("away_name") or ""),
                    home_goals = f.get("home_goals"),
                    away_goals = f.get("away_goals"),
                    updated_at = now,
                ))
            upserted += 1

        db.commit()

    return {"ok": True, "fixturesUpserted": upserted}
