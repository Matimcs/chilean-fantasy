import unicodedata

from fastapi import APIRouter, HTTPException

from ...cache import TTLCache
from ...providers.apisports import ApiSportsClient
from ...settings import settings
from ...db import db_session
from ...models import (
    Scores365StandingsRow,
    Scores365StandingsSnapshot,
    Scores365Player,
    Scores365SquadsSnapshot,
    Scores365PlayerRanking,
    TeamOfficial,
)
from sqlalchemy import select

router = APIRouter(prefix="/data")

cache = TTLCache(ttl_seconds=300)


def _client() -> ApiSportsClient | None:
    if not settings.apisports_key.strip():
        return None
    return ApiSportsClient(
        api_key=settings.apisports_key,
        season=settings.apisports_season,
        league_id=settings.apisports_league_id,
    )


@router.get("/teams")
async def list_teams():
    cached = cache.get("teams")
    if cached is not None:
        return {"teams": cached, "source": "cache"}

    client = _client()
    if client is None:
        raise HTTPException(
            status_code=412,
            detail="APISPORTS_KEY no configurada en backend/env (copia backend/env.example → backend/env).",
        )

    teams = await client.teams()
    cache.set("teams", teams)
    return {"teams": teams, "source": "apisports"}


@router.get("/players")
async def list_players(page: int = 1):
    key = f"players:p{page}"
    cached = cache.get(key)
    if cached is not None:
        return {"players": cached, "source": "cache"}

    client = _client()
    if client is None:
        raise HTTPException(status_code=412, detail="APISPORTS_KEY no configurada.")

    players = await client.players(page=page)
    cache.set(key, players)
    return {"players": players, "source": "apisports"}


@router.get("/standings")
async def standings():
    cached = cache.get("standings")
    if cached is not None:
        return {"standings": cached, "source": "cache"}

    client = _client()
    if client is None:
        raise HTTPException(status_code=412, detail="APISPORTS_KEY no configurada.")

    rows = await client.standings()
    cache.set("standings", rows)
    return {"standings": rows, "source": "apisports"}

@router.get("/standings/latest")
def standings_latest():
    """
    Devuelve el último snapshot guardado desde 365Scores (scores365_*).
    """
    with db_session() as db:
        snap = db.execute(
            select(Scores365StandingsSnapshot).order_by(Scores365StandingsSnapshot.id.desc()).limit(1)
        ).scalar_one_or_none()
        if snap is None:
            return {"standings": [], "source": "scores365", "snapshot": None}

        rows = db.execute(
            select(Scores365StandingsRow)
            .where(Scores365StandingsRow.snapshot_id == snap.id)
            .order_by(Scores365StandingsRow.rank.asc())
        ).scalars().all()

        return {
            "source": "scores365",
            "snapshot": {"id": snap.id, "url": snap.url, "as_of": snap.as_of.isoformat()},
            "standings": [
                {
                    "rank": r.rank,
                    "name": r.name,
                    "logo_url": r.logo_url,
                    "played": r.played,
                    "goals": r.goals,
                    "goal_diff": r.goal_diff,
                    "points": r.points,
                    "wins": r.wins,
                    "draws": r.draws,
                    "losses": r.losses,
                    "next_opponent_logo_url": r.next_opponent_logo_url,
                }
                for r in rows
            ],
        }


