from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus
from urllib.request import Request, urlopen

import yaml
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError


def _load_xpaths() -> dict[str, Any]:
    p = Path(__file__).with_name("xpaths_prices.yaml")
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def _get_json(url: str, timeout_s: int = 20) -> dict[str, Any]:
    req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(req, timeout=timeout_s) as r:  # noqa: S310 (trusted local url)
        return json.loads(r.read().decode("utf-8"))


def _norm(s: str) -> str:
    s = (s or "").lower().strip()
    repl = (
        ("á", "a"),
        ("é", "e"),
        ("í", "i"),
        ("ó", "o"),
        ("ú", "u"),
        ("ü", "u"),
        ("ñ", "n"),
        (".", " "),
        ("-", " "),
    )
    for a, b in repl:
        s = s.replace(a, b)
    s = re.sub(r"\s+", " ", s)
    return s


_MV_RE = re.compile(r"^\s*([0-9.,]+)\s*(mil|mio|mill\.)?\s*€\s*$", re.IGNORECASE)


def parse_market_value_eur(text: str | None) -> int | None:
    if not text:
        return None
    t = text.replace("\xa0", " ").strip()
    if t in {"-", ""}:
        return None
    m = _MV_RE.match(t)
    if not m:
        return None
    num_s = m.group(1)
    unit = (m.group(2) or "").lower()

    # transfermarkt suele usar "1,50 mill. €" o "225 mil €"
    num_s = num_s.replace(".", "").replace(",", ".")
    try:
        num = float(num_s)
    except Exception:
        return None
    mult = 1
    if unit == "mil":
        mult = 1000
    elif unit in {"mio", "mill."}:
        mult = 1_000_000
    return int(round(num * mult))


def fetch_players_from_backend(*, backend_url: str, round_n: int) -> tuple[int, list[dict[str, Any]]]:
    data = _get_json(f"{backend_url.rstrip('/')}/v1/data/players/latest?round={round_n}")
    snap = data.get("snapshot") or {}
    snapshot_id = int(snap.get("id") or 0)
    players = (data.get("players") or [])
    return snapshot_id, players


def scrape_transfermarkt_for_player(
    *,
    name: str,
    team_name: str | None,
    headless: bool,
    timeout_ms: int,
) -> dict[str, Any]:
    x = _load_xpaths()
    url_tpl = x["search"]["url_template"]
    rows_xpath = x["search"]["results_rows_xpath"]
    rel = x["row_relative"]

    query = quote_plus(name)
    url = url_tpl.format(query=query)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(
            locale="es-ES",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36",
        )
        page = context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        except PlaywrightTimeoutError:
            browser.close()
            return {"ok": False, "query_url": url, "error": "timeout"}

        # Esperar a que aparezca la tabla de resultados
        try:
            page.locator("xpath=//*[@id='yw0']/table").wait_for(state="visible", timeout=timeout_ms)
        except PlaywrightTimeoutError:
            browser.close()
            return {"ok": False, "query_url": url, "error": "no_table"}

        rows = page.locator(f"xpath={rows_xpath}")
        if rows.count() == 0:
            browser.close()
            return {"ok": False, "query_url": url, "error": "no_results"}

        want_team = _norm(team_name or "")
        best = None

        for i in range(min(rows.count(), 10)):
            r = rows.nth(i)
            club_loc = r.locator(f"xpath={rel['club']}").first
            mv_loc = r.locator(f"xpath={rel['market_value']}").first
            a = r.locator(f"xpath={rel['player_link']}").first

            club = ""
            mv_text = ""
            href = None
            try:
                if club_loc.count() > 0:
                    club = (club_loc.text_content(timeout=2000) or "").strip()
            except Exception:
                club = ""
            try:
                if mv_loc.count() > 0:
                    mv_text = (mv_loc.text_content(timeout=2000) or "").strip()
            except Exception:
                mv_text = ""
            try:
                if a.count() > 0:
                    href = a.get_attribute("href")
            except Exception:
                href = None
            if href and href.startswith("/"):
                href = x["search"]["base_url"].rstrip("/") + href

            cand = {
                "tm_club": club or None,
                "market_value_text": mv_text or None,
                "market_value_eur": parse_market_value_eur(mv_text),
                "tm_player_url": href,
                "rank": i + 1,
            }

            if want_team and _norm(club).find(want_team) >= 0:
                best = cand
                break
            if best is None:
                best = cand

        browser.close()

    return {"ok": True, "query_url": url, "best": best}


