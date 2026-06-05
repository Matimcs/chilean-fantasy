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
    Scores365RoundSnapshot,
    Scores365FixtureRow,
    TeamOfficial,
)
from sqlalchemy import select, func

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
    Devuelve todos los jugadores del ranking (fuente de verdad) enriquecidos
    con datos del squad (equipo, foto) cuando el nombre hace match.
    Estrategia: iterar sobre ranking_rows (no sobre squad), para no perder
    jugadores por fallos de nombre en el squad.
    """
    import urllib.parse as _urlparse

    with db_session() as db:
        snap = db.execute(
            select(Scores365SquadsSnapshot).order_by(Scores365SquadsSnapshot.id.desc()).limit(1)
        ).scalar_one_or_none()

        def _norm(s: str) -> str:
            """Normaliza: minúsculas, sin tildes, decodifica URL encoding."""
            try:
                s = _urlparse.unquote(s)
            except Exception:
                pass
            nfkd = unicodedata.normalize("NFKD", s)
            return "".join(c for c in nfkd if not unicodedata.combining(c)).lower().strip()

        # Ranking: fuente de verdad (puntos, precio, posición)
        ranking_rows = db.execute(select(Scores365PlayerRanking)).scalars().all()
        if not ranking_rows:
            return {"players": [], "source": "scores365", "snapshot": None}

        # Squad → lookup por player_id (exacto) y por nombre normalizado (fallback)
        squad_by_id: dict[int, object] = {}
        squad_by_norm: dict = {}
        squad_by_surname: dict = {}
        squad_by_prefix: dict = {}

        if snap is not None:
            squad_players = db.execute(
                select(Scores365Player).where(Scores365Player.snapshot_id == snap.id)
            ).scalars().all()

            for sp in squad_players:
                # Lookup por player_id (más confiable — no depende de nombres)
                pid = getattr(sp, "player_id", None)
                if pid is None and sp.player_url:
                    # Extraer ID del URL si la columna está vacía (datos viejos)
                    import re as _re
                    _m = _re.search(r"-(\d+)$", sp.player_url.rstrip("/").split("/")[-1])
                    pid = int(_m.group(1)) if _m else None
                if pid is not None:
                    squad_by_id[pid] = sp

                # Lookups por nombre (fallback para jugadores sin player_id)
                key = _norm(sp.name)
                squad_by_norm[key] = sp
                parts = key.split()
                if parts:
                    surname = parts[-1]
                    squad_by_surname[surname] = sp
                for i in range(2, len(parts)):
                    prefix = " ".join(parts[:i])
                    squad_by_prefix[prefix] = sp

        def _get_squad(ranking_player_id: int | None, ranking_name: str):
            # 1. Exacto por player_id
            if ranking_player_id is not None:
                sp = squad_by_id.get(ranking_player_id)
                if sp is not None:
                    return sp
            # 2. Fallback por nombre normalizado
            key = _norm(ranking_name)
            sp = squad_by_norm.get(key)
            if sp is not None:
                return sp
            parts = key.split()
            if len(parts) == 1:
                return squad_by_surname.get(parts[0])
            return squad_by_prefix.get(key)

        # map team provider_id -> team info
        team_rows = db.execute(
            select(TeamOfficial).where(TeamOfficial.provider == "365scores")
        ).scalars().all()
        team_by_pid = {t.provider_team_id: t for t in team_rows}

        # POR/DEF/MED/DEL (ranking) → ARQ/DEF/VOL/DEL (app Flutter)
        _POS_MAP = {"POR": "ARQ", "DEF": "DEF", "MED": "VOL", "DEL": "DEL"}

        # Deduplicar ranking por nombre normalizado (homónimos: quedar con más puntos)
        seen_norm: dict[str, object] = {}
        for r in ranking_rows:
            key = _norm(r.player_name)
            existing = seen_norm.get(key)
            if existing is None or r.points_total > existing.points_total:  # type: ignore[union-attr]
                seen_norm[key] = r
        deduped_ranking = list(seen_norm.values())

        # ── Últimas 5 jornadas: calcular puntos por jornada ──────────────────
        # Necesitamos 6 snapshots para calcular 5 deltas (jornada N - jornada N-1).
        recent_round_numbers: list[int] = list(db.execute(
            select(Scores365RoundSnapshot.round_number)
            .distinct()
            .order_by(Scores365RoundSnapshot.round_number.desc())
            .limit(6)
        ).scalars().all())

        # player_name normalizado → {round_number: points_total}
        snap_by_player: dict[str, dict[int, int]] = {}
        # player_name normalizado → {round_number: market_price_usd} (para variación de 5 fechas)
        price_by_player: dict[str, dict[int, int]] = {}
        if recent_round_numbers:
            round_snaps = db.execute(
                select(Scores365RoundSnapshot)
                .where(Scores365RoundSnapshot.round_number.in_(recent_round_numbers))
            ).scalars().all()
            for s in round_snaps:
                key = _norm(s.player_name)
                snap_by_player.setdefault(key, {})[s.round_number] = s.points_total
                price_by_player.setdefault(key, {})[s.round_number] = s.market_price_usd

        sorted_rounds = sorted(recent_round_numbers, reverse=True)  # más reciente primero

        def _price_change_5(player_name: str):
            """Variación de precio (USD) en las últimas 5 fechas: precio más reciente menos el
            precio de la 5ª fecha más reciente (o la más antigua disponible si hay menos).
            None si no hay al menos 2 snapshots. Representa a los jugadores 'en forma'."""
            key = _norm(player_name)
            hist = price_by_player.get(key, {})
            if len(hist) < 2:
                return None
            rounds_desc = sorted(hist.keys(), reverse=True)
            newest = rounds_desc[0]
            oldest = rounds_desc[:5][-1]   # 5ª más reciente, o la más antigua disponible
            return hist[newest] - hist[oldest]

        def _round_points(player_name: str) -> list[int]:
            """Devuelve hasta 5 puntos por jornada, más reciente primero."""
            key = _norm(player_name)
            history = snap_by_player.get(key, {})
            pts: list[int] = []
            for i, rn in enumerate(sorted_rounds[:5]):
                curr = history.get(rn)
                if curr is None:
                    break
                if i + 1 < len(sorted_rounds):
                    prev = history.get(sorted_rounds[i + 1], 0)
                    pts.append(curr - prev)
                else:
                    # No hay snapshot anterior (ej: se publica desde J10, no existe J9).
                    # NO mostrar el acumulado como si fuera una jornada (daba +46 falsos).
                    # Se omite; al publicarse más fechas habrá 5 deltas reales. (Matias 2026-06-05)
                    break
            return pts

        result = []
        for r in deduped_ranking:
            sp = _get_squad(getattr(r, "player_id", None), r.player_name)
            pos = _POS_MAP.get(r.pos or "", "") or (sp.position_group if sp else None) or "—"

            team_pid  = sp.team_provider_id if sp else None
            team_obj  = team_by_pid.get(team_pid) if team_pid else None
            team_name = team_obj.name if team_obj else None

            price_change: int | None = None
            if r.prev_market_price_usd is not None:
                price_change = r.market_price_usd - r.prev_market_price_usd

            result.append({
                "team": {
                    "id":       team_pid,
                    "name":     team_name,
                    "logo_url": team_obj.logo_url if team_obj else None,
                },
                "name":             r.player_name,
                "photo_url":        sp.photo_url if sp else None,
                "nationality":      sp.nationality if sp else None,
                "position_group":   pos,
                "position_detail":  sp.position_detail if sp else None,
                "shirt_number":     sp.shirt_number if sp else None,
                "team_url":         sp.team_url if sp else None,
                "squad_url":        sp.squad_url if sp else None,
                "player_url":       sp.player_url if sp else None,
                "price":            r.market_price_usd,
                "points":           r.points_total,
                "price_change":     price_change,
                "price_change_5":   _price_change_5(r.player_name),
                "round_number":     r.round_number,
                "round_points":     _round_points(r.player_name),
            })

        snap_info = None
        if snap is not None:
            snap_info = {
                "id":           snap.id,
                "standings_url": snap.standings_url,
                "as_of":        snap.as_of.isoformat(),
                "round_number": snap.round_number,
            }
        return {
            "source":   "scores365",
            "snapshot": snap_info,
            "players": result,
        }


@router.get("/rounds")
def list_rounds():
    """Lista las jornadas que tienen snapshot guardado, con metadata."""
    with db_session() as db:
        rows = db.execute(
            select(
                Scores365RoundSnapshot.round_number,
                func.count(Scores365RoundSnapshot.id).label("player_count"),
                func.max(Scores365RoundSnapshot.created_at).label("created_at"),
            )
            .group_by(Scores365RoundSnapshot.round_number)
            .order_by(Scores365RoundSnapshot.round_number.desc())
        ).all()

        return {
            "rounds": [
                {
                    "round_number": r.round_number,
                    "player_count": r.player_count,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]
        }


@router.get("/rounds/{round_number}")
def players_by_round(round_number: int):
    """Devuelve el snapshot de jugadores de una jornada específica.
    Incluye price_change respecto a la jornada anterior.
    """
    with db_session() as db:
        # Snapshot de la jornada pedida
        current_rows = db.execute(
            select(Scores365RoundSnapshot)
            .where(Scores365RoundSnapshot.round_number == round_number)
            .order_by(Scores365RoundSnapshot.market_price_usd.desc())
        ).scalars().all()

        if not current_rows:
            raise HTTPException(status_code=404, detail=f"No hay snapshot para la jornada {round_number}")

        # Snapshot de la jornada anterior (para calcular varianza)
        prev_rows = db.execute(
            select(Scores365RoundSnapshot)
            .where(Scores365RoundSnapshot.round_number == round_number - 1)
        ).scalars().all()

        def _norm_local(s: str) -> str:
            nfkd = unicodedata.normalize("NFKD", s)
            return "".join(c for c in nfkd if not unicodedata.combining(c)).lower().strip()

        prev_prices: dict[str, int] = {_norm_local(r.player_name): r.market_price_usd for r in prev_rows}

        # Squad info para team y foto (del último squad snapshot)
        squad_snap = db.execute(
            select(Scores365SquadsSnapshot).order_by(Scores365SquadsSnapshot.id.desc()).limit(1)
        ).scalar_one_or_none()

        player_info: dict[str, Scores365Player] = {}
        if squad_snap:
            squad_players = db.execute(
                select(Scores365Player).where(Scores365Player.snapshot_id == squad_snap.id)
            ).scalars().all()

            def _norm_local2(s: str) -> str:
                nfkd = unicodedata.normalize("NFKD", s)
                return "".join(c for c in nfkd if not unicodedata.combining(c)).lower().strip()

            for sp in squad_players:
                player_info[_norm_local2(sp.name)] = sp

        team_rows = db.execute(
            select(TeamOfficial).where(TeamOfficial.provider == "365scores")
        ).scalars().all()
        team_by_pid = {t.provider_team_id: t for t in team_rows}

        _POS_MAP = {"POR": "ARQ", "DEF": "DEF", "MED": "VOL", "DEL": "DEL"}

        result = []
        for r in current_rows:
            prev_price = prev_prices.get(_norm_local(r.player_name))
            price_change = (r.market_price_usd - prev_price) if prev_price is not None else None

            sp = player_info.get(_norm_local(r.player_name))
            team_pid = sp.team_provider_id if sp else None
            team_obj = team_by_pid.get(team_pid) if team_pid else None

            result.append({
                "name": r.player_name,
                "pos": _POS_MAP.get(r.pos or "", r.pos or ""),
                "points": r.points_total,
                "price": r.market_price_usd,
                "price_change": price_change,
                "team": {
                    "id": team_pid,
                    "name": team_obj.name if team_obj else (sp.team_url if sp else None),
                    "logo_url": team_obj.logo_url if team_obj else None,
                } if sp else None,
                "photo_url": sp.photo_url if sp else None,
                "player_url": sp.player_url if sp else None,
            })

        return {
            "round_number": round_number,
            "player_count": len(result),
            "has_previous": bool(prev_rows),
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


@router.get("/fixtures/latest")
def fixtures_latest():
    """
    Devuelve todos los partidos guardados en scores365_fixture_rows,
    ordenados por jornada y kickoff.
    """
    with db_session() as db:
        rows = db.execute(
            select(Scores365FixtureRow)
            .order_by(
                Scores365FixtureRow.round_num.asc().nulls_last(),
                Scores365FixtureRow.kickoff.asc().nulls_last(),
            )
        ).scalars().all()

        return {
            "source": "scores365",
            "count": len(rows),
            "fixtures": [
                {
                    "id":          r.game_id,
                    "round":       r.round_num,
                    "kickoff":     r.kickoff.isoformat() if r.kickoff else None,
                    "status":      r.status,
                    "home": {
                        "id":       r.home_id or "",
                        "name":     r.home_name,
                        "logo_url": None,
                    },
                    "away": {
                        "id":       r.away_id or "",
                        "name":     r.away_name,
                        "logo_url": None,
                    },
                    "home_goals": r.home_goals,
                    "away_goals": r.away_goals,
                }
                for r in rows
            ],
        }

