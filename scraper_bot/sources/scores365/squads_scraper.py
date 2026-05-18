from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import re

import yaml
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError


def _load_xpaths() -> dict[str, Any]:
    p = Path(__file__).with_name("xpaths_squads.yaml")
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def _text(locator) -> str:
    try:
        t = locator.text_content() or ""
        return t.strip()
    except Exception:
        return ""


def _attr(locator, name: str) -> str | None:
    try:
        v = locator.get_attribute(name)
        return v.strip() if v else None
    except Exception:
        return None


# XPath del rol en la página individual del jugador (ej: "Entrenador", "Portero", etc.)
_PLAYER_ROLE_XPATHS = [
    "/html/body/div[2]/div/div/main/div[3]/div[2]/div[1]/div[1]/div[1]/div",
    "/html/body/div[2]/div/div/main/div[3]/div[2]/div[1]/div[1]/div[2]/div",
    "//main//div[contains(@class,'athlete')]//div[contains(@class,'position')]",
    "//main//div[contains(@class,'role')]",
]
_STAFF_KWS_PAGE = ("entrenador", "tecnico", "técnico", "asistente", "preparador",
                   "coordinador", "dt", "coach", "manager", "utilero", "kinesiolog")


def _is_coach_on_player_page(page, player_url: str) -> bool:
    """
    Navega a la página individual del jugador y verifica si su rol dice 'Entrenador'
    u otro cargo del cuerpo técnico. Reutiliza la misma instancia de page.
    """
    try:
        page.goto(player_url, wait_until="domcontentloaded", timeout=10_000)
        page.wait_for_timeout(600)
    except Exception:
        return False

    for xpath in _PLAYER_ROLE_XPATHS:
        try:
            el = page.locator(f"xpath={xpath}").first
            if el.count() == 0:
                continue
            role = (el.text_content(timeout=1500) or "").strip().lower()
            role_norm = role.replace("é", "e").replace("ó", "o").replace("í", "i").replace("á", "a").replace("ú", "u")
            if any(kw in role or kw in role_norm for kw in _STAFF_KWS_PAGE):
                print(f"[squads]   Cuerpo tecnico detectado por pagina individual: '{role}' -> {player_url}", flush=True)
                return True
        except Exception:
            continue

    # Fallback: buscar texto "Entrenador" / "Tecnico" visible en el área del perfil
    try:
        profile_area = page.locator("main").first
        if profile_area.count() > 0:
            text = (profile_area.text_content(timeout=2000) or "")[:500].lower()
            text_norm = text.replace("é", "e").replace("ó", "o").replace("í", "i").replace("á", "a").replace("ú", "u")
            # Solo las primeras líneas (encabezado del perfil, no historial de partidos)
            for kw in ("entrenador", "head coach", "tecnico"):
                if kw in text_norm[:200]:
                    print(f"[squads]   Cuerpo tecnico detectado por texto de perfil: '{kw}' -> {player_url}", flush=True)
                    return True
    except Exception:
        pass

    return False


def _guess_group(section_title: str) -> str | None:
    s = section_title.lower()
    if "arqu" in s:
        return "ARQ"
    if "def" in s:
        return "DEF"
    if "medi" in s or "medio" in s:
        return "VOL"
    if "del" in s:
        return "DEL"
    return None


def _guess_group_from_position(pos: str) -> str | None:
    s = pos.lower().strip()
    s = s.strip("()[]{} ").replace("ó", "o").replace("í", "i").replace("á", "a").replace("é", "e").replace("ú", "u")
    if "arqu" in s or "portero" in s or "guardameta" in s:
        return "ARQ"
    if "def" in s:
        return "DEF"
    if "medi" in s or "vol" in s or "medio" in s:
        return "VOL"
    if "del" in s or "atac" in s or "extremo" in s or "punta" in s:
        return "DEL"
    return None


