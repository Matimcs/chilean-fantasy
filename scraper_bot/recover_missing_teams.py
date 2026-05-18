"""
Script de recuperación: scrape los equipos que faltan en squads.json.
Usa scrape_team_links_from_standings para obtener todos los URLs
y scrape_squad_for_team para scrapear solo los que faltan.
"""
import sys
import json
from pathlib import Path
from datetime import date

# Ajustar path para importar el módulo
sys.path.insert(0, str(Path(__file__).parent))
from sources.scores365.squads_scraper import (
    scrape_team_links_from_standings,
    scrape_squad_for_team,
)

SQUADS_PATH = Path(__file__).parent / "output" / "squads.json"
STANDINGS_URL = "https://www.365scores.com/es-mx/football/league/first-division-135/standings"
HEADLESS = True
TIMEOUT_MS = 30_000


def main():
    # Cargar squads.json actual
    squads = json.loads(SQUADS_PATH.read_text(encoding="utf-8"))
    existing_urls = {t["team_url"] for t in squads["teams"]}
    print(f"Equipos actuales: {len(existing_urls)}")
    for u in sorted(existing_urls):
        print(f"  {u}")

    # Obtener todos los URLs desde standings
    print("\nObteniendo lista completa desde standings...")
    all_urls = scrape_team_links_from_standings(
        url=STANDINGS_URL, headless=HEADLESS, timeout_ms=TIMEOUT_MS
    )
    print(f"Total URLs encontradas: {len(all_urls)}")

    # Detectar faltantes
    missing = [u for u in all_urls if u not in existing_urls]
    print(f"\nEquipos faltantes: {len(missing)}")
    for u in missing:
        print(f"  {u}")

    if not missing:
        print("No faltan equipos. squads.json está completo.")
        return

    # Scrapear cada equipo faltante
    new_teams = []
    for url in missing:
        print(f"\n{'='*60}")
        print(f"Scrapeando: {url}")
        try:
            result = scrape_squad_for_team(
                team_url=url,
                headless=HEADLESS,
                timeout_ms=TIMEOUT_MS,
                log_fn=lambda msg: print(msg, flush=True),
            )
            print(f"OK: {result['team_title']} — {result['count']} jugadores")
            new_teams.append(result)
        except Exception as e:
            print(f"ERROR: {e}")

    if not new_teams:
        print("\nNo se pudieron scrapear equipos faltantes.")
        return

    # Agregar a squads.json
    squads["teams"].extend(new_teams)
    # Reconstruir lista plana de jugadores
    all_players = []
    for t in squads["teams"]:
        all_players.extend(t.get("players", []))
    squads["players"] = all_players
    squads["teams_count"] = len(squads["teams"])
    squads["players_count"] = len(all_players)
    squads["as_of"] = date.today().isoformat()

    SQUADS_PATH.write_text(
        json.dumps(squads, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n✓ squads.json actualizado: {squads['teams_count']} equipos, {squads['players_count']} jugadores")
    for t in squads["teams"]:
        print(f"  {t['team_title']}: {t['count']} jugadores")


if __name__ == "__main__":
    main()
