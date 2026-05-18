#!/usr/bin/env python3
"""
Chilean Fantasy League — Panel de Administración Web
Ejecutar: python admin_server.py [--port 5050] [--database-url postgresql://...]
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# ── Auto-install Flask ─────────────────────────────────────────────────────────
try:
    from flask import Flask, Response, jsonify, request
except ImportError:
    print("Instalando Flask...", flush=True)
    subprocess.check_call([sys.executable, "-m", "pip", "install", "flask"], stdout=subprocess.DEVNULL)
    from flask import Flask, Response, jsonify, request

from sqlalchemy import create_engine, select, delete, func, text
from sqlalchemy.orm import sessionmaker

# ── Paths ──────────────────────────────────────────────────────────────────────
ROOT = Path(__file__).parent
BACKEND_PATH = ROOT.parent / "backend"
OUT_DIR = ROOT / "output" / "players"
MAIN_PY = ROOT / "main.py"
sys.path.insert(0, str(BACKEND_PATH))

# ── Args ───────────────────────────────────────────────────────────────────────
parser = argparse.ArgumentParser(description="Chilean Fantasy Admin Panel")
parser.add_argument("--port", type=int, default=5050)
parser.add_argument("--database-url", default=None, dest="database_url")
parser.add_argument("--debug", action="store_true")
args = parser.parse_args()

# ── DATABASE_URL ───────────────────────────────────────────────────────────────
DATABASE_URL = args.database_url
if not DATABASE_URL:
    env_file = BACKEND_PATH / "env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("DATABASE_URL="):
                DATABASE_URL = line.split("=", 1)[1].strip()
                break
if not DATABASE_URL:
    DATABASE_URL = f"sqlite:///{BACKEND_PATH / 'data' / 'db.sqlite3'}"
    print(f"[admin] ⚠️  Sin DATABASE_URL, usando SQLite: {DATABASE_URL}")

# ── DB ─────────────────────────────────────────────────────────────────────────
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine)

def get_db():
    return SessionLocal()

# ── Importar modelos ───────────────────────────────────────────────────────────
try:
    from app.models import Scores365Player
    MODELS_OK = True
except Exception as e:
    MODELS_OK = False
    print(f"[admin] ⚠️  No se pudieron cargar modelos: {e}")

# ── Helpers ────────────────────────────────────────────────────────────────────
POSITION_MAP = {"ARQ": "POR", "POR": "POR", "DEF": "DEF", "VOL": "MED", "MED": "MED", "DEL": "DEL"}

# Correcciones de nombres de equipos (slug → nombre correcto)
_TEAM_NAME_CORRECTIONS: dict[str, str] = {
    "Deportes Concepcion":  "Deportes Concepción",
    "Everton De Vina":      "Everton de Viña del Mar",
    "Nublense":             "Ñublense",
    "O Higgins":            "O'Higgins",
    "U. Catolica":          "U. Católica",
    "U. De Concepcion":     "U. de Concepción",
    "Universidad De Chile": "Universidad de Chile",
}

def team_name_from_url(url: str | None) -> str:
    if not url:
        return "—"
    m = re.search(r'/team/([^/?#]+)', url)
    if not m:
        return "—"
    slug = re.sub(r'-\d+(/.*)?$', '', m.group(1))
    raw = slug.replace('-', ' ').title()
    return _TEAM_NAME_CORRECTIONS.get(raw, raw)

def safe_filename(name: str) -> str:
    return "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in name)

def json_path_for(player_id: int) -> Path | None:
    hits = list(OUT_DIR.glob(f"*_{player_id}.json"))
    return hits[0] if hits else None

def read_player_json(player_id: int) -> dict | None:
    p = json_path_for(player_id)
    if not p:
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None

BASE_PRICE_USD = 200_000   # Precio base (neutro = 0 pts). Los puntos suman encima.
PRICE_PER_POINT = 10_000  # Cada punto vale 10K adicionales sobre la base

def calc_price(pts: int) -> int:
    """200K base + 10K por cada punto. Nunca baja de 200K."""
    return max(BASE_PRICE_USD, BASE_PRICE_USD + pts * PRICE_PER_POINT)

def stats_from_json(data: dict | None) -> dict:
    if not data:
        return {"points_total": 0, "avg_points": 0, "market_price_usd": 0, "count": 0}
    matches = data.get("matches") or []
    pts = sum(int(m.get("points_total") or 0) for m in matches)
    count = len(matches)
    price = calc_price(pts)  # Siempre recalculado desde pts, ignorando valor almacenado
    return {
        "points_total": pts,
        "avg_points": round(pts / count, 2) if count else 0,
        "market_price_usd": price,
        "count": count,
    }

def player_to_dict(p, include_matches=False) -> dict:
    data = read_player_json(p.id)
    stats = stats_from_json(data)
    j_path = json_path_for(p.id)
    last_scraped = None
    if j_path:
        last_scraped = datetime.fromtimestamp(j_path.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    d = {
        "id": p.id,
        "name": p.name,
        "position": POSITION_MAP.get(p.position_group or "", p.position_group or "—"),
        "position_raw": p.position_group or "",
        "team": team_name_from_url(p.squad_url or p.team_url),
        "player_url": p.player_url,
        "photo_url": p.photo_url,
        "shirt_number": p.shirt_number,
        "nationality": p.nationality,
        "has_data": data is not None,
        "last_scraped": last_scraped,
        **stats,
    }
    if include_matches:
        d["matches"] = (data or {}).get("matches", [])
    return d

# ── Flask ──────────────────────────────────────────────────────────────────────
app = Flask(__name__)

# ── API ────────────────────────────────────────────────────────────────────────

BLACKLIST_PATH      = ROOT / "output" / "coaches_blacklist.json"
HISTORY_PATH        = ROOT / "output" / "squads_history.json"
NAME_CORRECTIONS_PATH = ROOT / "output" / "name_corrections.json"


def _load_name_corrections() -> dict[int, str]:
    """Carga el mapa player_id → nombre correcto desde name_corrections.json."""
    if not NAME_CORRECTIONS_PATH.exists():
        return {}
    try:
        raw = json.loads(NAME_CORRECTIONS_PATH.read_text(encoding="utf-8"))
        return {int(k): v for k, v in raw.items()}
    except Exception:
        return {}


def _apply_name_correction(pid: int, candidate_name: str) -> str:
    """Devuelve el nombre corregido si existe en name_corrections, o candidate_name si no."""
    corrections = _load_name_corrections()
    return corrections.get(pid, candidate_name)
RESULTS_API_URL = (
    "https://webws.365scores.com/web/games/results/"
    "?appTypeId=5&langId=29&timezoneName=America%2FSantiago&userCountryId=28&competitions=135"
)


def _fetch_recent_matches() -> list[dict]:
    """Llama la API de resultados de 365scores. Retorna lista de partidos terminados."""
    try:
        req = urllib.request.Request(
            RESULTS_API_URL,
            headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return [g for g in (data.get("games") or []) if g.get("statusText") == "Finalizado"]
    except Exception:
        return []


def _team_id_from_url(url: str) -> int | None:
    """Extrae el ID numérico del final de una URL de equipo. ej: .../colo-colo-1239 → 1239"""
    m = re.search(r"-(\d+)/?$", (url or "").rstrip("/"))
    return int(m.group(1)) if m else None


def _team_last_scraped(team_id: int, squad_player_ids: list[int]) -> datetime | None:
    """
    Retorna el datetime del último scrape de un equipo:
    máximo scraped_at de sus jugadores (o mtime si no hay campo).
    """
    latest: datetime | None = None
    for pid in squad_player_ids:
        jf = json_path_for(pid)
        if not jf:
            continue
        # Intentar campo scraped_at primero
        try:
            d = json.loads(jf.read_text(encoding="utf-8"))
            sat = d.get("scraped_at")
            if sat:
                dt = datetime.fromisoformat(sat)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                if latest is None or dt > latest:
                    latest = dt
                continue
        except Exception:
            pass
        # Fallback: mtime del archivo
        try:
            mtime = jf.stat().st_mtime
            dt = datetime.fromtimestamp(mtime, tz=timezone.utc)
            if latest is None or dt > latest:
                latest = dt
        except Exception:
            pass
    return latest


def _squads_snapshot(squads_path: Path) -> dict:
    """Extrae un snapshot {player_id: {name, team}} y set de equipos del squads.json actual."""
    if not squads_path.exists():
        return {"players": {}, "teams": set()}
    try:
        sq = json.loads(squads_path.read_text(encoding="utf-8"))
        players = {}
        teams = set()
        for team in (sq.get("teams") or []):
            tname = team_name_from_url(team.get("team_url", ""))
            teams.add(tname)
            for pl in (team.get("players") or []):
                m = re.search(r"-(\d+)$", (pl.get("player_url") or "").rstrip("/"))
                if m:
                    players[int(m.group(1))] = {"name": pl.get("name", "?"), "team": tname}
        return {"players": players, "teams": teams}
    except Exception:
        return {"players": {}, "teams": set()}


def _squads_diff(before: dict, after: dict) -> dict:
    """Calcula diff entre dos snapshots."""
    bp, ap = before["players"], after["players"]
    bt, at = before["teams"],   after["teams"]

    added_ids   = set(ap) - set(bp)
    removed_ids = set(bp) - set(ap)

    # Detectar traspasos: mismo ID, distinto equipo
    transfers = []
    for pid in set(bp) & set(ap):
        if bp[pid]["team"] != ap[pid]["team"]:
            transfers.append({"name": ap[pid]["name"],
                              "from": bp[pid]["team"], "to": ap[pid]["team"]})

    return {
        "players_added":   [ap[i] for i in sorted(added_ids)],
        "players_removed": [bp[i] for i in sorted(removed_ids)],
        "transfers":       transfers,
        "teams_added":     sorted(at - bt),
        "teams_removed":   sorted(bt - at),
        "total_before":    len(bp),
        "total_after":     len(ap),
    }


def _append_history(entry: dict):
    """Añade una entrada al historial de scrapes."""
    try:
        history = []
        if HISTORY_PATH.exists():
            history = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
        history.insert(0, entry)        # más reciente primero
        history = history[:50]          # máximo 50 entradas
        HISTORY_PATH.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass

def _load_blacklist() -> set[int]:
    """Carga la lista negra de IDs bloqueados (entrenadores, staff, etc.)."""
    try:
        if BLACKLIST_PATH.exists():
            data = json.loads(BLACKLIST_PATH.read_text(encoding="utf-8"))
            return set(int(x) for x in data.get("blocked_ids", []))
    except Exception:
        pass
    return set()

def _save_blacklist(blocked_ids: set[int], names: dict | None = None):
    """Guarda la lista negra."""
    existing = {}
    try:
        if BLACKLIST_PATH.exists():
            existing = json.loads(BLACKLIST_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass
    existing_names = existing.get("names", {})
    if names:
        existing_names.update({str(k): v for k, v in names.items()})
    data = {
        "blocked_ids": sorted(blocked_ids),
        "names": existing_names,
    }
    BLACKLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    BLACKLIST_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _squad_team_lookup() -> dict:
    """Construye un dict {player_id: team_name} desde squads.json."""
    lookup: dict = {}
    squads_path = ROOT / "output" / "squads.json"
    if not squads_path.exists():
        return lookup
    try:
        sq = json.loads(squads_path.read_text(encoding="utf-8"))
        for team in (sq.get("teams") or []):
            tname = team_name_from_url(team.get("team_url", ""))
            for pl in (team.get("players") or []):
                purl = pl.get("player_url", "")
                m = re.search(r"-(\d+)$", purl.rstrip("/"))
                if m:
                    lookup[int(m.group(1))] = tname
    except Exception:
        pass
    return lookup


def _players_from_jsons() -> list[dict]:
    """Lee jugadores desde los JSONs locales cuando la BD no está disponible."""
    result = []
    if not OUT_DIR.exists():
        return result
    squad_lookup = _squad_team_lookup()
    seen = set()
    for jf in sorted(OUT_DIR.glob("*.json")):
        try:
            d = json.loads(jf.read_text(encoding="utf-8"))
            pid = d.get("player_id")
            if not pid or pid in seen:
                continue
            seen.add(pid)
            stats = stats_from_json(d)
            last_scraped = datetime.fromtimestamp(jf.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            # squad_lookup es la fuente de verdad más reciente (squads.json actualizado).
            # El campo "team" del JSON puede estar desactualizado si el jugador se traspasó.
            team = squad_lookup.get(pid) or d.get("team") or "—"
            # Actualizar el JSON si el equipo cambió, para mantener consistencia
            if pid in squad_lookup and d.get("team") != squad_lookup[pid]:
                try:
                    d["team"] = squad_lookup[pid]
                    jf.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
                except Exception:
                    pass
            result.append({
                "id": pid,
                "name": d.get("player_name", f"Jugador {pid}"),
                "position": d.get("pos", "—"),
                "position_raw": d.get("pos", ""),
                "team": team,
                "player_url": d.get("player_url"),
                "photo_url": None,
                "shirt_number": None,
                "nationality": None,
                "has_data": True,
                "last_scraped": last_scraped,
                **stats,
            })
        except Exception:
            pass
    return result

@app.route("/api/players")
def api_players():
    # Intento 1: BD
    if MODELS_OK:
        try:
            db = get_db()
            rows = db.execute(select(Scores365Player)).scalars().all()
            result = [player_to_dict(p) for p in rows]
            db.close()
            return jsonify(result)
        except Exception:
            pass  # caer al fallback
    # Intento 2: SQLite local
    if MODELS_OK:
        sqlite_path = BACKEND_PATH / "data" / "db.sqlite3"
        if sqlite_path.exists():
            try:
                local_engine = create_engine(f"sqlite:///{sqlite_path}")
                local_db = sessionmaker(bind=local_engine)()
                rows = local_db.execute(select(Scores365Player)).scalars().all()
                result = [player_to_dict(p) for p in rows]
                local_db.close()
                return jsonify(result)
            except Exception:
                pass
    # Intento 3: JSONs locales
    return jsonify(_players_from_jsons())

@app.route("/api/players/<int:pid>")
def api_player_detail(pid):
    # Intento 1: BD
    if MODELS_OK:
        try:
            db = get_db()
            p = db.execute(select(Scores365Player).where(Scores365Player.id == pid)).scalar_one_or_none()
            db.close()
            if p:
                return jsonify(player_to_dict(p, include_matches=True))
        except Exception:
            pass
    # Intento 2: SQLite
    if MODELS_OK:
        sqlite_path = BACKEND_PATH / "data" / "db.sqlite3"
        if sqlite_path.exists():
            try:
                local_engine = create_engine(f"sqlite:///{sqlite_path}")
                local_db = sessionmaker(bind=local_engine)()
                p = local_db.execute(select(Scores365Player).where(Scores365Player.id == pid)).scalar_one_or_none()
                local_db.close()
                if p:
                    return jsonify(player_to_dict(p, include_matches=True))
            except Exception:
                pass
    # Intento 3: JSON local
    j = json_path_for(pid)
    if j:
        try:
            d = json.loads(j.read_text(encoding="utf-8"))
            stats = stats_from_json(d)
            last_scraped = datetime.fromtimestamp(j.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            return jsonify({
                "id": pid,
                "name": d.get("player_name", f"Jugador {pid}"),
                "position": d.get("pos", "—"),
                "team": "—",
                "player_url": d.get("player_url"),
                "photo_url": None,
                "shirt_number": None,
                "nationality": None,
                "has_data": True,
                "last_scraped": last_scraped,
                "matches": d.get("matches", []),
                **stats,
            })
        except Exception as e:
            return jsonify({"error": str(e)}), 500
    return jsonify({"error": "No encontrado"}), 404

@app.route("/api/players/<int:pid>", methods=["DELETE"])
def api_delete_player(pid):
    json_only = request.args.get("json_only", "false").lower() == "true"
    json_deleted = False
    db_deleted   = False
    db_err       = None

    # 1. Borrar JSON (siempre, sin importar el estado de la BD)
    j = json_path_for(pid)
    if j and j.exists():
        try:
            j.unlink()
            json_deleted = True
        except Exception as e:
            return jsonify({"error": f"No se pudo borrar el JSON: {e}"}), 500

    # 2. Borrar de BD si corresponde
    if not json_only and MODELS_OK:
        try:
            db = get_db()
            db.execute(delete(Scores365Player).where(Scores365Player.id == pid))
            db.commit()
            db.close()
            db_deleted = True
        except Exception as e:
            db_err = str(e)

    # Si no había JSON ni registro en BD, devolver 404
    if not json_deleted and not db_deleted and not db_err:
        return jsonify({"error": "No encontrado"}), 404

    return jsonify({"ok": True, "json_deleted": json_deleted, "db_deleted": db_deleted,
                    "db_error": db_err})

@app.route("/api/players/<int:pid>/scrape/stream")
def api_scrape_player(pid):
    """SSE: re-scrapea un jugador individual."""
    if not MODELS_OK:
        def _err():
            yield f"data: {json.dumps('[ERROR] Modelos no disponibles')}\n\n"
            yield f"data: {json.dumps('__DONE__')}\n\n"
        return Response(_err(), content_type="text/event-stream")

    try:
        db = get_db()
        p = db.execute(select(Scores365Player).where(Scores365Player.id == pid)).scalar_one_or_none()
        db.close()
    except Exception as e:
        p = None

    if not p or not p.player_url:
        def _err():
            yield f"data: {json.dumps('[ERROR] Jugador no encontrado o sin player_url')}\n\n"
            yield f"data: {json.dumps('__DONE__')}\n\n"
        return Response(_err(), content_type="text/event-stream")

    limit = request.args.get("limit", "20")
    pos = POSITION_MAP.get(p.position_group or "", "DEL")
    player_name = p.name
    player_url = p.player_url

    # Borrar JSON anterior para que se regenere
    old_path = json_path_for(pid)
    if old_path and old_path.exists():
        old_path.unlink()

    cmd = [
        sys.executable, str(MAIN_PY), "player-minutes-url",
        "--player-url", player_url,
        "--limit", limit,
        "--pos", pos,
        "--verbose", "false",
    ]

    def generate():
        yield f"data: {json.dumps(f'▶ Scrapeando {player_name} ({pos}) — {limit} partidos...')}\n\n"
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, bufsize=1, encoding="utf-8", errors="replace", cwd=str(ROOT)
        )
        stdout_lines = []
        for line in proc.stdout:
            line = line.rstrip()
            stdout_lines.append(line)
            # Mostrar líneas que no sean parte del JSON final (evitar spam de llaves/indent)
            stripped = line.strip()
            is_json_fragment = stripped in ("{", "}") or stripped.startswith('"') or stripped.startswith("}")
            if line and not is_json_fragment:
                yield f"data: {json.dumps(line)}\n\n"

        # Stderr también
        stderr = proc.stderr.read()
        if stderr.strip():
            for ln in stderr.strip().splitlines():
                yield f"data: {json.dumps('[stderr] ' + ln)}\n\n"

        proc.wait()

        # Parsear JSON multilínea del output (main.py usa indent=2)
        full_out = "\n".join(stdout_lines)
        result_json = None
        try:
            result_json = json.loads(full_out.strip())
        except Exception:
            pass
        if result_json is None:
            try:
                i0 = full_out.index("{")
                i1 = full_out.rindex("}")
                if i1 > i0:
                    result_json = json.loads(full_out[i0:i1 + 1])
            except Exception:
                pass

        if result_json:
            # Guardar JSON en output/players/
            # Preferir nombre completo extraído de la página; reusar path existente para evitar duplicados
            _best_name = result_json.get("player_name_full") or player_name
            _existing_path = json_path_for(pid)
            # Si el nombre resultante es abreviado o tiene U+FFFD, conservar el nombre ya guardado
            if re.match(r"^[A-Za-z]\.", _best_name) or "�" in _best_name:
                _prev = read_player_json(pid)
                _prev_name = (_prev or {}).get("player_name", "")
                if _prev_name and not re.match(r"^[A-Za-z]\.", _prev_name) and "�" not in _prev_name:
                    _best_name = _prev_name
            # Aplicar corrección manual si existe (siempre tiene prioridad)
            _best_name = _apply_name_correction(pid, _best_name)
            out_file = _existing_path if _existing_path else OUT_DIR / f"{safe_filename(_best_name)}_{pid}.json"
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            out_data = {
                "player_id": pid,
                "player_name": _best_name,
                "player_url": player_url,
                "pos": pos,
                "matches": result_json.get("matches", []),
                "points_total": result_json.get("points_total", 0),
                "market_price_usd": result_json.get("market_price_usd", 0),
                "count": result_json.get("count", 0),
                "scraped_at": datetime.now(timezone.utc).isoformat(),
            }
            out_file.write_text(json.dumps(out_data, ensure_ascii=False, indent=2), encoding="utf-8")
            stats = stats_from_json(out_data)
            saved_msg = f"Guardado: {stats['count']} partidos, {stats['points_total']} puntos, ${stats['market_price_usd']:,}"
            yield f"data: {json.dumps('OK ' + saved_msg)}\n\n"
            yield f"data: {json.dumps({'type': 'result', **stats})}\n\n"
        else:
            yield f"data: {json.dumps('⚠️ No se encontró JSON en el output del scraper')}\n\n"

        yield f"data: {json.dumps('__DONE__')}\n\n"

    return Response(generate(), content_type="text/event-stream",
                    headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})

def _ev(obj) -> str:
    """Serializa un evento SSE."""
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"

@app.route("/api/launch-app", methods=["POST"])
def api_launch_app():
    """Lanza la app Flutter de Windows en una nueva consola."""
    bat = ROOT.parent / "run_windows.bat"
    if not bat.exists():
        return jsonify({"ok": False, "error": f"No se encontró {bat}"}), 404
    try:
        import subprocess as _sp
        _sp.Popen(
            ["cmd", "/c", "start", "", str(bat)],
            cwd=str(bat.parent),
            creationflags=_sp.CREATE_NEW_CONSOLE,
            close_fds=True,
        )
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/scrape-all/stream")
def api_scrape_all():
    """SSE: itera jugadores directamente (sin subprocess de scrape-all-players)."""
    limit      = request.args.get("limit", "20")
    max_p      = int(request.args.get("max_players", "0") or "0")
    skip_exist = request.args.get("skip_existing", "true") == "true"
    # team_ids: filtro opcional para scrapear solo jugadores de ciertos equipos (IDs numéricos)
    # Formato: ?team_ids=1239,1244  — fuerza re-scrape aunque ya exista JSON
    _team_ids_raw = request.args.get("team_ids", "").strip()
    filter_team_ids: set[int] = set()
    if _team_ids_raw:
        for _t in _team_ids_raw.split(","):
            try:
                filter_team_ids.add(int(_t.strip()))
            except ValueError:
                pass
    if filter_team_ids:
        skip_exist = False   # siempre re-scrapear cuando hay filtro de equipos
    # Modo incremental: solo scrapeea el último partido y hace merge en el JSON existente.
    # Se activa automáticamente cuando hay filtro de equipos (re-scrape post-partido).
    latest_only = bool(filter_team_ids)

    def generate():
        # ── Obtener lista de jugadores (BD → SQLite → JSONs) ──────────────────
        players = []   # lista de dicts: {id, name, player_url, pos}
        source_label = ""

        # Intento 1: BD configurada (Supabase o lo que sea)
        if MODELS_OK:
            try:
                db = get_db()
                rows = db.execute(
                    select(Scores365Player).where(Scores365Player.player_url.isnot(None))
                ).scalars().all()
                db.close()
                players = [{"id": p.id, "name": p.name, "player_url": p.player_url,
                            "pos": POSITION_MAP.get(p.position_group or "", "DEL")}
                           for p in rows]
                source_label = "base de datos"
            except Exception as e:
                yield _ev({"type": "line", "text": f"[BD] Sin conexion: {str(e)[:80]}"})
                yield _ev({"type": "line", "text": "[BD] Intentando SQLite local..."})

        # Intento 2: SQLite local
        if not players:
            sqlite_path = BACKEND_PATH / "data" / "db.sqlite3"
            if sqlite_path.exists() and MODELS_OK:
                try:
                    local_engine = create_engine(f"sqlite:///{sqlite_path}")
                    local_session = sessionmaker(bind=local_engine)
                    db2 = local_session()
                    rows2 = db2.execute(
                        select(Scores365Player).where(Scores365Player.player_url.isnot(None))
                    ).scalars().all()
                    db2.close()
                    players = [{"id": p.id, "name": p.name, "player_url": p.player_url,
                                "pos": POSITION_MAP.get(p.position_group or "", "DEL")}
                               for p in rows2]
                    source_label = "SQLite local"
                    yield _ev({"type": "line", "text": f"[BD] Usando SQLite local: {sqlite_path}"})
                except Exception as e2:
                    yield _ev({"type": "line", "text": f"[BD] SQLite falló: {str(e2)[:60]}"})

        # Intento 3: output/squads.json — fuente de verdad del plantel completo
        # (SIEMPRE se prefiere sobre los JSONs de resultados, que solo tienen los ya scrapeados)
        if not players:
            squads_path = ROOT / "output" / "squads.json"
            if squads_path.exists():
                yield _ev({"type": "line", "text": "[BD] Leyendo jugadores desde squads.json..."})
                try:
                    sq = json.loads(squads_path.read_text(encoding="utf-8"))
                    blacklisted_ids = _load_blacklist()
                    seen_ids_sq: set = set()
                    skipped_coaches = 0
                    for team in (sq.get("teams") or []):
                        tname = team_name_from_url(team.get("team_url", ""))
                        for pl in (team.get("players") or []):
                            # Sin position_detail → vino del related-entities-widget (cuerpo técnico)
                            if not pl.get("position_detail"):
                                skipped_coaches += 1
                                continue
                            pos_detail = pl["position_detail"].lower()
                            _pd_norm = pos_detail.replace("é","e").replace("ó","o").replace("í","i").replace("á","a").replace("ú","u")
                            _STAFF_FILTER = ("entrenador","tecnico","asistente","preparador","coordinador","utilero","kinesiolog","medico","dt ")
                            if any(kw in pos_detail or kw in _pd_norm for kw in _STAFF_FILTER):
                                skipped_coaches += 1
                                continue
                            purl_ = pl.get("player_url")
                            if not purl_:
                                continue
                            m_id = re.search(r"-(\d+)$", purl_.rstrip("/"))
                            if not m_id:
                                continue
                            pid_ = int(m_id.group(1))
                            if pid_ in seen_ids_sq:
                                continue
                            if pid_ in blacklisted_ids:
                                skipped_coaches += 1
                                continue
                            seen_ids_sq.add(pid_)
                            raw_pos = (pl.get("position_group") or "DEL").upper()
                            pos_mapped = POSITION_MAP.get(raw_pos, "DEL")
                            players.append({
                                "id": pid_,
                                "name": pl.get("name", f"Jugador {pid_}"),
                                "player_url": purl_,
                                "pos": pos_mapped,
                                "team": tname,
                            })
                    source_label = f"squads.json ({len(players)} jugadores, {skipped_coaches} cuerpo técnico omitido)"
                    yield _ev({"type": "line", "text": f"[squads] {source_label}"})
                except Exception as e:
                    yield _ev({"type": "line", "text": f"[squads] Error leyendo squads.json: {e}"})

        # Intento 4 (último recurso): JSONs ya scrapeados en output/players/
        # Solo si no hay ninguna otra fuente disponible
        if not players and OUT_DIR.exists():
            yield _ev({"type": "line", "text": "[BD] Último recurso: lista desde archivos JSON locales..."})
            seen_ids: set = set()
            for jf in sorted(OUT_DIR.glob("*.json")):
                try:
                    d = json.loads(jf.read_text(encoding="utf-8"))
                    pid_  = d.get("player_id")
                    purl_ = d.get("player_url")
                    if pid_ and purl_ and pid_ not in seen_ids:
                        seen_ids.add(pid_)
                        players.append({
                            "id": pid_,
                            "name": d.get("player_name", f"Jugador {pid_}"),
                            "player_url": purl_,
                            "pos": d.get("pos", "DEL"),
                            "team": d.get("team", "—"),
                        })
                except Exception:
                    pass
            if players:
                source_label = f"archivos JSON ({len(players)} encontrados)"

        if not players:
            yield _ev({"type": "error", "text": "No se encontraron jugadores. Usa 'Actualizar Planteles' primero para generar squads.json"})
            yield _ev({"type": "done", "success": 0, "skipped": 0, "errors": 0, "total_elapsed_s": 0})
            return

        yield _ev({"type": "line", "text": f"Fuente: {source_label}"})

        # ── Filtro por equipos (para re-scrape post-partido) ─────────────────
        if filter_team_ids:
            # Extraer team_id desde la URL del equipo o el campo team
            def _pid_team_id(p: dict) -> int | None:
                # Buscar en squads.json el team_url del jugador
                return _team_id_from_url(p.get("team_url", ""))

            # Para cada jugador, verificar si su equipo está en filter_team_ids
            # El campo "team_url" viene del squads.json si está disponible
            # Fallback: extraer desde el player_url (mismo ID de equipo no disponible ahí)
            # Construimos mapa pid → team_id desde squads.json
            _squad_pid_team: dict[int, int] = {}
            try:
                _sq = json.loads((ROOT / "output" / "squads.json").read_text(encoding="utf-8"))
                for _t in (_sq.get("teams") or []):
                    _tid = _team_id_from_url(_t.get("team_url", ""))
                    if not _tid:
                        continue
                    for _pl in (_t.get("players") or []):
                        _m = re.search(r"-(\d+)$", (_pl.get("player_url") or "").rstrip("/"))
                        if _m:
                            _squad_pid_team[int(_m.group(1))] = _tid
            except Exception:
                pass

            players = [p for p in players if _squad_pid_team.get(p["id"]) in filter_team_ids]
            yield _ev({"type": "line", "text":
                f"Filtro por equipos {sorted(filter_team_ids)}: {len(players)} jugadores a re-scrapear"})

        if max_p > 0:
            players = players[:max_p]

        # ── Pre-escaneo: separar los que se van a scrapear de los que se saltan ──
        # Re-scrapear si:
        #   - No tiene JSON
        #   - Tiene JSON con menos partidos que el límite Y el último scrape usó un límite
        #     menor al actual (scraped_with_limit < limit). Si scraped_with_limit == limit
        #     y count < limit, significa que ese es su máximo disponible → no re-scrapear.
        no_json_count      = 0
        few_matches_count  = 0
        to_scrape   = []
        pre_skipped = []

        for p in players:
            path = json_path_for(p["id"])
            if not path:
                no_json_count += 1
                to_scrape.append(p)
            elif skip_exist:
                existing = read_player_json(p["id"])
                n = len((existing or {}).get("matches", []))
                stored_limit = int((existing or {}).get("scraped_with_limit", 0))
                if n < int(limit) and stored_limit < int(limit):
                    # Scrapeado con límite menor → puede haber más partidos disponibles
                    few_matches_count += 1
                    to_scrape.append(p)
                else:
                    pre_skipped.append(p)
            else:
                to_scrape.append(p)

        total_all    = len(players)
        total_scrape = len(to_scrape)
        pre_skip_cnt = len(pre_skipped)

        yield _ev({"type": "start", "total": total_scrape, "total_all": total_all,
                   "pre_skipped": pre_skip_cnt, "no_json": no_json_count,
                   "few_matches": few_matches_count, "limit": limit, "skip_existing": skip_exist})

        success_count = 0
        error_count   = 0
        elapsed_times = []
        wall_start    = time.time()

        for idx, p in enumerate(to_scrape, 1):
            pos  = p["pos"]
            pid  = p["id"]
            name = p["name"]
            purl = p["player_url"]

            # ── Iniciar scrape del jugador ────────────────────────────────────
            yield _ev({"type": "player_start", "id": pid, "name": name,
                       "pos": pos, "idx": idx, "total": total_scrape})

            # Modo incremental: solo el partido más reciente (--only-match 1),
            # pero solo si el jugador ya tiene JSON previo. Si no tiene, scrapeamos
            # todo para no dejarlo con un solo partido.
            _has_existing = bool(read_player_json(pid))
            if latest_only and _has_existing:
                proc_timeout = 180   # 3 min max por jugador (solo 1 partido)
                cmd = [
                    sys.executable, str(MAIN_PY), "player-minutes-url",
                    "--player-url", purl,
                    "--limit", "1",
                    "--only-match", "1",
                    "--pos", pos,
                    "--verbose", "false",
                ]
            else:
                # timeout escala con el nº de partidos pedidos: ~20s/partido + 2 min de overhead
                proc_timeout = min(720, int(limit) * 20 + 120)
                cmd = [
                    sys.executable, str(MAIN_PY), "player-minutes-url",
                    "--player-url", purl,
                    "--limit", limit,
                    "--pos", pos,
                    "--verbose", "false",
                ]

            t0 = time.time()
            stdout_lines = []
            stderr_lines = []
            try:
                proc = subprocess.Popen(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, encoding="utf-8", errors="replace", cwd=str(ROOT)
                )
                # Esperar con heartbeats cada 25s para mantener la conexión SSE viva.
                # proc.communicate() bloquea el hilo y sin yields la conexión se cae.
                import threading as _threading
                _result = {}
                def _run():
                    try:
                        _result["out"], _result["err"] = proc.communicate(timeout=proc_timeout)
                    except subprocess.TimeoutExpired:
                        _result["timeout"] = True
                    except Exception as _ex:
                        _result["exc"] = _ex
                _t = _threading.Thread(target=_run, daemon=True)
                _t.start()
                _deadline = time.time() + proc_timeout
                while _t.is_alive():
                    _t.join(timeout=25)
                    if _t.is_alive():
                        yield _ev({"type": "ping"})  # mantiene SSE vivo
                        if time.time() > _deadline + 30:
                            break  # failsafe: matar si se pasa demasiado

                if _result.get("timeout") or (not _result.get("out") and _t.is_alive()):
                    try:
                        proc.kill()
                        subprocess.run(
                            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                            capture_output=True, timeout=5
                        )
                        proc.wait(timeout=5)
                    except Exception:
                        pass
                    elapsed_s = round(time.time() - t0, 1)
                    yield _ev({"type": "player_error", "id": pid, "name": name,
                               "idx": idx, "total": total_scrape, "elapsed_s": elapsed_s,
                               "reason": f"timeout ({proc_timeout}s)"})
                    error_count += 1
                    continue
                if _result.get("exc"):
                    yield _ev({"type": "player_error", "id": pid, "name": name,
                               "idx": idx, "total": total_scrape,
                               "elapsed_s": round(time.time()-t0, 1),
                               "reason": str(_result["exc"])})
                    error_count += 1
                    continue
                out = _result.get("out", "")
                err = _result.get("err", "")
                stdout_lines = out.strip().splitlines()
                stderr_lines = err.strip().splitlines()
            except Exception as e:
                yield _ev({"type": "player_error", "id": pid, "name": name,
                           "idx": idx, "total": total_scrape, "elapsed_s": round(time.time()-t0, 1),
                           "reason": str(e)})
                error_count += 1
                continue

            elapsed = round(time.time() - t0, 1)
            elapsed_times.append(elapsed)

            # ── Parsear JSON del output ──────────────────────────────────────
            # main.py imprime el JSON con indent=2 (multilínea), así que buscamos
            # el bloque completo entre el primer { y el último } del stdout.
            result_json = None
            try:
                result_json = json.loads(out.strip())
            except Exception:
                pass
            if result_json is None:
                try:
                    i0 = out.index("{")
                    i1 = out.rindex("}")
                    if i1 > i0:
                        result_json = json.loads(out[i0:i1 + 1])
                except Exception:
                    pass

            # pct y ETA basados solo en los jugadores reales a scrapear
            processed = success_count + error_count + 1
            remaining = total_scrape - processed
            avg = sum(elapsed_times) / len(elapsed_times) if elapsed_times else elapsed
            eta_s = int(remaining * avg) if elapsed_times else None
            pct = round(processed / total_scrape * 100, 1) if total_scrape else 100.0

            if result_json:
                # Usar nombre completo extraído de la página si está disponible
                full_name = result_json.get("player_name_full") or name
                # Si el nombre resultante es abreviado o tiene U+FFFD, conservar el nombre
                # ya guardado en el JSON existente (evita regresión a nombre malo)
                _existing_path = json_path_for(pid)
                if re.match(r"^[A-Za-z]\.", full_name) or "�" in full_name:
                    _prev = read_player_json(pid)
                    _prev_name = (_prev or {}).get("player_name", "")
                    if _prev_name and not re.match(r"^[A-Za-z]\.", _prev_name) and "�" not in _prev_name:
                        full_name = _prev_name
                # Aplicar corrección manual si existe (siempre tiene prioridad)
                full_name = _apply_name_correction(pid, full_name)
                out_file = _existing_path if _existing_path else OUT_DIR / f"{safe_filename(full_name)}_{pid}.json"
                OUT_DIR.mkdir(parents=True, exist_ok=True)
                new_matches = result_json.get("matches", [])

                if latest_only and _has_existing and new_matches:
                    # ── Modo incremental: merge del último partido en el JSON existente ──
                    new_match = new_matches[0]
                    existing = read_player_json(pid) or {}
                    existing_matches = existing.get("matches", [])
                    existing_hrefs = {m.get("match_href") for m in existing_matches}

                    if new_match.get("match_href") in existing_hrefs:
                        # El partido ya estaba registrado → skip
                        stats = stats_from_json(existing)
                        yield _ev({"type": "skip", "id": pid, "name": name,
                                   "idx": idx, "total": total_scrape,
                                   "processed": processed, "pct": pct, **stats})
                        # No cuenta como error ni como éxito; ajustar contadores
                        elapsed_times.append(elapsed)
                        continue

                    # Prepend nuevo partido y trim al límite original del JSON
                    stored_limit = existing.get("count") or int(limit)
                    updated_matches = [new_match] + existing_matches
                    if len(updated_matches) > max(int(limit), stored_limit):
                        updated_matches = updated_matches[:max(int(limit), stored_limit)]

                    out_data = {
                        **existing,
                        "player_id": pid, "player_name": full_name,
                        "player_url": purl, "pos": pos,
                        "team": p.get("team", existing.get("team", "—")),
                        "matches": updated_matches,
                        "scraped_with_limit": existing.get("scraped_with_limit", int(limit)),
                        "scraped_at": datetime.now(timezone.utc).isoformat(),
                    }
                else:
                    # ── Modo completo: reemplaza el JSON entero ──
                    out_data = {
                        "player_id": pid, "player_name": full_name,
                        "player_url": purl, "pos": pos,
                        "team": p.get("team", "—"),
                        "matches": new_matches,
                        "scraped_with_limit": int(limit),
                        "scraped_at": datetime.now(timezone.utc).isoformat(),
                    }

                out_file.write_text(json.dumps(out_data, ensure_ascii=False, indent=2), encoding="utf-8")
                stats = stats_from_json(out_data)
                success_count += 1
                yield _ev({"type": "player_done", "id": pid, "name": full_name, "pos": pos,
                           "idx": idx, "total": total_scrape, "processed": processed, "pct": pct,
                           "elapsed_s": elapsed, "avg_s": round(avg, 1), "eta_s": eta_s,
                           **stats})
            else:
                err_detail = "no_json"
                for src in (stderr_lines, stdout_lines):
                    for ln in reversed(src):
                        ln = ln.strip()
                        if ln and not ln.startswith("{"):
                            err_detail = ln[:120]
                            break
                    if err_detail != "no_json":
                        break
                error_count += 1
                yield _ev({"type": "player_error", "id": pid, "name": name,
                           "idx": idx, "total": total_scrape, "processed": processed, "pct": pct,
                           "elapsed_s": elapsed, "eta_s": eta_s, "reason": err_detail})

        total_elapsed = round(time.time() - wall_start, 1)
        yield _ev({"type": "done", "success": success_count, "skipped": pre_skip_cnt,
                   "errors": error_count, "total_elapsed_s": total_elapsed})

    return Response(generate(), content_type="text/event-stream",
                    headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})

@app.route("/api/squads/teams")
def api_squads_teams():
    """Devuelve la lista de equipos desde squads.json con conteo de jugadores."""
    squads_path = ROOT / "output" / "squads.json"
    if not squads_path.exists():
        return jsonify([])
    try:
        sq = json.loads(squads_path.read_text(encoding="utf-8"))
        result = []
        for team in (sq.get("teams") or []):
            turl = team.get("team_url", "")
            result.append({
                "team_url": turl,
                "name": team_name_from_url(turl),
                "player_count": len(team.get("players", [])),
                "squad_url": team.get("squad_url", turl.rstrip("/") + "/squad"),
            })
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/squads/team/stream")
def api_squads_team_stream():
    """SSE: re-scrapea un solo equipo y actualiza squads.json."""
    team_url = request.args.get("team_url", "").strip()
    if not team_url:
        def _err():
            yield _ev({"type": "done", "ok": False, "text": "Falta parámetro team_url"})
        return Response(_err(), content_type="text/event-stream",
                        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})

    def generate():
        import threading, queue as _queue
        team_name = team_name_from_url(team_url)
        yield _ev({"type": "line", "text": f"[squad] Scrapeando plantel de {team_name}..."})

        log_q: _queue.Queue = _queue.Queue()
        result_box = {}

        def _run():
            try:
                from sources.scores365.squads_scraper import scrape_squad_for_team
                res = scrape_squad_for_team(
                    team_url=team_url,
                    headless=True,
                    timeout_ms=30_000,
                    log_fn=lambda msg: log_q.put(("log", msg)),
                )
                result_box["result"] = res
            except Exception as e:
                result_box["error"] = e
            finally:
                log_q.put(("done", None))

        t = threading.Thread(target=_run, daemon=True)
        t.start()

        # Consumir logs en tiempo real hasta que el thread termine
        while True:
            try:
                kind, payload = log_q.get(timeout=60)
            except _queue.Empty:
                yield _ev({"type": "line", "text": "[squad] (sin respuesta — timeout interno)"})
                break
            if kind == "log":
                yield _ev({"type": "line", "text": payload})
            elif kind == "done":
                break

        t.join(timeout=5)

        if "error" in result_box:
            yield _ev({"type": "line", "text": f"[squad] ERROR: {result_box['error']}"})
            yield _ev({"type": "done", "ok": False, "text": f"Error: {result_box['error']}"})
            return

        result = result_box.get("result", {})
        players = result.get("players", [])
        yield _ev({"type": "line",
                   "text": f"[squad] OK {team_name}: {len(players)} jugadores encontrados"})

        # Filtrar blacklist
        blacklisted = _load_blacklist()
        before = len(players)
        players = [p for p in players
                   if not any(True for m in [re.search(r"-(\d+)$", (p.get("player_url") or "").rstrip("/"))]
                              if m and int(m.group(1)) in blacklisted)]
        if len(players) < before:
            yield _ev({"type": "line",
                       "text": f"[squad] Filtrados {before - len(players)} entrenadores (blacklist)"})

        # Actualizar squads.json
        squads_path = ROOT / "output" / "squads.json"
        try:
            snapshot_before = _squads_snapshot(squads_path)

            if squads_path.exists():
                sq = json.loads(squads_path.read_text(encoding="utf-8"))
            else:
                sq = {"source": "365scores", "kind": "squads", "teams": [], "players": []}

            # Reemplazar o insertar el equipo
            teams = sq.get("teams") or []
            replaced = False
            for i, t in enumerate(teams):
                if t.get("team_url", "").rstrip("/") == team_url.rstrip("/"):
                    teams[i] = {**result, "players": players, "count": len(players)}
                    replaced = True
                    break
            if not replaced:
                teams.append({**result, "players": players, "count": len(players)})
            sq["teams"] = teams

            # Reconstruir lista global
            all_players = [p for t in teams for p in t.get("players", [])]
            sq["players"] = all_players
            sq["players_count"] = len(all_players)
            squads_path.write_text(json.dumps(sq, ensure_ascii=False, indent=2), encoding="utf-8")

            # Historial
            snapshot_after = _squads_snapshot(squads_path)
            diff = _squads_diff(snapshot_before, snapshot_after)
            _append_history({
                "date": datetime.now().isoformat(timespec="seconds"),
                "type": "team",
                "team": team_name,
                **diff,
            })

            # Log del diff
            if diff["players_added"]:
                yield _ev({"type": "line", "text": f"[squad] +{len(diff['players_added'])} jugadores nuevos: " +
                           ", ".join(p["name"] for p in diff["players_added"][:5]) +
                           ("..." if len(diff["players_added"]) > 5 else "")})
            if diff["players_removed"]:
                yield _ev({"type": "line", "text": f"[squad] -{len(diff['players_removed'])} jugadores eliminados: " +
                           ", ".join(p["name"] for p in diff["players_removed"][:5]) +
                           ("..." if len(diff["players_removed"]) > 5 else "")})
            if diff["transfers"]:
                yield _ev({"type": "line", "text": f"[squad] {len(diff['transfers'])} traspasos detectados"})

            yield _ev({"type": "line",
                       "text": f"[squad] squads.json actualizado ({len(all_players)} jugadores totales)"})
            yield _ev({"type": "done", "ok": True,
                       "text": f"{team_name}: {len(players)} jugadores guardados",
                       "player_count": len(players)})
        except Exception as e:
            yield _ev({"type": "line", "text": f"[squad] Error guardando: {e}"})
            yield _ev({"type": "done", "ok": False, "text": f"Error guardando: {e}"})

    return Response(generate(), content_type="text/event-stream",
                    headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})


@app.route("/api/squads/history")
def api_squads_history():
    if not HISTORY_PATH.exists():
        return jsonify([])
    try:
        return jsonify(json.loads(HISTORY_PATH.read_text(encoding="utf-8")))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/squads/info")
def api_squads_info():
    """Devuelve info del squads.json actual."""
    squads_path = ROOT / "output" / "squads.json"
    if not squads_path.exists():
        return jsonify({"exists": False})
    try:
        sq = json.loads(squads_path.read_text(encoding="utf-8"))
        _STAFF_KWS = ("entrenador", "tecnico", "técnico", "asistente", "preparador",
                      "entrenamiento", "coordinador", "utilero", "kinesiolog", "medico", "dt ")
        total_players = 0
        for team in (sq.get("teams") or []):
            for pl in (team.get("players") or []):
                pd = (pl.get("position_detail") or "").lower()
                pd_norm = pd.replace("é","e").replace("ó","o").replace("í","i").replace("á","a").replace("ú","u")
                if not any(kw in pd or kw in pd_norm for kw in _STAFF_KWS):
                    total_players += 1
        mtime = datetime.fromtimestamp(squads_path.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        return jsonify({"exists": True, "teams": len(sq.get("teams") or []),
                        "players": total_players, "updated": mtime})
    except Exception as e:
        return jsonify({"exists": True, "error": str(e)})

@app.route("/api/squads/stream")
def api_squads_stream():
    """SSE: ejecuta 'squads' para re-scrapear todos los planteles."""
    def generate():
        squads_path = ROOT / "output" / "squads.json"
        snapshot_before = _squads_snapshot(squads_path)

        yield _ev({"type": "line", "text": "Iniciando scrape de planteles..."})
        cmd = [sys.executable, str(MAIN_PY), "squads",
               "--out", str(squads_path),
               "--headless", "true"]
        try:
            env = os.environ.copy()
            env["PYTHONIOENCODING"] = "utf-8"
            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", cwd=str(ROOT),
                bufsize=1, env=env
            )
            for line in proc.stdout:
                line = line.rstrip()
                if line:
                    yield _ev({"type": "line", "text": line})
            proc.wait(timeout=1800)  # 30 min máx para 16 equipos
            if proc.returncode == 0:
                teams_before_count = len(snapshot_before["teams"])
                try:
                    sq = json.loads(squads_path.read_text(encoding="utf-8"))
                    teams_after_count = len(sq.get("teams") or [])
                except Exception:
                    teams_after_count = 0

                # Filtrar blacklist del resultado del scrape completo
                try:
                    _blacklisted = _load_blacklist()
                    if _blacklisted:
                        _bl_removed = 0
                        for _t in (sq.get("teams") or []):
                            _filtered = []
                            for _p in (_t.get("players") or []):
                                _m = re.search(r"-(\d+)$", (_p.get("player_url") or "").rstrip("/"))
                                if _m and int(_m.group(1)) in _blacklisted:
                                    _bl_removed += 1
                                else:
                                    _filtered.append(_p)
                            _t["players"] = _filtered
                            _t["count"] = len(_filtered)
                        if _bl_removed:
                            # Reconstruir lista global y guardar
                            _all_pl = [_p for _t in (sq.get("teams") or []) for _p in _t.get("players", [])]
                            sq["players"] = _all_pl
                            sq["players_count"] = len(_all_pl)
                            squads_path.write_text(json.dumps(sq, ensure_ascii=False, indent=2), encoding="utf-8")
                            yield _ev({"type": "line",
                                       "text": f"[squads] Filtrados {_bl_removed} entrenadores (blacklist) de squads.json"})
                except Exception as _ble:
                    yield _ev({"type": "line", "text": f"[squads] Advertencia blacklist: {_ble}"})

                # Verificar integridad: si faltan equipos, NO hacer cleanup ni historial
                scrape_complete = teams_after_count >= max(teams_before_count, 1)
                if not scrape_complete:
                    yield _ev({"type": "line", "text":
                        f"[squads] ADVERTENCIA: scrape incompleto ({teams_after_count} equipos vs {teams_before_count} anteriores). "
                        f"Cleanup y historial omitidos para evitar pérdida de datos."})
                else:
                    # Cleanup: borrar JSONs solo si el scrape fue completo
                    try:
                        if squads_path.exists() and OUT_DIR.exists():
                            squad_ids: set = set()
                            # Construir set de IDs actuales en squads
                            for _team in (sq.get("teams") or []):
                                for _pl in (_team.get("players") or []):
                                    _m = re.search(r"-(\d+)$", (_pl.get("player_url") or "").rstrip("/"))
                                    if _m:
                                        squad_ids.add(int(_m.group(1)))
                            deleted_names = []
                            for jf in list(OUT_DIR.glob("*.json")):
                                try:
                                    _d = json.loads(jf.read_text(encoding="utf-8"))
                                    _pid = _d.get("player_id")
                                    if _pid and _pid not in squad_ids:
                                        deleted_names.append(_d.get("player_name", str(_pid)))
                                        jf.unlink()
                                except Exception:
                                    pass
                            if deleted_names:
                                yield _ev({"type": "line", "text": f"[squads] Eliminados {len(deleted_names)} jugadores que ya no están en planteles: {', '.join(deleted_names)}"})
                            else:
                                yield _ev({"type": "line", "text": "[squads] Ningún jugador scrapeado fue removido del plantel."})
                    except Exception as _ce:
                        yield _ev({"type": "line", "text": f"[squads] Advertencia cleanup: {_ce}"})

                    # Calcular diff y guardar historial solo si scrape completo
                    try:
                        snapshot_after = _squads_snapshot(squads_path)
                        diff = _squads_diff(snapshot_before, snapshot_after)
                        _append_history({
                            "date": datetime.now().isoformat(timespec="seconds"),
                            "type": "full",
                            "team": None,
                            **diff,
                        })
                        if diff["players_added"]:
                            yield _ev({"type": "line", "text": f"[squads] +{len(diff['players_added'])} jugadores nuevos"})
                        if diff["players_removed"]:
                            yield _ev({"type": "line", "text": f"[squads] -{len(diff['players_removed'])} jugadores eliminados"})
                        if diff["transfers"]:
                            yield _ev({"type": "line", "text": f"[squads] {len(diff['transfers'])} traspasos detectados"})
                    except Exception:
                        pass

                # Leer resultado
                try:
                    info_r = api_squads_info()
                    info = json.loads(info_r.get_data())
                    yield _ev({"type": "done", "ok": True,
                               "text": f"Planteles actualizados: {info.get('teams',0)} equipos, {info.get('players',0)} jugadores"})
                except Exception:
                    yield _ev({"type": "done", "ok": True, "text": "Planteles actualizados"})
            else:
                yield _ev({"type": "done", "ok": False, "text": f"❌ Error (código {proc.returncode})"})
        except Exception as e:
            yield _ev({"type": "done", "ok": False, "text": f"❌ Error: {e}"})

    return Response(generate(), content_type="text/event-stream",
                    headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})

def _rich_stats_from_players(players: list[dict]) -> dict:
    """Calcula estadísticas enriquecidas desde una lista de jugadores con datos."""
    priced  = [p for p in players if p.get("market_price_usd") and p["market_price_usd"] > 0]
    scored  = [p for p in players if p.get("points_total") and p["points_total"] > 0]
    by_pos: dict = {}
    by_team: dict = {}
    for p in players:
        pos  = p.get("position_raw") or p.get("position") or "—"
        team = p.get("team") or "—"
        by_pos[pos]   = by_pos.get(pos, 0) + 1
        by_team[team] = by_team.get(team, 0) + 1

    most_expensive = max(priced, key=lambda x: x["market_price_usd"], default=None)
    top_scorer     = max(scored, key=lambda x: x["points_total"], default=None)
    avg_price      = int(sum(p["market_price_usd"] for p in priced) / len(priced)) if priced else 0
    total_value    = sum(p["market_price_usd"] for p in priced)
    avg_points     = round(sum(p["points_total"] for p in scored) / len(scored), 1) if scored else 0

    # Por posición: valor promedio
    by_pos_avg: dict = {}
    for pos in set(p.get("position_raw") or "—" for p in players):
        pp = [p for p in priced if (p.get("position_raw") or "—") == pos]
        if pp:
            by_pos_avg[pos] = int(sum(x["market_price_usd"] for x in pp) / len(pp))

    # Equipo ideal 4-3-3: mejor jugador por precio en cada posición
    _IDEAL_SLOTS = [("POR", 1), ("DEF", 4), ("MED", 3), ("DEL", 3)]
    _POS_ALIASES = {
        "POR": {"POR", "ARQ"},
        "DEF": {"DEF"},
        "MED": {"MED", "VOL"},
        "DEL": {"DEL"},
    }
    ideal_team: dict = {}
    ideal_cost = 0
    for _pos, _n in _IDEAL_SLOTS:
        _aliases = _POS_ALIASES[_pos]
        _candidates = sorted(
            [p for p in players if (p.get("position_raw") or p.get("position", "")).upper() in _aliases],
            key=lambda x: x.get("market_price_usd", 0), reverse=True
        )[:_n]
        ideal_team[_pos] = [
            {"name": p["name"], "team": p.get("team", "—"),
             "price": p.get("market_price_usd", 0), "points": p.get("points_total", 0)}
            for p in _candidates
        ]
        ideal_cost += sum(p.get("market_price_usd", 0) for p in _candidates)

    return {
        "by_position":       by_pos,
        "by_team":           by_team,
        "most_expensive":    {"name": most_expensive["name"], "price": most_expensive["market_price_usd"],
                              "team": most_expensive.get("team","—"), "pos": most_expensive.get("position","—")} if most_expensive else None,
        "top_scorer":        {"name": top_scorer["name"], "points": top_scorer["points_total"],
                              "team": top_scorer.get("team","—"), "pos": top_scorer.get("position","—")} if top_scorer else None,
        "avg_price_usd":     avg_price,
        "total_value_usd":   total_value,
        "avg_points":        avg_points,
        "players_with_data": len(players),
        "players_priced":    len(priced),
        "by_pos_avg_price":  by_pos_avg,
        "ideal_team":        ideal_team,
        "ideal_cost":        ideal_cost,
    }


def _field_coverage_stats() -> list[dict]:
    """Analiza cobertura de cada campo estadístico en todos los JSONs de jugadores."""
    STAT_FIELDS = [
        ("minutes",              "Minutos jugados"),
        ("goals",                "Goles"),
        ("assists",              "Asistencias"),
        ("key_passes",           "Pases clave"),
        ("saves",                "Atajadas"),
        ("possession_recoveries","Recuperaciones"),
        ("goals_conceded",       "Goles recibidos"),
        ("yellow_cards",         "Tarjetas amarillas"),
        ("red_cards",            "Tarjetas rojas"),
        ("missed_penalties",     "Penales fallados"),
        ("penalties_saved",      "Penales atajados"),
        ("suspended",            "Suspendido"),
    ]
    players_dir = ROOT / "output" / "players"
    if not players_dir.exists():
        return []

    nonzero: dict[str, int] = {f: 0 for f, _ in STAT_FIELDS}
    total_matches = 0
    total_players = 0

    for jf in players_dir.glob("*.json"):
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
            matches = data.get("matches") or []
            if not matches:
                continue
            total_players += 1
            total_matches += len(matches)
            for m in matches:
                for field, _ in STAT_FIELDS:
                    v = m.get(field)
                    try:
                        if v is not None and float(v) != 0:
                            nonzero[field] += 1
                    except (TypeError, ValueError):
                        if v:
                            nonzero[field] += 1
        except Exception:
            pass

    result = []
    for field, label in STAT_FIELDS:
        n = nonzero.get(field, 0)
        pct = round(n / total_matches * 100, 1) if total_matches else 0
        result.append({
            "field": field,
            "label": label,
            "nonzero": n,
            "total_matches": total_matches,
            "pct": pct,
        })
    return result


@app.route("/api/stats")
def api_stats():
    try:
        json_files = list(OUT_DIR.glob("*.json")) if OUT_DIR.exists() else []
        result = {
            "total_players": 0,
            "json_count": len(json_files),
            "by_position": {},
            "db_ok": MODELS_OK,
            "source": "db",
        }
        db_ok = False
        # Intento 1: BD configurada
        if MODELS_OK:
            try:
                db = get_db()
                result["total_players"] = db.execute(
                    select(func.count()).select_from(Scores365Player)
                ).scalar() or 0
                for pos, cnt in db.execute(
                    select(Scores365Player.position_group, func.count()).group_by(Scores365Player.position_group)
                ):
                    result["by_position"][pos or "—"] = cnt
                db.close()
                db_ok = True
            except Exception:
                pass
        # Intento 2: SQLite local
        if not db_ok and MODELS_OK:
            sqlite_path = BACKEND_PATH / "data" / "db.sqlite3"
            if sqlite_path.exists():
                try:
                    local_engine = create_engine(f"sqlite:///{sqlite_path}")
                    local_db = sessionmaker(bind=local_engine)()
                    result["total_players"] = local_db.execute(
                        select(func.count()).select_from(Scores365Player)
                    ).scalar() or 0
                    for pos, cnt in local_db.execute(
                        select(Scores365Player.position_group, func.count()).group_by(Scores365Player.position_group)
                    ):
                        result["by_position"][pos or "—"] = cnt
                    local_db.close()
                    db_ok = True
                    result["source"] = "sqlite"
                except Exception:
                    pass
        # Siempre enriquecer con stats calculadas desde los JSONs locales
        players_json = _players_from_jsons()
        if not db_ok:
            # total_players = plantel completo desde squads.json (no solo los scrapeados)
            squads_total = 0
            squads_path = ROOT / "output" / "squads.json"
            if squads_path.exists():
                try:
                    sq = json.loads(squads_path.read_text(encoding="utf-8"))
                    for team in (sq.get("teams") or []):
                        for pl in (team.get("players") or []):
                            pd_ = (pl.get("position_detail") or "").lower()
                            pd_norm_ = pd_.replace("é","e").replace("ó","o").replace("í","i").replace("á","a").replace("ú","u")
                            _SF = ("entrenador","tecnico","técnico","asistente","preparador","coordinador","utilero","kinesiolog","medico","dt ")
                            if not any(kw in pd_ or kw in pd_norm_ for kw in _SF):
                                squads_total += 1
                except Exception:
                    pass
            result["total_players"] = squads_total if squads_total > 0 else len(players_json)
            result["source"] = "json"
        result.update(_rich_stats_from_players(players_json))
        result["field_coverage"] = _field_coverage_stats()
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/teams")
def api_teams():
    """Devuelve lista de equipos con sus jugadores y valor total."""
    try:
        players = _players_from_jsons()
        teams: dict = {}
        for p in players:
            team = p.get("team") or "—"
            if team not in teams:
                teams[team] = {"name": team, "players": [], "total_value": 0,
                               "total_points": 0, "player_count": 0}
            teams[team]["players"].append({
                "id":    p["id"], "name": p["name"],
                "pos":   p.get("position","—"),
                "price": p.get("market_price_usd", 0),
                "pts":   p.get("points_total", 0),
                "avg":   round(p.get("avg_points", 0), 1),
            })
            teams[team]["total_value"]  += p.get("market_price_usd", 0) or 0
            teams[team]["total_points"] += p.get("points_total", 0) or 0
            teams[team]["player_count"] += 1
        # Ordenar equipos por valor total desc
        result = sorted(teams.values(), key=lambda t: t["total_value"], reverse=True)
        # Ordenar jugadores de cada equipo por precio desc
        for t in result:
            t["players"].sort(key=lambda p: p["price"] or 0, reverse=True)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/players/<int:pid>/delete-json", methods=["DELETE"])
def api_delete_json(pid):
    """Solo borra el JSON local (sin tocar la BD)."""
    j = json_path_for(pid)
    if j and j.exists():
        j.unlink()
        return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "No existe"})

@app.route("/api/players/<int:pid>/block-coach", methods=["POST"])
def api_block_coach(pid):
    """Marca un jugador como entrenador/bloqueado: elimina su JSON y lo añade a la blacklist."""
    name = (request.get_json(force=True) or {}).get("name", f"ID {pid}")
    # Añadir a blacklist
    bl = _load_blacklist()
    bl.add(pid)
    _save_blacklist(bl, {pid: name})
    # Eliminar JSON scrapeado si existe
    j = json_path_for(pid)
    deleted_json = False
    if j and j.exists():
        j.unlink()
        deleted_json = True
    # Eliminar de squads.json
    removed_squads = False
    sq_path = ROOT / "output" / "squads.json"
    if sq_path.exists():
        try:
            sq = json.loads(sq_path.read_text(encoding="utf-8"))
            for team in sq.get("teams", []):
                before = len(team["players"])
                def _pid_from_url(u):
                    m = re.search(r"-(\d+)$", (u or "").rstrip("/"))
                    return int(m.group(1)) if m else None
                team["players"] = [p for p in team["players"] if _pid_from_url(p.get("player_url")) != pid]
                team["count"] = len(team["players"])
                if len(team["players"]) < before:
                    removed_squads = True
            all_p = [p for t in sq.get("teams", []) for p in t["players"]]
            sq["players"] = all_p
            sq["players_count"] = len(all_p)
            sq_path.write_text(json.dumps(sq, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    return jsonify({"ok": True, "blocked": pid, "name": name,
                    "deleted_json": deleted_json, "removed_from_squads": removed_squads})


@app.route("/api/coaches/blacklist")
def api_coaches_blacklist():
    """Devuelve la lista negra de entrenadores."""
    bl = {}
    try:
        if BLACKLIST_PATH.exists():
            bl = json.loads(BLACKLIST_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass
    return jsonify(bl)


@app.route("/api/matches/unscraped")
def api_matches_unscraped():
    """
    Retorna partidos terminados cuyos jugadores no han sido scrapeados después del partido.
    Consulta la API de 365scores y compara con el scraped_at de los JSONs locales.
    """
    squads_path = ROOT / "output" / "squads.json"
    if not squads_path.exists():
        return jsonify({"matches": [], "error": "squads.json no encontrado"})

    # Construir mapa team_id → [player_ids]
    try:
        sq = json.loads(squads_path.read_text(encoding="utf-8"))
    except Exception as e:
        return jsonify({"matches": [], "error": str(e)})

    team_players: dict[int, list[int]] = {}   # {team_id: [pid, ...]}
    team_names: dict[int, str] = {}
    for team in (sq.get("teams") or []):
        tid = _team_id_from_url(team.get("team_url", ""))
        if not tid:
            continue
        team_names[tid] = team.get("team_title", "").replace("Jugadores de ", "").split(":")[0].strip()
        pids = []
        for pl in (team.get("players") or []):
            m = re.search(r"-(\d+)$", (pl.get("player_url") or "").rstrip("/"))
            if m:
                pids.append(int(m.group(1)))
        team_players[tid] = pids

    # Obtener partidos terminados de la API
    games = _fetch_recent_matches()
    if not games:
        return jsonify({"matches": [], "error": "No se pudo contactar la API de 365scores"})

    # Para cada partido, verificar si fue jugado después del último scrape de ambos equipos
    unscraped = []
    seen_game_ids: set = set()
    for g in games:
        gid = g.get("id")
        if gid in seen_game_ids:
            continue
        seen_game_ids.add(gid)

        start_str = g.get("startTime", "")
        try:
            start_dt = datetime.fromisoformat(start_str)
            if start_dt.tzinfo is None:
                start_dt = start_dt.replace(tzinfo=timezone.utc)
        except Exception:
            continue

        home_id = g.get("homeCompetitor", {}).get("id")
        away_id = g.get("awayCompetitor", {}).get("id")
        home_name = g.get("homeCompetitor", {}).get("name", "")
        away_name = g.get("awayCompetitor", {}).get("name", "")

        needs_scrape = []
        for tid, tname in [(home_id, home_name), (away_id, away_name)]:
            if not tid or tid not in team_players:
                continue
            last = _team_last_scraped(tid, team_players[tid])
            if last is None or last < start_dt:
                needs_scrape.append({"id": tid, "name": tname})

        if needs_scrape:
            unscraped.append({
                "game_id": gid,
                "start_time": start_str,
                "home": home_name,
                "home_id": home_id,
                "away": away_name,
                "away_id": away_id,
                "home_score": g.get("homeCompetitor", {}).get("score"),
                "away_score": g.get("awayCompetitor", {}).get("score"),
                "round": g.get("roundNum"),
                "teams_to_scrape": needs_scrape,
            })

    # Ordenar más reciente primero
    unscraped.sort(key=lambda x: x["start_time"], reverse=True)
    return jsonify({"matches": unscraped})


@app.route("/api/players/bulk-delete", methods=["POST"])
def api_bulk_delete():
    """Borra múltiples jugadores a la vez. Body: {ids:[...], json_only:bool}"""
    data = request.get_json(force=True) or {}
    ids = [int(i) for i in (data.get("ids") or [])]
    json_only = bool(data.get("json_only", False))
    ok_ids, fail_ids = [], []
    for pid in ids:
        try:
            # Borrar JSON local siempre
            j = json_path_for(pid)
            if j and j.exists():
                j.unlink()
            if not json_only and MODELS_OK:
                try:
                    db = get_db()
                    db.execute(delete(Scores365Player).where(Scores365Player.id == pid))
                    db.commit()
                    db.close()
                except Exception:
                    pass  # Si no está en BD, igual el JSON ya se borró
            ok_ids.append(pid)
        except Exception as e:
            fail_ids.append({"id": pid, "error": str(e)})
    return jsonify({"ok": len(ok_ids), "fail": len(fail_ids), "ok_ids": ok_ids, "fail_ids": fail_ids})

# ── HTML SPA ───────────────────────────────────────────────────────────────────
HTML = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Chilean Fantasy — Admin</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
<link href="https://cdn.datatables.net/1.13.7/css/dataTables.bootstrap5.min.css" rel="stylesheet">
<link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.css" rel="stylesheet">
<style>
:root{--bg:#0f172a;--surf:#1e293b;--surf2:#273549;--bdr:#334155;--txt:#f1f5f9;--mut:#94a3b8;--acc:#60a5fa;--grn:#4ade80;--red:#f87171;--ylw:#fbbf24;--pur:#a78bfa}
*{box-sizing:border-box}
body{background:var(--bg);color:var(--txt);font-family:'Segoe UI',system-ui,sans-serif;margin:0}

/* Sidebar */
.sb{width:220px;min-height:100vh;background:var(--surf);border-right:1px solid var(--bdr);
    position:fixed;top:0;left:0;bottom:0;overflow-y:auto;z-index:100}
.sb-brand{padding:20px 16px 14px;border-bottom:1px solid var(--bdr);font-size:1.05rem;font-weight:700;color:var(--acc)}
.sb-brand small{display:block;font-size:.7rem;color:var(--mut);font-weight:400}
.sb .nav-link{color:var(--mut)!important;padding:9px 14px!important;border-radius:6px;
    margin:2px 8px;font-size:.88rem;display:flex;align-items:center;gap:8px;transition:.15s}
.sb .nav-link:hover,.sb .nav-link.active{background:var(--surf2);color:var(--txt)!important}
.sb .nav-link.active{color:var(--acc)!important}
.sb-section{padding:16px 16px 4px;font-size:.68rem;font-weight:700;letter-spacing:.08em;color:var(--mut);text-transform:uppercase}

/* Main */
.main{margin-left:220px;padding:28px;min-height:100vh}
h4.page-title{font-weight:700;margin-bottom:6px}
.page-sub{color:var(--mut);font-size:.85rem;margin-bottom:24px}

/* Cards */
.card{background:var(--surf);border:1px solid var(--bdr);border-radius:10px}
.card-header{background:var(--surf2);border-bottom:1px solid var(--bdr);font-weight:600;padding:12px 16px}

/* Stat cards */
.kpi{border-radius:10px;padding:20px 22px;border:1px solid var(--bdr)}
.kpi-val{font-size:2rem;font-weight:700;line-height:1}
.kpi-lbl{font-size:.75rem;color:var(--mut);text-transform:uppercase;letter-spacing:.06em;margin-top:4px}

/* Position badges */
.pb{display:inline-block;padding:2px 8px;border-radius:4px;font-size:.72rem;font-weight:700}
.pb-POR{background:#6d28d9;color:#fff}.pb-DEF{background:#1d4ed8;color:#fff}
.pb-MED{background:#15803d;color:#fff}.pb-DEL{background:#b45309;color:#fff}
.pb-???{background:var(--surf2);color:var(--mut)}

/* DataTable dark — neutralizamos Bootstrap y DataTables con variables propias */
.table{
  --bs-table-bg:var(--surf);
  --bs-table-hover-bg:var(--surf2);
  --bs-table-striped-bg:var(--surf);
  --bs-table-color:var(--txt);
  --bs-table-border-color:var(--bdr);
  --bs-table-hover-color:var(--txt);
  color:var(--txt)!important;
}
.dataTables_wrapper .dataTables_filter input,
.dataTables_wrapper .dataTables_length select{
    background:var(--surf2);border:1px solid var(--bdr);color:var(--txt);
    border-radius:6px;padding:5px 10px;outline:none}
.dataTables_wrapper .dataTables_filter input:focus{border-color:var(--acc)}
.dataTables_wrapper .dataTables_info,
.dataTables_wrapper .dataTables_filter label,
.dataTables_wrapper .dataTables_length label{color:var(--mut);font-size:.85rem}
table.dataTable thead th{background:var(--surf2)!important;color:#94a3b8!important;
    border-bottom:1px solid var(--bdr)!important;font-size:.75rem;text-transform:uppercase;letter-spacing:.05em;font-weight:600}
table.dataTable tbody tr{background:var(--surf)!important}
table.dataTable tbody tr:hover td{background:var(--surf2)!important}
table.dataTable td,table.dataTable th{color:var(--txt)!important;border-color:var(--bdr)!important;vertical-align:middle;padding:10px 12px!important}
table.dataTable td a{color:var(--acc)!important}
table.dataTable td input[type=checkbox]{accent-color:var(--acc);width:15px;height:15px;cursor:pointer}
.dataTables_wrapper .dataTables_paginate .paginate_button{color:var(--mut)!important;border-radius:4px!important}
.dataTables_wrapper .dataTables_paginate .paginate_button.current{background:var(--acc)!important;border-color:var(--acc)!important;color:#fff!important}
.dataTables_wrapper .dataTables_paginate .paginate_button:hover{background:var(--surf2)!important;color:var(--txt)!important;border-color:var(--bdr)!important}
/* Bulk-action bar */
#bulk-bar{background:var(--surf2);border:1px solid var(--bdr);border-radius:8px;
  padding:10px 16px;display:none;align-items:center;gap:12px;margin-bottom:12px}
#bulk-bar.show{display:flex}

/* Console */
.console{background:#080d1a;border:1px solid var(--bdr);border-radius:8px;
    padding:14px 16px;font-family:'Consolas','Courier New',monospace;font-size:.78rem;
    height:420px;overflow-y:auto;color:#dde6f0;line-height:1.65}
.console .ln{display:block;color:#dde6f0}
.console .ln.info{color:#7dd3fc}
.console .ln.ok{color:#4ade80;font-weight:600}
.console .ln.err{color:#f87171;font-weight:600}
.console .ln.warn{color:#fbbf24}

/* Player avatar */
.avatar{width:56px;height:56px;border-radius:50%;background:var(--surf2);
    display:flex;align-items:center;justify-content:center;font-size:1.4rem;overflow:hidden;flex-shrink:0}
.avatar img{width:100%;height:100%;object-fit:cover}

/* Reason badges */
.rb-modal{color:#86efac}.rb-dropdown_inicial{color:var(--mut)}
.rb-dnp{color:#93c5fd}.rb-suspended{color:#fca5a5}
.rb-modal_failed,.rb-modal_error{color:var(--ylw)}.rb-card_min0{color:var(--mut)}

/* Misc */
@keyframes spin{to{transform:rotate(360deg)}}
.spin{display:inline-block;animation:spin 1s linear infinite}
.page{display:none}.page.active{display:block}
#toast-box{position:fixed;bottom:20px;right:20px;z-index:9999;display:flex;flex-direction:column;gap:8px}
.toast-item{background:var(--surf2);border:1px solid var(--bdr);border-radius:8px;
    padding:10px 14px;min-width:250px;display:flex;align-items:center;gap:10px;font-size:.88rem;
    animation:slideIn .2s ease}
@keyframes slideIn{from{transform:translateX(40px);opacity:0}to{transform:translateX(0);opacity:1}}

.progress{background:var(--surf2);border-radius:8px}
.progress-bar{background:var(--acc);transition:width .4s}
.form-control,.form-select{background:var(--surf2)!important;border-color:var(--bdr)!important;color:var(--txt)!important}
.form-control:focus,.form-select:focus{border-color:var(--acc)!important;box-shadow:0 0 0 2px rgba(59,130,246,.2)!important}
.btn-outline-primary{border-color:var(--acc);color:var(--acc)}
.btn-outline-primary:hover{background:var(--acc);color:#fff;border-color:var(--acc)}
.btn-icon{width:32px;height:32px;display:inline-flex;align-items:center;justify-content:center;border-radius:6px;font-size:.85rem}
/* Neutralizar grises de Bootstrap en tema oscuro */
.text-muted,.form-label,.form-check-label,.card-header,.modal-title,.small,small{color:var(--txt)!important}
.form-label.small,.form-label small,label.small,label small{color:#cbd5e1!important}
.form-check-label{color:#cbd5e1!important}
.kpi-lbl,.kpi-val,.page-sub,.dataTables_wrapper .dataTables_info{color:#cbd5e1!important}
.modal-body .text-muted,.modal-footer .text-muted{color:#94a3b8!important}
.form-switch .form-check-input{background-color:var(--surf2);border-color:var(--bdr)}
.form-switch .form-check-input:checked{background-color:var(--acc);border-color:var(--acc)}
/* Opción "Todos" en DataTable selector */
.dataTables_wrapper .dataTables_length select option{background:var(--surf2);color:var(--txt)}
</style>
</head>
<body>
<div class="d-flex">

<!-- SIDEBAR -->
<nav class="sb">
  <div class="sb-brand">🏆 Fantasy Admin<small>Chilean League</small></div>
  <div class="sb-section">Principal</div>
  <ul class="nav flex-column">
    <li><a class="nav-link active" href="#" data-page="players"><i class="bi bi-people-fill"></i>Jugadores</a></li>
    <li><a class="nav-link" href="#" data-page="teams"><i class="bi bi-shield-fill"></i>Equipos</a></li>
    <li><a class="nav-link" href="#" data-page="stats"><i class="bi bi-bar-chart-fill"></i>Estadísticas</a></li>
  </ul>
  <div class="sb-section">Scraping</div>
  <ul class="nav flex-column">
    <li><a class="nav-link" href="#" data-page="squads"><i class="bi bi-people"></i>Planteles</a></li>
    <li><a class="nav-link" href="#" data-page="scrape-all"><i class="bi bi-cloud-download-fill"></i>Scrapear Todo <span id="nav-bell" class="badge bg-warning text-dark ms-1 d-none">!</span></a></li>
  </ul>
  <div style="position:absolute;bottom:0;left:0;right:0;padding:12px 16px;border-top:1px solid var(--bdr)">
    <button id="btn-launch-app" onclick="launchApp()" style="
      width:100%;padding:9px 0;margin-bottom:10px;border:none;border-radius:8px;
      background:var(--acc);color:#fff;font-weight:600;font-size:.85rem;
      cursor:pointer;display:flex;align-items:center;justify-content:center;gap:6px;
      transition:opacity .15s;">
      <i class="bi bi-play-circle-fill"></i> Abrir App
    </button>
    <div style="font-size:.72rem;color:var(--mut)">
      <div id="sb-db-status">⏳ Conectando...</div>
    </div>
  </div>
</nav>

<!-- MAIN -->
<main class="main">

<!-- ═══ PAGE: JUGADORES ═══════════════════════════════════════════════════════ -->
<div class="page active" id="page-players">
  <div class="d-flex align-items-start justify-content-between mb-1">
    <div>
      <h4 class="page-title">Jugadores</h4>
      <div class="page-sub" id="players-sub">Cargando...</div>
    </div>
    <button class="btn btn-sm btn-outline-primary" onclick="loadPlayers()">
      <i class="bi bi-arrow-clockwise"></i> Actualizar
    </button>
  </div>

  <!-- Filtros rápidos -->
  <div class="d-flex gap-2 mb-3 flex-wrap">
    <button class="btn btn-sm btn-outline-secondary active" id="filter-all" onclick="applyFilter('all',this)">Todos</button>
    <button class="btn btn-sm btn-outline-secondary" id="filter-POR" onclick="applyFilter('POR',this)"><span class="pb pb-POR">POR</span></button>
    <button class="btn btn-sm btn-outline-secondary" id="filter-DEF" onclick="applyFilter('DEF',this)"><span class="pb pb-DEF">DEF</span></button>
    <button class="btn btn-sm btn-outline-secondary" id="filter-MED" onclick="applyFilter('MED',this)"><span class="pb pb-MED">MED</span></button>
    <button class="btn btn-sm btn-outline-secondary" id="filter-DEL" onclick="applyFilter('DEL',this)"><span class="pb pb-DEL">DEL</span></button>
    <button class="btn btn-sm btn-outline-secondary" id="filter-nodata" onclick="applyFilter('nodata',this)">Sin datos</button>
  </div>

  <!-- Barra selección masiva -->
  <div id="bulk-bar">
    <input type="checkbox" id="chk-all" title="Seleccionar / Deseleccionar todos" onchange="toggleSelectAll(this.checked)" style="accent-color:var(--acc);width:16px;height:16px;cursor:pointer">
    <span id="bulk-count" style="color:var(--txt);font-size:.88rem;font-weight:600">0 seleccionados</span>
    <button class="btn btn-sm btn-danger ms-auto" onclick="openBulkDeleteModal()">
      <i class="bi bi-trash-fill me-1"></i>Eliminar seleccionados
    </button>
    <button class="btn btn-sm btn-outline-secondary" onclick="clearSelection()">Cancelar</button>
  </div>

  <div class="card">
    <div class="card-body p-0">
      <table id="players-table" class="table table-hover w-100">
        <thead>
          <tr>
            <th style="width:36px"><input type="checkbox" id="chk-header" title="Seleccionar página" onchange="togglePageSelect(this.checked)" style="accent-color:var(--acc);width:15px;height:15px;cursor:pointer"></th>
            <th>Jugador</th><th>Equipo</th><th>Pos</th>
            <th>Partidos</th><th>Puntos</th><th>$/partido</th><th>Precio</th>
            <th>Último scrape</th><th style="width:110px">Acciones</th>
          </tr>
        </thead>
        <tbody></tbody>
      </table>
    </div>
  </div>
</div>

<!-- ═══ PAGE: DETALLE JUGADOR ════════════════════════════════════════════════ -->
<div class="page" id="page-player">
  <button class="btn btn-sm btn-outline-secondary mb-3" onclick="showPage('players')">
    <i class="bi bi-arrow-left"></i> Volver
  </button>
  <div id="player-content"><div class="text-center py-5 text-muted"><span class="spin fs-3">⚽</span><br>Cargando...</div></div>
</div>

<!-- ═══ PAGE: ESTADÍSTICAS ═══════════════════════════════════════════════════ -->
<div class="page" id="page-stats">
  <h4 class="page-title">Estadísticas Generales</h4>
  <div class="page-sub">Resumen de la base de datos</div>
  <div id="stats-content"><div class="text-center py-5 text-muted"><span class="spin fs-3">⚽</span></div></div>
</div>

<!-- ═══ PAGE: EQUIPOS ════════════════════════════════════════════════════════ -->
<div class="page" id="page-teams">
  <h4 class="page-title"><i class="bi bi-shield-fill me-2"></i>Equipos</h4>
  <div class="page-sub">Valor y jugadores de cada equipo (basado en datos scrapeados)</div>
  <div id="teams-content"><div class="text-center py-5"><span class="spin fs-3">⚽</span></div></div>
</div>

<!-- ═══ PAGE: PLANTELES ═══════════════════════════════════════════════════════ -->
<div class="page" id="page-squads">
  <h4 class="page-title"><i class="bi bi-people me-2"></i>Planteles</h4>
  <div class="page-sub">Jugadores de cada equipo de la Primera División (fuente: 365Scores)</div>

  <div class="row g-3 mb-3">
    <div class="col-lg-5">
      <div class="card">
        <div class="card-header"><i class="bi bi-info-circle me-1"></i>Estado actual</div>
        <div class="card-body" id="squads-info-box">
          <div class="text-center text-muted py-2"><span class="spin">⏳</span> Cargando...</div>
        </div>
        <div class="card-footer d-flex gap-2" style="border-top:1px solid var(--bdr);background:transparent">
          <button class="btn btn-primary btn-sm" id="squads-btn-start" onclick="startSquadsScrape()">
            <i class="bi bi-arrow-repeat me-1"></i>Actualizar Planteles
          </button>
          <button class="btn btn-danger btn-sm d-none" id="squads-btn-stop" onclick="stopSquadsScrape()">
            <i class="bi bi-stop-fill me-1"></i>Detener
          </button>
        </div>
      </div>
    </div>
    <div class="col-lg-7">
      <div class="card h-100">
        <div class="card-header"><i class="bi bi-terminal me-1"></i>Consola</div>
        <div class="card-body p-0">
          <div class="console" id="squads-console" style="height:220px"><span style="color:var(--mut)">Listo...</span></div>
        </div>
      </div>
    </div>
  </div>

  <div class="card">
    <div class="card-header d-flex justify-content-between align-items-center">
      <span><i class="bi bi-list-ul me-1"></i>Equipos — scrapeo individual</span>
      <span style="font-size:.78rem;color:var(--mut)">Click en <i class="bi bi-arrow-repeat"></i> para re-scrapear un equipo</span>
    </div>
    <div class="card-body p-0" id="squads-list-box">
      <div class="text-center text-muted py-4"><span class="spin">⏳</span> Cargando...</div>
    </div>
  </div>

  <!-- Historial de scrapes -->
  <div class="card mt-3">
    <div class="card-header d-flex justify-content-between align-items-center">
      <span><i class="bi bi-clock-history me-1"></i>Historial de actualizaciones</span>
      <button class="btn btn-sm btn-outline-secondary" onclick="loadSquadsHistory()">
        <i class="bi bi-arrow-clockwise"></i>
      </button>
    </div>
    <div class="card-body p-0" id="squads-history-box">
      <div class="text-center text-muted py-3" style="font-size:.85rem">Cargando...</div>
    </div>
  </div>

  <!-- Modal de progreso para scrapeo individual -->
  <div id="squad-team-modal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:9999;align-items:center;justify-content:center">
    <div class="card" style="min-width:380px;max-width:520px;width:90%">
      <div class="card-header d-flex justify-content-between align-items-center">
        <span id="squad-team-modal-title">Scrapeando equipo...</span>
        <button onclick="closeTeamScrapeModal()" class="btn btn-sm btn-outline-secondary"><i class="bi bi-x"></i></button>
      </div>
      <div class="card-body p-0">
        <div class="console" id="squad-team-console" style="height:180px;font-size:.8rem"></div>
      </div>
      <div class="card-footer d-flex justify-content-between align-items-center">
        <span id="squad-team-status" style="font-size:.82rem;color:var(--mut)">Iniciando...</span>
        <div class="d-flex gap-2">
          <button id="squad-team-close-btn" class="btn btn-sm btn-primary d-none" onclick="closeTeamScrapeModal()">Cerrar</button>
        </div>
      </div>
    </div>
  </div>
</div>

<!-- ═══ PAGE: SCRAPE ALL ══════════════════════════════════════════════════════ -->
<div class="page" id="page-scrape-all">
  <div class="d-flex align-items-center gap-3 mb-1">
    <h4 class="page-title mb-0"><i class="bi bi-cloud-download-fill me-2"></i>Scrapear Todos los Jugadores</h4>
    <button id="bell-btn" class="btn btn-sm btn-warning d-none" onclick="toggleMatchPanel()"
            title="Partidos jugados desde el último scrape">
      <i class="bi bi-bell-fill"></i>
      <span id="bell-count" class="badge bg-danger ms-1">0</span>
    </button>
  </div>
  <div class="page-sub">Obtiene los últimos partidos de todos los jugadores de la base de datos</div>

  <!-- Panel de partidos pendientes -->
  <div id="match-panel" class="card mb-3 d-none border-warning">
    <div class="card-header d-flex justify-content-between align-items-center" style="background:rgba(255,193,7,.15)">
      <span><i class="bi bi-bell-fill text-warning me-2"></i>Partidos sin scrapear</span>
      <button class="btn btn-sm btn-outline-secondary" onclick="toggleMatchPanel()">
        <i class="bi bi-x"></i>
      </button>
    </div>
    <div class="card-body p-0">
      <table class="table table-sm mb-0" id="match-panel-table">
        <thead><tr>
          <th>Fecha</th><th>Jornada</th><th>Partido</th><th>Resultado</th><th></th>
        </tr></thead>
        <tbody id="match-panel-body"></tbody>
      </table>
    </div>
    <div class="card-footer d-flex gap-2">
      <button class="btn btn-sm btn-warning" onclick="scrapeAllPendingMatches()">
        <i class="bi bi-lightning-fill"></i> Re-scrapear todos los partidos pendientes
      </button>
    </div>
  </div>

  <div class="row g-3 mb-3">
    <!-- Config -->
    <div class="col-lg-5">
      <div class="card">
        <div class="card-header"><i class="bi bi-gear me-1"></i>Configuración</div>
        <div class="card-body">
          <div class="row g-2 mb-3">
            <div class="col-6">
              <label class="form-label small text-muted fw-semibold">Partidos por jugador</label>
              <select class="form-select form-select-sm" id="sa-limit">
                <option value="10">10 partidos</option>
                <option value="20" selected>20 partidos</option>
                <option value="30">30 partidos</option>
                <option value="50">50 partidos</option>
              </select>
            </div>
            <div class="col-6">
              <label class="form-label small text-muted fw-semibold">Máx. jugadores <small>(0=todos)</small></label>
              <input type="number" class="form-control form-control-sm" id="sa-max" value="0" min="0">
            </div>
          </div>
          <div class="form-check form-switch mb-3">
            <input class="form-check-input" type="checkbox" id="sa-skip" checked>
            <label class="form-check-label small text-muted" for="sa-skip">Saltar jugadores ya scrapeados</label>
          </div>
          <div class="d-flex gap-2">
            <button class="btn btn-primary btn-sm" id="sa-btn-start" onclick="startScrapeAll()">
              <i class="bi bi-play-fill"></i> Iniciar
            </button>
            <button class="btn btn-danger btn-sm d-none" id="sa-btn-stop" onclick="stopScrapeAll()">
              <i class="bi bi-stop-fill"></i> Detener
            </button>
            <button class="btn btn-outline-secondary btn-sm" onclick="clearConsole('sa-console')">
              <i class="bi bi-trash"></i>
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Jugador actual + ETA -->
    <div class="col-lg-7">
      <div class="card h-100">
        <div class="card-header"><i class="bi bi-activity me-1"></i>Progreso</div>
        <div class="card-body">
          <!-- Barra de progreso -->
          <div class="mb-3">
            <div class="d-flex justify-content-between mb-1" style="font-size:.82rem">
              <span id="sa-prog-label" style="color:var(--mut)">Sin iniciar</span>
              <span id="sa-pct" style="color:var(--acc);font-weight:700"></span>
            </div>
            <div class="progress" style="height:12px">
              <div class="progress-bar" id="sa-bar" style="width:0%;transition:width .5s"></div>
            </div>
          </div>
          <!-- Stats fila -->
          <div class="d-flex gap-4 mb-3" style="font-size:.82rem">
            <div><span style="color:var(--grn);font-weight:700" id="sa-cnt-ok">0</span> <span style="color:var(--mut)">exitosos</span></div>
            <div><span style="color:var(--mut);font-weight:700" id="sa-cnt-skip">0</span> <span style="color:var(--mut)">saltados</span></div>
            <div><span style="color:var(--red);font-weight:700" id="sa-cnt-err">0</span> <span style="color:var(--mut)">errores</span></div>
            <div><span style="color:var(--ylw);font-weight:700" id="sa-elapsed">—</span> <span style="color:var(--mut)">transcurrido</span></div>
          </div>
          <!-- Jugador actual -->
          <div id="sa-current-box" style="background:var(--surf2);border-radius:8px;padding:10px 14px;display:none">
            <div style="font-size:.7rem;color:var(--mut);text-transform:uppercase;letter-spacing:.06em;margin-bottom:4px">Scrapeando ahora</div>
            <div class="d-flex align-items-center justify-content-between gap-2">
              <div>
                <span class="spin me-2">⏳</span>
                <strong id="sa-cur-name" style="color:var(--txt)">—</strong>
                <span id="sa-cur-pos" class="ms-2"></span>
                <span style="font-size:.78rem;color:var(--mut)" id="sa-cur-idx"></span>
              </div>
              <div style="font-size:.8rem;color:var(--mut)">
                ETA: <strong id="sa-eta" style="color:var(--acc)">—</strong>
              </div>
            </div>
            <div style="font-size:.75rem;color:var(--mut);margin-top:4px">
              Prom. por jugador: <span id="sa-avg">—</span>s
            </div>
          </div>
          <!-- Listo -->
          <div id="sa-done-box" style="display:none;background:rgba(34,197,94,.08);border:1px solid rgba(34,197,94,.2);border-radius:8px;padding:10px 14px">
            <div style="font-size:.85rem;color:var(--grn);font-weight:600" id="sa-done-msg">✅ Completado</div>
            <div style="font-size:.78rem;color:var(--mut)" id="sa-done-detail"></div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- Consola -->
  <div class="card">
    <div class="card-header d-flex justify-content-between align-items-center">
      <span><i class="bi bi-terminal me-1"></i>Consola</span>
      <span class="text-muted small" id="sa-line-count"></span>
    </div>
    <div class="card-body p-0">
      <div class="console" id="sa-console"><span class="text-muted">Listo para iniciar...</span></div>
    </div>
  </div>
</div>

</main>
</div>

<!-- Toasts -->
<div id="toast-box"></div>

<!-- Modal: Eliminar jugador -->
<div class="modal fade" id="modal-delete" tabindex="-1">
  <div class="modal-dialog modal-dialog-centered">
    <div class="modal-content" style="background:var(--surf);border:1px solid var(--bdr)">
      <div class="modal-header" style="border-bottom:1px solid var(--bdr)">
        <h5 class="modal-title"><i class="bi bi-exclamation-triangle-fill text-danger me-2"></i>Eliminar jugador</h5>
        <button type="button" class="btn-close btn-close-white" data-bs-dismiss="modal"></button>
      </div>
      <div class="modal-body">
        ¿Eliminar a <strong id="del-name"></strong> de la base de datos?<br>
        <small class="text-muted">Se eliminará también el archivo de datos local (JSON).</small>
        <div class="form-check mt-3">
          <input class="form-check-input" type="checkbox" id="del-json-only">
          <label class="form-check-label small text-muted" for="del-json-only">
            Solo borrar datos locales (mantener en DB)
          </label>
        </div>
      </div>
      <div class="modal-footer" style="border-top:1px solid var(--bdr)">
        <button class="btn btn-secondary" data-bs-dismiss="modal">Cancelar</button>
        <button class="btn btn-danger" id="del-confirm-btn">Eliminar</button>
      </div>
    </div>
  </div>
</div>

<!-- Modal: Scrape jugador individual -->
<div class="modal fade" id="modal-scrape" tabindex="-1">
  <div class="modal-dialog modal-lg modal-dialog-centered">
    <div class="modal-content" style="background:var(--surf);border:1px solid var(--bdr)">
      <div class="modal-header" style="border-bottom:1px solid var(--bdr)">
        <div>
          <h5 class="modal-title mb-0">Actualizar datos</h5>
          <small class="text-muted" id="sp-name"></small>
        </div>
        <button type="button" class="btn-close btn-close-white" data-bs-dismiss="modal"></button>
      </div>
      <div class="modal-body">
        <div class="d-flex gap-3 mb-3">
          <div>
            <label class="form-label small text-muted fw-semibold">Partidos</label>
            <select class="form-select form-select-sm" id="sp-limit" style="width:140px">
              <option value="10">10 partidos</option>
              <option value="20" selected>20 partidos</option>
              <option value="30">30 partidos</option>
            </select>
          </div>
        </div>
        <div class="console" id="sp-console">Listo...</div>
      </div>
      <div class="modal-footer" style="border-top:1px solid var(--bdr)">
        <button class="btn btn-secondary" data-bs-dismiss="modal">Cerrar</button>
        <button class="btn btn-primary" id="sp-btn">
          <i class="bi bi-play-fill"></i> Iniciar scrape
        </button>
      </div>
    </div>
  </div>
</div>

<script src="https://code.jquery.com/jquery-3.7.1.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/js/bootstrap.bundle.min.js"></script>
<script src="https://cdn.datatables.net/1.13.7/js/jquery.dataTables.min.js"></script>
<script src="https://cdn.datatables.net/1.13.7/js/dataTables.bootstrap5.min.js"></script>
<script>
// ══════════════════════════════════════════════════════════════════════════════
// STATE
// ══════════════════════════════════════════════════════════════════════════════
let playersData = [];
let dt = null;
let currentFilter = 'all';
let scrapeAllES = null;
let scrapePlayerES = null;
let deleteTarget = {id:null, jsonOnly:false};
let scrapeTarget = {id:null, name:''};
let selectedIds = new Set();

const bsDelete = new bootstrap.Modal('#modal-delete');
const bsScrape = new bootstrap.Modal('#modal-scrape');

// ══════════════════════════════════════════════════════════════════════════════
// ── Abrir App Flutter ─────────────────────────────────────────────────────────
async function launchApp() {
  const btn = document.getElementById('btn-launch-app');
  btn.disabled = true;
  btn.style.opacity = '0.6';
  btn.innerHTML = '<i class="bi bi-hourglass-split"></i> Iniciando...';
  try {
    const r = await fetch('/api/launch-app', { method: 'POST' });
    const data = await r.json();
    if (data.ok) {
      btn.innerHTML = '<i class="bi bi-check-circle-fill"></i> App iniciada';
      setTimeout(() => {
        btn.innerHTML = '<i class="bi bi-play-circle-fill"></i> Abrir App';
        btn.disabled = false;
        btn.style.opacity = '1';
      }, 3000);
    } else {
      btn.innerHTML = '<i class="bi bi-x-circle-fill"></i> Error';
      console.error(data.error);
      setTimeout(() => {
        btn.innerHTML = '<i class="bi bi-play-circle-fill"></i> Abrir App';
        btn.disabled = false;
        btn.style.opacity = '1';
      }, 3000);
    }
  } catch(e) {
    btn.innerHTML = '<i class="bi bi-x-circle-fill"></i> Error';
    setTimeout(() => {
      btn.innerHTML = '<i class="bi bi-play-circle-fill"></i> Abrir App';
      btn.disabled = false;
      btn.style.opacity = '1';
    }, 3000);
  }
}

// INIT
// ══════════════════════════════════════════════════════════════════════════════
document.addEventListener('DOMContentLoaded', () => {
  // Nav
  document.querySelectorAll('[data-page]').forEach(el => {
    el.addEventListener('click', e => {
      e.preventDefault();
      document.querySelectorAll('[data-page]').forEach(x => x.classList.remove('active'));
      el.classList.add('active');
      showPage(el.dataset.page);
    });
  });

  // Plugin: ordenar nulos al final (ascendente y descendente)
  $.fn.dataTable.ext.type.order['num-null-last-pre'] = d => (d === null || d === undefined || d === 0 || d === '') ? null : +d;
  $.fn.dataTable.ext.type.order['num-null-last-asc']  = (a,b) => { if(a===null)return 1; if(b===null)return -1; return a<b?-1:a>b?1:0; };
  $.fn.dataTable.ext.type.order['num-null-last-desc'] = (a,b) => { if(a===null)return 1; if(b===null)return -1; return a>b?-1:a<b?1:0; };

  // DataTable
  dt = $('#players-table').DataTable({
    data: [], columns: [
      { data: 'id', orderable:false, render: (d,t,r) =>
        `<input type="checkbox" class="row-chk" data-id="${r.id}" ${selectedIds.has(r.id)?'checked':''} onchange="onRowCheck(${r.id},this.checked)" style="accent-color:var(--acc);width:15px;height:15px;cursor:pointer">` },
      { data: 'name', render: (d,t,r) =>
        `<div class="d-flex align-items-center gap-2">
          ${r.photo_url ? `<img src="${r.photo_url}" style="width:30px;height:30px;border-radius:50%;object-fit:cover" onerror="this.remove()">` : ''}
          <a href="#" style="color:var(--acc);text-decoration:none;font-weight:600" onclick="openPlayer(${r.id});return false">${esc(d)}</a>
         </div>` },
      { data: 'team', render: d => `<span style="color:var(--txt)">${esc(d||'—')}</span>` },
      { data: 'position', render: d => `<span class="pb pb-${d}">${d}</span>` },
      { data: 'count', render: (d,t,r) => r.has_data ? d : `<span style="color:var(--mut)">—</span>` },
      { data: 'points_total', type:'num-null-last', render: (d,t,r) => {
          if(t==='sort'||t==='type') return (r.has_data && d) ? d : null;
          if(!r.has_data) return `<span style="color:var(--mut)">—</span>`;
          const c = d>30?'var(--grn)':d>10?'var(--ylw)':'var(--txt)';
          return `<strong style="color:${c}">${d}</strong>`;
        }},
      { data: 'avg_points', render: (d,t,r) => r.has_data ? d.toFixed(1) : `<span style="color:var(--mut)">—</span>` },
      { data: 'market_price_usd', type:'num-null-last', render: (d,t,r) => {
          if(t==='sort'||t==='type') return (r.has_data && d) ? d : null;
          if(!r.has_data || !d) return `<span style="color:var(--mut)">—</span>`;
          return `<span style="color:var(--grn)">${fmtPrice(d)}</span>`;
        }},
      { data: 'last_scraped', render: d => d
          ? `<span style="font-size:.8rem">${d}</span>`
          : `<span class="badge" style="font-size:.7rem;background:var(--surf2);color:var(--mut)">Sin datos</span>` },
      { data: null, orderable:false, render: (d,t,r) =>
        `<div class="d-flex gap-1">
          <button class="btn btn-icon btn-outline-primary" title="Ver detalle" onclick="openPlayer(${r.id})"><i class="bi bi-eye"></i></button>
          <button class="btn btn-icon btn-outline-warning" title="Re-scrapear" onclick="openScrapeModal(${r.id},'${esc(r.name).replace(/'/g,"\\'")}')"><i class="bi bi-arrow-repeat"></i></button>
          <button class="btn btn-icon btn-outline-danger" title="Eliminar" onclick="openDeleteModal(${r.id},'${esc(r.name).replace(/'/g,"\\'")}')"><i class="bi bi-trash"></i></button>
         </div>` }
    ],
    pageLength: 25,
    lengthMenu: [[10, 25, 50, 100, -1], [10, 25, 50, 100, 'Todos']],
    order: [[5,'desc']],
    language: {
      search:'',searchPlaceholder:'Buscar jugador...',
      lengthMenu:'Mostrar _MENU_',
      info:'_START_–_END_ de _TOTAL_',
      infoEmpty:'0 jugadores',
      paginate:{first:'«',last:'»',next:'›',previous:'‹'},
      emptyTable:'Sin jugadores',zeroRecords:'Sin resultados'
    },
    dom: '<"d-flex justify-content-between align-items-center mb-3"lf>rt<"d-flex justify-content-between align-items-center mt-3"ip>',
  });

  loadPlayers();
  checkStatus();
  // Verificar partidos pendientes al cargar y cada 5 minutos
  checkUnscrapedMatches();
  setInterval(checkUnscrapedMatches, 5 * 60 * 1000);
});

// ══════════════════════════════════════════════════════════════════════════════
// NAVIGATION
// ══════════════════════════════════════════════════════════════════════════════
function showPage(name) {
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.getElementById('page-' + name).classList.add('active');
  if (name === 'stats')      loadStats();
  if (name === 'squads')     loadSquadsPage();
  if (name === 'teams')      loadTeams();
  if (name === 'scrape-all') checkUnscrapedMatches();
}

// ══════════════════════════════════════════════════════════════════════════════
// PLAYERS LIST
// ══════════════════════════════════════════════════════════════════════════════
async function loadPlayers() {
  document.getElementById('players-sub').textContent = 'Cargando...';
  try {
    const r = await fetch('/api/players');
    if (!r.ok) throw new Error(await r.text());
    playersData = await r.json();
    redrawTable();
    const withData = playersData.filter(p => p.has_data).length;
    document.getElementById('players-sub').textContent =
      `${playersData.length} jugadores · ${withData} con datos · ${playersData.length - withData} pendientes`;
  } catch(e) {
    document.getElementById('players-sub').textContent = 'Error al cargar';
    toast('Error: ' + e.message, 'danger');
  }
}

function applyFilter(filter, btn) {
  currentFilter = filter;
  document.querySelectorAll('[id^="filter-"]').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  redrawTable();
}

function redrawTable() {
  let data = playersData;
  if (currentFilter !== 'all') {
    if (currentFilter === 'nodata') data = data.filter(p => !p.has_data);
    else data = data.filter(p => p.position === currentFilter);
  }
  dt.clear().rows.add(data).draw();
  updateBulkBar();
}

// ── Selección masiva ───────────────────────────────────────────────────────────
function onRowCheck(id, checked) {
  if (checked) selectedIds.add(id);
  else selectedIds.delete(id);
  updateBulkBar();
  syncHeaderCheckbox();
}

function togglePageSelect(checked) {
  // Selecciona/deselecciona sólo los de la página actual
  document.querySelectorAll('.row-chk').forEach(chk => {
    const id = parseInt(chk.dataset.id);
    if (checked) selectedIds.add(id);
    else selectedIds.delete(id);
    chk.checked = checked;
  });
  updateBulkBar();
}

function toggleSelectAll(checked) {
  // Selecciona/deselecciona TODOS (no sólo la página)
  let data = playersData;
  if (currentFilter !== 'all') {
    if (currentFilter === 'nodata') data = data.filter(p => !p.has_data);
    else data = data.filter(p => p.position === currentFilter);
  }
  data.forEach(p => {
    if (checked) selectedIds.add(p.id);
    else selectedIds.delete(p.id);
  });
  // Actualizar checkboxes visibles
  document.querySelectorAll('.row-chk').forEach(chk => {
    chk.checked = checked;
  });
  updateBulkBar();
  syncHeaderCheckbox();
}

function clearSelection() {
  selectedIds.clear();
  document.querySelectorAll('.row-chk').forEach(c => c.checked = false);
  const chkAll = document.getElementById('chk-all');
  if (chkAll) chkAll.checked = false;
  syncHeaderCheckbox();
  updateBulkBar();
}

function syncHeaderCheckbox() {
  const chks = document.querySelectorAll('.row-chk');
  const hdr = document.getElementById('chk-header');
  if (!hdr || !chks.length) return;
  const allChecked = [...chks].every(c => c.checked);
  const someChecked = [...chks].some(c => c.checked);
  hdr.checked = allChecked;
  hdr.indeterminate = someChecked && !allChecked;
}

function updateBulkBar() {
  const bar = document.getElementById('bulk-bar');
  const cnt = document.getElementById('bulk-count');
  const n = selectedIds.size;
  if (n > 0) {
    bar.classList.add('show');
    cnt.textContent = `${n} jugador${n !== 1 ? 'es' : ''} seleccionado${n !== 1 ? 's' : ''}`;
  } else {
    bar.classList.remove('show');
    const chkAll = document.getElementById('chk-all');
    if (chkAll) chkAll.checked = false;
  }
}


// ══════════════════════════════════════════════════════════════════════════════
// PLAYER DETAIL
// ══════════════════════════════════════════════════════════════════════════════
async function openPlayer(id) {
  showPage('player');
  document.querySelectorAll('[data-page]').forEach(x => x.classList.remove('active'));
  document.getElementById('player-content').innerHTML =
    '<div class="text-center py-5 text-muted"><span class="spin fs-3">⚽</span><br>Cargando...</div>';
  try {
    const r = await fetch(`/api/players/${id}`);
    const p = await r.json();
    renderPlayer(p);
  } catch(e) {
    document.getElementById('player-content').innerHTML =
      `<div class="alert alert-danger">Error: ${e.message}</div>`;
  }
}

function renderPlayer(p) {
  const matches = p.matches || [];
  const reasonLabel = {
    modal:'Jugó', dropdown_inicial:'No convocado', dnp:'Suplente sin entrar',
    suspended:'Suspendido', card_min0:'0 min (card)', modal_failed:'Error modal',
    popup:'Popup', no_modal:'Sin modal', modal_error:'Error'
  };
  const matchRows = matches.map((m,i) => {
    const reason = m.reason || 'modal';
    const pts = m.points_total || 0;
    const ptsColor = pts > 0 ? 'var(--grn)' : pts < 0 ? 'var(--red)' : 'var(--mut)';
    const rowStyle = {
      modal:'', dropdown_inicial:'opacity:.65', dnp:'opacity:.75',
      suspended:'background:rgba(239,68,68,.06)', modal_failed:'background:rgba(245,158,11,.06)'
    }[reason] || '';
    return `<tr style="${rowStyle}">
      <td style="color:var(--mut);font-size:.8rem">${i+1}</td>
      <td><strong>${m.minutes ?? '—'}'</strong></td>
      <td>${m.goals||0}</td><td>${m.assists||0}</td>
      <td>${m.key_passes||0}</td>
      <td>${m.yellow_cards?'🟨':''} ${m.red_cards?'🟥':''}</td>
      <td><span class="rb-${reason}" style="font-size:.78rem">${reasonLabel[reason]||reason}</span></td>
      <td><strong style="color:${ptsColor}">${pts >= 0 ? '+' : ''}${pts}</strong></td>
      <td>${m.goals_conceded !== undefined && m.goals_conceded !== null ? m.goals_conceded : '—'}</td>
      <td>${m.match_href
        ? `<a href="https://365scores.com${m.match_href}" target="_blank" style="color:var(--mut);font-size:.8rem"><i class="bi bi-box-arrow-up-right"></i></a>`
        : ''}</td>
    </tr>`;
  }).join('');

  // Resumen de minutos
  const played = matches.filter(m => (m.minutes||0) > 0 && m.reason === 'modal').length;
  const notCalled = matches.filter(m => m.reason === 'dropdown_inicial').length;
  const bench = matches.filter(m => m.reason === 'dnp').length;
  const susp = matches.filter(m => m.reason === 'suspended').length;

  document.getElementById('player-content').innerHTML = `
    <!-- Header -->
    <div class="d-flex align-items-center gap-3 mb-4 flex-wrap">
      <div class="avatar" style="width:72px;height:72px">
        ${p.photo_url
          ? `<img src="${p.photo_url}" onerror="this.parentElement.innerHTML='👤'">`
          : '👤'}
      </div>
      <div class="flex-grow-1">
        <h3 class="mb-1 fw-bold">${esc(p.name)}</h3>
        <div class="d-flex align-items-center gap-2 flex-wrap">
          <span class="pb pb-${p.position}">${p.position}</span>
          <span style="color:var(--mut)">${esc(p.team)}</span>
          ${p.shirt_number ? `<span class="badge text-bg-secondary">#${p.shirt_number}</span>` : ''}
          ${p.nationality ? `<span style="color:var(--mut);font-size:.82rem">${esc(p.nationality)}</span>` : ''}
        </div>
      </div>
      <div class="d-flex gap-2">
        ${p.player_url ? `<a href="${p.player_url}" target="_blank" class="btn btn-sm btn-outline-secondary"><i class="bi bi-box-arrow-up-right"></i> 365scores</a>` : ''}
        <button class="btn btn-sm btn-outline-warning" onclick="openScrapeModal(${p.id},'${esc(p.name).replace(/'/g,"\\'")}')"><i class="bi bi-arrow-repeat"></i> Actualizar</button>
        <button class="btn btn-sm btn-outline-danger" onclick="openDeleteModal(${p.id},'${esc(p.name).replace(/'/g,"\\'")}')"><i class="bi bi-trash"></i></button>
        <button class="btn btn-sm btn-outline-secondary" title="Marcar como entrenador: elimina sus datos y lo excluye de futuros scrapes"
                onclick="blockCoach(${p.id},'${esc(p.name).replace(/'/g,"\\'")}')"><i class="bi bi-slash-circle"></i> Entrenador</button>
      </div>
    </div>

    <!-- KPIs -->
    <div class="row g-3 mb-4">
      <div class="col-6 col-sm-3">
        <div class="kpi"><div class="kpi-val" style="color:var(--acc)">${p.points_total}</div><div class="kpi-lbl">Puntos totales</div></div>
      </div>
      <div class="col-6 col-sm-3">
        <div class="kpi"><div class="kpi-val">${p.avg_points}</div><div class="kpi-lbl">Pts/partido</div></div>
      </div>
      <div class="col-6 col-sm-3">
        <div class="kpi"><div class="kpi-val" style="color:var(--grn)">${fmtPrice(p.market_price_usd||0)}</div><div class="kpi-lbl">Precio mercado</div></div>
      </div>
      <div class="col-6 col-sm-3">
        <div class="kpi"><div class="kpi-val">${p.count}</div><div class="kpi-lbl">Partidos</div></div>
      </div>
    </div>

    <!-- Breakdown de participación -->
    <div class="card mb-4">
      <div class="card-body">
        <div class="d-flex gap-4 flex-wrap" style="font-size:.85rem">
          <span><strong style="color:var(--grn)">${played}</strong> <span style="color:var(--mut)">Jugó</span></span>
          <span><strong style="color:var(--mut)">${notCalled}</strong> <span style="color:var(--mut)">No convocado</span></span>
          <span><strong style="color:#93c5fd">${bench}</strong> <span style="color:var(--mut)">Suplente sin entrar</span></span>
          <span><strong style="color:var(--red)">${susp}</strong> <span style="color:var(--mut)">Suspendido</span></span>
        </div>
      </div>
    </div>

    <!-- Tabla de partidos -->
    <div class="card">
      <div class="card-header d-flex justify-content-between">
        <span>Historial de partidos</span>
        <span style="color:var(--mut);font-size:.82rem">${matches.length} partidos${p.last_scraped ? ' · scrapeado '+p.last_scraped : ''}</span>
      </div>
      <div class="card-body p-0">
        <div class="table-responsive">
          <table class="table table-sm mb-0" style="background:transparent">
            <thead><tr style="background:var(--surf2)">
              <th style="font-size:.72rem;color:var(--mut)">#</th>
              <th style="font-size:.72rem;color:var(--mut)">MIN</th>
              <th style="font-size:.72rem;color:var(--mut)">⚽</th>
              <th style="font-size:.72rem;color:var(--mut)">🎯</th>
              <th style="font-size:.72rem;color:var(--mut)">KP</th>
              <th style="font-size:.72rem;color:var(--mut)">Tarjetas</th>
              <th style="font-size:.72rem;color:var(--mut)">Razón</th>
              <th style="font-size:.72rem;color:var(--mut)">PTS</th>
              <th style="font-size:.72rem;color:var(--mut)">GC</th>
              <th style="font-size:.72rem;color:var(--mut)"></th>
            </tr></thead>
            <tbody style="background:var(--surf)">
              ${matchRows || '<tr><td colspan="10" class="text-center text-muted py-4">Sin datos</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;
}

// ══════════════════════════════════════════════════════════════════════════════
// DELETE
// ══════════════════════════════════════════════════════════════════════════════
function _openDeleteModalCommon() {
  const btn = document.getElementById('del-confirm-btn');
  btn.disabled = false;
  btn.innerHTML = 'Eliminar';
  btn.onclick = confirmDelete;
}

async function blockCoach(id, name) {
  if (!confirm(`¿Marcar a "${name}" como entrenador?\n\nEsto eliminará sus datos scrapeados y lo excluirá permanentemente de futuros scrapes.`)) return;
  try {
    const r = await fetch(`/api/players/${id}/block-coach`, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({name})
    });
    const res = await r.json();
    if (res.ok) {
      alert(`"${name}" bloqueado correctamente.\nJSON eliminado: ${res.deleted_json ? 'sí' : 'no'}\nEliminado de planteles: ${res.removed_from_squads ? 'sí' : 'no'}`);
      showPage('players');
      loadPlayers();
    } else {
      alert('Error al bloquear: ' + JSON.stringify(res));
    }
  } catch(e) {
    alert('Error: ' + e.message);
  }
}

function openDeleteModal(id, name) {
  deleteTarget = {id, jsonOnly: false};
  document.getElementById('del-name').textContent = name;
  document.getElementById('del-json-only').checked = false;
  document.getElementById('del-json-only').parentElement.style.display = '';
  _openDeleteModalCommon();
  bsDelete.show();
}

function openBulkDeleteModal() {
  if (!selectedIds.size) return;
  const n = selectedIds.size;
  deleteTarget = {id: '__bulk__', jsonOnly: false};
  document.getElementById('del-name').textContent = `${n} jugador${n!==1?'es':''}`;
  document.getElementById('del-json-only').checked = false;
  document.getElementById('del-json-only').parentElement.style.display = '';
  _openDeleteModalCommon();
  bsDelete.show();
}

async function confirmDelete() {
  const jsonOnly = document.getElementById('del-json-only').checked;
  const {id} = deleteTarget;
  const btn = document.getElementById('del-confirm-btn');
  btn.disabled = true;
  btn.innerHTML = '<span class="spin">⏳</span> Eliminando...';

  // Borrado masivo — un solo request al servidor
  if (id === '__bulk__') {
    const ids = [...selectedIds];
    try {
      const r = await fetch('/api/players/bulk-delete', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({ids, json_only: jsonOnly})
      });
      const d = await r.json();
      bsDelete.hide();
      btn.disabled = false;
      btn.innerHTML = 'Eliminar';
      clearSelection();
      toast(`${d.ok} eliminados${d.fail ? ` · ${d.fail} errores` : ''}`, d.fail ? 'warning' : 'success');
      loadPlayers();
    } catch(e) {
      bsDelete.hide();
      btn.disabled = false;
      btn.innerHTML = 'Eliminar';
      toast('Error: ' + e.message, 'danger');
    }
    return;
  }

  // Borrado individual
  try {
    const url = jsonOnly ? `/api/players/${id}/delete-json` : `/api/players/${id}`;
    const r = await fetch(url, {method:'DELETE'});
    const d = await r.json();
    bsDelete.hide();
    btn.disabled = false;
    btn.innerHTML = 'Eliminar';
    if (d.ok) {
      if (d.db_error) {
        toast('JSON eliminado · BD sin conexión (' + d.db_error.split('\n')[0] + ')', 'warning');
      } else {
        toast(jsonOnly ? 'Datos locales eliminados' : 'Jugador eliminado', 'success');
      }
      loadPlayers();
      if (document.getElementById('page-player').classList.contains('active')) showPage('players');
    } else {
      toast('Error: ' + (d.error||'desconocido'), 'danger');
    }
  } catch(e) {
    bsDelete.hide();
    btn.disabled = false;
    btn.innerHTML = 'Eliminar';
    toast('Error: ' + e.message, 'danger');
  }
}

// ══════════════════════════════════════════════════════════════════════════════
// SCRAPE SINGLE
// ══════════════════════════════════════════════════════════════════════════════
function openScrapeModal(id, name) {
  scrapeTarget = {id, name};
  document.getElementById('sp-name').textContent = name;
  document.getElementById('sp-console').innerHTML = '<span style="color:var(--mut)">Listo para iniciar...</span>';
  document.getElementById('sp-btn').disabled = false;
  document.getElementById('sp-btn').innerHTML = '<i class="bi bi-play-fill"></i> Iniciar scrape';
  document.getElementById('sp-btn').onclick = startScrapePlayer;
  if (scrapePlayerES) { scrapePlayerES.close(); scrapePlayerES = null; }
  bsScrape.show();
}

function startScrapePlayer() {
  const limit = document.getElementById('sp-limit').value;
  const con = document.getElementById('sp-console');
  con.innerHTML = '';
  document.getElementById('sp-btn').disabled = true;
  document.getElementById('sp-btn').innerHTML = '<span class="spin">⏳</span> Scrapeando...';

  if (scrapePlayerES) scrapePlayerES.close();
  scrapePlayerES = new EventSource(`/api/players/${scrapeTarget.id}/scrape/stream?limit=${limit}`);

  scrapePlayerES.onmessage = e => {
    const msg = JSON.parse(e.data);
    if (msg === '__DONE__') {
      scrapePlayerES.close(); scrapePlayerES = null;
      document.getElementById('sp-btn').disabled = false;
      document.getElementById('sp-btn').innerHTML = '<i class="bi bi-play-fill"></i> Iniciar scrape';
      appendLine(con, '─'.repeat(40), 'info');
      appendLine(con, '✅ Completado', 'ok');
      loadPlayers();
      return;
    }
    if (typeof msg === 'object' && msg.type === 'result') return; // datos internos, no mostrar
    const cls = (msg+'').includes('✅')||(msg+'').includes('OK') ? 'ok'
               : (msg+'').includes('ERROR')||(msg+'').includes('⚠') ? 'err' : '';
    appendLine(con, msg, cls);
  };
  scrapePlayerES.onerror = () => {
    appendLine(con, '[ERROR] Conexión perdida', 'err');
    document.getElementById('sp-btn').disabled = false;
    document.getElementById('sp-btn').innerHTML = '<i class="bi bi-play-fill"></i> Iniciar scrape';
  };
}

// ══════════════════════════════════════════════════════════════════════════════
// SCRAPE ALL
// ══════════════════════════════════════════════════════════════════════════════
let saLineCount = 0;
let saWallStart = null;
let saElapsedTimer = null;

function fmtTime(s) {
  if (s === null || s === undefined || isNaN(s)) return '—';
  s = Math.round(s);
  if (s < 60) return s + 's';
  const m = Math.floor(s / 60), sec = s % 60;
  if (m < 60) return `${m}m ${sec}s`;
  return `${Math.floor(m/60)}h ${m%60}m`;
}

function saReset() {
  document.getElementById('sa-bar').style.width = '0%';
  document.getElementById('sa-pct').textContent = '';
  document.getElementById('sa-prog-label').textContent = 'Sin iniciar';
  document.getElementById('sa-cnt-ok').textContent = '0';
  document.getElementById('sa-cnt-skip').textContent = '0';
  document.getElementById('sa-cnt-err').textContent = '0';
  document.getElementById('sa-elapsed').textContent = '—';
  document.getElementById('sa-current-box').style.display = 'none';
  document.getElementById('sa-done-box').style.display = 'none';
  document.getElementById('sa-line-count').textContent = '';
  saLineCount = 0;
  if (saElapsedTimer) { clearInterval(saElapsedTimer); saElapsedTimer = null; }
}

function startScrapeAll() {
  const limit     = document.getElementById('sa-limit').value;
  const max       = document.getElementById('sa-max').value;
  const skipExist = document.getElementById('sa-skip').checked;
  const con       = document.getElementById('sa-console');
  con.innerHTML   = '';
  saReset();
  saWallStart     = Date.now();

  // Actualizar elapsed cada segundo
  saElapsedTimer = setInterval(() => {
    if (saWallStart) {
      document.getElementById('sa-elapsed').textContent = fmtTime((Date.now()-saWallStart)/1000);
    }
  }, 1000);

  document.getElementById('sa-btn-start').classList.add('d-none');
  document.getElementById('sa-btn-stop').classList.remove('d-none');
  document.getElementById('sa-prog-label').textContent = 'Iniciando...';
  document.getElementById('sa-current-box').style.display = 'block';

  if (scrapeAllES) scrapeAllES.close();
  const params = new URLSearchParams({limit, max_players:max, skip_existing: skipExist ? 'true':'false'});
  scrapeAllES = new EventSource(`/api/scrape-all/stream?${params}`);

  scrapeAllES.onmessage = e => {
    const msg = JSON.parse(e.data);
    if (typeof msg !== 'object') return;
    handleScrapeAllMsg(msg, con);
  };
  scrapeAllES.onerror = () => {
    // Cerrar explícitamente para que NO auto-reconecte y reinicie el scrape desde cero
    if (scrapeAllES) { scrapeAllES.close(); scrapeAllES = null; }
    if (saElapsedTimer) { clearInterval(saElapsedTimer); saElapsedTimer = null; }
    appendLine(con, '[ERROR] Conexion perdida o servidor detenido', 'err');
    document.getElementById('sa-btn-start').classList.remove('d-none');
    document.getElementById('sa-btn-stop').classList.add('d-none');
    document.getElementById('sa-prog-label').textContent = 'Error de conexion';
  };
}

function handleScrapeAllMsg(msg, con) {
    switch(msg.type) {

      case 'start': {
        const parts = [];
        if (msg.no_json > 0)     parts.push(`${msg.no_json} sin datos`);
        if (msg.few_matches > 0) parts.push(`${msg.few_matches} por falta de partidos`);
        const reasonNote = parts.length ? ` (${parts.join(', ')})` : '';
        const skipNote   = msg.pre_skipped > 0 ? ` · ${msg.pre_skipped} ya scrapeados (se saltan)` : '';
        appendLine(con,
          `${msg.total_all} jugadores totales · ${msg.total} a scrapear${reasonNote}${skipNote} · ${msg.limit} partidos/jugador`,
          'info');
        document.getElementById('sa-prog-label').textContent = `0 / ${msg.total} a scrapear`;
        break; }
        break;

      case 'player_start':
        document.getElementById('sa-cur-name').textContent = msg.name;
        document.getElementById('sa-cur-pos').innerHTML = `<span class="pb pb-${msg.pos}">${msg.pos}</span>`;
        document.getElementById('sa-cur-idx').textContent = `(${msg.idx}/${msg.total})`;
        document.getElementById('sa-current-box').style.display = 'block';
        appendLine(con, `[${msg.idx}/${msg.total}] ▶ ${msg.name} (${msg.pos})...`);
        break;

      case 'player_done': {
        // Actualizar contadores
        document.getElementById('sa-cnt-ok').textContent =
          parseInt(document.getElementById('sa-cnt-ok').textContent||0) + 1;
        // Barra y %
        document.getElementById('sa-bar').style.width = msg.pct + '%';
        document.getElementById('sa-pct').textContent = msg.pct.toFixed(1) + '%';
        document.getElementById('sa-prog-label').textContent =
          `${msg.processed} / ${msg.total} a scrapear`;
        // ETA y avg
        document.getElementById('sa-eta').textContent = fmtTime(msg.eta_s);
        document.getElementById('sa-avg').textContent = msg.avg_s;
        // Log
        const price = msg.market_price_usd ? fmtPrice(msg.market_price_usd) : '—';
        appendLine(con,
          `[${msg.idx}/${msg.total}] ✅ ${msg.name} · ${msg.count}p · ${msg.points_total}pts · ${price} · ${msg.elapsed_s}s`,
          'ok');
        saLineCount++;
        // Actualizar fila en la tabla de jugadores
        updatePlayerRowFromScrape(msg);
        break;
      }

      case 'skip': {
        const skip = parseInt(document.getElementById('sa-cnt-skip').textContent||0) + 1;
        document.getElementById('sa-cnt-skip').textContent = skip;
        if (msg.pct !== undefined) {
          document.getElementById('sa-bar').style.width = msg.pct + '%';
          document.getElementById('sa-pct').textContent = msg.pct.toFixed(1) + '%';
          document.getElementById('sa-prog-label').textContent = `${msg.processed} / ${msg.total} jugadores`;
        }
        if (msg.eta_s !== null && msg.eta_s !== undefined) {
          document.getElementById('sa-eta').textContent = fmtTime(msg.eta_s);
        }
        appendLine(con, `[skip] ${msg.name} (ya existe)`, 'warn');
        saLineCount++;
        break;
      }

      case 'player_error': {
        const err = parseInt(document.getElementById('sa-cnt-err').textContent||0) + 1;
        document.getElementById('sa-cnt-err').textContent = err;
        if (msg.pct !== undefined) {
          document.getElementById('sa-bar').style.width = msg.pct + '%';
          document.getElementById('sa-pct').textContent = msg.pct.toFixed(1) + '%';
        }
        appendLine(con, `[${msg.idx}/${msg.total}] ✗ ${msg.name} · ${msg.reason||'error'} · ${msg.elapsed_s}s`, 'err');
        saLineCount++;
        break;
      }

      case 'error':
        appendLine(con, '[ERROR] ' + msg.text, 'err');
        break;

      case 'done': {
        if (saElapsedTimer) { clearInterval(saElapsedTimer); saElapsedTimer = null; }
        scrapeAllES.close(); scrapeAllES = null;
        document.getElementById('sa-btn-start').classList.remove('d-none');
        document.getElementById('sa-btn-stop').classList.add('d-none');
        document.getElementById('sa-bar').style.width = '100%';
        document.getElementById('sa-pct').textContent = '100%';
        document.getElementById('sa-current-box').style.display = 'none';
        document.getElementById('sa-done-box').style.display = 'block';
        document.getElementById('sa-done-msg').textContent =
          `✅ Completado en ${fmtTime(msg.total_elapsed_s)}`;
        document.getElementById('sa-done-detail').textContent =
          `${msg.success} exitosos · ${msg.skipped} saltados · ${msg.errors} errores`;
        appendLine(con, '═'.repeat(60), 'info');
        appendLine(con, `Completado: ${msg.success} OK, ${msg.skipped} saltados, ${msg.errors} errores · ${fmtTime(msg.total_elapsed_s)}`, 'ok');
        document.getElementById('sa-line-count').textContent = `${saLineCount} líneas`;
        loadPlayers();
        // Refrescar campanita tras completar scrape
        checkUnscrapedMatches();
        break;
      }
    }
}

function stopScrapeAll() {
  if (scrapeAllES) { scrapeAllES.close(); scrapeAllES = null; }
  if (saElapsedTimer) { clearInterval(saElapsedTimer); saElapsedTimer = null; }
  document.getElementById('sa-btn-start').classList.remove('d-none');
  document.getElementById('sa-btn-stop').classList.add('d-none');
  document.getElementById('sa-prog-label').textContent = 'Detenido por el usuario';
  document.getElementById('sa-current-box').style.display = 'none';
  appendLine(document.getElementById('sa-console'), 'Detenido por el usuario', 'warn');
}

// ── Campanita: partidos pendientes ──────────────────────────────────────────
let _pendingMatches = [];

function checkUnscrapedMatches() {
  fetch('/api/matches/unscraped')
    .then(r => r.json())
    .then(data => {
      _pendingMatches = data.matches || [];
      const n = _pendingMatches.length;
      const bell = document.getElementById('bell-btn');
      const navBell = document.getElementById('nav-bell');
      if (n > 0) {
        document.getElementById('bell-count').textContent = n;
        bell.classList.remove('d-none');
        navBell.classList.remove('d-none');
        navBell.textContent = n;
        renderMatchPanel();
      } else {
        bell.classList.add('d-none');
        navBell.classList.add('d-none');
        document.getElementById('match-panel').classList.add('d-none');
      }
    })
    .catch(() => {});
}

function toggleMatchPanel() {
  const panel = document.getElementById('match-panel');
  panel.classList.toggle('d-none');
}

function renderMatchPanel() {
  const tbody = document.getElementById('match-panel-body');
  tbody.innerHTML = '';
  _pendingMatches.forEach(m => {
    const dt = new Date(m.start_time);
    const dateStr = dt.toLocaleDateString('es-CL', {day:'2-digit', month:'2-digit'});
    const timeStr = dt.toLocaleTimeString('es-CL', {hour:'2-digit', minute:'2-digit'});
    const teamIds = m.teams_to_scrape.map(t => t.id).join(',');
    const teamNames = m.teams_to_scrape.map(t => t.name).join(' + ');
    tbody.innerHTML += `<tr>
      <td class="text-muted small">${dateStr} ${timeStr}</td>
      <td class="text-muted small">J${m.round || '?'}</td>
      <td><strong>${m.home}</strong> vs <strong>${m.away}</strong></td>
      <td>${m.home_score ?? '?'} - ${m.away_score ?? '?'}</td>
      <td>
        <button class="btn btn-xs btn-warning py-0 px-2" style="font-size:.75rem"
                data-ids="${teamIds}" data-label="${teamNames}"
                onclick="scrapeTeamIds(this.dataset.ids, this.dataset.label)">
          <i class="bi bi-lightning-fill"></i> Re-scrapear
        </button>
      </td>
    </tr>`;
  });
}

function scrapeTeamIds(teamIds, label) {
  const con = document.getElementById('sa-console');
  con.innerHTML = '';
  saReset();
  saWallStart = Date.now();
  saElapsedTimer = setInterval(() => {
    if (saWallStart) document.getElementById('sa-elapsed').textContent = fmtTime((Date.now()-saWallStart)/1000);
  }, 1000);
  document.getElementById('sa-btn-start').classList.add('d-none');
  document.getElementById('sa-btn-stop').classList.remove('d-none');
  document.getElementById('sa-prog-label').textContent = 'Iniciando...';
  document.getElementById('sa-current-box').style.display = 'block';
  document.getElementById('match-panel').classList.add('d-none');

  const limit = document.getElementById('sa-limit').value;
  appendLine(con, `Re-scrapeando jugadores de: ${label}`, 'info');

  if (scrapeAllES) scrapeAllES.close();
  const params = new URLSearchParams({ limit, team_ids: teamIds });
  scrapeAllES = new EventSource(`/api/scrape-all/stream?${params}`);
  scrapeAllES.onmessage = e => {
    const msg = JSON.parse(e.data);
    if (typeof msg !== 'object') return;
    // Reusar el mismo handler del scrape-all normal
    handleScrapeAllMsg(msg, con);
  };
  scrapeAllES.onerror = () => {
    if (saElapsedTimer) { clearInterval(saElapsedTimer); saElapsedTimer = null; }
    appendLine(con, '[ERROR] Conexion perdida', 'err');
    document.getElementById('sa-btn-start').classList.remove('d-none');
    document.getElementById('sa-btn-stop').classList.add('d-none');
  };
}

function scrapeAllPendingMatches() {
  const allIds = [...new Set(_pendingMatches.flatMap(m => m.teams_to_scrape.map(t => t.id)))].join(',');
  const allNames = [...new Set(_pendingMatches.flatMap(m => m.teams_to_scrape.map(t => t.name)))].join(', ');
  scrapeTeamIds(allIds, allNames);
}

function updatePlayerRowFromScrape(msg) {
  // Actualiza la fila del jugador en la DataTable sin recargar todo
  const now = new Date().toISOString().slice(0,16).replace('T',' ');
  const idx = playersData.findIndex(p => p.id === msg.id);
  if (idx >= 0) {
    playersData[idx] = Object.assign({}, playersData[idx], {
      has_data: true,
      points_total: msg.points_total || 0,
      avg_points: msg.avg_points || 0,
      market_price_usd: msg.market_price_usd || 0,
      count: msg.count || 0,
      last_scraped: now,
    });
    // Actualizar la fila en el DataTable sin resetear paginación
    dt.rows().every(function() {
      if (this.data() && this.data().id === msg.id) {
        this.data(playersData[idx]).invalidate();
      }
    });
    if (currentFilter === 'all' || currentFilter === playersData[idx].position) {
      dt.draw(false);
    }
  }
}

// ══════════════════════════════════════════════════════════════════════════════
// PLANTELES
// ══════════════════════════════════════════════════════════════════════════════
let squadsES = null;

async function loadSquadsPage() {
  loadSquadsInfo();
  loadSquadsList();
  loadSquadsHistory();
}

async function loadSquadsInfo() {
  try {
    const r = await fetch('/api/squads/info');
    const s = await r.json();
    const box = document.getElementById('squads-info-box');
    if (!s.exists) {
      box.innerHTML = `
        <div style="color:var(--ylw)"><i class="bi bi-exclamation-triangle me-1"></i>squads.json no encontrado</div>
        <div style="font-size:.82rem;color:var(--mut);margin-top:6px">Haz clic en <strong>Actualizar Planteles</strong> para generar el archivo scrapeando la liga.</div>`;
    } else if (s.error) {
      box.innerHTML = `<div style="color:var(--red)">Error: ${s.error}</div>`;
    } else {
      box.innerHTML = `
        <div class="d-flex gap-4">
          <div><div style="font-size:1.6rem;font-weight:700;color:var(--acc)">${s.teams}</div><div style="font-size:.75rem;color:var(--mut)">EQUIPOS</div></div>
          <div><div style="font-size:1.6rem;font-weight:700;color:var(--grn)">${s.players}</div><div style="font-size:.75rem;color:var(--mut)">JUGADORES</div></div>
        </div>
        <div style="font-size:.78rem;color:var(--mut);margin-top:8px"><i class="bi bi-clock me-1"></i>Actualizado: ${s.updated}</div>`;
    }
  } catch(e) {
    document.getElementById('squads-info-box').innerHTML = `<div style="color:var(--red)">Error: ${e.message}</div>`;
  }
}

async function loadSquadsList() {
  const box = document.getElementById('squads-list-box');
  try {
    const teams = await fetch('/api/squads/teams').then(r => r.json());
    if (!teams.length) {
      box.innerHTML = '<div class="text-center py-4" style="color:var(--mut)">Sin datos de planteles. Actualiza primero.</div>';
      return;
    }
    const rows = teams.map(t => {
      const warn = t.player_count < 10
        ? `<i class="bi bi-exclamation-triangle-fill" style="color:var(--ylw)" title="Pocos jugadores — considera re-scrapear"></i> `
        : '';
      const countColor = t.player_count < 10 ? 'color:var(--ylw)' : 'color:var(--txt)';
      return `<tr>
        <td style="padding:9px 14px;font-weight:500;color:var(--txt)">${warn}${esc(t.name)}</td>
        <td style="padding:9px 14px;text-align:center;${countColor}">${t.player_count}</td>
        <td style="padding:9px 14px;text-align:right">
          <button class="btn btn-sm btn-outline-secondary" style="padding:2px 10px"
                  onclick="scrapeTeam('${t.team_url}','${esc(t.name)}')"
                  title="Re-scrapear solo este equipo">
            <i class="bi bi-arrow-repeat"></i>
          </button>
        </td>
      </tr>`;
    }).join('');
    box.innerHTML = `
      <table style="width:100%;border-collapse:collapse;font-size:.88rem">
        <thead>
          <tr style="border-bottom:1px solid var(--bdr);font-size:.75rem;color:var(--mut);text-transform:uppercase">
            <th style="padding:7px 14px">Equipo</th>
            <th style="padding:7px 14px;text-align:center">Jugadores</th>
            <th style="padding:7px 14px;text-align:right">Acción</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>`;
  } catch(e) {
    box.innerHTML = `<div class="p-3" style="color:var(--red)">Error: ${e.message}</div>`;
  }
}

// ── Scrapeo individual de equipo ──────────────────────────────────────────────
let teamScrapeES = null;

function scrapeTeam(teamUrl, teamName) {
  const modal = document.getElementById('squad-team-modal');
  const con   = document.getElementById('squad-team-console');
  const title = document.getElementById('squad-team-modal-title');
  const status = document.getElementById('squad-team-status');
  const closeBtn = document.getElementById('squad-team-close-btn');

  con.innerHTML = '';
  title.textContent = `Scrapeando ${teamName}...`;
  status.textContent = 'Iniciando...';
  status.style.color = 'var(--mut)';
  closeBtn.classList.add('d-none');
  modal.style.display = 'flex';

  if (teamScrapeES) teamScrapeES.close();
  teamScrapeES = new EventSource(`/api/squads/team/stream?team_url=${encodeURIComponent(teamUrl)}`);

  teamScrapeES.onmessage = e => {
    try {
      const msg = JSON.parse(e.data);
      if (msg.type === 'line') {
        const cls = msg.text.includes('ERROR') ? 'err' : msg.text.includes('OK') ? 'ok' : 'info';
        appendLine(con, msg.text, cls);
      } else if (msg.type === 'done') {
        teamScrapeES.close(); teamScrapeES = null;
        closeBtn.classList.remove('d-none');
        if (msg.ok) {
          status.textContent = `✓ ${msg.text}`;
          status.style.color = 'var(--grn)';
          appendLine(con, msg.text, 'ok');
          loadSquadsInfo();
          loadSquadsList();
          loadSquadsHistory();
        } else {
          status.textContent = `✗ ${msg.text}`;
          status.style.color = 'var(--red)';
          appendLine(con, msg.text, 'err');
        }
      }
    } catch {}
  };
  teamScrapeES.onerror = () => {
    if (teamScrapeES) { teamScrapeES.close(); teamScrapeES = null; }
    status.textContent = 'Error de conexión';
    status.style.color = 'var(--red)';
    closeBtn.classList.remove('d-none');
  };
}

// ── Historial de scrapes de planteles ────────────────────────────────────────
async function loadSquadsHistory() {
  const box = document.getElementById('squads-history-box');
  try {
    const history = await fetch('/api/squads/history').then(r => r.json());
    if (!history.length) {
      box.innerHTML = '<div class="text-center py-3" style="color:var(--mut);font-size:.85rem">Sin historial aún. Los scrapes futuros quedarán registrados aquí.</div>';
      return;
    }

    const rows = history.map((h, i) => {
      const date = h.date ? h.date.replace('T', ' ') : '—';
      const typeLabel = h.type === 'full'
        ? '<span style="color:var(--acc);font-size:.75rem">COMPLETO</span>'
        : `<span style="color:var(--ylw);font-size:.75rem">EQUIPO</span>`;
      const teamLabel = h.team ? ` · ${esc(h.team)}` : '';
      const added   = h.players_added   || [];
      const removed = h.players_removed || [];
      const xfers   = h.transfers       || [];
      const tAdded  = h.teams_added     || [];
      const tRem    = h.teams_removed   || [];

      const badge = (n, color, sign) => n
        ? `<span style="color:${color};font-weight:600">${sign}${n}</span>`
        : '';

      const summary = [
        badge(added.length,   'var(--grn)', '+'),
        badge(removed.length, 'var(--red)', '-'),
        badge(xfers.length,   'var(--ylw)', '⇄ '),
      ].filter(Boolean).join(' <span style="color:var(--bdr)">|</span> ') || '<span style="color:var(--mut)">Sin cambios</span>';

      // Detalle expandible
      const detailId = `hist-detail-${i}`;
      let detailHtml = '';

      if (added.length) {
        detailHtml += `<div style="margin-top:6px"><span style="color:var(--grn);font-weight:600">+ Nuevos (${added.length}):</span> <span style="color:var(--txt)">${added.map(p => `${esc(p.name)} <span style="color:var(--mut);font-size:.78rem">(${esc(p.team)})</span>`).join(', ')}</span></div>`;
      }
      if (removed.length) {
        detailHtml += `<div style="margin-top:4px"><span style="color:var(--red);font-weight:600">- Eliminados (${removed.length}):</span> <span style="color:var(--txt)">${removed.map(p => `${esc(p.name)} <span style="color:var(--mut);font-size:.78rem">(${esc(p.team)})</span>`).join(', ')}</span></div>`;
      }
      if (xfers.length) {
        detailHtml += `<div style="margin-top:4px"><span style="color:var(--ylw);font-weight:600">⇄ Traspasos (${xfers.length}):</span> <span style="color:var(--txt)">${xfers.map(x => `${esc(x.name)} <span style="color:var(--mut);font-size:.78rem">${esc(x.from)} → ${esc(x.to)}</span>`).join(', ')}</span></div>`;
      }
      if (tAdded.length) {
        detailHtml += `<div style="margin-top:4px"><span style="color:var(--grn);font-weight:600">+ Equipos nuevos:</span> <span style="color:var(--txt)">${tAdded.map(esc).join(', ')}</span></div>`;
      }
      if (tRem.length) {
        detailHtml += `<div style="margin-top:4px"><span style="color:var(--red);font-weight:600">- Equipos eliminados:</span> <span style="color:var(--txt)">${tRem.map(esc).join(', ')}</span></div>`;
      }
      if (!detailHtml) detailHtml = '<div style="color:var(--mut);font-size:.82rem;margin-top:4px">Sin cambios en este scrape.</div>';

      const counter = `<span style="color:var(--mut);font-size:.75rem">${h.total_before ?? '?'} → ${h.total_after ?? '?'} jugadores</span>`;

      return `
        <div style="border-bottom:1px solid var(--bdr);padding:10px 14px">
          <div class="d-flex justify-content-between align-items-center" style="cursor:pointer"
               onclick="this.nextElementSibling.classList.toggle('d-none')">
            <div class="d-flex align-items-center gap-2 flex-wrap">
              ${typeLabel}
              <span style="color:var(--mut);font-size:.82rem">${date}${teamLabel}</span>
              <span style="font-size:.85rem">${summary}</span>
            </div>
            <div class="d-flex align-items-center gap-2">
              ${counter}
              <i class="bi bi-chevron-down" style="color:var(--mut);font-size:.75rem"></i>
            </div>
          </div>
          <div class="d-none" style="font-size:.82rem;margin-top:6px;padding-left:4px">
            ${detailHtml}
          </div>
        </div>`;
    }).join('');

    box.innerHTML = rows;
  } catch(e) {
    box.innerHTML = `<div class="p-3" style="color:var(--red)">Error: ${e.message}</div>`;
  }
}

function closeTeamScrapeModal() {
  if (teamScrapeES) { teamScrapeES.close(); teamScrapeES = null; }
  document.getElementById('squad-team-modal').style.display = 'none';
}

let squadsTimer = null;
let squadsStart = null;
let squadsTeamsDone = 0;
let squadsTeamsTotal = 0;

function squadsElapsed() {
  if (!squadsStart) return '';
  const s = Math.floor((Date.now() - squadsStart) / 1000);
  const m = Math.floor(s / 60), r = s % 60;
  return m > 0 ? `${m}m ${r}s` : `${r}s`;
}

function squadsUpdateTimer() {
  const el = document.getElementById('squads-timer');
  if (el) el.textContent = squadsElapsed();
}

function squadsSetProgress(done, total) {
  squadsTeamsDone = done; squadsTeamsTotal = total;
  const bar = document.getElementById('squads-progress-bar');
  const lbl = document.getElementById('squads-progress-lbl');
  if (!bar || !lbl) return;
  const pct = total > 0 ? Math.round(done / total * 100) : 0;
  bar.style.width = pct + '%';
  bar.setAttribute('aria-valuenow', pct);
  lbl.textContent = total > 0 ? `${done} / ${total} equipos` : '';
}

function startSquadsScrape() {
  const con = document.getElementById('squads-console');
  con.innerHTML = '';
  document.getElementById('squads-btn-start').classList.add('d-none');
  document.getElementById('squads-btn-stop').classList.remove('d-none');

  // Mostrar barra de progreso e indicador de tiempo
  const progressHtml = `
    <div id="squads-progress-wrap" class="px-3 pt-2 pb-1">
      <div class="d-flex justify-content-between align-items-center mb-1" style="font-size:.8rem;color:var(--mut)">
        <span id="squads-progress-lbl">Iniciando...</span>
        <span>⏱ <span id="squads-timer">0s</span></span>
      </div>
      <div class="progress" style="height:6px;background:var(--bdr)">
        <div id="squads-progress-bar" class="progress-bar bg-primary" role="progressbar"
             style="width:0%;transition:width .4s" aria-valuenow="0" aria-valuemin="0" aria-valuemax="100"></div>
      </div>
    </div>`;
  const progressWrap = document.getElementById('squads-progress-wrap');
  if (!progressWrap) {
    document.getElementById('squads-console').insertAdjacentHTML('beforebegin', progressHtml);
  } else {
    progressWrap.outerHTML = progressHtml;
  }
  squadsSetProgress(0, 0);

  squadsStart = Date.now();
  squadsTeamsDone = 0; squadsTeamsTotal = 0;
  if (squadsTimer) clearInterval(squadsTimer);
  squadsTimer = setInterval(squadsUpdateTimer, 1000);

  appendLine(con, '🔄 Iniciando scrape de planteles de la Primera División...', 'info');

  if (squadsES) squadsES.close();
  squadsES = new EventSource('/api/squads/stream');
  squadsES.onmessage = e => {
    try {
      const msg = JSON.parse(e.data);
      if (msg.type === 'line') {
        const txt = msg.text || '';
        // Detectar línea de equipos encontrados: "[squads] N equipos encontrados."
        const mTotal = txt.match(/\[squads\]\s+(\d+)\s+equipos encontrados/i);
        if (mTotal) { squadsSetProgress(0, parseInt(mTotal[1])); }
        // Detectar equipo completado: "[squads]   OK ..."
        const mDone = txt.match(/\[squads\]\s+OK\s/);
        if (mDone) { squadsTeamsDone++; squadsSetProgress(squadsTeamsDone, squadsTeamsTotal); }
        // Detectar equipo con error: "[squads]   ERROR ..."
        const mErr = txt.match(/\[squads\]\s+ERROR\s/);
        if (mErr) { squadsTeamsDone++; squadsSetProgress(squadsTeamsDone, squadsTeamsTotal); }

        // Color según contenido
        let cls = '';
        if (txt.match(/\[squads\]\s+OK\s/)) cls = 'ok';
        else if (txt.match(/\[squads\]\s+ERROR\s/) || txt.includes('Error')) cls = 'err';
        else if (txt.includes('ADVERTENCIA') || txt.includes('Completado')) cls = 'warn';
        else if (txt.includes('[squads]')) cls = 'info';
        appendLine(con, txt, cls);
      } else if (msg.type === 'done') {
        if (squadsTimer) { clearInterval(squadsTimer); squadsTimer = null; }
        squadsES.close(); squadsES = null;
        document.getElementById('squads-btn-start').classList.remove('d-none');
        document.getElementById('squads-btn-stop').classList.add('d-none');
        squadsSetProgress(squadsTeamsTotal || squadsTeamsDone, squadsTeamsTotal || squadsTeamsDone);
        const elapsed = squadsElapsed();
        appendLine(con, `${msg.text}  (${elapsed})`, msg.ok ? 'ok' : 'err');
        if (msg.ok) {
          loadSquadsInfo();
          loadSquadsList();
          loadSquadsHistory();
        }
      }
    } catch {}
  };
  squadsES.onerror = () => {
    if (squadsTimer) { clearInterval(squadsTimer); squadsTimer = null; }
    if (squadsES) { squadsES.close(); squadsES = null; }
    document.getElementById('squads-btn-start').classList.remove('d-none');
    document.getElementById('squads-btn-stop').classList.add('d-none');
    appendLine(document.getElementById('squads-console'), '[ERROR] Conexión perdida', 'err');
  };
}

function stopSquadsScrape() {
  if (squadsTimer) { clearInterval(squadsTimer); squadsTimer = null; }
  if (squadsES) { squadsES.close(); squadsES = null; }
  document.getElementById('squads-btn-start').classList.remove('d-none');
  document.getElementById('squads-btn-stop').classList.add('d-none');
  appendLine(document.getElementById('squads-console'), `⏹ Detenido (${squadsElapsed()})`, 'warn');
}

// ══════════════════════════════════════════════════════════════════════════════
// STATS
// ══════════════════════════════════════════════════════════════════════════════
function fmtPrice(usd) {
  if (!usd) return '—';
  if (usd >= 1_000_000) {
    return '$' + (usd / 1_000_000).toFixed(2) + 'M';
  }
  return '$' + Math.round(usd / 1000) + 'K';
}

async function loadStats() {
  document.getElementById('stats-content').innerHTML =
    '<div class="text-center py-5"><span class="spin fs-3">⚽</span></div>';
  try {
    const r = await fetch('/api/stats');
    const s = await r.json();
    const posLabel = {ARQ:'Porteros',POR:'Porteros',DEF:'Defensas',VOL:'Mediocampistas',MED:'Mediocampistas',DEL:'Delanteros'};
    const posMap   = {ARQ:'POR',POR:'POR',DEF:'DEF',VOL:'MED',MED:'MED',DEL:'DEL'};

    const srcNote = s.source === 'json'
      ? ' <small style="color:var(--mut)">(archivos locales)</small>'
      : s.source === 'sqlite' ? ' <small style="color:var(--mut)">(SQLite)</small>' : '';
    const pct = s.total_players > 0 ? Math.min(100,(s.json_count/s.total_players*100)).toFixed(0) : 0;

    // KPIs principales
    const mainKpis = `
      <div class="row g-3 mb-4">
        <div class="col-6 col-md-3">
          <div class="kpi" style="border-color:var(--acc)">
            <div class="kpi-val" style="color:var(--acc)">${s.total_players}</div>
            <div class="kpi-lbl">Jugadores${srcNote}</div>
          </div>
        </div>
        <div class="col-6 col-md-3">
          <div class="kpi" style="border-color:var(--grn)">
            <div class="kpi-val" style="color:var(--grn)">${s.json_count}</div>
            <div class="kpi-lbl">Con datos scrapeados</div>
          </div>
        </div>
        <div class="col-6 col-md-3">
          <div class="kpi" style="border-color:var(--ylw)">
            <div class="kpi-val" style="color:var(--ylw)">${s.total_players - s.json_count}</div>
            <div class="kpi-lbl">Sin scrapear</div>
          </div>
        </div>
        <div class="col-6 col-md-3">
          <div class="kpi" style="border-color:#a78bfa">
            <div class="kpi-val" style="color:#a78bfa">${Object.keys(s.by_team||{}).filter(t=>t!=='—').length}</div>
            <div class="kpi-lbl">Equipos con datos</div>
          </div>
        </div>
      </div>`;

    // KPIs económicos
    const totalValM = s.total_value_usd ? (s.total_value_usd/1_000_000).toFixed(1) : '—';
    const economicKpis = s.avg_price_usd ? `
      <div class="row g-3 mb-4">
        <div class="col-6 col-md-3">
          <div class="kpi" style="border-color:var(--grn)">
            <div class="kpi-val" style="color:var(--grn);font-size:1.5rem">${fmtPrice(s.avg_price_usd)}</div>
            <div class="kpi-lbl">Precio promedio</div>
          </div>
        </div>
        <div class="col-6 col-md-3">
          <div class="kpi" style="border-color:var(--grn)">
            <div class="kpi-val" style="color:var(--grn);font-size:1.5rem">$${totalValM}M</div>
            <div class="kpi-lbl">Valor total plantilla</div>
          </div>
        </div>
        <div class="col-6 col-md-3">
          <div class="kpi" style="border-color:var(--ylw)">
            <div class="kpi-val" style="color:var(--ylw);font-size:1.5rem">${s.avg_points||0}</div>
            <div class="kpi-lbl">Puntos promedio</div>
          </div>
        </div>
        <div class="col-6 col-md-3">
          <div class="kpi" style="border-color:var(--ylw)">
            <div class="kpi-val" style="color:var(--ylw);font-size:1.5rem">${s.players_priced||0}</div>
            <div class="kpi-lbl">Jugadores con precio</div>
          </div>
        </div>
      </div>` : '';

    // Jugador destacado (solo el más caro)
    const me = s.most_expensive;
    const destacados = me ? `
      <div class="row g-3 mb-4">
        <div class="col-md-6">
          <div class="card h-100">
            <div class="card-header" style="font-size:.8rem">💰 Jugador más caro</div>
            <div class="card-body d-flex align-items-center gap-3">
              <span class="pb pb-${me.pos}" style="font-size:1rem">${me.pos}</span>
              <div>
                <div style="font-weight:700;font-size:1.05rem;color:var(--txt)">${esc(me.name)}</div>
                <div style="font-size:.85rem;color:var(--mut)">${esc(me.team)}</div>
              </div>
              <div class="ms-auto" style="color:var(--grn);font-weight:700;font-size:1.2rem">${fmtPrice(me.price)}</div>
            </div>
          </div>
        </div>
      </div>` : '';

    // Equipo ideal 4-3-3 — orden visual: DEL arriba, POR abajo (como cancha real)
    const it = s.ideal_team || {};
    const idealCost = s.ideal_cost || 0;
    const posOrder = ['DEL','MED','DEF','POR'];
    const posRowLabel = {POR:'Portero',DEF:'Defensas',MED:'Mediocampistas',DEL:'Delanteros'};
    const idealRows = posOrder.map(pos => {
      const pl = it[pos] || [];
      if (!pl.length) return '';
      const cards = pl.map(p => `
        <div class="d-flex flex-column align-items-center text-center" style="min-width:90px;max-width:130px;flex:1">
          <span class="pb pb-${pos}" style="font-size:.75rem;margin-bottom:4px">${pos}</span>
          <div style="font-weight:600;font-size:.82rem;color:var(--txt);line-height:1.2">${esc(p.name)}</div>
          <div style="font-size:.72rem;color:var(--mut);margin-top:2px">${esc(p.team)}</div>
          <div style="font-size:.8rem;color:var(--grn);font-weight:700;margin-top:3px">${fmtPrice(p.price)}</div>
        </div>`).join('');
      const isLast = pos === 'POR';
      return `<div class="d-flex justify-content-center gap-3 flex-wrap py-2" style="${isLast ? '' : 'border-bottom:1px solid var(--bdr)'}">${cards}</div>`;
    }).join('');

    const idealCard = idealRows ? `
      <div class="card mb-4">
        <div class="card-header d-flex justify-content-between align-items-center">
          <span>&#127944; Equipo Ideal <span style="color:var(--mut);font-size:.8rem">4-3-3</span></span>
          <span style="color:var(--grn);font-weight:700">${fmtPrice(idealCost)} <span style="color:var(--mut);font-size:.8rem">total</span></span>
        </div>
        <div class="card-body p-2">${idealRows}</div>
      </div>` : '';

    // Barra de cobertura
    const coverageBar = `
      <div class="card mb-4">
        <div class="card-header">Cobertura de scraping</div>
        <div class="card-body">
          <div class="d-flex justify-content-between mb-1" style="font-size:.85rem;color:var(--txt)">
            <span>${s.json_count} scrapeados de ${s.total_players}</span><span>${pct}%</span>
          </div>
          <div class="progress" style="height:12px">
            <div class="progress-bar" style="width:${pct}%;background:var(--grn)"></div>
          </div>
        </div>
      </div>`;

    // Por posición
    const posCards = Object.entries(s.by_position||{})
      .filter(([,v]) => v > 0)
      .map(([pos,cnt]) => {
        const avg = (s.by_pos_avg_price||{})[pos];
        return `
        <div class="col-6 col-sm-3">
          <div class="kpi text-center">
            <div class="mb-2"><span class="pb pb-${posMap[pos]||pos}">${posMap[pos]||pos}</span></div>
            <div class="kpi-val">${cnt}</div>
            <div class="kpi-lbl">${posLabel[pos]||pos}</div>
            ${avg ? `<div style="font-size:.72rem;color:var(--grn);margin-top:4px">${fmtPrice(avg)} prom.</div>` : ''}
          </div>
        </div>`;
      }).join('');

    // ── Cobertura de campos ──────────────────────────────────────────────────
    const cov = s.field_coverage || [];
    const covRows = cov.map(f => {
      const pct = f.pct;
      const barColor = pct === 0 ? 'var(--red,#e55)' : pct < 3 ? 'var(--ylw)' : 'var(--grn)';
      const badge = pct === 0
        ? `<span style="color:var(--red,#e55);font-weight:700">SIN DATOS</span>`
        : `<span style="color:${barColor};font-weight:600">${pct}%</span>`;
      return `<tr>
        <td style="font-size:.85rem;padding:6px 8px;color:var(--txt)">${f.label}</td>
        <td style="padding:6px 8px;width:55%;vertical-align:middle">
          <div style="background:var(--bdr);border-radius:4px;height:8px;overflow:hidden">
            <div style="width:${Math.min(pct,100)}%;height:100%;background:${barColor};border-radius:4px;transition:width .4s"></div>
          </div>
        </td>
        <td style="padding:6px 8px;text-align:right;white-space:nowrap;font-size:.82rem">
          ${badge} <span style="color:var(--mut);font-size:.78rem">(${f.nonzero.toLocaleString()} partidos)</span>
        </td>
      </tr>`;
    }).join('');
    const covCard = cov.length ? `
      <div class="card mt-3">
        <div class="card-header d-flex justify-content-between align-items-center">
          <span>&#128202; Cobertura de campos scrapeados</span>
          <span style="color:var(--mut);font-size:.8rem">${(cov[0]?.total_matches||0).toLocaleString()} partidos totales</span>
        </div>
        <div class="card-body p-0">
          <table style="width:100%;border-collapse:collapse">
            <thead><tr style="border-bottom:1px solid var(--bdr);font-size:.78rem;color:var(--mut)">
              <th style="padding:5px 8px">Campo</th><th style="padding:5px 8px">Cobertura</th><th style="padding:5px 8px;text-align:right">Registros</th>
            </tr></thead>
            <tbody>${covRows}</tbody>
          </table>
        </div>
      </div>` : '';

    document.getElementById('stats-content').innerHTML =
      mainKpis + economicKpis + destacados + idealCard + coverageBar +
      `<div class="card"><div class="card-header">Por posición</div>
       <div class="card-body"><div class="row g-3">${posCards}</div></div></div>` +
      covCard;

  } catch(e) {
    document.getElementById('stats-content').innerHTML =
      `<div class="alert alert-danger">${e.message}</div>`;
  }
}

// ══════════════════════════════════════════════════════════════════════════════
// EQUIPOS
// ══════════════════════════════════════════════════════════════════════════════
let _teamsData = [];

function toggleTeamDetail(idx) {
  const det = document.getElementById('team-detail-' + idx);
  const ico = document.getElementById('team-ico-' + idx);
  const row = document.getElementById('team-row-' + idx);
  if (!det) return;
  const open = det.style.display !== 'none';
  det.style.display = open ? 'none' : '';
  ico.textContent = open ? '▶' : '▼';
  row.style.background = open ? '' : 'var(--hover,rgba(255,255,255,.04))';
}

let _teamsSortKey = 'name';
let _teamsSortAsc = true;

async function loadTeams() {
  document.getElementById('teams-content').innerHTML =
    '<div class="text-center py-5"><span class="spin fs-3">⚽</span></div>';
  try {
    const r = await fetch('/api/teams');
    _teamsData = await r.json();
    if (!_teamsData.length) {
      document.getElementById('teams-content').innerHTML =
        '<div class="alert alert-warning">No hay datos de equipos. Scrapea jugadores primero.</div>';
      return;
    }
    const totalVal     = _teamsData.reduce((s,t) => s + (t.total_value||0), 0);
    const totalPts     = _teamsData.reduce((s,t) => s + (t.total_points||0), 0);
    const totalPlayers = _teamsData.reduce((s,t) => s + (t.player_count||0), 0);

    const thStyle  = 'padding:7px 12px;cursor:pointer;user-select:none;white-space:nowrap';
    const thStyleC = thStyle + ';text-align:center';
    const thStyleR = thStyle + ';text-align:right';

    document.getElementById('teams-content').innerHTML = `
      <div class="card">
        <div class="card-header d-flex justify-content-between align-items-center">
          <span>&#127944; Equipos — ${_teamsData.length} equipos, ${totalPlayers} jugadores scrapeados</span>
          <span style="color:var(--mut);font-size:.8rem">Click fila para ver plantilla · Click columna para ordenar</span>
        </div>
        <div class="card-body p-0">
          <table style="width:100%;border-collapse:collapse">
            <thead>
              <tr id="teams-thead" style="border-bottom:1px solid var(--bdr);font-size:.75rem;color:var(--mut);text-transform:uppercase;letter-spacing:.04em">
                <th style="padding:7px 12px;width:32px"></th>
                <th style="${thStyle}"         onclick="sortTeams('name')">Equipo</th>
                <th style="${thStyleC}"        onclick="sortTeams('player_count')">Jugadores</th>
                <th style="${thStyleR}"        onclick="sortTeams('total_value')">Valor total</th>
                <th style="${thStyleR}"        onclick="sortTeams('total_points')">Puntos</th>
                <th style="${thStyleR}"        onclick="sortTeams('avg_pts')">Pts/jug.</th>
              </tr>
            </thead>
            <tbody id="teams-tbody" style="font-size:.88rem"></tbody>
            <tfoot>
              <tr style="border-top:2px solid var(--bdr);font-weight:700;font-size:.85rem;color:var(--mut)">
                <td colspan="2" style="padding:8px 12px">TOTAL LIGA</td>
                <td style="padding:8px 12px;text-align:center">${totalPlayers}</td>
                <td style="padding:8px 12px;text-align:right;color:var(--grn)">${fmtPrice(totalVal)}</td>
                <td style="padding:8px 12px;text-align:right;color:var(--ylw)">${totalPts}</td>
                <td style="padding:8px 12px;text-align:right">${totalPlayers ? (totalPts/totalPlayers).toFixed(1) : '—'}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      </div>`;
    renderTeamsTable();
  } catch(e) {
    document.getElementById('teams-content').innerHTML =
      `<div class="alert alert-danger">${e.message}</div>`;
  }
}

function sortTeams(key) {
  if (_teamsSortKey === key) {
    _teamsSortAsc = !_teamsSortAsc;
  } else {
    _teamsSortKey = key;
    _teamsSortAsc = key === 'name';  // nombre: A→Z por defecto; números: mayor→menor
  }
  renderTeamsTable();
}

function renderTeamsTable() {
  const tbody = document.getElementById('teams-tbody');
  if (!tbody || !_teamsData) return;

  // Ordenar copia
  const sorted = [..._teamsData].sort((a, b) => {
    let va, vb;
    if (_teamsSortKey === 'name') {
      va = (a.name || '').toLowerCase();
      vb = (b.name || '').toLowerCase();
      return _teamsSortAsc ? va.localeCompare(vb) : vb.localeCompare(va);
    }
    if (_teamsSortKey === 'avg_pts') {
      va = a.player_count ? a.total_points / a.player_count : 0;
      vb = b.player_count ? b.total_points / b.player_count : 0;
    } else {
      va = a[_teamsSortKey] || 0;
      vb = b[_teamsSortKey] || 0;
    }
    return _teamsSortAsc ? va - vb : vb - va;
  });

  // Indicadores de orden en encabezados
  const keys = ['name', 'player_count', 'total_value', 'total_points', 'avg_pts'];
  const ths  = document.querySelectorAll('#teams-thead th');
  // ths[0] = expand col, ths[1..5] = columnas ordenables
  keys.forEach((k, i) => {
    const th = ths[i + 1];
    if (!th) return;
    const labels = ['Equipo', 'Jugadores', 'Valor total', 'Puntos', 'Pts/jug.'];
    const arrow  = _teamsSortKey === k ? (_teamsSortAsc ? ' ▲' : ' ▼') : '';
    th.innerHTML = labels[i] + `<span style="color:var(--acc)">${arrow}</span>`;
  });

  // Filas
  tbody.innerHTML = sorted.map((t, idx) => {
    const origIdx = _teamsData.indexOf(t);
    const avgPts  = t.player_count ? (t.total_points / t.player_count).toFixed(1) : '—';
    return `
      <tr id="team-row-${origIdx}" onclick="toggleTeamDetail(${origIdx})"
          style="cursor:pointer;transition:background .15s">
        <td style="padding:10px 12px;font-size:.8rem;color:var(--mut);text-align:center">
          <span id="team-ico-${origIdx}" style="font-size:.65rem">▶</span>
        </td>
        <td style="padding:10px 12px;font-weight:600;color:var(--txt)">${esc(t.name)}</td>
        <td style="padding:10px 12px;text-align:center;color:var(--mut)">${t.player_count}</td>
        <td style="padding:10px 12px;text-align:right;color:var(--grn);font-weight:700">${t.total_value ? fmtPrice(t.total_value) : '—'}</td>
        <td style="padding:10px 12px;text-align:right;color:var(--ylw)">${t.total_points || '—'}</td>
        <td style="padding:10px 12px;text-align:right;color:var(--mut);font-size:.82rem">${avgPts}</td>
      </tr>
      <tr id="team-detail-${origIdx}" style="display:none">
        <td colspan="6" style="padding:0;background:var(--bg2,var(--bg))">
          ${buildTeamDetail(t)}
        </td>
      </tr>`;
  }).join('');
}

function buildTeamDetail(t) {
  const rows = t.players.map(p => `
    <tr style="border-bottom:1px solid var(--bdr)">
      <td style="padding:6px 16px 6px 40px"><span class="pb pb-${p.pos}">${p.pos}</span></td>
      <td style="padding:6px 12px;font-weight:500;color:var(--txt)">${esc(p.name)}</td>
      <td style="padding:6px 12px;text-align:right;color:var(--grn)">${p.price ? fmtPrice(p.price) : '<span style="color:var(--mut)">—</span>'}</td>
      <td style="padding:6px 12px;text-align:right;color:var(--ylw)">${p.pts != null ? p.pts : '<span style="color:var(--mut)">—</span>'}</td>
      <td style="padding:6px 12px;text-align:right;color:var(--mut);font-size:.8rem">${p.avg ? p.avg.toFixed(1) : '—'}</td>
    </tr>`).join('');
  return `
    <table style="width:100%;border-collapse:collapse;font-size:.83rem">
      <thead>
        <tr style="font-size:.72rem;color:var(--mut);border-bottom:1px solid var(--bdr)">
          <th style="padding:5px 12px 5px 40px;width:60px">Pos</th>
          <th style="padding:5px 12px">Nombre</th>
          <th style="padding:5px 12px;text-align:right">Precio</th>
          <th style="padding:5px 12px;text-align:right">Pts</th>
          <th style="padding:5px 12px;text-align:right">Prom.</th>
        </tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>`;
}

// ══════════════════════════════════════════════════════════════════════════════
// STATUS CHECK
// ══════════════════════════════════════════════════════════════════════════════
async function checkStatus() {
  try {
    const r = await fetch('/api/stats');
    const s = await r.json();
    document.getElementById('sb-db-status').innerHTML =
      s.db_ok
        ? `<span style="color:var(--grn)">● BD conectada</span><br>${s.total_players} jugadores`
        : `<span style="color:var(--red)">● Sin modelos DB</span>`;
  } catch(e) {
    document.getElementById('sb-db-status').innerHTML = `<span style="color:var(--red)">● Error de conexión</span>`;
  }
}

// ══════════════════════════════════════════════════════════════════════════════
// HELPERS
// ══════════════════════════════════════════════════════════════════════════════
function appendLine(el, text, cls='') {
  const d = document.createElement('span');
  d.className = 'ln ' + cls;
  d.textContent = text;
  el.appendChild(d);
  el.appendChild(document.createTextNode('\n'));
  el.scrollTop = el.scrollHeight;
}

function clearConsole(id) {
  document.getElementById(id).innerHTML = '<span style="color:var(--mut)">Consola limpia.</span>';
}

function esc(s) {
  return (s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function toast(msg, type='info') {
  const colors = {success:'var(--grn)',danger:'var(--red)',info:'var(--acc)',warning:'var(--ylw)'};
  const icons = {success:'bi-check-circle-fill',danger:'bi-x-circle-fill',info:'bi-info-circle-fill',warning:'bi-exclamation-triangle-fill'};
  const el = document.createElement('div');
  el.className = 'toast-item';
  el.style.borderLeft = `3px solid ${colors[type]||colors.info}`;
  el.innerHTML = `<i class="bi ${icons[type]||icons.info}" style="color:${colors[type]||colors.info}"></i><span>${esc(msg)}</span><button onclick="this.parentElement.remove()" style="background:none;border:none;color:var(--mut);margin-left:auto;cursor:pointer">✕</button>`;
  document.getElementById('toast-box').appendChild(el);
  setTimeout(() => el.remove(), 5000);
}
</script>
</html>"""

@app.route("/")
def index():
    return HTML

# ── Main ───────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print(f"\n{'━'*55}")
    print(f"  🏆  Chilean Fantasy Admin Panel")
    print(f"{'━'*55}")
    print(f"  URL   → http://localhost:{args.port}")
    db_short = DATABASE_URL[:60] + ('...' if len(DATABASE_URL) > 60 else '')
    print(f"  DB    → {db_short}")
    print(f"  JSON  → {OUT_DIR}  ({len(list(OUT_DIR.glob('*.json'))) if OUT_DIR.exists() else 0} archivos)")
    print(f"  DB OK → {'✅' if MODELS_OK else '❌ (modelos no cargados)'}")
    print(f"{'━'*55}\n")
    app.run(host="0.0.0.0", port=args.port, debug=args.debug, threaded=True)