def scrape_team_links_from_standings(*, url: str, headless: bool, timeout_ms: int) -> list[str]:
    x = _load_xpaths()
    rows_xpath = x["standings"]["rows_xpath"]
    rel = x["standings"]["team_link_relative"]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(locale="es-CL")
        page = context.new_page()

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            page.locator("xpath=//*[@id='table-container']/table").wait_for(
                state="visible", timeout=timeout_ms
            )
        except PlaywrightTimeoutError as e:
            browser.close()
            raise RuntimeError("No se pudo cargar standings para extraer links.") from e

        # Scroll para asegurar que todas las filas están renderizadas (lazy loading)
        try:
            for _y in (300, 800, 1500, 2500, 3500):
                page.evaluate(f"window.scrollTo(0, {_y})")
                page.wait_for_timeout(200)
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(400)
        except Exception:
            pass

        # Esperar estabilización del número de links de equipo
        prev_count = 0
        for _ in range(8):
            cur_count = page.locator("a[href*='/football/team/']").count()
            if cur_count == prev_count and cur_count > 0:
                break
            prev_count = cur_count
            page.wait_for_timeout(400)

        # Extraer links de equipo directamente desde la tabla (más robusto que iterar filas)
        # Filtramos por links que estén dentro del contenedor de standings
        team_anchors = page.locator("#table-container a[href*='/football/team/']")
        n = team_anchors.count()
        print(f"[squads] {n} links de equipos en standings", flush=True)

        links: list[str] = []
        for i in range(n):
            href = _attr(team_anchors.nth(i), "href")
            if href:
                if href.startswith("/"):
                    href = "https://www.365scores.com" + href
                links.append(href)

        browser.close()

    # dedupe
    out: list[str] = []
    seen = set()
    for u in links:
        if u not in seen:
            out.append(u)
            seen.add(u)
    return out


_PLAYER_LINK_CSS = "a[href*='/football/player/']"

def _load_squad_page(page, squad_url: str, timeout_ms: int, log_fn=None) -> bool:
    """
    Navega a squad_url en una página ya abierta y espera a que carguen los links de jugadores.
    Retorna True si encontró jugadores, False si falló.
    """
    _log = log_fn or (lambda msg: print(msg, flush=True))

    _log(f"[squads]     Navegando a la página...")
    try:
        page.goto(squad_url, wait_until="domcontentloaded", timeout=timeout_ms)
        _log(f"[squads]     Página cargada (domcontentloaded)")
    except PlaywrightTimeoutError:
        _log(f"[squads]     Timeout en domcontentloaded, reintentando con 'commit'...")
        try:
            page.goto(squad_url, wait_until="commit", timeout=timeout_ms)
            _log(f"[squads]     Página cargada (commit)")
        except Exception as e:
            _log(f"[squads]     ERROR al navegar: {e}")
            return False
    except Exception as e:
        _log(f"[squads]     ERROR al navegar: {e}")
        return False

    # Scroll rápido para activar lazy loading
    _log(f"[squads]     Activando lazy loading con scroll...")
    try:
        page.wait_for_timeout(600)
        for _y in (400, 1200, 2500):
            page.evaluate(f"window.scrollTo(0, {_y})")
            page.wait_for_timeout(150)
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(200)
    except Exception:
        pass

    # Esperar cualquier link de jugador (timeout razonable)
    _log(f"[squads]     Esperando links de jugadores (hasta 8s)...")
    try:
        page.locator(_PLAYER_LINK_CSS).first.wait_for(state="visible", timeout=8_000)
        n = page.locator(_PLAYER_LINK_CSS).count()
        _log(f"[squads]     {n} links de jugadores visibles")
        return True
    except PlaywrightTimeoutError:
        pass

    # Último intento: scroll adicional y esperar un poco más
    _log(f"[squads]     No se encontraron links, scroll adicional (hasta 6s más)...")
    try:
        for _y in (1000, 3000, 5000):
            page.evaluate(f"window.scrollTo(0, {_y})")
            page.wait_for_timeout(200)
        page.locator(_PLAYER_LINK_CSS).first.wait_for(state="visible", timeout=6_000)
        n = page.locator(_PLAYER_LINK_CSS).count()
        _log(f"[squads]     {n} links encontrados tras scroll adicional")
        return True
    except Exception:
        _log(f"[squads]     ERROR: no se encontraron links de jugadores")
        return False


_STAFF_KWS = ("entrenador", "tecnico", "técnico", "asistente", "preparador",
              "coordinador", "utilero", "kinesiologo", "kinesiolog", "medico",
              "director tecnico", "dt ", "head coach", "coach")
_POS_VALID_KWS = ("arqu", "portero", "defens", "lateral", "central", "volante",
                  "medioc", "delant", "centro", "extremo", "punta", "atacante",
                  "goalkeeper", "defender", "midfielder", "forward")


