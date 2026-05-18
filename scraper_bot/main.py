import argparse
import json
import os
import sys
import signal
from pathlib import Path
from datetime import date
import time

from sources.scores365.standings_scraper import scrape_standings
from sources.scores365.uploader import post_json
from sources.scores365.squads_scraper import scrape_all_squads
from sources.transfermarkt.prices_scraper import scrape_transfermarkt_prices
from sources.scores365.player_minutes_scraper import scrape_player_last30_minutes_by_name
from sources.scores365.player_minutes_scraper import scrape_last_match_minutes


def _parse_date(s: str) -> date:
    y, m, d = [int(x) for x in s.split("-")]
    return date(y, m, d)


def main() -> int:
    parser = argparse.ArgumentParser(prog="scraper_bot")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("standings", help="Scrapea tabla de posiciones (365Scores)")
    p.add_argument(
        "--url",
        default="https://www.365scores.com/es-mx/football/league/first-division-135/standings",
        help="URL standings 365Scores",
    )
    p.add_argument("--out", default="output/standings.json", help="Ruta de salida JSON")
    p.add_argument("--headless", default="true", choices=["true", "false"])
    p.add_argument("--timeout-ms", type=int, default=30000)
    p.add_argument("--simulate-date", default=None, help="YYYY-MM-DD (solo para nombrar salida)")
    p.add_argument("--push-backend", default="false", choices=["true", "false"])
    p.add_argument("--backend-url", default="http://127.0.0.1:8080")
    p.add_argument("--admin-key", default="", help="ADMIN_KEY del backend (solo para ingest)")
    p.add_argument("--retries", type=int, default=3, help="Reintentos al subir al backend")

    p2 = sub.add_parser("squads", help="Scrapea plantillas por equipo (365Scores)")
    p2.add_argument(
        "--standings-url",
        default="https://www.365scores.com/es-mx/football/league/first-division-135/standings",
    )
    p2.add_argument("--out", default="output/squads.json")
    p2.add_argument("--headless", default="true", choices=["true", "false"])
    p2.add_argument("--timeout-ms", type=int, default=45000)
    p2.add_argument("--simulate-date", default=None, help="YYYY-MM-DD")
    p2.add_argument("--push-backend", default="false", choices=["true", "false"])
    p2.add_argument("--backend-url", default="http://127.0.0.1:8080")
    p2.add_argument("--admin-key", default="")
    p2.add_argument("--retries", type=int, default=3)

    p3 = sub.add_parser("tm-prices", help="Scrapea precios de Transfermarkt (Jornada 1)")
    p3.add_argument("--round", type=int, default=1)
    p3.add_argument("--out", default="output/tm_prices_round1.json")
    p3.add_argument("--headless", default="true", choices=["true", "false"])
    p3.add_argument("--timeout-ms", type=int, default=45000)
    p3.add_argument("--limit", type=int, default=40, help="Límite de jugadores (para test)")
    p3.add_argument("--verbose", default="false", choices=["true", "false"])
    p3.add_argument("--progress-every", type=int, default=1, help="Imprime progreso cada N jugadores")
    p3.add_argument("--push-backend", default="false", choices=["true", "false"])
    p3.add_argument("--backend-url", default="http://127.0.0.1:8080")
    p3.add_argument("--admin-key", default="", help="ADMIN_KEY del backend")
    p3.add_argument("--retries", type=int, default=3)

    p4 = sub.add_parser("player-minutes", help="Debug: minutos de últimos partidos (365Scores)")
    p4.add_argument("--team", required=True, help="Nombre del equipo (ej: Colo-Colo)")
    p4.add_argument("--player", required=True, help="Nombre del jugador (ej: Tomás Alarcón)")
    p4.add_argument(
        "--standings-url",
        default="https://www.365scores.com/es-mx/football/league/first-division-135/standings",
    )
    p4.add_argument("--limit", type=int, default=30)
    p4.add_argument("--headless", default="true", choices=["true", "false"])
    p4.add_argument("--timeout-ms", type=int, default=60000)
    p4.add_argument("--out", default="output/player_minutes.json")

    p5 = sub.add_parser("player-minutes-url", help="Minutos últimos partidos desde player_url (365Scores)")
    p5.add_argument("--player-url", required=True)
    p5.add_argument("--limit", type=int, default=5)
    p5.add_argument(
        "--only-match",
        type=int,
        default=0,
        help="Modo test: intenta SOLO el partido N (1-based) del listado. 0 = desactivado.",
    )
    p5.add_argument(
        "--scan-first",
        type=int,
        default=0,
        help="Solo intenta los primeros N partidos del listado (para test). Usa 0 para sin límite.",
    )
    p5.add_argument("--headless", default="true", choices=["true", "false"])
    p5.add_argument("--ui", default="false", choices=["true", "false"], help="Abre navegador visible (más parecido a click humano)")
    p5.add_argument("--slow-mo-ms", type=int, default=200, help="Delay entre acciones en modo UI")
    # Debug opcional (desactivado por defecto)
    p5.add_argument("--pause-on", type=int, default=0, help="Pausa en el partido N (1-based). 0 = sin pausa")
    p5.add_argument("--pause-ms", type=int, default=0, help="Duración de la pausa en ms (0 = sin pausa)")
    p5.add_argument("--timeout-ms", type=int, default=60000)
    p5.add_argument("--verbose", default="false", choices=["true", "false"])
    p5.add_argument("--debug-screens", default="false", choices=["true", "false"])
    p5.add_argument("--out", default="output/player_minutes_url.json")
    p5.add_argument(
        "--pos",
        default="DEL",
        choices=["POR", "DEF", "MED", "DEL"],
        help="Posición para puntaje (POR/DEF/MED/DEL). Ej: Lucas Cepeda = DEL",
    )

    p6 = sub.add_parser("scrape-all-players", help="Scrapea 20 partidos para todos los jugadores de la base de datos")
    p6.add_argument("--database-url", default=None, help="URL de conexión a Supabase (o leer de backend/env)")
    p6.add_argument("--out-dir", default="output/players", help="Directorio donde guardar los JSONs")
    p6.add_argument("--headless", default="true", choices=["true", "false"])
    p6.add_argument("--ui", default="false", choices=["true", "false"])
    p6.add_argument("--slow-mo-ms", type=int, default=200)
    p6.add_argument("--timeout-ms", type=int, default=60000)
    p6.add_argument("--verbose", default="true", choices=["true", "false"])
    p6.add_argument("--limit", type=int, default=20, help="Número de partidos a scrapear por jugador")
    p6.add_argument("--max-players", type=int, default=0, help="Máximo de jugadores a procesar (0 = todos)")
    p6.add_argument("--simple-output", default="false", choices=["true", "false"], help="Modo simple: solo muestra 'N.- Nombre Apellido - $Precio - %Progreso'")

    args = parser.parse_args()

    def _score_from_minutes(m: int) -> int:
        # Regla temporal:
        # - 0 minutos => 0
        # - 1..59 minutos => 1
        # - 60 o más => 2
        try:
            mm = int(m)
        except Exception:
            mm = 0
        if mm <= 0:
            return 0
        return 1 if mm < 60 else 2

    def _goal_points_per_goal(pos: str) -> int:
        pos = (pos or "").upper().strip()
        return {"POR": 10, "DEF": 6, "MED": 5, "DEL": 4}.get(pos, 4)

    def _conceded_goal_penalty(pos: str, goals_conceded: int | None) -> int:
        """
        Goles recibidos (cada 2):
        - Portero/Defensa: -2 cada 2
        - Mediocampista/Delantero: -1 cada 2
        """
        if goals_conceded is None:
            return 0
        try:
            gc = int(goals_conceded)
        except Exception:
            gc = 0
        if gc <= 0:
            return 0
        blocks = gc // 2
        pos = (pos or "").upper().strip()
        per_block = 2 if pos in ("POR", "DEF") else 1
        return -(blocks * per_block)

    def _clean_sheet_bonus(pos: str, minutes: int, goals_conceded: int | None) -> int:
        """
        Portería a cero (solo si jugó >= 60 minutos y el equipo no recibió goles):
        - Portero = +4
        - Defensa = +4
        - Centrocampista = +2
        - Delantero = +0
        """
        try:
            mm = int(minutes)
        except Exception:
            mm = 0
        if mm < 60:
            return 0
        if goals_conceded is None:
            return 0
        try:
            gc = int(goals_conceded)
        except Exception:
            gc = 0
        if gc != 0:
            return 0
        pos = (pos or "").upper().strip()
        return {"POR": 4, "DEF": 4, "MED": 2}.get(pos, 0)

    def _card_penalty(yellow_cards: int, red_cards: int) -> int:
        # Tarjetas:
        # - Amarilla = -1
        # - Roja = -4
        try:
            y = int(yellow_cards)
        except Exception:
            y = 0
        try:
            r = int(red_cards)
        except Exception:
            r = 0
        return -(max(0, y) * 1 + max(0, r) * 4)

    def _missed_penalty_penalty(missed_penalties: int) -> int:
        # Penal fallado = -2 (por cada uno)
        try:
            mp = int(missed_penalties)
        except Exception:
            mp = 0
        return -(max(0, mp) * 2)

    def _saves_points(pos: str, saves: int) -> int:
        """
        Puntos por saves (solo para porteros):
        - 1 punto por cada 2 saves
        """
        pos = (pos or "").upper().strip()
        if pos != "POR":
            return 0
        try:
            s = int(saves)
        except Exception:
            s = 0
        if s <= 0:
            return 0
        # 1 punto por cada 2 saves (división entera)
        return s // 2

    def _possession_recoveries_points(pos: str, possession_recoveries: int) -> int:
        """
        Contribuciones defensivas (Recuperación de la posesión):
        - Defensa = 1 punto por cada 3 recuperaciones
        - Centrocampista = 1 punto por cada 4 recuperaciones
        - Delantero = 1 punto por cada 4 recuperaciones
        - Portero = 0 (no aplica)
        """
        pos = (pos or "").upper().strip()
        if pos == "POR":
            return 0
        try:
            pr = int(possession_recoveries)
        except Exception:
            pr = 0
        if pr <= 0:
            return 0
        # División según posición
        if pos == "DEF":
            return pr // 3
        elif pos in ("MED", "DEL"):
            return pr // 4
        return 0

    if args.cmd == "standings":
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)

        as_of = _parse_date(args.simulate_date) if args.simulate_date else None
        payload = scrape_standings(
            url=args.url,
            headless=args.headless == "true",
            timeout_ms=args.timeout_ms,
            as_of=as_of,
        )

        # Si simulate-date, guardamos en un archivo con sufijo fecha si el user no dio uno explícito.
        if args.simulate_date and args.out.endswith("standings.json"):
            out = out.parent / f"standings_{args.simulate_date}.json"

        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"OK: {out}")

        if args.push_backend == "true":
            if not args.admin_key.strip():
                raise SystemExit("Falta --admin-key para --push-backend true.")
            resp = post_json(
                base_url=args.backend_url,
                admin_key=args.admin_key,
                path="/v1/admin/ingest/standings",
                payload=payload,
                retries=args.retries,
            )
            print("Ingest backend:", json.dumps(resp, ensure_ascii=False))
        return 0

    if args.cmd == "squads":
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        as_of = _parse_date(args.simulate_date) if args.simulate_date else None
        payload = scrape_all_squads(
            standings_url=args.standings_url,
            headless=args.headless == "true",
            timeout_ms=args.timeout_ms,
            as_of=as_of,
        )
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"OK: {out}")
        if args.push_backend == "true":
            if not args.admin_key.strip():
                raise SystemExit("Falta --admin-key para --push-backend true.")
            resp = post_json(
                base_url=args.backend_url,
                admin_key=args.admin_key,
                path="/v1/admin/ingest/squads",
                payload=payload,
                retries=args.retries,
            )
            print("Ingest backend:", json.dumps(resp, ensure_ascii=False))
        return 0

    if args.cmd == "tm-prices":
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = scrape_transfermarkt_prices(
            backend_url=args.backend_url,
            round_n=args.round,
            headless=args.headless == "true",
            timeout_ms=args.timeout_ms,
            limit=args.limit,
            verbose=args.verbose == "true",
            progress_every=max(1, int(args.progress_every)),
        )
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"OK: {out}")

        if args.push_backend == "true":
            if not args.admin_key.strip():
                raise SystemExit("Falta --admin-key para --push-backend true.")
            resp = post_json(
                base_url=args.backend_url,
                admin_key=args.admin_key,
                path="/v1/admin/ingest/prices/transfermarkt",
                payload=payload,
                retries=args.retries,
            )
            print("Ingest backend:", json.dumps(resp, ensure_ascii=False))
        return 0

    if args.cmd == "player-minutes":
        payload = scrape_player_last30_minutes_by_name(
            standings_url=args.standings_url,
            team_name=args.team,
            player_name=args.player,
            headless=args.headless == "true",
            timeout_ms=args.timeout_ms,
            limit=args.limit,
        )
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "player-minutes-url":
        headless = args.headless == "true"
        debug_screens = args.debug_screens == "true"
        if debug_screens and headless:
            print(
                "[player-minutes] Nota: debug-screens funciona en headless, pero si quieres ver la ventana usa --headless false",
                flush=True,
            )
        scan_first = None if int(args.scan_first) <= 0 else int(args.scan_first)
        pos = (args.pos or "DEL").upper().strip()
        # Auto-reintentos en el mismo comando (evita tener que Ctrl+C y re-ejecutar manualmente).
        # Cuando 365Scores se queda en estado "solo 5-6 partidos" bajo automatización, un rerun limpio suele destrabarlo.
        run_retries = 3
        last_err: Exception | None = None
        _out_meta: dict = {}
        for attempt in range(run_retries):
            try:
                matches = scrape_last_match_minutes(
                    player_url=args.player_url,
                    limit=args.limit,
                    headless=headless,
                    ui=args.ui == "true",
                    slow_mo_ms=max(0, int(args.slow_mo_ms)),
                    timeout_ms=args.timeout_ms,
                    verbose=args.verbose == "true",
                    scan_first=scan_first,
                    debug_screens=debug_screens,
                    pause_on=max(0, int(args.pause_on)),
                    pause_ms=max(0, int(args.pause_ms)),
                    return_details=True,
                    only_match_n=max(0, int(args.only_match)),
                    position=pos,
                    player_name=None,  # No disponible en este contexto
                    out_meta=_out_meta,
                )
                last_err = None
                break
            except Exception as e:
                last_err = e
                msg = str(e)
                retryable = (
                    (
                        "Listado de partidos no cargó" in msg
                        or "pocos partidos detectados" in msg
                        or "no cargó el historial" in msg
                    )
                    # No reintentar si el error es por 0 partidos (jugador sin historial)
                    and "se quedó en 0" not in msg
                )
                if attempt < run_retries - 1 and retryable:
                    print(f"[player-minutes] retry {attempt+1}/{run_retries} por error de carga: {msg}", flush=True)
                    time.sleep(1.2)
                    continue
                raise
        if last_err is not None:
            raise last_err
        # matches: lista de dicts {minutes, goals, assists, key_passes, ...}
        scored = []
        total_points = 0
        mins = []
        points = []
        for m in matches:
            minutes = int(m.get("minutes", 0) or 0)
            goals = int(m.get("goals", 0) or 0)
            assists = int(m.get("assists", 0) or 0)
            key_passes = int(m.get("key_passes", 0) or 0)
            goals_conceded = m.get("goals_conceded", None)
            yellow_cards = int(m.get("yellow_cards", 0) or 0)
            red_cards = int(m.get("red_cards", 0) or 0)
            missed_penalties = int(m.get("missed_penalties", 0) or 0)
            saves = int(m.get("saves", 0) or 0)
            possession_recoveries = int(m.get("possession_recoveries", 0) or 0)
            suspended = bool(m.get("suspended", False))
            p_minutes = _score_from_minutes(minutes)
            p_goals = goals * _goal_points_per_goal(pos)
            # Interpretación: cada asistencia = 3 puntos (según "Asistencia con gol = 3")
            p_assists = assists * 3
            p_key = key_passes * 1
            p_conceded = _conceded_goal_penalty(pos, goals_conceded)
            p_clean = _clean_sheet_bonus(pos, minutes, goals_conceded)
            p_cards = _card_penalty(yellow_cards, red_cards)
            p_missed_pen = _missed_penalty_penalty(missed_penalties)
            p_saves = _saves_points(pos, saves)
            p_possession_recoveries = _possession_recoveries_points(pos, possession_recoveries)
            p_total = p_minutes + p_goals + p_assists + p_key + p_conceded + p_clean + p_cards + p_missed_pen + p_saves + p_possession_recoveries
            # Si está suspendido, es 0 puntos para ese partido (override).
            if suspended:
                p_minutes = 0
                p_goals = 0
                p_assists = 0
                p_key = 0
                p_conceded = 0
                p_clean = 0
                p_cards = 0
                p_missed_pen = 0
                p_saves = 0
                p_possession_recoveries = 0
                p_total = 0
            total_points += p_total
            mins.append(minutes)
            points.append(p_total)
            scored.append(
                {
                    **m,
                    "pos": pos,
                    "points_minutes": p_minutes,
                    "points_goals": p_goals,
                    "points_assists": p_assists,
                    "points_key_passes": p_key,
                    "points_conceded_goals": p_conceded,
                    "points_clean_sheet": p_clean,
                    "points_cards": p_cards,
                    "points_missed_penalties": p_missed_pen,
                    "points_saves": p_saves,
                    "points_possession_recoveries": p_possession_recoveries,
                    "points_total": p_total,
                }
            )
        # Precio de mercado = puntos totales * 10000 USD
        market_price_usd = total_points * 10000
        
        payload = {
            "player_url": args.player_url,
            "pos": pos,
            "matches": scored,
            "minutes": mins,
            "points": points,
            "points_total": total_points,
            "market_price_usd": market_price_usd,
            "count": len(scored),
        }
        if _out_meta.get("player_name_full"):
            payload["player_name_full"] = _out_meta["player_name_full"]
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "scrape-all-players":
        # Importar dependencias de DB (solo cuando se necesita)
        try:
            from sqlalchemy import create_engine, select
            from sqlalchemy.orm import Session, sessionmaker
        except ImportError as e:
            print(f"ERROR: Faltan dependencias. Instala: pip install sqlalchemy psycopg[binary] pydantic-settings", flush=True)
            print(f"Error: {e}", flush=True)
            return 1

        # Obtener DATABASE_URL
        database_url = args.database_url
        if not database_url:
            # Intentar leer del backend/env
            backend_env = Path(__file__).parent.parent / "backend" / "env"
            if backend_env.exists():
                with open(backend_env, "r", encoding="utf-8") as f:
                    for line in f:
                        if line.startswith("DATABASE_URL="):
                            database_url = line.split("=", 1)[1].strip()
                            break
        if not database_url:
            print("ERROR: No se encontró DATABASE_URL. Usa --database-url o configúralo en backend/env", flush=True)
            return 1

        # Conectar a la DB
        try:
            engine = create_engine(database_url)
            SessionLocal = sessionmaker(bind=engine)
        except Exception as e:
            print(f"ERROR: No se pudo conectar a la base de datos: {e}", flush=True)
            return 1

        # Importar modelos (necesitamos la ruta del backend)
        backend_path = Path(__file__).parent.parent / "backend"
        sys.path.insert(0, str(backend_path))
        try:
            from app.models import Scores365Player
            from app.db import Base
            # Asegurar que las tablas existan
            Base.metadata.create_all(engine)
        except Exception as e:
            print(f"ERROR: No se pudieron importar los modelos: {e}", flush=True)
            return 1

        # Mapeo de posiciones: ARQ->POR, VOL->MED, DEF->DEF, DEL->DEL
        POSITION_MAP = {
            "ARQ": "POR",
            "POR": "POR",  # passthrough si ya viene normalizado
            "DEF": "DEF",
            "VOL": "MED",
            "MED": "MED",  # por si acaso
            "DEL": "DEL",
        }

        # Obtener todos los jugadores con player_url
        with SessionLocal() as db:
            stmt = select(Scores365Player).where(Scores365Player.player_url.isnot(None))
            players = db.execute(stmt).scalars().all()
            total = len(players)
            if args.max_players > 0:
                players = players[:args.max_players]
                total = min(total, args.max_players)
            print(f"[scrape-all-players] Encontrados {total} jugadores con player_url", flush=True)

        # Crear directorio de salida
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        headless = args.headless == "true"
        verbose = args.verbose == "true"
        ui = args.ui == "true"
        simple_output = args.simple_output == "true"
        
        # En modo simple, desactivar verbose para reducir ruido
        if simple_output:
            verbose = False

        # Manejo de interrupciones (Ctrl+C)
        interrupted = False
        def signal_handler(sig, frame):
            nonlocal interrupted
            interrupted = True
            print(f"\n\n[INTERRUPCIÓN] Proceso cancelado por el usuario. Progreso guardado hasta ahora.", flush=True)
        
        signal.signal(signal.SIGINT, signal_handler)
        if hasattr(signal, 'SIGBREAK'):  # Windows
            signal.signal(signal.SIGBREAK, signal_handler)

        # Procesar cada jugador
        success_count = 0
        error_count = 0
        skipped_count = 0
        for idx, player in enumerate(players, 1):
            if interrupted:
                print(f"\n[INTERRUPCIÓN] Deteniendo procesamiento...", flush=True)
                break

            player_url = player.player_url
            if not player_url:
                continue

            # Mapear posición
            pos_db = (player.position_group or "").upper().strip()
            pos = POSITION_MAP.get(pos_db, "DEL")  # default DEL si no se encuentra

            # Nombre de archivo seguro
            safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in player.name)
            out_file = out_dir / f"{safe_name}_{player.id}.json"

            # Si el archivo ya existe, saltarlo (permite continuar después de cancelar)
            if out_file.exists():
                skipped_count += 1
                if not simple_output:
                    percentage = (idx / total * 100) if total > 0 else 0
                    print(f"[{idx}/{total}] ({percentage:.1f}%) ⊘ Saltado (ya existe): {player.name}", flush=True)
                continue

            # Calcular porcentaje
            percentage = (idx / total * 100) if total > 0 else 0
            if not simple_output:
                print(f"\n[{idx}/{total}] ({percentage:.1f}%) Procesando: {player.name} ({pos}) - {player_url}", flush=True)

            try:
                # Ejecutar scraping (reutilizar lógica de player-minutes-url)
                matches = scrape_last_match_minutes(
                    player_url=player_url,
                    limit=args.limit,
                    headless=headless,
                    ui=ui,
                    slow_mo_ms=max(0, int(args.slow_mo_ms)),
                    timeout_ms=args.timeout_ms,
                    verbose=verbose,
                    scan_first=None,
                    debug_screens=False,
                    pause_on=0,
                    pause_ms=0,
                    return_details=True,
                    only_match_n=0,
                    position=pos,
                    player_name=player.name,
                )

                # Detectar errores (matches con reason="error_modal_required")
                error_matches = [m for m in matches if m.get("reason") == "error_modal_required"]
                
                # Calcular puntos (reutilizar lógica de scoring)
                scored = []
                total_points = 0
                mins = []
                points = []
                for m in matches:
                    minutes = int(m.get("minutes", 0) or 0)
                    goals = int(m.get("goals", 0) or 0)
                    assists = int(m.get("assists", 0) or 0)
                    key_passes = int(m.get("key_passes", 0) or 0)
                    goals_conceded = m.get("goals_conceded", None)
                    yellow_cards = int(m.get("yellow_cards", 0) or 0)
                    red_cards = int(m.get("red_cards", 0) or 0)
                    missed_penalties = int(m.get("missed_penalties", 0) or 0)
                    saves = int(m.get("saves", 0) or 0)
                    possession_recoveries = int(m.get("possession_recoveries", 0) or 0)
                    suspended = bool(m.get("suspended", False))
                    p_minutes = _score_from_minutes(minutes)
                    p_goals = goals * _goal_points_per_goal(pos)
                    p_assists = assists * 3
                    p_key = key_passes * 1
                    p_conceded = _conceded_goal_penalty(pos, goals_conceded)
                    p_clean = _clean_sheet_bonus(pos, minutes, goals_conceded)
                    p_cards = _card_penalty(yellow_cards, red_cards)
                    p_missed_pen = _missed_penalty_penalty(missed_penalties)
                    p_saves = _saves_points(pos, saves)
                    p_possession_recoveries = _possession_recoveries_points(pos, possession_recoveries)
                    p_total = p_minutes + p_goals + p_assists + p_key + p_conceded + p_clean + p_cards + p_missed_pen + p_saves + p_possession_recoveries
                    if suspended:
                        p_minutes = 0
                        p_goals = 0
                        p_assists = 0
                        p_key = 0
                        p_conceded = 0
                        p_clean = 0
                        p_cards = 0
                        p_missed_pen = 0
                        p_saves = 0
                        p_possession_recoveries = 0
                        p_total = 0
                    total_points += p_total
                    mins.append(minutes)
                    points.append(p_total)
                    scored.append(
                        {
                            **m,
                            "pos": pos,
                            "points_minutes": p_minutes,
                            "points_goals": p_goals,
                            "points_assists": p_assists,
                            "points_key_passes": p_key,
                            "points_conceded_goals": p_conceded,
                            "points_clean_sheet": p_clean,
                            "points_cards": p_cards,
                            "points_missed_penalties": p_missed_pen,
                            "points_saves": p_saves,
                            "points_possession_recoveries": p_possession_recoveries,
                            "points_total": p_total,
                        }
                    )

                market_price_usd = total_points * 10000
                payload = {
                    "player_id": player.id,
                    "player_name": player.name,
                    "player_url": player_url,
                    "pos": pos,
                    "pos_db": pos_db,
                    "matches": scored,
                    "minutes": mins,
                    "points": points,
                    "points_total": total_points,
                    "market_price_usd": market_price_usd,
                    "count": len(scored),
                }

                out_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
                
                # Si hay errores, guardarlos en players_error/
                if error_matches:
                    error_dir = Path("scraper_bot/output/players_error")
                    error_dir.mkdir(parents=True, exist_ok=True)
                    error_file = error_dir / f"{player.name.replace(' ', '_')}_{player.id}_errors.json"
                    error_payload = {
                        "player_id": player.id,
                        "player_name": player.name,
                        "player_url": player_url,
                        "pos": pos,
                        "error_matches": error_matches,
                        "error_count": len(error_matches),
                    }
                    error_file.write_text(json.dumps(error_payload, ensure_ascii=False, indent=2), encoding="utf-8")
                    if not simple_output:
                        print(f"⚠️  {len(error_matches)} error(es) detectado(s) - guardado en: {error_file}", flush=True)
                
                percentage = (idx / total * 100) if total > 0 else 0
                
                if simple_output:
                    # Formato simple: "N.- Nombre Apellido - $Precio - %Progreso"
                    # Separar nombre y apellido (asumir que el último espacio separa nombre de apellido)
                    name_parts = player.name.strip().split()
                    if len(name_parts) >= 2:
                        nombre = " ".join(name_parts[:-1])
                        apellido = name_parts[-1]
                    else:
                        nombre = player.name
                        apellido = ""
                    
                    precio_str = f"${market_price_usd:,}"
                    porcentaje_str = f"{percentage:.1f}%"
                    print(f"{idx}.- {nombre} {apellido} - {precio_str} - {porcentaje_str}", flush=True)
                else:
                    print(f"[{idx}/{total}] ({percentage:.1f}%) ✓ Guardado: {out_file} (puntos: {total_points}, precio: ${market_price_usd:,} USD)", flush=True)
                success_count += 1

            except Exception as e:
                error_count += 1
                percentage = (idx / total * 100) if total > 0 else 0
                # Filtrar errores de callbacks asíncronos de Playwright (no son críticos)
                error_msg = str(e)
                is_playwright_callback_error = (
                    "CancelledError" in error_msg or
                    "TargetClosedError" in error_msg or
                    "asyncio" in error_msg
                )
                
                if not simple_output:
                    if is_playwright_callback_error:
                        # Estos errores son warnings, no errores críticos
                        print(f"[{idx}/{total}] ({percentage:.1f}%) ⚠ WARNING con {player.name}: Error de callback de Playwright (puede ignorarse)", flush=True)
                    else:
                        print(f"[{idx}/{total}] ({percentage:.1f}%) ✗ ERROR con {player.name}: {e}", flush=True)
                else:
                    # En modo simple, también mostrar errores pero de forma simple
                    name_parts = player.name.strip().split()
                    if len(name_parts) >= 2:
                        nombre = " ".join(name_parts[:-1])
                        apellido = name_parts[-1]
                    else:
                        nombre = player.name
                        apellido = ""
                    porcentaje_str = f"{percentage:.1f}%"
                    if is_playwright_callback_error:
                        print(f"{idx}.- {nombre} {apellido} - WARNING - {porcentaje_str}", flush=True)
                    else:
                        print(f"{idx}.- {nombre} {apellido} - ERROR - {porcentaje_str}", flush=True)
                if verbose and not is_playwright_callback_error:
                    import traceback
                    traceback.print_exc()

        print(f"\n[scrape-all-players] Completado: {success_count} exitosos, {error_count} errores, {skipped_count} saltados", flush=True)
        if interrupted:
            remaining = total - (success_count + error_count + skipped_count)
            print(f"[scrape-all-players] Proceso interrumpido. Quedan {remaining} jugadores por procesar.", flush=True)
            print(f"[scrape-all-players] Para continuar, ejecuta el mismo comando nuevamente (los completados se saltarán automáticamente).", flush=True)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())

