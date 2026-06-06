#!/usr/bin/env python3
"""
supabase_sync.py
================
Espeja el feed del scraper hacia Supabase (para el modelo de economía) y dispara
el cierre de jornada.

Fuente de verdad = los snapshots publicados (output/snapshots/round_*.json), que es
lo MISMO que ve la app. Así `player_market` y `player_round_points` quedan consistentes
con lo publicado.

  - player_market         ← último snapshot (precio actual de cada jugador)
  - player_round_points   ← delta entre snapshots consecutivos (puntos por jornada)
  - settle_round(N)        ← RPC que convierte puntos→dinero (solo service_role)

REQUIERE (variables de entorno; NO hardcodear secretos):
    SUPABASE_URL          ej: https://xxxx.supabase.co
    SUPABASE_SERVICE_KEY  service_role key (secreta) — da rol service_role en PostgREST

USO:
    cd scraper_bot
    python supabase_sync.py market         # upsert player_market
    python supabase_sync.py points         # upsert player_round_points (deltas)
    python supabase_sync.py all            # market + points
    python supabase_sync.py settle 14      # cerrar jornada 14 (puntos→dinero)
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
SNAP_DIR = ROOT / "output" / "snapshots"
SQUADS = ROOT / "output" / "squads.json"

_GID = re.compile(r"round_(\d+)\.json$")


def _cfg() -> tuple[str, str]:
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_KEY", "")
    if not url or not key:
        sys.exit("ERROR: define SUPABASE_URL y SUPABASE_SERVICE_KEY en el entorno.")
    return url, key


def _req(method: str, path: str, body=None, prefer: str | None = None) -> tuple[int, str]:
    url, key = _cfg()
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(f"{url}/rest/v1{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def _upsert(table: str, rows: list[dict], on_conflict: str) -> None:
    """Upsert por lotes a PostgREST (merge-duplicates)."""
    if not rows:
        print(f"  {table}: nada que subir")
        return
    ok = 0
    for i in range(0, len(rows), 500):
        chunk = rows[i:i + 500]
        st, txt = _req(
            "POST",
            f"/{table}?on_conflict={on_conflict}",
            body=chunk,
            prefer="resolution=merge-duplicates,return=minimal",
        )
        if st >= 300:
            sys.exit(f"ERROR upsert {table} (HTTP {st}): {txt[:300]}")
        ok += len(chunk)
    print(f"  {table}: {ok} filas upserted")


def _load_snapshots() -> dict[int, dict]:
    """round_number -> {player_id: row}."""
    out: dict[int, dict] = {}
    for f in glob.glob(str(SNAP_DIR / "round_*.json")):
        m = _GID.search(f)
        if not m:
            continue
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        out[int(m.group(1))] = {p["player_id"]: p for p in d.get("players", [])}
    return out


def _team_lookup() -> dict[int, str]:
    """player_id -> team name (desde squads.json)."""
    res: dict[int, str] = {}
    if not SQUADS.exists():
        return res
    try:
        sq = json.loads(SQUADS.read_text(encoding="utf-8"))
        for t in sq.get("teams", []):
            tm = re.search(r"/team/([^/?#]+)", t.get("team_url", "") or "")
            name = re.sub(r"-\d+(/.*)?$", "", tm.group(1)).replace("-", " ").title() if tm else None
            for p in t.get("players", []):
                pm = re.search(r"-(\d+)$", (p.get("player_url") or "").rstrip("/"))
                if pm and name:
                    res[int(pm.group(1))] = name
    except Exception:
        pass
    return res


def sync_market(snaps: dict[int, dict]) -> None:
    """player_market = último snapshot: precio + puntos (total y por jornada)."""
    if not snaps:
        sys.exit("No hay snapshots en output/snapshots/")
    last = max(snaps)
    rounds = sorted(snaps)
    teams = _team_lookup()
    # round_points = deltas de las últimas 5 jornadas (más reciente primero)
    delta_rounds = [r for r in rounds if (r - 1) in snaps]
    last5 = sorted(delta_rounds, reverse=True)[:5]
    rows = []
    for pid, p in snaps[last].items():
        rp = []
        for r in last5:
            cur = (snaps[r].get(pid) or {}).get("points_total") or 0
            prev = (snaps[r - 1].get(pid) or {}).get("points_total") or 0
            rp.append(int(round(cur - prev)))
        rows.append({
            "player_id": pid,
            "name": p.get("player_name"),
            "position": p.get("pos"),
            "team_name": teams.get(pid),
            "current_price_usd": int(round(p.get("market_price_usd") or 200000)),
            "last_round": last,
            "total_points": int(round(p.get("points_total") or 0)),
            "round_points": rp,
        })
    print(f"player_market desde J{last} ({len(rows)} jugadores, con puntos)")
    _upsert("player_market", rows, "player_id")


def sync_points(snaps: dict[int, dict]) -> None:
    """player_round_points = delta de puntos entre snapshots consecutivos (= por jornada)."""
    rounds = sorted(snaps)
    rows = []
    for idx in range(1, len(rounds)):
        n, prev = rounds[idx], rounds[idx - 1]
        if n - prev != 1:
            continue  # solo jornadas consecutivas
        cur_s, prev_s = snaps[n], snaps[prev]
        for pid, p in cur_s.items():
            cur_pts = p.get("points_total") or 0
            prev_pts = (prev_s.get(pid) or {}).get("points_total") or 0
            rows.append({"player_id": pid, "round": n, "points": int(round(cur_pts - prev_pts))})
    print(f"player_round_points: {len(rows)} filas (jornadas con delta disponible)")
    _upsert("player_round_points", rows, "player_id,round")


def settle(round_num: int) -> None:
    st, txt = _req("POST", "/rpc/settle_round", body={"p_round": round_num})
    if st >= 300:
        sys.exit(f"ERROR settle_round({round_num}) HTTP {st}: {txt[:300]}")
    print(f"settle_round({round_num}) OK → managers liquidados: {txt}")


def main() -> int:
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 0
    cmd = args[0]
    if cmd == "settle":
        if len(args) < 2:
            sys.exit("uso: python supabase_sync.py settle <jornada>")
        settle(int(args[1]))
        return 0
    snaps = _load_snapshots()
    if cmd in ("market", "all"):
        sync_market(snaps)
    if cmd in ("points", "all"):
        sync_points(snaps)
    if cmd not in ("market", "points", "all"):
        print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