def _is_staff_text(text: str) -> bool:
    """True si el texto de posición corresponde a cuerpo técnico."""
    t = text.lower()
    t_norm = t.replace("é","e").replace("ó","o").replace("í","i").replace("á","a").replace("ú","u")
    return any(kw in t or kw in t_norm for kw in _STAFF_KWS)


def _parse_meta_from_link(a, name: str) -> tuple[str | None, str | None, str | None]:
    """
    Extrae (nationality, position_detail, shirt_number) desde un <a> de jugador.

    La página usa dos widgets distintos:
      • squad-widget_athlete: texto en formato "{Nombre}\\n{Nac}({Posición})\\n{Número}"
        → el texto del text_container tiene la posición entre paréntesis.
      • related-entities-widget: texto "{Nombre}\\n{NombreEquipo}"
        → no tiene posición, son jugadores destacados que reaparecen en squad-widget.

    Estrategia: buscar en el innerText una línea con paréntesis finales → posición limpia.
    """
    nationality: str | None = None
    position_detail: str | None = None
    shirt_number: str | None = None

    try:
        full_text = (a.inner_text(timeout=400) or "").strip()
    except Exception:
        return None, None, None

    # Separar líneas (ignorar la primera que es el nombre)
    lines = [l.strip() for l in full_text.split("\n") if l.strip()]
    lines = [l for l in lines if l.lower() != name.lower()]

    for line in lines:
        # Número de camiseta: solo dígitos
        if re.match(r"^\d{1,3}$", line):
            shirt_number = line
            continue

        # Línea con formato "Nac(Posición)" o solo "(Posición)"
        m = re.search(r"^(.*?)\((.+?)\)\s*$", line)
        if m:
            nat_part = m.group(1).strip()
            pos_part = m.group(2).strip()
            if nat_part:
                nationality = nat_part
            position_detail = f"({pos_part})"  # conservar paréntesis como antes
            break
        # Línea sin paréntesis → nombre del equipo (related-entities-widget), ignorar
        # (no asignar como posición)

    return nationality, position_detail, shirt_number


def _extract_players_from_page(page, team_url: str, players_xpath: str, rel: dict) -> tuple[list, str]:
    """
    Extrae la lista de jugadores desde una página ya cargada.
    Retorna (players_list, team_title).

    Robusto frente a los dos widgets de 365scores:
      - squad-widget_athlete: posición explícita entre paréntesis → filtro de cuerpo técnico fiable.
      - related-entities-widget: jugadores destacados sin posición → se deduplicarán con su
        entrada en squad-widget donde sí aparece la posición.
    """
    player_nodes = page.locator(f"xpath={players_xpath}")
    if player_nodes.count() == 0:
        player_nodes = page.locator(_PLAYER_LINK_CSS)

    team_name = page.title() or ""
    players: list[dict[str, Any]] = []

    for i in range(player_nodes.count()):
        a = player_nodes.nth(i)

        # URL del jugador
        player_url = _attr(a, "href")
        if not player_url:
            try:
                link = a.locator("xpath=.//a").first
                if link.count() > 0:
                    player_url = _attr(link, "href")
            except Exception:
                pass
        if player_url and player_url.startswith("/"):
            player_url = "https://www.365scores.com" + player_url
        if player_url and not player_url.startswith("http"):
            player_url = None
        if not player_url or "/football/player/" not in player_url:
            continue

        # Nombre desde URL (siempre confiable)
        name = ""
        try:
            slug = player_url.rstrip("/").split("/")[-1]
            slug = re.sub(r"-\d+$", "", slug)
            name = " ".join(w.capitalize() for w in slug.split("-"))
        except Exception:
            pass
        if not name:
            continue

        # Foto
        photo = None
        try:
            img = a.locator("img").first
            photo = _attr(img, "src") if img.count() > 0 else None
        except Exception:
            pass

        # Metadatos: nationality, position_detail, shirt_number
        nationality, position_detail, shirt_number = _parse_meta_from_link(a, name)

        # ── Filtro de cuerpo técnico ───────────────────────────────────────────
        # Si la posición está entre paréntesis y es de staff → descartar sin visitar página
        if position_detail and _is_staff_text(position_detail):
            print(f"[squads]   Cuerpo tecnico descartado: {name} -> {position_detail}", flush=True)
            continue

        # Si no hay posición, verificar si la posición es válida de jugador
        if position_detail:
            pd_lower = position_detail.lower()
            pd_norm = pd_lower.replace("é","e").replace("ó","o").replace("í","i").replace("á","a").replace("ú","u")
            if not any(kw in pd_lower or kw in pd_norm for kw in _POS_VALID_KWS):
                # No es posición válida conocida → limpiar (puede ser texto raro)
                position_detail = None
                nationality = None

        group = _guess_group_from_position(position_detail or "") or "VOL"

        # ── Deduplicar ────────────────────────────────────────────────────────
        # Los jugadores de related-entities-widget aparecen primero (sin posición)
        # y luego reaparecen en squad-widget (con posición). La segunda entrada
        # enriquece a la primera.
        existing = next((p for p in players if p["player_url"] == player_url), None)
        if existing:
            if position_detail and not existing.get("position_detail"):
                existing["position_detail"] = position_detail
                existing["position_group"] = group
                existing["nationality"] = nationality or existing.get("nationality")
            if shirt_number and not existing.get("shirt_number"):
                existing["shirt_number"] = shirt_number
            if photo and not existing.get("photo_url"):
                existing["photo_url"] = photo
            continue

        players.append({
            "name": name,
            "player_url": player_url,
            "photo_url": photo,
            "nationality": nationality,
            "position_detail": position_detail,
            "position_group": group,
            "shirt_number": shirt_number,
            "team_url": team_url,
            "squad_url": team_url.rstrip("/") + "/squad",
        })

    # Descartar entradas que nunca recibieron position_detail (solo aparecieron en
    # related-entities-widget y jamás en squad-widget → cuerpo técnico, no jugadores)
    before = len(players)
    players = [p for p in players if p.get("position_detail")]
    dropped = before - len(players)
    if dropped:
        print(f"[squads]   {dropped} entrada(s) sin posicion descartada(s) (cuerpo tecnico)", flush=True)

    return players, team_name


