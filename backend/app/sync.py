from __future__ import annotations

import datetime as dt
import hashlib
from typing import Any

from sqlalchemy import select

from .db import db_session
from .models import (
    FixtureOfficial,
    PlayerOfficial,
    PlayerPrice,
    Season,
    StandingsRow,
    StandingsSnapshot,
    TeamOfficial,
)
from .providers.apisports import ApiSportsClient
from .settings import settings


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def _team_colors(seed: str) -> tuple[str, str]:
    """
    Genera 2 colores hex determinísticos por equipo para reemplazar logos.
    """
    h = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    # Tomamos bytes para HSL-ish simple (no perfecto, pero consistente)
    a = int(h[0:2], 16)
    b = int(h[2:4], 16)
    c = int(h[4:6], 16)
    # Colores oscuros + acento
    primary = f"#{(80 + a % 176):02x}{(180 + b % 60):02x}{(90 + c % 140):02x}"
    secondary = f"#{(10 + a % 40):02x}{(14 + b % 40):02x}{(24 + c % 50):02x}"
    return primary, secondary


def _client() -> ApiSportsClient:
    if not settings.apisports_key.strip():
        raise RuntimeError("APISPORTS_KEY no configurada.")
    return ApiSportsClient(
        api_key=settings.apisports_key,
        season=settings.apisports_season,
        league_id=settings.apisports_league_id,
    )


def ensure_season(db, year: int) -> Season:
    s = db.execute(select(Season).where(Season.year == year)).scalar_one_or_none()
    if s is None:
        s = Season(year=year)
        db.add(s)
        db.commit()
        db.refresh(s)
    return s


def upsert_team(
    db,
    provider: str,
    provider_team_id: str,
    name: str,
    short_name: str | None,
    logo_url: str | None = None,
):
    existing = db.execute(
        select(TeamOfficial).where(
            TeamOfficial.provider == provider,
            TeamOfficial.provider_team_id == provider_team_id,
        )
    ).scalar_one_or_none()

    if existing is None:
        primary, secondary = _team_colors(provider_team_id)
        t = TeamOfficial(
            provider=provider,
            provider_team_id=provider_team_id,
            name=name,
            short_name=short_name,
            primary_color=primary,
            secondary_color=secondary,
            logo_url=logo_url,
            updated_at=_now(),
        )
        db.add(t)
        db.flush()
        return t

    existing.name = name
    existing.short_name = short_name
    if logo_url and not existing.logo_url:
        existing.logo_url = logo_url
    if not existing.primary_color or not existing.secondary_color:
        primary, secondary = _team_colors(provider_team_id)
        existing.primary_color = primary
        existing.secondary_color = secondary
    existing.updated_at = _now()
    db.flush()
    return existing


def upsert_player(
    db,
    provider: str,
    provider_player_id: str,
    name: str,
    team_id: int | None,
    position: str | None,
):
    existing = db.execute(
        select(PlayerOfficial).where(
            PlayerOfficial.provider == provider,
            PlayerOfficial.provider_player_id == provider_player_id,
        )
    ).scalar_one_or_none()

    if existing is None:
        p = PlayerOfficial(
            provider=provider,
            provider_player_id=provider_player_id,
            name=name,
            team_id=team_id,
            position=position,
            updated_at=_now(),
        )
        db.add(p)
        db.flush()
        return p

    existing.name = name
    existing.team_id = team_id
    existing.position = position
    existing.updated_at = _now()
    db.flush()
    return existing


def upsert_fixture(
    db,
    provider: str,
    provider_fixture_id: str,
    season_id: int,
    round_n: int,
    kickoff: dt.datetime,
    home_team_id: int,
    away_team_id: int,
    home_goals: int | None,
    away_goals: int | None,
    status: str | None,
):
    existing = db.execute(
        select(FixtureOfficial).where(
            FixtureOfficial.provider == provider,
            FixtureOfficial.provider_fixture_id == provider_fixture_id,
        )
    ).scalar_one_or_none()

    if existing is None:
        fx = FixtureOfficial(
            provider=provider,
            provider_fixture_id=provider_fixture_id,
            season_id=season_id,
            round=round_n,
            kickoff=kickoff,
            home_team_id=home_team_id,
            away_team_id=away_team_id,
            home_goals=home_goals,
            away_goals=away_goals,
            status=status,
            updated_at=_now(),
        )
        db.add(fx)
        db.flush()
        return fx

    existing.season_id = season_id
    existing.round = round_n
    existing.kickoff = kickoff
    existing.home_team_id = home_team_id
    existing.away_team_id = away_team_id
    existing.home_goals = home_goals
    existing.away_goals = away_goals
    existing.status = status
    existing.updated_at = _now()
    db.flush()
    return existing