@router.get("/players/latest")
def players_latest(round: int = 1):
    """
    Devuelve el último snapshot de plantillas (players) guardado desde 365Scores.
    """
    with db_session() as db:
        snap = db.execute(
            select(Scores365SquadsSnapshot).order_by(Scores365SquadsSnapshot.id.desc()).limit(1)
        ).scalar_one_or_none()
        if snap is None:
            return {"players": [], "source": "scores365", "snapshot": None}

        players = db.execute(
            select(Scores365Player).where(Scores365Player.snapshot_id == snap.id)
        ).scalars().all()

        def _norm(s: str) -> str:
            """Normaliza: minúsculas, sin tildes, sin espacios dobles."""
            nfkd = unicodedata.normalize("NFKD", s)
            return "".join(c for c in nfkd if not unicodedata.combining(c)).lower().strip()

        # Ranking calculado por el scraper de minutos (puntos y precio reales)
        ranking_rows = db.execute(select(Scores365PlayerRanking)).scalars().all()
        # Lookup 1: exacto
        ranking_by_name: dict = {r.player_name: r for r in ranking_rows}
        # Lookup 2: normalizado (sin tildes, minúsculas)
        ranking_by_norm: dict = {_norm(r.player_name): r for r in ranking_rows}
        # Lookup 3: por apellido (última palabra del nombre normalizado)
        # Cubre casos donde squad guarda solo el apellido, ej. "Castellon" → "Gabriel Castellón"
        ranking_by_surname: dict = {}
        for r in ranking_rows:
            parts = _norm(r.player_name).split()
            if parts:
                surname = parts[-1]
                existing = ranking_by_surname.get(surname)
                if existing is None or r.points_total > existing.points_total:
                    ranking_by_surname[surname] = r

        # Lookup 4: por prefijo de nombre normalizado (≥2 palabras)
        # Cubre casos donde squad guarda solo nombre(s) sin apellido, ej. "Jean David" → "Jean David Meneses"
        ranking_by_prefix: dict = {}
        for r in ranking_rows:
            parts = _norm(r.player_name).split()
            for i in range(2, len(parts)):
                prefix = " ".join(parts[:i])
                existing = ranking_by_prefix.get(prefix)
                if existing is None or r.points_total > existing.points_total:
                    ranking_by_prefix[prefix] = r

        def _get_ranking(name: str):
            norm = _norm(name)
            result = ranking_by_name.get(name) or ranking_by_norm.get(norm)
            if result is not None:
                return result
            parts = norm.split()
            if len(parts) == 1:
                # Fallback por apellido
                return ranking_by_surname.get(parts[0])
            else:
                # Fallback por prefijo (nombre sin apellido)
                return ranking_by_prefix.get(norm)
            return None

        # map team provider_id -> team info
        team_rows = db.execute(
            select(TeamOfficial).where(TeamOfficial.provider == "365scores")
        ).scalars().all()
        team_by_pid = {t.provider_team_id: t for t in team_rows}

        DEFAULT_PRICE = 200_000

        # POR/DEF/MED/DEL (ranking) → ARQ/DEF/VOL/DEL (app Flutter)
        _POS_MAP = {"POR": "ARQ", "DEF": "DEF", "MED": "VOL", "DEL": "DEL"}

        # Solo jugadores que tienen archivo scrapeado en output/players (igual que admin.bat)
        result = []
        for p in players:
            r = _get_ranking(p.name)
            if r is None:
                continue
            # Priorizar posición del ranking (más precisa que la del squad scraper)
            pos = _POS_MAP.get(r.pos or "", "") or p.position_group
            result.append({
                "team": {
                    "id": p.team_provider_id,
                    "name": (team_by_pid.get(p.team_provider_id).name if team_by_pid.get(p.team_provider_id) else None),
                    "logo_url": (team_by_pid.get(p.team_provider_id).logo_url if team_by_pid.get(p.team_provider_id) else None),
                },
                "name": r.player_name,  # nombre canónico del ranking (con tildes y apellido completo)
                "photo_url": p.photo_url,
                "nationality": p.nationality,
                "position_group": pos,
                "position_detail": p.position_detail,
                "shirt_number": p.shirt_number,
                "team_url": p.team_url,
                "squad_url": p.squad_url,
                "player_url": p.player_url,
                "price": r.market_price_usd,
                "points": r.points_total,
            })

        return {
            "source": "scores365",
            "snapshot": {"id": snap.id, "standings_url": snap.standings_url, "as_of": snap.as_of.isoformat()},
            "players": result,
        }


@router.get("/fixtures")
async def fixtures(next: int = 20):  # noqa: A002 (next)
    key = f"fixtures:next{next}"
    cached = cache.get(key)
    if cached is not None:
        return {"fixtures": cached, "source": "cache"}

    client = _client()
    if client is None:
        raise HTTPException(status_code=412, detail="APISPORTS_KEY no configurada.")

    fx = await client.fixtures(next_n=next)
    cache.set(key, fx)
    return {"fixtures": fx, "source": "apisports"}