def scrape_squad_for_team(
    *, team_url: str, headless: bool, timeout_ms: int,
    log_fn=None,
) -> dict[str, Any]:
    """Scrape un solo equipo (crea su propio browser). Para uso individual.
    log_fn: callable(str) para recibir mensajes de progreso en tiempo real.
    """
    _log = log_fn or print
    x = _load_xpaths()
    players_xpath = x["team"]["players_xpath"]
    rel = x["player_fields_relative"]
    squad_url = team_url.rstrip("/") + x["team"]["squad_suffix"]
    team_display = _team_name_from_url(team_url)

    _log(f"[squad] Abriendo navegador...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(
            locale="es-CL",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36",
        )
        page = context.new_page()

        _log(f"[squad] Cargando página del plantel...")
        ok = _load_squad_page(page, squad_url, timeout_ms, log_fn=_log)
        if not ok:
            browser.close()
            raise RuntimeError(f"No se pudo cargar squad: {squad_url}")

        _log(f"[squad] Extrayendo jugadores...")
        players, team_name = _extract_players_from_page(page, team_url, players_xpath, rel)
        _log(f"[squad] {len(players)} jugadores extraídos del DOM")

        # Fallback: jugadores que quedaron sin posición (no aparecieron en squad-widget)
        # → verificar página individual por si son cuerpo técnico
        no_pos = [pl for pl in players if not pl.get("position_detail")]
        if no_pos:
            _log(f"[squad] {len(no_pos)} jugadores sin posición → verificando página individual...")
            coaches_found = []
            for pl in no_pos:
                purl = pl.get("player_url", "")
                if purl:
                    _log(f"[squad]   Revisando: {pl['name']}...")
                    if _is_coach_on_player_page(page, purl):
                        coaches_found.append(pl)
                        _log(f"[squad]   → Cuerpo técnico detectado: {pl['name']}")
            if coaches_found:
                players = [pl for pl in players if pl not in coaches_found]
                _log(f"[squad] Eliminados {len(coaches_found)} del cuerpo técnico (página individual)")
            # Volver a la página del plantel
            try:
                _load_squad_page(page, squad_url, timeout_ms, log_fn=_log)
            except Exception:
                pass

        # Distribución por posición
        pos_counts: dict[str, int] = {}
        for pl in players:
            g = pl.get("position_group", "?")
            pos_counts[g] = pos_counts.get(g, 0) + 1
        pos_str = "  ".join(f"{g}:{c}" for g, c in sorted(pos_counts.items()))
        _log(f"[squad] Distribución: {pos_str}")

        browser.close()
        _log(f"[squad] Navegador cerrado.")

    return {
        "team_url": team_url,
        "squad_url": squad_url,
        "team_title": team_name,
        "players": players,
        "count": len(players),
    }

