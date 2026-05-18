from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException

from ...sync import sync_all
from ...settings import settings

router = APIRouter(prefix="/admin/sync")


def _require_admin(x_admin_key: str | None) -> None:
    if not settings.admin_key.strip():
        raise HTTPException(
            status_code=412,
            detail="ADMIN_KEY no configurada en backend/env.",
        )
    if not x_admin_key or x_admin_key.strip() != settings.admin_key:
        raise HTTPException(status_code=401, detail="No autorizado.")


def _client() -> ApiSportsClient:
    if not settings.apisports_key.strip():
        raise HTTPException(status_code=412, detail="APISPORTS_KEY no configurada.")
    return ApiSportsClient(
        api_key=settings.apisports_key,
        season=settings.apisports_season,
        league_id=settings.apisports_league_id,
    )


@router.post("/dry-run")
async def dry_run(x_admin_key: str | None = Header(default=None)):
    """
    Prueba el acceso a API-Sports sin tocar DB.
    """
    _require_admin(x_admin_key)
    client = _client()
    teams = await client.teams()
    players = await client.players(page=1)
    fixtures = await client.fixtures(next_n=5)
    standings = await client.standings()
    return {
        "ok": True,
        "sample": {
            "teams": len(teams),
            "players_page_1": len(players),
            "fixtures_next_5": len(fixtures),
            "standings_rows": len(standings),
        },
    }


@router.get("/debug")
async def debug_info(x_admin_key: str | None = Header(default=None)):
    """
    Diagnóstico: muestra ligas disponibles en Chile, leagueId resuelto y conteos.
    """
    _require_admin(x_admin_key)
    client = _client()
    leagues = await client.leagues_chile()
    resolved = await client.resolve_chile_league_id()
    teams = await client.teams()
    players = await client.players(page=1)
    return {
        "ok": True,
        "season": settings.apisports_season,
        "resolvedLeagueId": resolved,
        "leaguesChile": leagues[:25],
        "counts": {"teams": len(teams), "players_page_1": len(players)},
        "hint": "Si counts=0, prueba cambiar APISPORTS_SEASON (ej. 2025/2024) o fija APISPORTS_LEAGUE_ID.",
    }


@router.post("/all")
async def sync_everything(
    players_pages: int = 2,
    next_fixtures: int = 60,
    round_for_prices: int | None = None,
    x_admin_key: str | None = Header(default=None),
):
    """
    Sincroniza datos al DB (histórico):
    - equipos
    - jugadores (paginado)
    - fixtures (próximos N)
    - snapshot de standings
    - snapshot de precios por jornada (si round_for_prices está presente)
    """
    _require_admin(x_admin_key)
    return await sync_all(
        players_pages=players_pages,
        next_fixtures=next_fixtures,
        round_for_prices=round_for_prices,
    )