def _candidate_queries(full_name: str) -> list[str]:
    """
    Genera alternativas para cuando el nombre completo no devuelve resultados.
    Ej: "Fernando Nicolas Zampedri" -> ["Fernando Nicolas Zampedri","Fernando Zampedri","Zampedri"]
    """
    n = " ".join((full_name or "").split()).strip()
    if not n:
        return []
    parts = n.split(" ")
    cands = [n]
    if len(parts) >= 2:
        cands.append(f"{parts[0]} {parts[-1]}")
        cands.append(parts[-1])
    # dedupe manteniendo orden
    out: list[str] = []
    seen = set()
    for s in cands:
        if s and s not in seen:
            out.append(s)
            seen.add(s)
    return out


def scrape_transfermarkt_prices(
    *,
    backend_url: str,
    round_n: int,
    headless: bool,
    timeout_ms: int,
    limit: int | None,
    verbose: bool = False,
    progress_every: int = 1,
) -> dict[str, Any]:
    snapshot_id, players = fetch_players_from_backend(backend_url=backend_url, round_n=round_n)

    out_prices: list[dict[str, Any]] = []
    for idx, p in enumerate(players):
        if limit is not None and idx >= limit:
            break
        name = (p.get("name") or "").strip()
        team = (p.get("team") or {})
        team_pid = str(team.get("id") or "").strip()
        team_name = team.get("name")
        shirt_number = p.get("shirt_number")

        if not name or not team_pid:
            continue

        if verbose and ((idx + 1) % max(1, progress_every) == 0):
            print(f"[TM] {idx+1}/{len(players)} buscando: '{name}' | equipo='{team_name}' | dorsal='{shirt_number}'")

        res = None
        for q in _candidate_queries(name):
            res = scrape_transfermarkt_for_player(
                name=q, team_name=team_name, headless=headless, timeout_ms=timeout_ms
            )
            if verbose:
                print(f"     query='{q}' -> ok={res.get('ok')} err={res.get('error')} url={res.get('query_url')}")
            # si devolvió best con market_value_text o URL, lo aceptamos
            if res.get("ok") and res.get("best"):
                b = res["best"]
                if b.get("market_value_text") or b.get("tm_player_url") or b.get("tm_club"):
                    break
            # si no hay resultados/tabla, probamos siguiente query

        best = res.get("best") if res and res.get("ok") else None
        if verbose:
            if best:
                print(
                    f"     elegido: club={best.get('tm_club')} mv={best.get('market_value_text')} eur={best.get('market_value_eur')} link={best.get('tm_player_url')}"
                )
            else:
                print(f"     sin match: ok={res.get('ok') if res else None} err={res.get('error') if res else None}")

        out_prices.append(
            {
                "team_provider_id": team_pid,
                "name": name,
                "shirt_number": (str(shirt_number).strip() if shirt_number is not None else None),
                "tm_club": (best.get("tm_club") if best else None),
                "tm_player_url": (best.get("tm_player_url") if best else None),
                "market_value_text": (best.get("market_value_text") if best else None),
                "market_value_eur": (best.get("market_value_eur") if best else None),
                "query_url": (res.get("query_url") if res else None),
                "ok": bool(res.get("ok") if res else False),
                "error": (res.get("error") if res else "no_attempt"),
            }
        )

    return {
        "source": "transfermarkt",
        "round": round_n,
        "snapshot_id": snapshot_id,
        "count": len(out_prices),
        "prices": out_prices,
    }