def _team_name_from_url(url: str) -> str:
    """Extrae el nombre del equipo desde la URL. ej: .../team/colo-colo-1239 → 'Colo Colo'"""
    try:
        slug = url.rstrip("/").split("/")[-1]   # colo-colo-1239
        slug = re.sub(r"-\d+$", "", slug)        # colo-colo
        return " ".join(w.capitalize() for w in slug.split("-"))
    except Exception:
        return url


def scrape_all_squads(
    *,
    standings_url: str,
    headless: bool,
    timeout_ms: int,
    as_of: date | None,
) -> dict[str, Any]:
    print("[squads] Obteniendo links de equipos desde la tabla de posiciones...", flush=True)
    team_links = scrape_team_links_from_standings(
        url=standings_url, headless=headless, timeout_ms=timeout_ms
    )
    n_teams = len(team_links)
    print(f"[squads] {n_teams} equipos encontrados.", flush=True)

    x = _load_xpaths()
    players_xpath = x["team"]["players_xpath"]
    rel = x["player_fields_relative"]
    squad_suffix = x["team"]["squad_suffix"]

    teams: list[dict[str, Any]] = []
    errors: list[str] = []

    # Un solo browser para todos los equipos — evita 16 arranques de Chromium
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        context = browser.new_context(
            locale="es-CL",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36",
        )
        page = context.new_page()

        for i, link in enumerate(team_links, 1):
            team_display = _team_name_from_url(link)
            squad_url = link.rstrip("/") + squad_suffix
            print(f"[squads] [{i}/{n_teams}] Scrapeando: {team_display} ...", flush=True)
            try:
                ok = _load_squad_page(page, squad_url, timeout_ms)
                if not ok:
                    raise RuntimeError(f"No se pudo cargar: {squad_url}")
                print(f"[squads]   Extrayendo jugadores de {team_display}...", flush=True)
                players, team_name = _extract_players_from_page(page, link, players_xpath, rel)
                print(f"[squads]   {len(players)} jugadores extraídos del DOM", flush=True)

                # Fallback: jugadores sin posición → verificar página individual
                no_pos = [pl for pl in players if not pl.get("position_detail")]
                if no_pos:
                    print(f"[squads]   {len(no_pos)} sin posición → verificando página individual...", flush=True)
                    coaches_found = []
                    for pl in no_pos:
                        purl = pl.get("player_url", "")
                        if purl and _is_coach_on_player_page(page, purl):
                            coaches_found.append(pl)
                    if coaches_found:
                        coach_names = [pl["name"] for pl in coaches_found]
                        print(f"[squads]   Eliminando cuerpo tecnico: {coach_names}", flush=True)
                        players = [pl for pl in players if pl not in coaches_found]
                    # Volver a la página de plantel para no perder el contexto
                    _load_squad_page(page, squad_url, timeout_ms)

                result = {
                    "team_url": link,
                    "squad_url": squad_url,
                    "team_title": team_name,
                    "players": players,
                    "count": len(players),
                }
                pos_counts: dict[str, int] = {}
                for pl in players:
                    g = pl.get("position_group", "?")
                    pos_counts[g] = pos_counts.get(g, 0) + 1
                pos_str = "  ".join(f"{g}:{c}" for g, c in sorted(pos_counts.items()))
                print(f"[squads]   OK {team_display}: {len(players)} jugadores  ({pos_str})", flush=True)
                teams.append(result)
            except Exception as e:
                print(f"[squads]   ERROR {team_display}: {e}", flush=True)
                errors.append(f"{team_display}: {e}")

        browser.close()

    # Flatten players
    all_players: list[dict[str, Any]] = []
    for t in teams:
        for p in t.get("players", []):
            all_players.append(p)

    print(f"[squads] Completado: {len(teams)}/{n_teams} equipos, {len(all_players)} jugadores totales.", flush=True)
    if errors:
        print(f"[squads] ADVERTENCIA: {len(errors)} errores: {'; '.join(errors)}", flush=True)

    return {
        "source": "365scores",
        "kind": "squads",
        "standings_url": standings_url,
        "as_of": (as_of.isoformat() if as_of else None),
        "teams": teams,
        "players": all_players,
        "teams_count": len(teams),
        "players_count": len(all_players),
    }