def sync_teams() -> dict[str, Any]:
    client = _client()
    with db_session() as db:
        ensure_season(db, settings.apisports_season)
        raw = client  # keep
        # teams() es async; lo consumimos afuera en la ruta, este módulo se usa desde async wrapper
        raise RuntimeError("sync_teams debe llamarse desde wrapper async.")


async def sync_all(players_pages: int = 2, next_fixtures: int = 60, round_for_prices: int | None = None):
    """
    Sincroniza:
    - teams
    - players (paginado)
    - fixtures (próximos N)
    - standings snapshot
    - prices snapshot por jornada (round_for_prices)
    """
    client = _client()
    provider = "apisports"

    teams = await client.teams()
    players = []
    for page in range(1, players_pages + 1):
        page_players = await client.players(page=page)
        if not page_players:
            break
        players.extend(page_players)

    fixtures = await client.fixtures(next_n=next_fixtures)
    standings = await client.standings()

    with db_session() as db:
        season = ensure_season(db, settings.apisports_season)

        # Teams upsert
        team_id_by_provider: dict[str, int] = {}
        for t in teams:
            team = upsert_team(
                db,
                provider=provider,
                provider_team_id=str(t.get("id")),
                name=t.get("name") or "Equipo",
                short_name=t.get("shortName"),
            )
            team_id_by_provider[str(t.get("id"))] = team.id
        db.commit()

        # Players upsert
        player_id_by_provider: dict[str, int] = {}
        for p in players:
            team = (p.get("team") or {}) if isinstance(p.get("team"), dict) else {}
            team_pid = str(team.get("id")) if team.get("id") is not None else None
            team_id = team_id_by_provider.get(team_pid) if team_pid else None
            po = upsert_player(
                db,
                provider=provider,
                provider_player_id=str(p.get("id")),
                name=p.get("name") or "Jugador",
                team_id=team_id,
                position=p.get("position"),
            )
            player_id_by_provider[str(p.get("id"))] = po.id
        db.commit()

        # Fixtures upsert
        for fx in fixtures:
            kickoff_str = fx.get("kickoff")
            kickoff = dt.datetime.fromisoformat(kickoff_str.replace("Z", "+00:00")) if kickoff_str else _now()
            home = fx.get("home") or {}
            away = fx.get("away") or {}
            home_id = team_id_by_provider.get(str(home.get("id")))
            away_id = team_id_by_provider.get(str(away.get("id")))
            if home_id is None or away_id is None:
                continue
            upsert_fixture(
                db,
                provider=provider,
                provider_fixture_id=str(fx.get("id")),
                season_id=season.id,
                round_n=int(fx.get("round") or 1),
                kickoff=kickoff,
                home_team_id=home_id,
                away_team_id=away_id,
                home_goals=fx.get("homeGoals"),
                away_goals=fx.get("awayGoals"),
                status=fx.get("status"),
            )
        db.commit()

        # Standings snapshot (historical)
        snapshot = StandingsSnapshot(season_id=season.id, round=None, as_of=_now())
        db.add(snapshot)
        db.flush()
        for idx, row in enumerate(standings, start=1):
            team = row.get("team") or {}
            team_id = team_id_by_provider.get(str(team.get("id")))
            if team_id is None:
                continue
            db.add(
                StandingsRow(
                    snapshot_id=snapshot.id,
                    team_id=team_id,
                    rank=idx,
                    played=int(row.get("played") or 0),
                    wins=int(row.get("wins") or 0),
                    draws=int(row.get("draws") or 0),
                    losses=int(row.get("losses") or 0),
                    goals_for=int(row.get("goalsFor") or 0),
                    goals_against=int(row.get("goalsAgainst") or 0),
                    points=int(row.get("points") or 0),
                )
            )
        db.commit()

        # Prices snapshot (historical por jornada)
        if round_for_prices is not None:
            for p in players:
                pid = player_id_by_provider.get(str(p.get("id")))
                if pid is None:
                    continue
                price = int(p.get("price") or 0)
                if price <= 0:
                    continue
                existing = db.execute(
                    select(PlayerPrice).where(
                        PlayerPrice.player_id == pid,
                        PlayerPrice.season_id == season.id,
                        PlayerPrice.round == round_for_prices,
                    )
                ).scalar_one_or_none()
                if existing is None:
                    db.add(
                        PlayerPrice(
                            player_id=pid,
                            season_id=season.id,
                            round=round_for_prices,
                            price=price,
                        )
                    )
                else:
                    existing.price = price
            db.commit()

        return {
            "ok": True,
            "synced": {
                "teams": len(teams),
                "players": len(players),
                "fixtures": len(fixtures),
                "standings_rows": len(standings),
                "prices_round": round_for_prices,
            },
        }

