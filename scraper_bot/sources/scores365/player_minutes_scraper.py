from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright


def _norm(s: str) -> str:
    s = (s or "").lower().strip()
    for a, b in (
        ("á", "a"),
        ("é", "e"),
        ("í", "i"),
        ("ó", "o"),
        ("ú", "u"),
        ("ü", "u"),
        ("ñ", "n"),
    ):
        s = s.replace(a, b)
    s = s.replace("-", " ").replace(".", " ")
    s = re.sub(r"\s+", " ", s)
    return s


def resolve_team_url_from_standings(
    *, standings_url: str, team_name: str, headless: bool, timeout_ms: int
) -> str:
    """
    Busca en standings el link al equipo por nombre.
    """
    want = _norm(team_name)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        page = browser.new_page()
        page.goto(standings_url, wait_until="domcontentloaded", timeout=timeout_ms)
        page.locator("xpath=//*[@id='table-container']/table").wait_for(
            state="visible", timeout=timeout_ms
        )
        try:
            page.wait_for_timeout(1200)
        except Exception:
            pass

        rows = page.locator("xpath=//*[@id='table-container']/table/tbody/tr")
        for i in range(rows.count()):
            tr = rows.nth(i)
            a = tr.locator("xpath=./td[3]/a").first
            if a.count() == 0:
                continue
            href = None
            try:
                href = a.get_attribute("href")
            except Exception:
                href = None
            if href and href.startswith("/"):
                href = "https://www.365scores.com" + href

            # nombre del equipo: depende del DOM (a veces div, a veces texto directo)
            name = ""
            try:
                div = a.locator("xpath=.//div").first
                if div.count() > 0:
                    name = (div.inner_text(timeout=1000) or "").strip()
                else:
                    name = (a.inner_text(timeout=1000) or "").strip()
            except Exception:
                name = ""

            if href and want and name and _norm(name) == want:
                browser.close()
                return href

        # fallback: contains
        for i in range(rows.count()):
            tr = rows.nth(i)
            a = tr.locator("xpath=./td[3]/a").first
            if a.count() == 0:
                continue
            href = a.get_attribute("href")
            if href and href.startswith("/"):
                href = "https://www.365scores.com" + href
            name = ""
            try:
                div = a.locator("xpath=.//div").first
                if div.count() > 0:
                    name = (div.inner_text(timeout=1000) or "").strip()
                else:
                    name = (a.inner_text(timeout=1000) or "").strip()
            except Exception:
                name = ""

            if href and want and name and want in _norm(name):
                browser.close()
                return href

        browser.close()
        raise RuntimeError(f"No encontré team '{team_name}' en standings.")


def resolve_player_url_from_team_squad(
    *, team_url: str, player_name: str, headless: bool, timeout_ms: int
) -> str:
    want = _norm(player_name)
    squad_url = team_url.rstrip("/") + "/squad"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        page = browser.new_page()
        page.goto(squad_url, wait_until="domcontentloaded", timeout=timeout_ms)
        page.locator("xpath=//*[@id='competitor_squad']/div").wait_for(
            state="visible", timeout=timeout_ms
        )

        anchors = page.locator("xpath=//*[@id='competitor_squad']/div/a")
        for i in range(anchors.count()):
            a = anchors.nth(i)
            name = (a.locator("xpath=./div[1]/div/span").first.text_content() or "").strip()
            if not name:
                continue
            if _norm(name) == want or want in _norm(name):
                href = a.get_attribute("href")
                if href and href.startswith("/"):
                    href = "https://www.365scores.com" + href
                if not href:
                    browser.close()
                    raise RuntimeError("Encontré el jugador pero no el href.")
                browser.close()
                return href

        browser.close()
        raise RuntimeError(f"No encontré player '{player_name}' en {squad_url}.")


_MIN_RE = re.compile(r"(\d+)")
_MATCH_ID_RE = re.compile(r"#id=(\d+)")
_RATING_HINT_RE = re.compile(r"\b\d{1,2}[.,]\d\b")
# 365Scores a veces usa apóstrofe ASCII ('), comilla curva (’) o símbolo prime (′).
_MINUTES_TEXT_RE = re.compile(r"(\d{1,3})\s*['’′]")
_MINUTES_LABEL_RE = re.compile(r"minutos?\s+jugados?\s*[:\-]?\s*(\d{1,3})", re.IGNORECASE)
_DNP_HINT_RE = re.compile(
    r"\b("
    r"no\s+jugo|no\s+jugó|"
    r"no\s+participo|no\s+participó|"
    r"no\s+convocado|no\s+convocad[oa]|"
    r"lesionado|lesionad[oa]|"
    r"suplente|"
    r"suspendido"
    r")\b",
    re.IGNORECASE,
)


def _parse_minutes(s: str | None) -> int | None:
    if not s:
        return None
    m = _MIN_RE.search(s)
    return int(m.group(1)) if m else None


def _parse_minutes_from_modal_text(text: str | None) -> int | None:
    if not text:
        return None
    t = text.replace("\xa0", " ").strip()
    m = _MINUTES_TEXT_RE.search(t)
    if not m:
        return None
    v = int(m.group(1))
    return v if 0 <= v <= 130 else None


def _extract_competition_slug(href: str | None) -> str | None:
    """
    Extrae el slug de competición de un href de partido.
    Ejemplo: '/es-mx/football/match/chilean-cup-593/audax-italiano-deportes-temuco-1229-12684-'
    Retorna: 'chilean-cup-593'
    """
    if not href:
        return None
    # Buscar el patrón /football/match/{slug}/
    match = re.search(r'/football/match/([^/]+)', href)
    if match:
        return match.group(1)
    return None


def _save_omitted_competition(slug: str, player_name: str | None = None) -> None:
    """
    Guarda un slug de competición omitido en un archivo JSON.
    Evita duplicados leyendo el archivo existente primero.
    Ahora incluye el nombre del jugador asociado a cada competición.
    """
    if not slug:
        return
    output_dir = Path("scraper_bot/output")
    output_dir.mkdir(parents=True, exist_ok=True)
    omitted_file = output_dir / "omitted_competitions.json"
    
    # Leer datos existentes
    competitions_data: dict[str, list[str]] = {}
    if omitted_file.exists():
        try:
            data = json.loads(omitted_file.read_text(encoding="utf-8"))
            # Compatibilidad con formato antiguo (solo lista de slugs)
            if "competitions" in data:
                if isinstance(data["competitions"], list):
                    # Formato antiguo: convertir a nuevo formato
                    for old_slug in data["competitions"]:
                        competitions_data[old_slug] = []
                elif isinstance(data["competitions"], dict):
                    # Formato nuevo: usar directamente
                    competitions_data = data["competitions"]
        except Exception:
            pass
    
    # Agregar o actualizar el slug con el nombre del jugador
    if slug not in competitions_data:
        competitions_data[slug] = []
    
    # Agregar el nombre del jugador si se proporciona y no está ya en la lista
    if player_name and player_name not in competitions_data[slug]:
        competitions_data[slug].append(player_name)
    
    try:
        # Ordenar las listas de jugadores dentro de cada competición
        sorted_competitions = {
            slug: sorted(players) if players else []
            for slug, players in sorted(competitions_data.items())
        }
        data = {
            "competitions": sorted_competitions,
            "last_updated": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        omitted_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def _parse_minutes_from_modal_label(text: str | None) -> int | None:
    if not text:
        return None
    t = text.replace("\xa0", " ").strip()
    m = _MINUTES_LABEL_RE.search(t)
    if not m:
        return None
    v = int(m.group(1))
    return v if 0 <= v <= 130 else None


def scrape_last_match_minutes(
    *,
    player_url: str,
    limit: int,
    headless: bool,
    ui: bool = False,
    slow_mo_ms: int = 200,
    timeout_ms: int,
    verbose: bool = False,
    scan_first: int | None = None,
    debug_screens: bool = False,
    pause_on: int = 0,
    pause_ms: int = 0,
    return_details: bool = False,
    only_match_n: int = 0,
    position: str | None = None,
    player_name: str | None = None,
    out_meta: dict | None = None,
) -> list[int] | list[dict]:
    """
    Abre el player_url, entra a la pestaña "Partidos" y recorre partidos.
    Cuenta partidos "oficiales" según el href del match (liga/league/etc).
    Si hay modal, intenta extraer minutos desde ahí. Si no hay modal o no hay estadísticas, cuenta 0.
    Devuelve minutos (int) de cada partido válido, en orden del listado (más reciente → más antiguo).
    """
    matches_tab_xpath = "/html/body/div[2]/div/div/main/div[3]/div[2]/div[1]/div[2]/a[2]"
    # Pestaña vecina (a[1]) usada como "reset" de UI cuando Partidos se queda clavado en 5-6.
    # El usuario reportó que clickear esta y volver a Partidos destraba la carga.
    overview_tab_xpath = "/html/body/div[2]/div/div/main/div[3]/div[2]/div[1]/div[2]/a[1]"
    matches_table_xpath = "/html/body/div[2]/div/div/main/div[3]/div[2]/div[1]/div[3]"
    # A veces hay un dropdown que filtra y esconde partidos donde no jugó.
    # Queremos mostrar TODOS para poder contar también esos con minutos=0.
    matches_filter_xpath = f"{matches_table_xpath}/div[2]/div/div[1]"
    # Importante: XPaths pueden fallar si el contenido vive en Shadow DOM o cambia de estructura.
    # Preferimos anclar por CSS y luego buscar por texto/role.
    modal_root_css = "#modal-root"
    minutes_xpath = "//*[@id='modal-root']/div/div[2]/div/div[2]/div[1]/div[2]/div[2]/div[1]/div[2]"
    # NO porteros (top cards)
    # Variante A (valor directo, como se usó antes)
    goals_xpath_field = "//*[@id='modal-root']/div/div[2]/div/div[2]/div[1]/div[2]/div[2]/div[2]/div[2]"
    assists_xpath_field = "//*[@id='modal-root']/div/div[2]/div/div[2]/div[1]/div[2]/div[2]/div[3]/div[2]"
    # Variante B (label en div[3] y valor en div[2]) - reportada en algunos modales
    goals_label_xpath = "//*[@id='modal-root']/div/div[2]/div/div[2]/div[1]/div[2]/div[2]/div[2]/div[3]"
    goals_value_xpath = "//*[@id='modal-root']/div/div[2]/div/div[2]/div[1]/div[2]/div[2]/div[2]/div[2]"
    assists_label_xpath = "//*[@id='modal-root']/div/div[2]/div/div[2]/div[1]/div[2]/div[2]/div[3]/div[3]"
    assists_value_xpath = "//*[@id='modal-root']/div/div[2]/div/div[2]/div[1]/div[2]/div[2]/div[3]/div[2]"
    # Variante C (full XPath reportado por el user para el valor de Goles)
    goals_full_xpath_value = "/html/body/div[3]/div/div[2]/div/div[2]/div[1]/div[2]/div[2]/div[2]/div[2]"
    # Porteros: tabla distinta (label/value), leer dinámicamente por label
    gk_stats_panel_xpath = "//*[@id='modal-root']/div/div[2]/div/div[2]/div[1]/div[3]/div[2]"
    close_modal_xpath = "//*[@id='modal-root']/div/div[2]/div/div[3]/div"

    minutes: list[int] = []
    details: list[dict] = []
    reloads = 0
    max_reloads = 8
    # Para casos SIN modal queremos fallar rápido. En UI damos un poco más de margen por animaciones.
    # En headless, aumentamos los timeouts para dar más tiempo a que el modal se cargue
    modal_quick_wait_fast_ms = 450 if ui else 600
    modal_quick_wait_slow_ms = 1200 if ui else 1500
    official_href_keywords = ["league", "liga", "first-division", "primera-division"]

    def _is_officialish_href(href: str | None) -> bool:
        h = (href or "").lower()
        return any(k in h for k in official_href_keywords)

    def _parse_int(s: str | None) -> int | None:
        if s is None:
            return None
        t = str(s).strip()
        if not t:
            return None
        # 45' / "90" / "0" -> 45 / 90 / 0
        m = re.search(r"(-?\d+)", t)
        if not m:
            return None
        try:
            return int(m.group(1))
        except Exception:
            return None

    def _parse_fraction_left(s: str | None) -> int | None:
        """
        Parsea formatos tipo "1/2" y retorna el numerador (1).
        Si no hay "/", cae a _parse_int.
        """
        if not s:
            return None
        t = str(s).strip()
        if "/" in t:
            left = t.split("/", 1)[0].strip()
            return _parse_int(left)
        return _parse_int(t)

    def _competitor_id_from_img_src(src: str | None) -> str | None:
        if not src:
            return None
        m = re.search(r"/Competitors/(\d+)", src)
        return m.group(1) if m else None

    def _competitor_id_from_team_href(href: str | None) -> str | None:
        if not href:
            return None
        # Ej: /es-mx/football/team/colo-colo-1239
        m = re.search(r"/football/team/[^/]*-(\d+)", href)
        return m.group(1) if m else None

    def _competitor_id_from_modal_html(html: str | None) -> str | None:
        if not html:
            return None
        # Preferir el link del header (logo del equipo del jugador) si está presente
        m = re.search(
            r"class=[\"'][^\"']*header_logo_container[^\"']*[\"'][^>]*href=[\"'](?:[^\"']*)/football/team/[^\"']*-(\d+)[\"']",
            html,
        )
        if m:
            return m.group(1)
        # Fallback: primer href a /football/team/...-ID dentro del HTML del modal
        m2 = re.search(r"href=[\"'](?:[^\"']*)/football/team/[^\"']*-(\d+)[\"']", html)
        return m2.group(1) if m2 else None

    def _extract_score_from_card(card) -> tuple[str | None, str | None, int | None, int | None]:
        """
        Intenta extraer (team1_id, team2_id, team1_goals, team2_goals) desde el card del listado.
        Basado en la estructura que reportó el usuario:
          img1: .../div/div[2]/img
          img2: .../div/div[3]/img
          g1:   .../div/div[4]
          g2:   .../div/div[5]
        """
        # Preferimos la estructura exacta reportada por el user (hijos directos):
        #   .../a[n]/div/div[2]/img  y  .../a[n]/div/div[3]/img
        # y goles: div[4] / div[5]
        img1 = None
        img2 = None
        try:
            img1 = card.locator("xpath=./div[2]/img").first.get_attribute("src")
        except Exception:
            img1 = None
        try:
            img2 = card.locator("xpath=./div[3]/img").first.get_attribute("src")
        except Exception:
            img2 = None
        # Fallback: estructura anidada (por si cambia el layout)
        if not img1:
            try:
                img1 = card.locator("xpath=.//div/div[2]/img").first.get_attribute("src")
            except Exception:
                img1 = None
        if not img2:
            try:
                img2 = card.locator("xpath=.//div/div[3]/img").first.get_attribute("src")
            except Exception:
                img2 = None
        t1 = _competitor_id_from_img_src(img1)
        t2 = _competitor_id_from_img_src(img2)
        g1t = ""
        g2t = ""
        try:
            g1t = (card.locator("xpath=./div[4]").first.inner_text(timeout=500) or "").strip()
        except Exception:
            g1t = ""
        try:
            g2t = (card.locator("xpath=./div[5]").first.inner_text(timeout=500) or "").strip()
        except Exception:
            g2t = ""
        # Fallback anidado
        if not g1t:
            try:
                g1t = (card.locator("xpath=.//div/div[4]").first.inner_text(timeout=500) or "").strip()
            except Exception:
                g1t = ""
        if not g2t:
            try:
                g2t = (card.locator("xpath=.//div/div[5]").first.inner_text(timeout=500) or "").strip()
            except Exception:
                g2t = ""
        g1 = _parse_int(g1t)
        g2 = _parse_int(g2t)
        return (t1, t2, g1, g2)

    def _extract_cards_from_card(card) -> tuple[int, int]:
        """
        Detecta tarjetas desde el listado (no el modal).
        User report:
          dark/1 => amarilla
          dark/2 => roja
        """
        yellow = 0
        red = 0
        # La URL puede venir en dark o light, y el icono puede estar en distintos div[i].
        # Escaneamos TODOS los img del card y detectamos los ids 1 (amarilla) y 2 (roja).
        try:
            imgs = card.locator("css=img[src*='SportTypes/StatisticTypes/']")
            n = min(imgs.count(), 16)
        except Exception:
            n = 0
        for i in range(n):
            try:
                src = (imgs.nth(i).get_attribute("src") or "").lower()
            except Exception:
                src = ""
            if re.search(r"/sporttypes/statistictypes/(dark|light)/1(\D|$)", src):
                yellow += 1
            elif re.search(r"/sporttypes/statistictypes/(dark|light)/2(\D|$)", src):
                red += 1
        return yellow, red

    def _extract_value_after_label(modal_text: str, label_re: re.Pattern) -> int | None:
        """
        Busca un label en el texto (usualmente aparece como línea) y retorna el número de la línea siguiente.
        Ej: "Pases claves\\n3" => 3
        """
        if not modal_text:
            return None
        lines = [ln.strip() for ln in modal_text.replace("\xa0", " ").splitlines() if ln.strip()]
        for i, ln in enumerate(lines):
            if label_re.search(ln):
                if i + 1 < len(lines):
                    v = _parse_int(lines[i + 1])
                    if v is not None:
                        return v
        return None

    def _extract_value_before_label(modal_text: str, label_re: re.Pattern) -> int | None:
        """
        Variante inversa: algunos modales vienen como "1\\nGoles" (valor ANTES del label).
        """
        if not modal_text:
            return None
        lines = [ln.strip() for ln in modal_text.replace("\xa0", " ").splitlines() if ln.strip()]
        for i, ln in enumerate(lines):
            if label_re.search(ln):
                if i - 1 >= 0:
                    v = _parse_int(lines[i - 1])
                    if v is not None:
                        return v
        return None

    def _extract_list_stat(modal_root, label_want: str) -> int | None:
        """
        Extrae stats desde las listas del modal (Ataque/Defensa/etc).
        Estructura: div[1] = label, div[2] = valor
        Busca en todas las listas del modal con selectores amplios.
        """
        want_n = _norm(label_want)
        # Selectores amplios — cubre múltiples versiones del HTML de 365scores
        _LIST_SELECTORS = (
            "div[class*='list_container']",
            "div[class*='player_stats_list']",
            "div[class*='stats_list']",
            "div[class*='statsList']",
            "div[class*='statsSection']",
            "div[class*='stats_section']",
            "div[class*='playerStats']",
            "div[class*='player_stats']",
        )
        for css in _LIST_SELECTORS:
            try:
                lists = modal_root.locator(f"css={css}")
                n_lists = min(lists.count(), 12)
            except Exception:
                continue
            for list_idx in range(n_lists):
                list_container = lists.nth(list_idx)
                try:
                    rows = list_container.locator("xpath=./div")
                    n_rows = rows.count()
                except Exception:
                    continue
                for row_idx in range(n_rows):
                    row = rows.nth(row_idx)
                    try:
                        lab = (row.locator("xpath=./div[1]").first.inner_text(timeout=300) or "").strip()
                    except Exception:
                        lab = ""
                    if _norm(lab) != want_n:
                        continue
                    try:
                        val = (row.locator("xpath=./div[2]").first.inner_text(timeout=300) or "").strip()
                    except Exception:
                        val = ""
                    v = _parse_int(val)
                    if v is not None:
                        return v
        return None

    def _extract_gk_stat(modal_root, label_want: str) -> int | None:
        """
        Algunas stats vienen en tabla label/value (en particular para porteros, pero a veces también para otros).
        Recorremos filas bajo gk_stats_panel_xpath buscando label exacto.
        """
        want_n = _norm(label_want)
        try:
            panel = modal_root.locator(f"xpath={gk_stats_panel_xpath}").first
            if panel.count() == 0:
                return None
        except Exception:
            return None
        # filas típicas: div[i] con div[1]=label, div[2]=valor
        try:
            rows = panel.locator("xpath=./div")
            n = rows.count()
        except Exception:
            n = 0
        for i in range(n):
            row = rows.nth(i)
            try:
                lab = (row.locator("xpath=./div[1]").first.inner_text(timeout=400) or "").strip()
            except Exception:
                lab = ""
            if _norm(lab) != want_n:
                continue
            try:
                val = (row.locator("xpath=./div[2]").first.inner_text(timeout=400) or "").strip()
            except Exception:
                val = ""
            return _parse_int(val)
        return None

    def _extract_top_stat_card_from_html(html: str, label_want: str) -> int | None:
        """
        Fallback: extrae stats desde HTML string cuando el modal ya se cerró.
        Busca el patrón de top stat cards en el HTML.
        El orden en el HTML es: logo, valor, label dentro de cada card.
        """
        if not html:
            return None
        want_re = re.compile(rf"^{re.escape(label_want)}$", re.I)
        # Buscar el label primero: <div class="...stats_name...">Salvadas</div>
        label_pattern = re.compile(
            r'<div[^>]*class="[^"]*(?:stats_name|card_stats_name)[^"]*"[^>]*>([^<]*)</div>',
            re.IGNORECASE
        )
        for label_match in label_pattern.finditer(html):
            label_text = label_match.group(1).strip()
            if not want_re.search(label_text):
                continue
            # Encontró el label correcto. Ahora buscar el valor ANTES del label en el mismo contexto.
            # El valor está en: <div class="...content_card_value...">3</div>
            # Buscamos hacia atrás desde la posición del label hasta encontrar el valor en la misma card.
            label_pos = label_match.start()
            # Buscar hacia atrás el valor más cercano antes del label
            # Buscamos desde el inicio del HTML hasta el label, pero solo dentro de la misma card container
            before_label = html[:label_pos]
            # Buscar el último valor antes del label (el orden es: logo, valor, label)
            value_pattern = re.compile(
                r'<div[^>]*class="[^"]*content_card_value[^"]*"[^>]*>([^<]*)</div>',
                re.IGNORECASE
            )
            # Buscar todos los valores antes del label y tomar el último (el más cercano)
            value_matches = list(value_pattern.finditer(before_label))
            if value_matches:
                # Tomar el último match (el más cercano al label)
                value_match = value_matches[-1]
                value_text = value_match.group(1).strip()
                v = _parse_int(value_text)
                if v is not None:
                    return v
        return None

    def _extract_top_stat_card(modal_root, label_want: str) -> int | None:
        """
        Extrae stats tipo "tarjeta" en la parte superior del modal (Min / Goles / Asistencias, etc),
        buscando por el label (más robusto que XPath fijo).

        HTML típico:
          <div class="...content_card_container...">
            <div class="...content_card_value...">0</div>
            <div class="...stats_name...">Goles</div>
          </div>
        """
        # En algunos modales hay múltiples ocurrencias de "Goles" (en listas, etc).
        # Para no equivocarnos, escaneamos las cards "top stats" y buscamos el label dentro de cada una.
        want_re = re.compile(rf"^{re.escape(label_want)}$", re.I)
        try:
            cards = modal_root.locator("css=div[class*='content_card_container']")
            n = min(cards.count(), 12)
        except Exception:
            n = 0
        for i in range(n):
            card = cards.nth(i)
            try:
                lab_loc = card.locator("css=div[class*='stats_name'],div[class*='card_stats_name']").first
                lab = (lab_loc.inner_text(timeout=500) or "").strip()
            except Exception:
                lab = ""
            if not want_re.search(lab):
                continue
            try:
                val_loc = card.locator("css=div[class*='content_card_value']").first
                if val_loc.count() == 0:
                    val_loc = card.locator("xpath=./div[2]").first
                txt = (val_loc.inner_text(timeout=700) or "").strip()
                v = _parse_int(txt)
                return v if v is not None else None
            except Exception:
                continue
        return None

    def _install_adblock(ctx) -> None:
        """
        Adblock liviano por red: aborta requests típicos de ads/tracking que tienden a disparar overlays
        y evitan que 'networkidle' llegue. No usa extensiones.
        """
        blocked_substrings = [
            "doubleclick.net",
            "googlesyndication.com",
            "googleads.g.doubleclick.net",
            "adservice.google.com",
            "adsystem.com",
            "googletagmanager.com",
            "google-analytics.com",
            "analytics.google.com",
            "facebook.com/tr",
            "connect.facebook.net",
            "cdn.taboola.com",
            "trc.taboola.com",
            "outbrain.com",
            "criteo.com",
            "pubmatic.com",
            "rubiconproject.com",
            "openx.net",
            "adsrvr.org",
            "scorecardresearch.com",
        ]
        blocked_path_markers = [
            "/ads",
            "adserver",
            "ads?",
            "adunit",
            "prebid",
            "gpt.js",
        ]

        def _route_handler(route, request):
            try:
                url = (request.url or "").lower()
                # Si es un 365scores asset, lo dejamos pasar (evita romper la app).
                if "365scores.com" in url:
                    return route.continue_()
                # Bloqueo por dominio/patrones típicos
                if any(s in url for s in blocked_substrings) or any(m in url for m in blocked_path_markers):
                    return route.abort()
                # Bloqueo ultra seguro por tipo (media suele ser ads/video)
                if request.resource_type in ("media",):
                    return route.abort()
                return route.continue_()
            except Exception:
                try:
                    return route.continue_()
                except Exception:
                    return

        try:
            ctx.route("**/*", _route_handler)
        except Exception:
            pass

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=(False if ui else headless),
            slow_mo=(slow_mo_ms if ui else 0),
            args=[
                "--disable-blink-features=AutomationControlled",
            ],
        )
        context = browser.new_context(
            locale="es-CL",
            viewport={"width": 1280, "height": 720},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36",
        )
        # Adblock (por red) para reducir overlays de publicidad y evitar esperas infinitas.
        _install_adblock(context)
        # stealth-lite
        try:
            context.add_init_script(
                """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
"""
            )
        except Exception:
            pass
        page = context.new_page()
        # Importante: el default_timeout de Playwright impacta MUCHO la latencia.
        # Si un click/locator falla, puede comerse 10-15s por partido. Preferimos fallar rápido
        # y usar timeouts explícitos en los lugares críticos.
        default_timeout_ms = 6000 if ui else 12000
        page_default_timeout = min(default_timeout_ms, timeout_ms)
        page.set_default_timeout(page_default_timeout)

        def _new_page() -> None:
            """
            Re-crea la página dentro del mismo contexto (útil cuando la UI queda en un estado roto
            y la recarga normal no basta).
            """
            nonlocal page
            try:
                page.close()
            except Exception:
                pass
            page = context.new_page()
            page.set_default_timeout(page_default_timeout)

        def _install_modal_observer() -> None:
            """
            IMPORTANTE: esto se pierde al navegar/recargar (page.goto).
            Hay que reinstalarlo después de cada goto para que modal_open_quick funcione.
            """
            try:
                page.evaluate(
                    """
() => {
  window.__cfModalSeen = false;
  window.__cfModalLastText = "";
  window.__cfModalLastHTML = "";
  window.__cfModalObserverInstalled = false; // Reset para reinstalar si es necesario
  const root = document.getElementById('modal-root');
  if (!root) return;
  
  const mark = () => {
    try {
      const txt = (root.innerText || '').trim();
      // Capturar texto incluso si es corto (puede tener minutos)
      if (txt && txt.length > 5) {
        window.__cfModalLastText = txt;
        window.__cfModalLastHTML = root.innerHTML || "";
      } else if (txt) {
        // Incluso si es corto, guardarlo si no tenemos nada mejor
        if (!window.__cfModalLastText || window.__cfModalLastText.length < txt.length) {
          window.__cfModalLastText = txt;
          window.__cfModalLastHTML = root.innerHTML || "";
        }
      }
    } catch (e) {}
    window.__cfModalSeen = true;
  };
  
  // Evitar instalar múltiples observers en la misma página.
  if (window.__cfModalObserverInstalled) return;
  
  // Observer más agresivo: captura cambios inmediatamente
  const obs = new MutationObserver((mutations) => {
    mark();
    // También intentar capturar después de un pequeño delay (por si el contenido se carga después)
    setTimeout(() => {
      try {
        const txt = (root.innerText || '').trim();
        if (txt && txt.length > 5) {
          window.__cfModalLastText = txt;
          window.__cfModalLastHTML = root.innerHTML || "";
        }
      } catch (e) {}
    }, 50);
  });
  obs.observe(root, { childList: true, subtree: true, attributes: true, characterData: true });
  window.__cfModalObserverInstalled = true;
  
  // También verificar periódicamente si el modal está visible (fallback)
  window.__cfModalCheckInterval = setInterval(() => {
    try {
      if (root && root.offsetParent !== null) {
        // Modal está visible
        mark();
      }
    } catch (e) {}
  }, 100);
}
"""
                )
            except Exception:
                pass

        def _goto_player_url() -> None:
            page.goto(player_url, wait_until="domcontentloaded", timeout=timeout_ms)
            _install_modal_observer()

        _goto_player_url()

        # ── Extraer nombre completo del jugador desde la página ───────────────
        if out_meta is not None:
            _full_name = None
            # Esperar hasta que el h1 tenga un nombre real (no abreviado, no vacío)
            try:
                page.wait_for_function(
                    """() => {
                        const h1 = document.querySelector('h1');
                        if (!h1) return false;
                        const t = h1.textContent.trim();
                        return t.length > 3 && !t.match(/^[A-Za-z]\\.$/) && !t.includes('365');
                    }""",
                    timeout=7000,
                )
            except Exception:
                pass
            # Intentar CSS con clases típicas de 365scores para el nombre del jugador
            for _css in (
                "h1[class*='competitor_name']",
                "h1[class*='competitorName']",
                "h1[class*='player']",
                "div[class*='competitor_name'] h1",
                "div[class*='competitorName'] h1",
                "h1",
            ):
                try:
                    _el = page.locator(f"css={_css}").first
                    if _el.count() > 0:
                        _txt = (_el.inner_text(timeout=2000) or "").strip()
                        if _txt and len(_txt) > 2 and "365" not in _txt and "�" not in _txt:
                            _full_name = _txt
                            break
                except Exception:
                    pass
            # Fallback: título de la página ("Nombre Completo - ... | 365Scores")
            if not _full_name:
                try:
                    _title = page.title() or ""
                    # Quitar sufijo " | 365Scores", " - 365Scores", " – ..."
                    _title = re.split(r"\s*[\|\-–]\s*", _title)[0].strip()
                    # Descartar si parece un título genérico o abreviado
                    if (_title and len(_title) > 2 and "365" not in _title
                            and "score" not in _title.lower()
                            and "�" not in _title
                            and not re.match(r"^[A-Za-z]\.", _title)):
                        _full_name = _title
                except Exception:
                    pass
            if _full_name:
                out_meta["player_name_full"] = _full_name

        try:
            page.wait_for_timeout(800)
        except Exception:
            pass

        # cookie/banner best-effort
        for label in ["Aceptar", "Acepto", "Accept", "I agree", "Entendido"]:
            try:
                btn = page.get_by_role("button", name=re.compile(label, re.I))
                if btn.count() > 0:
                    btn.first.click(timeout=800)
            except Exception:
                pass
        # a veces aparece un banner con link "deshacer" (opt-out). Intentamos cerrarlo.
        try:
            undo = page.get_by_text(re.compile(r"deshacer", re.I))
            if undo.count() > 0:
                undo.first.click(timeout=1200)
        except Exception:
            pass

        def _ensure_matches_list() -> None:
            # asegurar pestaña Partidos + lista visible
            if verbose:
                print("[player-minutes] ensure_matches_list(): abrir pestaña Partidos", flush=True)
            try:
                page.locator(f"xpath={matches_tab_xpath}").wait_for(state="visible", timeout=timeout_ms)
                page.locator(f"xpath={matches_tab_xpath}").click(timeout=5000, no_wait_after=True)
            except Exception:
                try:
                    page.get_by_role("link", name=re.compile(r"Partidos", re.I)).click(timeout=5000)
                except Exception:
                    pass
            # Esperar a que existan anchors del listado.
            # Limitamos el wait a 12 s para no bloquearnos en jugadores sin partidos.
            _match_wait_ms = min(12_000, timeout_ms)
            try:
                page.locator("css=main a[href*='/football/match/']").first.wait_for(
                    state="visible", timeout=_match_wait_ms
                )
            except Exception:
                pass
            if verbose:
                try:
                    c = page.locator("css=main a[href*='/football/match/']").count()
                except Exception:
                    c = -1
                print(f"[player-minutes] ensure_matches_list(): partidos_en_lista={c}", flush=True)

        def _match_count() -> int:
            try:
                # Preferimos href de partido para no contar separadores (mes/temporada).
                container = page.locator(f"xpath={matches_table_xpath}").first
                loc = container.locator("css=a[href*='/football/match/']")
                c = loc.count()
                # A/B layouts: a veces el XPath apunta a un contenedor “chico”.
                # Tomamos el mayor entre contenedor y el main completo.
                try:
                    c_main = page.locator("css=main a[href*='/football/match/']").count()
                except Exception:
                    c_main = 0
                if c > 0 or c_main > 0:
                    return max(c, c_main)
                # Fallbacks
                exact = page.locator(f"xpath={matches_table_xpath}/div[2]/div/a")
                c2 = exact.count()
                if c2 > 0:
                    return max(c2, c_main)
                try:
                    c3 = container.locator("css=a:has(div)").count()
                except Exception:
                    c3 = 0
                return max(c3, c_main)
            except Exception:
                return 0

        def _count_dropdown_matches_from_text() -> int:
            """
            Lee el TEXTO de los dropdowns sin abrirlos para obtener el conteo esperado de partidos.
            Retorna la suma de partidos que están dentro de los dropdowns.
            """
            total_dropdown_matches = 0
            try:
                matches_table = page.locator(f"xpath={matches_table_xpath}").first
                if matches_table.count() == 0:
                    return 0
                
                # Buscar elementos que contengan texto de dropdown (sin abrirlos)
                # Usar múltiples patrones y estrategias de búsqueda
                dropdown_patterns = [
                    "no jugó en",
                    "no jugo en",
                    "no jugó",
                    "no jugo",
                ]
                
                seen_dropdowns = set()  # Para evitar contar el mismo dropdown múltiples veces
                
                # Estrategia 1: Buscar por texto directo
                for pattern in dropdown_patterns:
                    try:
                        # Buscar en toda la tabla
                        candidates = matches_table.locator(f"xpath=.//*[contains(translate(., 'ÁÉÍÓÚÑ', 'aeioun'), '{pattern}')]")
                        candidate_count = min(candidates.count(), 50)
                        
                        for i in range(candidate_count):
                            candidate = candidates.nth(i)
                            try:
                                # Intentar obtener texto de múltiples formas
                                text = ""
                                try:
                                    text = (candidate.inner_text(timeout=300) or "").strip().lower()
                                except Exception:
                                    try:
                                        text = (candidate.text_content(timeout=300) or "").strip().lower()
                                    except Exception:
                                        pass
                                
                                # Buscar patrón "no jugó en X partidos" o "no jugo en X partidos"
                                if text and ("no jugó en" in text or "no jugo en" in text):
                                    # Extraer el número de partidos del texto usando regex más robusto
                                    match_count_text = re.search(r'no\s+jug[oó]\s+en\s+(\d+)', text, re.IGNORECASE)
                                    if not match_count_text:
                                        # Fallback: buscar cualquier número después de "no jugó en"
                                        match_count_text = re.search(r'(\d+)', text)
                                    
                                    if match_count_text:
                                        expected_count = int(match_count_text.group(1))
                                        
                                        # Usar posición Y como identificador único para evitar duplicados
                                        try:
                                            candidate_box = candidate.bounding_box(timeout=300)
                                            if candidate_box:
                                                # Usar Y redondeado a múltiplos de 10 para agrupar elementos similares
                                                y_rounded = int(candidate_box['y'] / 10) * 10
                                                dropdown_id = f"{y_rounded}-{expected_count}"
                                                if dropdown_id not in seen_dropdowns:
                                                    seen_dropdowns.add(dropdown_id)
                                                    total_dropdown_matches += expected_count
                                                    if verbose:
                                                        print(f"[player-minutes] Dropdown detectado: {expected_count} partidos (texto: '{text[:60]}', y={candidate_box['y']:.0f})", flush=True)
                                        except Exception:
                                            # Si no podemos obtener posición, usar solo el número como identificador
                                            dropdown_id = f"unknown-{expected_count}"
                                            if dropdown_id not in seen_dropdowns:
                                                seen_dropdowns.add(dropdown_id)
                                                total_dropdown_matches += expected_count
                                                if verbose:
                                                    print(f"[player-minutes] Dropdown detectado (sin posición): {expected_count} partidos (texto: '{text[:60]}')", flush=True)
                            except Exception:
                                continue
                    except Exception:
                        continue
                
                # Estrategia 2: Buscar también en el texto completo de la tabla (fallback)
                if total_dropdown_matches == 0:
                    try:
                        table_text = (matches_table.inner_text(timeout=500) or "").lower()
                        # Buscar todos los patrones "no jugó en X partidos"
                        matches = re.findall(r'no\s+jug[oó]\s+en\s+(\d+)\s+partidos?', table_text, re.IGNORECASE)
                        for match in matches:
                            expected_count = int(match)
                            dropdown_id = f"text-{expected_count}"
                            if dropdown_id not in seen_dropdowns:
                                seen_dropdowns.add(dropdown_id)
                                total_dropdown_matches += expected_count
                                if verbose:
                                    print(f"[player-minutes] Dropdown detectado desde texto completo: {expected_count} partidos", flush=True)
                    except Exception:
                        pass
                
                # Estrategia 3: Buscar en el HTML completo (puede estar en atributos o texto oculto)
                if total_dropdown_matches == 0:
                    try:
                        table_html = matches_table.inner_html(timeout=500) or ""
                        table_html_lower = table_html.lower()
                        # Buscar en el HTML completo
                        matches = re.findall(r'no\s+jug[oó]\s+en\s+(\d+)\s+partidos?', table_html_lower, re.IGNORECASE)
                        for match in matches:
                            expected_count = int(match)
                            dropdown_id = f"html-{expected_count}"
                            if dropdown_id not in seen_dropdowns:
                                seen_dropdowns.add(dropdown_id)
                                total_dropdown_matches += expected_count
                                if verbose:
                                    print(f"[player-minutes] Dropdown detectado desde HTML: {expected_count} partidos", flush=True)
                    except Exception:
                        pass
                
                # Estrategia 4: Buscar en atributos (aria-label, title, data-*, etc.)
                if total_dropdown_matches == 0:
                    try:
                        all_elements = matches_table.locator("xpath=.//*")
                        elem_count = min(all_elements.count(), 200)
                        for i in range(elem_count):
                            elem = all_elements.nth(i)
                            try:
                                # Buscar en múltiples atributos
                                attrs_to_check = ['aria-label', 'title', 'data-title', 'data-text', 'alt']
                                for attr in attrs_to_check:
                                    try:
                                        attr_value = elem.get_attribute(attr)
                                        if attr_value:
                                            attr_value_lower = attr_value.lower()
                                            if "no jugó en" in attr_value_lower or "no jugo en" in attr_value_lower:
                                                match_count_text = re.search(r'no\s+jug[oó]\s+en\s+(\d+)', attr_value_lower, re.IGNORECASE)
                                                if match_count_text:
                                                    expected_count = int(match_count_text.group(1))
                                                    try:
                                                        elem_box = elem.bounding_box(timeout=200)
                                                        if elem_box:
                                                            y_rounded = int(elem_box['y'] / 10) * 10
                                                            dropdown_id = f"attr-{attr}-{y_rounded}-{expected_count}"
                                                            if dropdown_id not in seen_dropdowns:
                                                                seen_dropdowns.add(dropdown_id)
                                                                total_dropdown_matches += expected_count
                                                                if verbose:
                                                                    print(f"[player-minutes] Dropdown detectado en atributo {attr}: {expected_count} partidos", flush=True)
                                                                break
                                                    except Exception:
                                                        pass
                                    except Exception:
                                        continue
                            except Exception:
                                continue
                    except Exception:
                        pass
                
                # Estrategia 5: Buscar elementos que puedan ser botones/clickeables con ese texto
                if total_dropdown_matches == 0:
                    try:
                        # Buscar botones, divs clickeables, etc. que contengan el patrón
                        clickable_elements = matches_table.locator("xpath=.//button | .//div[@role='button'] | .//*[@onclick] | .//*[contains(@class, 'dropdown')] | .//*[contains(@class, 'toggle')]")
                        clickable_count = min(clickable_elements.count(), 50)
                        for i in range(clickable_count):
                            elem = clickable_elements.nth(i)
                            try:
                                elem_text = (elem.inner_text(timeout=200) or "").strip().lower()
                                if "no jugó en" in elem_text or "no jugo en" in elem_text:
                                    match_count_text = re.search(r'no\s+jug[oó]\s+en\s+(\d+)', elem_text, re.IGNORECASE)
                                    if match_count_text:
                                        expected_count = int(match_count_text.group(1))
                                        try:
                                            elem_box = elem.bounding_box(timeout=200)
                                            if elem_box:
                                                y_rounded = int(elem_box['y'] / 10) * 10
                                                dropdown_id = f"clickable-{y_rounded}-{expected_count}"
                                                if dropdown_id not in seen_dropdowns:
                                                    seen_dropdowns.add(dropdown_id)
                                                    total_dropdown_matches += expected_count
                                                    if verbose:
                                                        print(f"[player-minutes] Dropdown detectado en elemento clickeable: {expected_count} partidos (texto: '{elem_text[:60]}')", flush=True)
                                        except Exception:
                                            pass
                            except Exception:
                                continue
                    except Exception:
                        pass
                
                if verbose:
                    if total_dropdown_matches > 0:
                        print(f"[player-minutes] Total de partidos en dropdowns (sin abrir): {total_dropdown_matches}", flush=True)
                    else:
                        # Debug: intentar ver qué hay en la tabla
                        try:
                            table_text_sample = (matches_table.inner_text(timeout=300) or "")[:500]
                            if verbose:
                                print(f"[player-minutes] No se detectaron dropdowns. Muestra del texto de la tabla (primeros 500 chars): '{table_text_sample}'", flush=True)
                        except Exception:
                            if verbose:
                                print(f"[player-minutes] No se detectaron dropdowns y no se pudo leer el texto de la tabla", flush=True)
                
            except Exception as e:
                if verbose:
                    print(f"[player-minutes] Error contando dropdowns desde texto: {type(e).__name__}: {str(e)[:100]}", flush=True)
            
            return total_dropdown_matches

        def _match_count_with_dropdowns() -> int:
            """
            Cuenta partidos visibles + partidos en dropdowns (sin abrir los dropdowns).
            Esta es la función que debe usarse para verificar si hay suficientes partidos.
            """
            visible_count = _match_count()
            dropdown_count = _count_dropdown_matches_from_text()
            total = visible_count + dropdown_count
            
            if verbose:
                print(f"[player-minutes] Conteo total: {visible_count} visibles + {dropdown_count} en dropdowns = {total}", flush=True)
            
            return total

        def _match_links():
            """
            Locator robusto de los <a> de partidos.
            Mantiene el XPath exacto como primera opción, pero cae a CSS dentro del contenedor si queda en 0.
            """
            try:
                container = page.locator(f"xpath={matches_table_xpath}").first
                loc = container.locator("css=a[href*='/football/match/']")
                # Si en main hay más, usamos main (más estable ante cambios de layout).
                main_loc = page.locator("css=main a[href*='/football/match/']")
                try:
                    if main_loc.count() > loc.count():
                        return main_loc
                except Exception:
                    pass
                if loc.count() > 0:
                    return loc
            except Exception:
                pass
            try:
                exact = page.locator(f"xpath={matches_table_xpath}/div[2]/div/a")
                if exact.count() > 0:
                    return exact
            except Exception:
                pass
            try:
                container = page.locator(f"xpath={matches_table_xpath}").first
                return container.locator("css=a:has(div)")
            except Exception:
                return page.locator("css=main a:has(div)")

        def _try_load_more(target_index: int) -> None:
            """
            Asegura que exista a[target_index] (1-based). Si no, scrollea la lista para cargar más.
            """
            # protegemos con pocos pasos para evitar loops infinitos
            max_steps = 4 if ui else 6
            for step in range(max_steps):
                if _match_count() >= target_index:
                    return
                if verbose:
                    print(
                        f"[player-minutes] load_more: faltan partidos para a[{target_index}] (step {step+1})",
                        flush=True,
                    )
                try:
                    # scrollear al final del bloque de partidos
                    container = page.locator(f"xpath={matches_table_xpath}").first
                    container.scroll_into_view_if_needed(timeout=2000)
                    # En UI, poner el mouse sobre el contenedor ayuda a que el wheel dispare el lazy-load del listado.
                    try:
                        if ui:
                            container.hover(timeout=800)
                    except Exception:
                        pass
                    # Algunos listados son scroll internos (virtualizados). Buscamos el elemento realmente scrollable
                    # (overflowY auto/scroll) dentro del contenedor y scrolleamos en pasos pequeños para gatillar lazy-load.
                    did_inner = False
                    try:
                        did_inner = bool(
                            page.evaluate(
                                """
(root) => {
  try {
    const els = [root, ...Array.from(root.querySelectorAll('*'))];
    let best = null;
    let bestDelta = 0;
    for (const e of els) {
      const st = window.getComputedStyle(e);
      if (!st) continue;
      const oy = (st.overflowY || '').toLowerCase();
      if (oy !== 'auto' && oy !== 'scroll') continue;
      const delta = (e.scrollHeight || 0) - (e.clientHeight || 0);
      if (delta > bestDelta) {
        bestDelta = delta;
        best = e;
      }
    }
    if (!best || bestDelta < 50) return false;
    best.scrollTop = (best.scrollTop || 0) + 900;
    return true;
  } catch (e) { return false; }
}
""",
                                container,
                            )
                        )
                    except Exception:
                        did_inner = False
                    # Scroll global (algunos lazy-loaders escuchan window scroll / wheel)
                    try:
                        page.evaluate("() => window.scrollBy(0, 900)")
                    except Exception:
                        pass
                    try:
                        page.mouse.wheel(0, 900)
                    except Exception:
                        pass
                    if ui and not did_inner:
                        try:
                            page.keyboard.press("PageDown")
                        except Exception:
                            pass
                    page.wait_for_timeout(320)
                except Exception:
                    try:
                        page.wait_for_timeout(320)
                    except Exception:
                        pass

        def _ensure_show_all_matches() -> bool:
            """
            Si existe dropdown de filtro de partidos (ej: "solo jugó"), seleccionar "Todos".
            Esto permite contar partidos donde no jugó (min=0).
            """
            # Timeout máximo total para evitar quedarse atascado
            max_total_timeout = 3000  # 3 segundos máximo
            start_time = time.time()
            
            # 1) Intento por XPath (rápido si sigue vigente)
            filt = None
            try:
                cand = page.locator(f"xpath={matches_filter_xpath}").first
                if cand.count() > 0:
                    try:
                        if cand.is_visible(timeout=500):
                            filt = cand
                    except Exception:
                        pass
            except Exception:
                filt = None
            
            if time.time() - start_time > max_total_timeout / 1000:
                return False

            # 2) Fallback: buscar por texto/roles dentro del contenedor de partidos (menos frágil)
            if filt is None:
                try:
                    container = page.locator(f"xpath={matches_table_xpath}").first
                except Exception:
                    container = page.locator("css=main").first
                try:
                    # Elementos típicos: combobox/button/div clickeable con texto "Todos"/"All"/"Jugó"/"Played"
                    cand = (
                        container.locator(
                            "css=[role='combobox'],[aria-haspopup='listbox'],[aria-haspopup='menu'],button,div"
                        )
                        .filter(has_text=re.compile(r"\b(todos|all|jug[oó]|played)\b", re.I))
                        .first
                    )
                    if cand.count() > 0:
                        try:
                            if cand.is_visible(timeout=400):
                                filt = cand
                        except Exception:
                            pass
                except Exception:
                    filt = None
            
            if time.time() - start_time > max_total_timeout / 1000:
                return False

            # 3) Fallback final: buscar por texto global ("Todos"/"Jugó") y clickear el ancestro clickeable
            if filt is None:
                try:
                    txt = page.get_by_text(re.compile(r"\b(todos|all|jug[oó]|played)\b", re.I)).first
                    if txt.count() > 0:
                        try:
                            if txt.is_visible(timeout=400):
                                # intentar subir a un botón/role=button/combobox
                                for anc in (
                                    txt.locator("xpath=ancestor-or-self::button[1]"),
                                    txt.locator("xpath=ancestor-or-self::*[@role='button'][1]"),
                                    txt.locator("xpath=ancestor-or-self::*[@role='combobox'][1]"),
                                ):
                                    try:
                                        if anc.count() > 0 and anc.is_visible(timeout=200):
                                            filt = anc
                                            break
                                    except Exception:
                                        pass
                                if filt is None:
                                    filt = txt
                        except Exception:
                            pass
                except Exception:
                    filt = None

            if filt is None:
                if verbose:
                    print("[player-minutes] No se encontró filtro de partidos, continuando...", flush=True)
                return False

            # Si ya está en "Todos", no hacemos nada.
            try:
                cur_txt = (filt.inner_text(timeout=300) or "").strip()
            except Exception:
                cur_txt = ""
            if re.search(r"\btodos\b|\ball\b", cur_txt, re.I):
                if verbose:
                    print("[player-minutes] Filtro ya está en 'Todos'", flush=True)
                return True

            if verbose:
                print("[player-minutes] filtro detectado: intentando seleccionar 'Todos'…", flush=True)

            # Intentar varias estrategias (click + opción visible, y fallback teclado) y confirmar que queda en "Todos".
            for attempt in range(3):  # Reducido de 4 a 3
                if time.time() - start_time > max_total_timeout / 1000:
                    if verbose:
                        print("[player-minutes] Timeout máximo alcanzado en filtro, continuando...", flush=True)
                    return False
                
                # abrir dropdown
                try:
                    filt.click(timeout=800)
                    page.wait_for_timeout(150)
                except Exception:
                    if attempt < 2:  # Reintentar solo si no es el último intento
                        continue
                    return False

                picked = False
                for loc in (
                    page.get_by_role("option", name=re.compile(r"todos|all", re.I)).first,
                    page.get_by_role("menuitem", name=re.compile(r"todos|all", re.I)).first,
                    page.get_by_text(re.compile(r"\b(todos|all)\b", re.I)).first,
                    page.get_by_text(re.compile(r"todos.*partidos|all.*matches", re.I)).first,
                ):
                    try:
                        if loc.count() > 0 and loc.is_visible(timeout=300):
                            loc.click(timeout=800)
                            picked = True
                            break
                    except Exception:
                        pass

                if not picked:
                    # Fallback teclado: escribir "Todos" y Enter (suele filtrar en listbox)
                    try:
                        page.keyboard.type("Todos", delay=25)
                        page.keyboard.press("Enter")
                        picked = True
                    except Exception:
                        pass

                # Confirmar selección
                try:
                    page.wait_for_timeout(150)
                except Exception:
                    pass
                try:
                    cur_txt = (filt.inner_text(timeout=400) or "").strip()
                except Exception:
                    cur_txt = ""
                if re.search(r"\btodos\b|\ball\b", cur_txt, re.I):
                    if verbose:
                        print("[player-minutes] Filtro cambiado a 'Todos' exitosamente", flush=True)
                    return True
                # cerrar dropdown si sigue abierto
                try:
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(100)
                except Exception:
                    pass

            if verbose:
                print("[player-minutes] No se pudo cambiar el filtro a 'Todos', continuando...", flush=True)
            return False

        # click "Partidos"
        try:
            page.locator(f"xpath={matches_tab_xpath}").wait_for(state="visible", timeout=timeout_ms)
            if verbose:
                print("[player-minutes] click pestaña 'Partidos' (xpath absoluto)", flush=True)
            page.locator(f"xpath={matches_tab_xpath}").click(timeout=5000, no_wait_after=True)
        except PlaywrightTimeoutError:
            # fallback por texto
            try:
                if verbose:
                    print("[player-minutes] click pestaña 'Partidos' (por texto)", flush=True)
                page.get_by_role("link", name=re.compile(r"Partidos", re.I)).click()
            except Exception as e:
                browser.close()
                raise RuntimeError("No pude abrir pestaña Partidos.") from e

        # Intentar esperar el contenedor “clásico”; si no existe, seguimos igual (fallback genérico)
        try:
            page.locator(f"xpath={matches_table_xpath}").wait_for(state="visible", timeout=timeout_ms)
        except Exception:
            pass
        _ensure_matches_list()
        _ensure_show_all_matches()
        _ensure_matches_list()

        def _force_load_matches(min_count: int) -> None:
            """
            Fuerza el lazy-load del listado ANTES de empezar a scrapear.
            Idea: scrollear (window + scroll interno) hasta que el count suba y se estabilice,
            o hasta alcanzar min_count. Evita el estado típico "se quedó en 5-6".
            """
            min_count = max(0, int(min_count))
            if min_count <= 0:
                return
            # count inicial
            try:
                last = _match_count()
            except Exception:
                last = 0
            if verbose:
                print(f"[player-minutes] force-load: start count={last}, target>={min_count}", flush=True)
            # max pasos: en UI preferimos más pasos pequeños para gatillar IntersectionObserver
            max_steps = 26 if ui else 18
            stable = 0
            for step in range(max_steps):
                try:
                    now = _match_count()
                except Exception:
                    now = 0
                if now >= min_count:
                    if verbose:
                        print(f"[player-minutes] force-load: reached {now} (>= {min_count})", flush=True)
                    return
                if now <= last:
                    stable += 1
                else:
                    stable = 0
                    last = now
                # Si llevamos demasiados pasos sin subir, reintentar asegurar "Todos" (clave para destrabar)
                if stable in (4, 8, 12):
                    try:
                        ok = _ensure_show_all_matches()
                        if verbose:
                            print(f"[player-minutes] force-load: ensure Todos => {ok}", flush=True)
                    except Exception:
                        pass
                    try:
                        _ensure_matches_list()
                    except Exception:
                        pass
                # Si sigue clavado muy bajo, hacemos "tab reset": a[1] y luego Partidos.
                if now <= 6 and stable in (6, 10, 14):
                    try:
                        if verbose:
                            print("[player-minutes] force-load: tab-reset (a[1] -> Partidos)", flush=True)
                        page.locator(f"xpath={overview_tab_xpath}").click(timeout=2500, no_wait_after=True)
                        page.wait_for_timeout(250)
                    except Exception:
                        pass
                    try:
                        page.locator(f"xpath={matches_tab_xpath}").click(timeout=2500, no_wait_after=True)
                        page.wait_for_timeout(350)
                    except Exception:
                        pass
                    try:
                        _ensure_matches_list()
                    except Exception:
                        pass
                    try:
                        _ensure_show_all_matches()
                    except Exception:
                        pass
                # Scroll interno + window scroll en pasos chicos
                try:
                    container = page.locator(f"xpath={matches_table_xpath}").first
                except Exception:
                    container = page.locator("css=main").first
                try:
                    container.scroll_into_view_if_needed(timeout=1200)
                except Exception:
                    pass
                # inner scroll real (overflow-y)
                try:
                    page.evaluate(
                        """
(root) => {
  try {
    const els = [root, ...Array.from(root.querySelectorAll('*'))];
    let best = null;
    let bestDelta = 0;
    for (const e of els) {
      const st = window.getComputedStyle(e);
      if (!st) continue;
      const oy = (st.overflowY || '').toLowerCase();
      if (oy !== 'auto' && oy !== 'scroll') continue;
      const delta = (e.scrollHeight || 0) - (e.clientHeight || 0);
      if (delta > bestDelta) {
        bestDelta = delta;
        best = e;
      }
    }
    if (!best || bestDelta < 50) return false;
    best.scrollTop = (best.scrollTop || 0) + 950;
    return true;
  } catch (e) { return false; }
}
""",
                        container,
                    )
                except Exception:
                    pass
                try:
                    page.evaluate("() => window.scrollBy(0, 950)")
                except Exception:
                    pass
                try:
                    page.mouse.wheel(0, 950)
                except Exception:
                    pass
                if ui:
                    try:
                        page.keyboard.press("PageDown")
                    except Exception:
                        pass
                # Esperar un poco y, si sube, resetear stable
                try:
                    page.wait_for_timeout(260 if ui else 220)
                except Exception:
                    pass
                if verbose and step in (0, 2, 5, 8, 12, 16, 20, 24):
                    try:
                        c = _match_count()
                    except Exception:
                        c = -1
                    print(f"[player-minutes] force-load: step {step+1}/{max_steps} count={c}", flush=True)
            # si no llegamos, lo dejamos logueado (luego puede activar _reload_if_too_few_matches)
            if verbose:
                try:
                    c = _match_count()
                except Exception:
                    c = -1
                print(f"[player-minutes] force-load: end count={c} (<{min_count})", flush=True)
        if debug_screens:
            try:
                out_dir = Path("output")
                out_dir.mkdir(parents=True, exist_ok=True)
                # Evitar full_page=True: puede scrollear y hacer que la lista se “desmonte” (virtualizada).
                try:
                    page.locator(f"xpath={matches_table_xpath}").first.screenshot(
                        path=str(out_dir / "matches_table.png"),
                        timeout=8000,
                    )
                except Exception:
                    page.screenshot(path=str(out_dir / "matches_table.png"), full_page=False)
                if verbose:
                    print("Screenshot: output/matches_table.png", flush=True)
            except Exception:
                pass

        def _reload_if_too_few_matches(min_count: int, tries: int = 5) -> None:
            """
            Si la tabla queda con muy pocos partidos (típicamente 0-5), probablemente hubo un problema de carga.
            En ese caso, hacemos click en el tab a[1] (overview) y luego en a[2] (Partidos) para recargar la lista.
            Usa _match_count_with_dropdowns() para contar partidos visibles + partidos en dropdowns.
            """
            nonlocal reloads
            min_count = int(min_count)
            tries = int(tries)
            if tries <= 0:
                return
            for attempt in range(tries):
                try:
                    c = _match_count_with_dropdowns()
                except Exception:
                    c = 0
                if c >= min_count:
                    return
                if verbose:
                    print(
                        f"[player-minutes] pocos partidos detectados (count={c} < {min_count}), recargando tabs... (try {attempt+1}/{tries})",
                        flush=True,
                    )
                try:
                    reloads += 1
                    if reloads > max_reloads:
                        if verbose:
                            print("[player-minutes] corte por max_reloads (protección anti-loop)", flush=True)
                        return
                    # Método preferido: click en a[1] (overview) y luego en a[2] (Partidos) para recargar la lista
                    try:
                        if verbose:
                            print("[player-minutes] tab-reset: click a[1] (overview)", flush=True)
                        page.locator(f"xpath={overview_tab_xpath}").click(timeout=2500, no_wait_after=True)
                        page.wait_for_timeout(300 if ui else 200)
                    except Exception:
                        pass
                    try:
                        if verbose:
                            print("[player-minutes] tab-reset: click a[2] (Partidos)", flush=True)
                        page.locator(f"xpath={matches_tab_xpath}").click(timeout=2500, no_wait_after=True)
                        page.wait_for_timeout(500 if ui else 300)
                    except Exception:
                        pass
                    _ensure_matches_list()
                    _ensure_show_all_matches()
                    _ensure_matches_list()
                    
                    # pequeño scroll para activar lazy-load (varios pasos)
                    for _ in range(3):
                        try:
                            page.keyboard.press("PageDown")
                        except Exception:
                            pass
                        try:
                            page.mouse.wheel(0, 900)
                        except Exception:
                            pass
                        try:
                            page.wait_for_timeout(260)
                        except Exception:
                            pass
                except Exception:
                    try:
                        page.wait_for_timeout(500)
                    except Exception:
                        pass
            # Si llegamos acá, no pudimos salir del estado "pocos partidos"
            if verbose:
                try:
                    c = _match_count_with_dropdowns()
                except Exception:
                    c = -1
                print(f"[player-minutes] WARNING: tras recargas, partidos_en_lista={c} (<{min_count})", flush=True)

        # Si inicialmente vemos muy pocos partidos, reintentar recargar (problema de carga/virtualización).
        # Umbral dinámico:
        # - Normal: al menos min(limit, 10) — más bajo que antes para no castigar a jugadores con pocos partidos.
        # - Modo test only_match_n: al menos (only_match_n + 1) para poder llegar a ese índice.
        if only_match_n > 0:
            min_initial = max(3, min(int(only_match_n) + 1, 20))
        else:
            min_initial = max(3, min(int(limit), 15))

        # Primera pasada rápida: ¿hay aunque sea 1 partido ya cargado?
        _c_quick_visible  = 0
        _c_quick_dropdown = 0
        try:
            _c_quick_visible  = _match_count()
            _c_quick_dropdown = _count_dropdown_matches_from_text()
        except Exception:
            pass
        _c_quick = _c_quick_visible + _c_quick_dropdown

        if _c_quick == 0:
            # Nada visible ni en dropdowns: 2 reloads rápidos para confirmar si la página cargó.
            _reload_if_too_few_matches(min_count=1, tries=2)
        elif _c_quick_visible == 0 and _c_quick_dropdown > 0:
            # Todos los partidos están en dropdowns de temporada: no recargar ni force-load,
            # el código de dropdowns los procesará directamente.
            if verbose:
                print(
                    f"[player-minutes] Partidos solo en dropdowns ({_c_quick_dropdown}), "
                    "omitiendo reload y force-load de cartas individuales.", flush=True
                )
        else:
            _reload_if_too_few_matches(min_count=min_initial, tries=3)

        # Fuerza el scroll/lazy-load SOLO si los partidos deben aparecer como cartas individuales.
        # Si todos están en dropdowns, este paso es inútil y muy lento → saltarlo.
        _skip_force_load = (_c_quick_visible == 0 and _c_quick_dropdown > 0)
        if not _skip_force_load:
            _force_load_matches(min_count=min_initial)

        # Verificar conteo final
        try:
            c_after = _match_count_with_dropdowns()
        except Exception:
            c_after = 0

        if c_after == 0:
            # El jugador genuinamente no tiene partidos en su historial (nunca jugó, recién incorporado,
            # o 365scores no tiene datos). Retornar vacío inmediatamente sin reintentar.
            try:
                context.unroute("*")
            except Exception:
                pass
            return []

        if c_after < min_initial:
            # Tiene algunos partidos pero menos que el umbral.
            # Si tiene al menos 1, lo más probable es que el jugador simplemente tiene pocos partidos
            # (no un error de carga). Proceder con los que hay en lugar de reintentar.
            if c_after >= 1:
                # Ajustar min_initial al conteo real para que el resto del código funcione
                min_initial = c_after
            else:
                try:
                    context.unroute("*")
                except Exception:
                    pass
                raise RuntimeError(
                    f"Listado de partidos no cargó (se quedó en {c_after} < {min_initial}). "
                    "Reintenta automáticamente."
                )

        # Partidos: usar estructura específica que describiste:
        # .../div[3]/div[2]/div/a[n]/div  (dentro de matches_table_xpath = .../div[3])
        def _match_cards_exact():
            # anchors del listado (a[1], a[2], ...)
            return _match_links()

        # OJO: el DOM re-renderiza; count() a veces da 0 justo después de cargar.
        # Usamos el count dinámico del selector base.
        total = 0
        # Reintento corto: a veces el listado aparece 300-800ms después del ensure_matches_list().
        for _ in range(6):
            total = _match_count()
            if total > 0:
                break
            try:
                page.wait_for_timeout(350)
            except Exception:
                pass
        if verbose:
            print(f"Total partidos detectados: {total}", flush=True)

        def _preload_matches(desired_count: int) -> None:
            """
            En Chrome, la lista carga más partidos al hacer scroll.
            En automatización, a veces se queda en ~5 si no generamos suficiente scroll.
            """
            desired_count = max(0, int(desired_count))
            if desired_count <= 0:
                return
            # Si todos los partidos están en dropdowns, el scroll no sirve de nada.
            try:
                if _match_count() == 0 and _count_dropdown_matches_from_text() > 0:
                    if verbose:
                        print("[player-minutes] preload: omitido (partidos solo en dropdowns)", flush=True)
                    return
            except Exception:
                pass
            stable = 0
            last = _match_count()
            for step in range(30):
                now = _match_count()
                if now >= desired_count:
                    return
                if now <= last:
                    stable += 1
                else:
                    stable = 0
                    last = now
                # A veces el lazy-load “engancha” tarde: no cortemos tan rápido.
                if stable >= 15:
                    return
                if verbose and step in (0, 3, 6, 10, 15, 20, 25):
                    print(f"[player-minutes] preload: count={now} -> target={desired_count} (step {step+1})", flush=True)

                # Preferimos el contenedor, pero también hacemos scroll global (window) porque algunos lazy-loaders lo dependen.
                try:
                    container = page.locator(f"xpath={matches_table_xpath}").first
                except Exception:
                    container = page.locator("css=main").first

                try:
                    container.scroll_into_view_if_needed(timeout=1200)
                except Exception:
                    pass
                # Reintentar dropdown "Todos" periódicamente: a veces es el gatillo real del render del historial completo.
                if step in (0, 6, 12, 18, 24):
                    try:
                        _ensure_show_all_matches()
                    except Exception:
                        pass
                    try:
                        _ensure_matches_list()
                    except Exception:
                        pass
                # Scroll interno real (overflow-y auto/scroll) si existe dentro del contenedor
                try:
                    page.evaluate(
                        """
(root) => {
  try {
    const els = [root, ...Array.from(root.querySelectorAll('*'))];
    let best = null;
    let bestDelta = 0;
    for (const e of els) {
      const st = window.getComputedStyle(e);
      if (!st) continue;
      const oy = (st.overflowY || '').toLowerCase();
      if (oy !== 'auto' && oy !== 'scroll') continue;
      const delta = (e.scrollHeight || 0) - (e.clientHeight || 0);
      if (delta > bestDelta) {
        bestDelta = delta;
        best = e;
      }
    }
    if (!best || bestDelta < 50) return false;
    best.scrollTop = (best.scrollTop || 0) + 1200;
    return true;
  } catch (e) { return false; }
}
""",
                        container,
                    )
                except Exception:
                    pass
                try:
                    page.evaluate("() => window.scrollBy(0, 1200)")
                except Exception:
                    pass
                try:
                    page.mouse.wheel(0, 1200)
                except Exception:
                    pass
                if ui and step % 4 == 0:
                    try:
                        page.keyboard.press("PageDown")
                    except Exception:
                        pass
                try:
                    page.wait_for_timeout(260)
                except Exception:
                    pass
                # NO re-clickear la pestaña acá: a veces eso resetea el listado a 5.
                # Solo re-asegurar si el contador se fue a 0.
                try:
                    if _match_count() == 0:
                        _ensure_matches_list()
                except Exception:
                    pass

            # Si quedamos clavados en 5, a veces el dropdown "Todos" dispara el render con lista completa.
            # Lo intentamos una vez acá para destrabar.
            try:
                if _match_count() <= 5:
                    _ensure_show_all_matches()
                    _ensure_matches_list()
            except Exception:
                pass

        # Si el listado se quedó en ~5, pre-cargamos como en Chrome (scroll) antes de iterar.
        # EXCEPCIÓN: si los partidos están todos en dropdowns de temporada, los scrolls son inútiles.
        if scan_first is None and not _skip_force_load:
            desired = min(max(limit * 4, 40), 200)
            if total < min(desired, 12):
                _preload_matches(desired)
                total = _match_count()
                if verbose:
                    print(f"Total partidos detectados (post-preload): {total}", flush=True)

        # Scroll inicial adicional SOLO si hay cartas individuales que cargar.
        if scan_first is None and limit >= 10 and total < 12 and not _skip_force_load:
            try:
                _try_load_more(12)
            except Exception:
                pass
            total = _match_count()
            if verbose:
                print(f"Total partidos detectados (post-initial-scroll): {total}", flush=True)
        if total == 0 and ui:
            # No cerrar de inmediato en UI: deja la ventana abierta para inspección.
            if verbose:
                print(
                    "[player-minutes] WARNING: total=0 (no detecté partidos). Dejando el navegador abierto 10s para inspección.",
                    flush=True,
                )
            try:
                page.wait_for_timeout(10000)
            except Exception:
                pass
        # Modo test: intentar SOLO el partido N (1-based) del listado.
        only_match_n = max(0, int(only_match_n or 0))
        idx = 0 if only_match_n <= 0 else max(0, only_match_n - 1)
        # Guard extra: no iterar infinito si el DOM cambia
        max_clicks = max(limit * 6, 50)
        clicks = 0
        stalls = 0
        # Protección adicional: si el listado no crece (ej: se queda en 6) no spameamos load_more para siempre.
        stuck_load_more = 0
        stuck_last_count = -1
        max_idx = total
        if scan_first is not None:
            max_idx = min(max_idx, int(scan_first))
        else:
            # En algunos casos el listado carga pocos anchors al inicio (ej: 5) y luego agrega más al scrollear.
            # Si cortamos en max_idx=total nunca alcanzamos a gatillar el scroll/carga.
            # Límite razonable: limit*4 + 40 buffer (evita bucles de 400 iteraciones para limit=20)
            max_idx = max(max_idx, limit * 4 + 40, 60)
        if only_match_n > 0:
            # Asegura una sola iteración (idx empieza en N-1 y el while usa idx < max_idx)
            max_idx = max(only_match_n, idx + 1)

        # Procesar TODOS los dropdowns iniciales de "No jugó en X partidos"
        # Puede haber múltiples dropdowns en la lista (ej: uno de 6 partidos, otro de 35)
        def _process_initial_dropdown() -> list[dict]:
            """
            Busca y procesa TODOS los dropdowns iniciales que dicen "No jugó en X partidos".
            Retorna lista de dicts con href, card y anchor para cada partido de TODOS los dropdowns.
            Versión mejorada: busca y abre TODOS los dropdowns, no solo el primero.
            """
            all_dropdown_matches = []
            
            # Variantes del texto a buscar
            dropdown_patterns = [
                "no jugó",
                "no jugo",
                "no jugó en",
                "no jugo en",
                "partidos",
            ]
            
            def _try_open_dropdown_initial(elem) -> bool:
                """Intenta abrir un dropdown usando múltiples estrategias. Retorna True si parece que se abrió."""
                if elem.count() == 0:
                    return False
                
                opened = False
                # Estrategia 1: Click directo en el elemento con force
                try:
                    elem.scroll_into_view_if_needed(timeout=1000)
                    page.wait_for_timeout(200)
                    elem.click(timeout=2000, force=True)
                    page.wait_for_timeout(1000 if ui else 600)
                    opened = True
                    if verbose:
                        print(f"[player-minutes] Dropdown inicial click directo exitoso", flush=True)
                except Exception:
                    pass
                
                # Estrategia 2: Click en el padre del elemento
                if not opened:
                    try:
                        parent = elem.locator("xpath=./parent::*").first
                        if parent.count() > 0:
                            parent.scroll_into_view_if_needed(timeout=1000)
                            page.wait_for_timeout(200)
                            parent.click(timeout=2000, force=True)
                            page.wait_for_timeout(1000 if ui else 600)
                            opened = True
                            if verbose:
                                print(f"[player-minutes] Dropdown inicial click en padre exitoso", flush=True)
                    except Exception:
                        pass
                
                # Estrategia 3: Click en ancestros (buscar hacia arriba)
                if not opened:
                    for level in range(1, 6):
                        try:
                            ancestor = elem.locator(f"xpath=./ancestor::*[{level}]").first
                            if ancestor.count() > 0:
                                ancestor.scroll_into_view_if_needed(timeout=1000)
                                page.wait_for_timeout(200)
                                ancestor.click(timeout=2000, force=True)
                                page.wait_for_timeout(1000 if ui else 600)
                                opened = True
                                if verbose:
                                    print(f"[player-minutes] Dropdown inicial click en ancestro nivel {level} exitoso", flush=True)
                                break
                        except Exception:
                            continue
                
                # Estrategia 4: Click con mouse en las coordenadas del elemento
                if not opened:
                    try:
                        box = elem.bounding_box(timeout=1000)
                        if box:
                            x = box["x"] + box["width"] / 2
                            y = box["y"] + box["height"] / 2
                            page.mouse.click(x, y)
                            page.wait_for_timeout(1000 if ui else 600)
                            opened = True
                            if verbose:
                                print(f"[player-minutes] Dropdown inicial click por coordenadas exitoso", flush=True)
                    except Exception:
                        pass
                
                return opened
            
            def _extract_matches_from_dropdown(dropdown_elem, dropdown_text: str, dropdown_y: float) -> list[dict]:
                """Extrae los partidos de un dropdown específico ya abierto."""
                dropdown_matches = []
                
                # Intentar extraer el número de partidos del texto del dropdown
                expected_count = None
                try:
                    match_count_text = re.search(r'(\d+)', dropdown_text)
                    if match_count_text:
                        expected_count = int(match_count_text.group(1))
                        if verbose:
                            print(f"[player-minutes] Dropdown indica {expected_count} partidos", flush=True)
                except Exception:
                    pass
                
                if not expected_count:
                    if verbose:
                        print(f"[player-minutes] No se pudo extraer número de partidos del dropdown, saltando", flush=True)
                    return dropdown_matches
                
                # Estrategia mejorada: Buscar partidos dentro del contenedor del dropdown abierto
                # Los partidos del dropdown están dentro de un contenedor específico cuando se abre
                try:
                    # Buscar el contenedor padre que contiene el dropdown y sus partidos
                    # Intentar múltiples niveles de ancestros para encontrar el contenedor correcto
                    containers_to_try = []
                    
                    # Estrategia 1: Buscar el contenedor padre inmediato
                    for level in range(1, 6):
                        try:
                            ancestor = dropdown_elem.locator(f"xpath=./ancestor::div[{level}]").first
                            if ancestor.count() > 0:
                                containers_to_try.append(ancestor)
                        except Exception:
                            continue
                    
                    # Estrategia 2: Buscar el siguiente hermano que podría contener los partidos
                    try:
                        next_sibling = dropdown_elem.locator("xpath=./following-sibling::div[1]").first
                        if next_sibling.count() > 0:
                            containers_to_try.append(next_sibling)
                    except Exception:
                        pass
                    
                    # Estrategia 3: Buscar el contenedor padre y luego su siguiente hermano
                    try:
                        parent = dropdown_elem.locator("xpath=./parent::div[1]").first
                        if parent.count() > 0:
                            parent_sibling = parent.locator("xpath=./following-sibling::div[1]").first
                            if parent_sibling.count() > 0:
                                containers_to_try.append(parent_sibling)
                    except Exception:
                        pass
                    
                    # Probar cada contenedor hasta encontrar uno con el número correcto de partidos
                    for container in containers_to_try:
                        try:
                            if container.count() == 0:
                                continue
                            
                            # Buscar partidos SOLO en este contenedor
                            container_matches = container.locator("xpath=.//a[contains(@href, '/football/match/')]")
                            match_count = container_matches.count()
                            
                            if match_count > 0:
                                if verbose:
                                    print(f"[player-minutes] Encontrados {match_count} partidos en contenedor del dropdown", flush=True)
                                
                                # Si encontramos aproximadamente el número esperado, usar este contenedor
                                if abs(match_count - expected_count) <= 3 or (match_count >= expected_count - 2 and match_count <= expected_count + 10):
                                    for i in range(min(match_count, expected_count + 5)):
                                        match_link = container_matches.nth(i)
                                        try:
                                            match_href = match_link.get_attribute("href")
                                            if match_href:
                                                match_card = match_link.locator("xpath=./div").first
                                                dropdown_matches.append({
                                                    "href": match_href,
                                                    "card": match_card,
                                                    "anchor": match_link,
                                                })
                                                
                                                if len(dropdown_matches) >= expected_count:
                                                    break
                                        except Exception:
                                            continue
                                    
                                    # Si encontramos el número correcto, usar este contenedor
                                    if len(dropdown_matches) >= expected_count - 2:
                                        if verbose:
                                            print(f"[player-minutes] Extraídos {len(dropdown_matches)} partidos de este dropdown (esperados {expected_count})", flush=True)
                                        break
                        except Exception:
                            continue
                    
                    # Si no encontramos suficientes partidos, intentar búsqueda más amplia
                    if len(dropdown_matches) < expected_count - 2:
                        if verbose:
                            print(f"[player-minutes] No se encontraron suficientes partidos en contenedores específicos, intentando búsqueda amplia", flush=True)
                        
                        # Buscar todos los partidos y usar posición Y como fallback
                        matches_table = page.locator(f"xpath={matches_table_xpath}").first
                        if matches_table.count() > 0:
                            all_match_links = matches_table.locator("xpath=.//a[contains(@href, '/football/match/')]")
                            all_match_count = all_match_links.count()
                            
                            # Obtener posición Y del dropdown
                            dropdown_box = dropdown_elem.bounding_box(timeout=500)
                            if dropdown_box:
                                dropdown_end_y = dropdown_box["y"] + dropdown_box["height"]
                                
                                for i in range(min(all_match_count, 100)):
                                    match_link = all_match_links.nth(i)
                                    try:
                                        match_box = match_link.bounding_box(timeout=300)
                                        if match_box and match_box["y"] > dropdown_end_y and match_box["y"] < dropdown_end_y + 800:
                                            match_href = match_link.get_attribute("href")
                                            if match_href and match_href not in [m.get("href") for m in dropdown_matches]:
                                                match_card = match_link.locator("xpath=./div").first
                                                dropdown_matches.append({
                                                    "href": match_href,
                                                    "card": match_card,
                                                    "anchor": match_link,
                                                })
                                                
                                                if len(dropdown_matches) >= expected_count:
                                                    break
                                    except Exception:
                                        continue
                    
                    if verbose:
                        print(f"[player-minutes] Extraídos {len(dropdown_matches)} partidos de este dropdown (esperados {expected_count})", flush=True)
                    
                except Exception as e:
                    if verbose:
                        print(f"[player-minutes] Error extrayendo partidos del dropdown: {type(e).__name__}: {str(e)[:100]}", flush=True)
                
                return dropdown_matches
            
            try:
                matches_table = page.locator(f"xpath={matches_table_xpath}").first
                if matches_table.count() == 0:
                    return all_dropdown_matches
                
                # Buscar TODOS los elementos que contengan texto de dropdown
                all_dropdown_candidates = []
                for pattern in dropdown_patterns:
                    candidates = matches_table.locator(f"xpath=.//*[contains(translate(., 'ÁÉÍÓÚÑ', 'aeioun'), '{pattern}')]")
                    candidate_count = candidates.count()
                    for i in range(min(candidate_count, 50)):  # Buscar hasta 50 candidatos
                        candidate = candidates.nth(i)
                        try:
                            text = (candidate.inner_text(timeout=500) or "").strip().lower()
                            if any(p in text for p in dropdown_patterns):
                                try:
                                    candidate_box = candidate.bounding_box(timeout=500)
                                    if candidate_box:
                                        all_dropdown_candidates.append((candidate, text, candidate_box["y"]))
                                except Exception:
                                    pass
                        except Exception:
                            continue
                
                # Ordenar por posición vertical (de arriba hacia abajo)
                all_dropdown_candidates.sort(key=lambda x: x[2])
                
                if verbose:
                    print(f"[player-minutes] Encontrados {len(all_dropdown_candidates)} candidatos a dropdowns iniciales", flush=True)
                
                # Procesar cada dropdown encontrado
                # Agrupar por dropdown real (filtrar duplicados de candidatos)
                # Usar un set para evitar duplicados basados en href
                seen_hrefs = set()
                dropdown_groups = []  # Lista de (dropdown_num, matches_list)
                dropdown_num = 0
                
                for dropdown_idx, (dropdown_elem, dropdown_text, y_pos) in enumerate(all_dropdown_candidates):
                    # Extraer número de partidos del texto para identificar dropdowns únicos
                    expected_count = None
                    try:
                        match_count_text = re.search(r'(\d+)', dropdown_text)
                        if match_count_text:
                            expected_count = int(match_count_text.group(1))
                    except Exception:
                        pass
                    
                    # Solo procesar si tiene un número de partidos válido
                    if not expected_count:
                        continue
                    
                    if verbose:
                        print(f"[player-minutes] Procesando dropdown inicial {dropdown_idx + 1}/{len(all_dropdown_candidates)}: '{dropdown_text[:60]}' (y={y_pos:.0f})", flush=True)
                    
                    # Intentar abrir el dropdown
                    if _try_open_dropdown_initial(dropdown_elem):
                        page.wait_for_timeout(800 if ui else 500)
                        
                        # Extraer partidos de este dropdown usando la posición Y
                        matches_from_this_dropdown = _extract_matches_from_dropdown(dropdown_elem, dropdown_text, y_pos)
                        
                        # Filtrar duplicados basados en href y verificar que tenga el número correcto
                        unique_matches = []
                        for match in matches_from_this_dropdown:
                            href = match.get("href")
                            if href and href not in seen_hrefs:
                                seen_hrefs.add(href)
                                unique_matches.append(match)
                        
                        # Solo agregar si tiene aproximadamente el número esperado de partidos
                        if len(unique_matches) >= expected_count - 2 and len(unique_matches) <= expected_count + 2:
                            dropdown_num += 1
                            dropdown_groups.append((dropdown_num, unique_matches))
                            if verbose:
                                print(f"[player-minutes] Dropdown {dropdown_num} procesado: {len(unique_matches)} partidos (esperados ~{expected_count})", flush=True)
                        else:
                            if verbose:
                                print(f"[player-minutes] Dropdown descartado: {len(unique_matches)} partidos encontrados pero esperados ~{expected_count}", flush=True)
                    else:
                        if verbose:
                            print(f"[player-minutes] No se pudo abrir el dropdown {dropdown_idx + 1}", flush=True)
                
                if verbose:
                    total_matches = sum(len(matches) for _, matches in dropdown_groups)
                    print(f"[player-minutes] Total de {len(dropdown_groups)} dropdowns con {total_matches} partidos únicos", flush=True)
                
                # Retornar lista de tuplas (dropdown_num, matches_list)
                return dropdown_groups
                    
            except Exception as e:
                if verbose:
                    print(f"[player-minutes] Error buscando dropdowns iniciales: {type(e).__name__}: {str(e)[:100]}", flush=True)
            
            return all_dropdown_matches
        
        # Funciones auxiliares para procesamiento de partidos (necesarias para dropdown inicial)
        def _block_match_navigation_aux(href_to_block: str | None) -> None:
            try:
                page.evaluate(
                    """
(href) => {
  const shouldBlock = (u) => typeof u === 'string' && u.includes('/football/match/');
  window.__cfNavBk = window.__cfNavBk || {
    pushState: history.pushState,
    replaceState: history.replaceState,
  };
  history.pushState = function(state, title, url) {
    if (shouldBlock(url)) return;
    return window.__cfNavBk.pushState.apply(this, arguments);
  };
  history.replaceState = function(state, title, url) {
    if (shouldBlock(url)) return;
    return window.__cfNavBk.replaceState.apply(this, arguments);
  };
  window.__cfPreventClick = (e) => {
    const a = e.target && e.target.closest ? e.target.closest('a') : null;
    if (!a) return;
    const h = a.getAttribute('href');
    if ((href && h === href) || (!href && shouldBlock(h))) {
      e.preventDefault();
    }
  };
  document.addEventListener('click', window.__cfPreventClick, true);
}
""",
                    href_to_block,
                )
            except Exception:
                pass

        def _unblock_match_navigation_aux() -> None:
            try:
                page.evaluate(
                    """
() => {
  if (window.__cfNavBk) {
    history.pushState = window.__cfNavBk.pushState;
    history.replaceState = window.__cfNavBk.replaceState;
  }
  if (window.__cfPreventClick) {
    document.removeEventListener('click', window.__cfPreventClick, true);
  }
  delete window.__cfPreventClick;
}
"""
                )
            except Exception:
                pass

        def _modal_open_quick_aux(timeout_ms: int) -> bool:
            try:
                page.wait_for_function("() => window.__cfModalSeen === true", timeout=timeout_ms)
                return True
            except Exception:
                return False

        # NO procesar dropdowns iniciales aquí - se procesarán secuencialmente en el loop principal
        # Esto permite procesar en el orden correcto: dropdown 1, partido normal, dropdown 2, etc.
        initial_dropdown_matches = []
        
        # Contador global de partidos procesados (incluye dropdowns + normales)
        # Se incrementa después de procesar cada partido (dropdown o normal)
        global_match_counter = 0
        
        # Rastrear qué dropdowns ya fueron procesados (por posición Y para evitar duplicados)
        processed_dropdowns = set()
        
        # Rastrear hrefs de partidos ya procesados para evitar duplicados
        processed_match_hrefs = set()
        
        # Función auxiliar para procesar un partido del dropdown (reutilizable)
        def _process_dropdown_match(dropdown_match, dropdown_num, match_num):
            """Procesa un partido individual de un dropdown."""
            nonlocal global_match_counter, processed_match_hrefs
            if len(minutes) >= limit:
                return
                
            dropdown_href = dropdown_match.get("href")
            dropdown_card = dropdown_match.get("card")
            dropdown_anchor = dropdown_match.get("anchor")
            if not dropdown_href or not dropdown_card or not dropdown_anchor:
                return
            
            # Verificar si este partido ya fue procesado
            if dropdown_href in processed_match_hrefs:
                if verbose:
                    print(f"[player-minutes] Partido ya procesado (href duplicado), saltando: {dropdown_href[:80]}", flush=True)
                return
            
            # Marcar como procesado
            processed_match_hrefs.add(dropdown_href)
            
            try:
                # Leer label del card
                try:
                    label = (dropdown_card.inner_text(timeout=500) or "").strip()
                except Exception:
                    label = ""
                
                # Extraer tarjetas
                yellow_cards, red_cards = (0, 0)
                try:
                    yellow_cards, red_cards = _extract_cards_from_card(dropdown_card)
                except Exception:
                    yellow_cards, red_cards = (0, 0)
                suspended = _norm(label).find("suspendido") >= 0
                
                # Si está suspendido, 0 minutos
                if suspended:
                    minutes.append(0)
                    if return_details:
                        details.append({
                            "minutes": 0,
                            "goals": 0,
                            "assists": 0,
                            "key_passes": 0,
                            "missed_penalties": 0,
                            "saves": 0,
                            "penalties_saved": 0,
                            "possession_recoveries": 0,
                            "yellow_cards": yellow_cards,
                            "red_cards": red_cards,
                            "suspended": True,
                            "match_href": dropdown_href,
                            "match_href_modal": None,
                            "reason": "suspended",
                        })
                    global_match_counter += 1
                    if verbose:
                        print(f"Partido (dropdown {dropdown_num}. {match_num}): OK minutos=0 (Suspendido) - Partido global: {global_match_counter}", flush=True)
                    return
                
                # Si dice que no jugó (lesionado/suplente), 0 minutos — en dropdown siempre es "no convocado"
                if _DNP_HINT_RE.search(label or ""):
                    minutes.append(0)
                    if return_details:
                        details.append({
                            "minutes": 0,
                            "goals": 0,
                            "assists": 0,
                            "key_passes": 0,
                            "missed_penalties": 0,
                            "saves": 0,
                            "penalties_saved": 0,
                            "possession_recoveries": 0,
                            "yellow_cards": yellow_cards,
                            "red_cards": red_cards,
                            "suspended": False,
                            "match_href": dropdown_href,
                            "match_href_modal": None,
                            "reason": "dropdown_inicial",
                        })
                    global_match_counter += 1
                    if verbose:
                        print(f"Partido (dropdown {dropdown_num}. {match_num}): OK minutos=0 (no convocado) - Partido global: {global_match_counter}", flush=True)
                    return
                
                # Intentar abrir modal y extraer datos (igual que partidos normales)
                try:
                    dropdown_anchor.scroll_into_view_if_needed(timeout=800)
                except Exception:
                    pass
                
                before_url = page.url
                
                # Bloquear navegación y hacer click
                _block_match_navigation_aux(dropdown_href)
                popup = None
                try:
                    page.evaluate("() => { window.__cfModalSeen = false; window.__cfModalLastText = ''; window.__cfModalLastHTML = ''; }")
                except Exception:
                    pass
                try:
                    with page.expect_popup(timeout=180) as pop:
                        dropdown_card.click(timeout=1400, no_wait_after=True)
                    popup = pop.value
                except PlaywrightTimeoutError:
                    popup = None
                    try:
                        dropdown_card.click(timeout=1400, no_wait_after=True)
                    except Exception:
                        pass
                _unblock_match_navigation_aux()
                
                if popup is not None:
                    try:
                        popup.close()
                    except Exception:
                        pass
                    minutes.append(0)
                    if return_details:
                        details.append({
                            "minutes": 0,
                            "goals": 0,
                            "assists": 0,
                            "key_passes": 0,
                            "missed_penalties": 0,
                            "saves": 0,
                            "penalties_saved": 0,
                            "possession_recoveries": 0,
                            "yellow_cards": yellow_cards,
                            "red_cards": red_cards,
                            "suspended": False,
                            "match_href": dropdown_href,
                            "match_href_modal": None,
                            "reason": "popup",
                        })
                    global_match_counter += 1
                    if verbose:
                        print(f"Partido (dropdown {dropdown_num}. {match_num}): OK minutos=0 (popup) - Partido global: {global_match_counter}", flush=True)
                    return
                
                # Esperar modal
                likely_has_modal = bool(_RATING_HINT_RE.search(label or ""))
                modal_open = _modal_open_quick_aux(modal_quick_wait_slow_ms if likely_has_modal else modal_quick_wait_fast_ms)
                
                modal_root_aux = page.locator(modal_root_css).first
                if not modal_open:
                    try:
                        if modal_root_aux.is_visible(timeout=350):
                            modal_open = True
                    except Exception:
                        pass
                
                if not modal_open:
                    minutes.append(0)
                    if return_details:
                        details.append({
                            "minutes": 0,
                            "goals": 0,
                            "assists": 0,
                            "key_passes": 0,
                            "missed_penalties": 0,
                            "saves": 0,
                            "penalties_saved": 0,
                            "possession_recoveries": 0,
                            "yellow_cards": yellow_cards,
                            "red_cards": red_cards,
                            "suspended": False,
                            "match_href": dropdown_href,
                            "match_href_modal": None,
                            "reason": "no_modal",
                        })
                    global_match_counter += 1
                    if verbose:
                        print(f"Partido (dropdown {dropdown_num}. {match_num}): OK minutos=0 (no abrió modal) - Partido global: {global_match_counter}", flush=True)
                    return
                
                # Extraer datos del modal
                modal_text = ""
                try:
                    modal_text = str(page.evaluate("() => window.__cfModalLastText || ''")).strip()
                except Exception:
                    pass
                if not modal_text:
                    try:
                        modal_text = (modal_root_aux.inner_text(timeout=800) or "").strip()
                    except Exception:
                        pass
                
                minutes_val = _parse_minutes_from_modal_text(modal_text)
                if minutes_val is None:
                    minutes_val = _parse_minutes_from_modal_label(modal_text)
                
                # Si no encontramos minutos, asumir 0 (pero al menos intentamos)
                if minutes_val is None:
                    minutes_val = 0
                
                minutes.append(minutes_val)
                if return_details:
                    details.append({
                        "minutes": int(minutes_val),
                        "goals": 0,  # Simplificado - en producción extraer igual que partidos normales
                        "assists": 0,
                        "key_passes": 0,
                        "missed_penalties": 0,
                        "saves": 0,
                        "penalties_saved": 0,
                        "possession_recoveries": 0,
                        "yellow_cards": yellow_cards,
                        "red_cards": red_cards,
                        "suspended": False,
                        "match_href": dropdown_href,
                        "match_href_modal": None,
                        "reason": "dropdown_inicial",
                    })
                global_match_counter += 1
                if verbose:
                    print(f"Partido (dropdown {dropdown_num}. {match_num}): OK minutos={minutes_val} - Partido global: {global_match_counter}", flush=True)
                
                # Cerrar modal
                try:
                    btn = page.locator(f"xpath={close_modal_xpath}").first
                    if btn.count() > 0:
                        btn.click(timeout=1200)
                except Exception:
                    try:
                        page.keyboard.press("Escape")
                    except Exception:
                        pass
                try:
                    page.locator(modal_root_css).wait_for(state="hidden", timeout=2000)
                except Exception:
                    pass
                    
            except Exception as e:
                if verbose:
                    print(f"[player-minutes] Error procesando partido dropdown {dropdown_num}. {match_num}: {type(e).__name__}", flush=True)
                # En caso de error, contar como 0 para no perder el partido
                minutes.append(0)
                if return_details:
                    details.append({
                        "minutes": 0,
                        "goals": 0,
                        "assists": 0,
                        "key_passes": 0,
                        "missed_penalties": 0,
                        "saves": 0,
                        "penalties_saved": 0,
                        "possession_recoveries": 0,
                        "yellow_cards": 0,
                        "red_cards": 0,
                        "suspended": False,
                        "match_href": dropdown_href,
                        "match_href_modal": None,
                        "reason": "error",
                    })
        
        # Procesar todos los partidos de los dropdowns (esto ya no se ejecuta, pero lo dejamos por compatibilidad)
        for dropdown_match in initial_dropdown_matches:
                    if len(minutes) >= limit:
                        break
                    dropdown_href = dropdown_match.get("href")
                    dropdown_card = dropdown_match.get("card")
                    dropdown_anchor = dropdown_match.get("anchor")
                    dropdown_num = dropdown_match.get("_dropdown_num", 0)
                    match_num = dropdown_match.get("_match_num", 0)
                    if not dropdown_href or not dropdown_card or not dropdown_anchor:
                        continue
                    
                    # Procesar este partido del dropdown igual que un partido normal
                    try:
                        # Leer label del card
                        try:
                            label = (dropdown_card.inner_text(timeout=500) or "").strip()
                        except Exception:
                            label = ""
                        
                        # Extraer tarjetas
                        yellow_cards, red_cards = (0, 0)
                        try:
                            yellow_cards, red_cards = _extract_cards_from_card(dropdown_card)
                        except Exception:
                            yellow_cards, red_cards = (0, 0)
                        suspended = _norm(label).find("suspendido") >= 0
                        
                        # Si está suspendido, 0 minutos
                        if suspended:
                            minutes.append(0)
                            if return_details:
                                details.append({
                                    "minutes": 0,
                                    "goals": 0,
                                    "assists": 0,
                                    "key_passes": 0,
                                    "missed_penalties": 0,
                                    "saves": 0,
                                    "penalties_saved": 0,
                                    "possession_recoveries": 0,
                                    "yellow_cards": yellow_cards,
                                    "red_cards": red_cards,
                                    "suspended": True,
                                    "match_href": dropdown_href,
                                    "match_href_modal": None,
                                    "reason": "suspended",
                                })
                            if verbose:
                                print(f"Partido (dropdown {dropdown_num}. {match_num}): OK minutos=0 (Suspendido)", flush=True)
                            continue
                        
                        # Si dice que no jugó (lesionado/suplente), 0 minutos
                        if _DNP_HINT_RE.search(label or ""):
                            minutes.append(0)
                            if return_details:
                                details.append({
                                    "minutes": 0,
                                    "goals": 0,
                                    "assists": 0,
                                    "key_passes": 0,
                                    "missed_penalties": 0,
                                    "saves": 0,
                                    "penalties_saved": 0,
                                    "possession_recoveries": 0,
                                    "yellow_cards": yellow_cards,
                                    "red_cards": red_cards,
                                    "suspended": False,
                                    "match_href": dropdown_href,
                                    "match_href_modal": None,
                                    "reason": "dnp",
                                })
                            if verbose:
                                print(f"Partido (dropdown {dropdown_num}. {match_num}): OK minutos=0 (no jugó)", flush=True)
                            continue
                        
                        # Intentar abrir modal y extraer datos (igual que partidos normales)
                        try:
                            dropdown_anchor.scroll_into_view_if_needed(timeout=800)
                        except Exception:
                            pass
                        
                        before_url = page.url
                        
                        # Bloquear navegación y hacer click
                        _block_match_navigation_aux(dropdown_href)
                        popup = None
                        try:
                            page.evaluate("() => { window.__cfModalSeen = false; window.__cfModalLastText = ''; window.__cfModalLastHTML = ''; }")
                        except Exception:
                            pass
                        try:
                            with page.expect_popup(timeout=180) as pop:
                                dropdown_card.click(timeout=1400, no_wait_after=True)
                            popup = pop.value
                        except PlaywrightTimeoutError:
                            popup = None
                            try:
                                dropdown_card.click(timeout=1400, no_wait_after=True)
                            except Exception:
                                pass
                        _unblock_match_navigation_aux()
                        
                        if popup is not None:
                            try:
                                popup.close()
                            except Exception:
                                pass
                            minutes.append(0)
                            if return_details:
                                details.append({
                                    "minutes": 0,
                                    "goals": 0,
                                    "assists": 0,
                                    "key_passes": 0,
                                    "missed_penalties": 0,
                                    "saves": 0,
                                    "penalties_saved": 0,
                                    "possession_recoveries": 0,
                                    "yellow_cards": yellow_cards,
                                    "red_cards": red_cards,
                                    "suspended": False,
                                    "match_href": dropdown_href,
                                    "match_href_modal": None,
                                    "reason": "popup",
                                })
                            if verbose:
                                print(f"Partido (dropdown {dropdown_num}. {match_num}): OK minutos=0 (popup)", flush=True)
                            continue
                        
                        # Esperar modal
                        likely_has_modal = bool(_RATING_HINT_RE.search(label or ""))
                        modal_open = _modal_open_quick_aux(modal_quick_wait_slow_ms if likely_has_modal else modal_quick_wait_fast_ms)
                        
                        modal_root_aux = page.locator(modal_root_css).first
                        if not modal_open:
                            try:
                                if modal_root_aux.is_visible(timeout=350):
                                    modal_open = True
                            except Exception:
                                pass
                        
                        if not modal_open:
                            minutes.append(0)
                            if return_details:
                                details.append({
                                    "minutes": 0,
                                    "goals": 0,
                                    "assists": 0,
                                    "key_passes": 0,
                                    "missed_penalties": 0,
                                    "saves": 0,
                                    "penalties_saved": 0,
                                    "possession_recoveries": 0,
                                    "yellow_cards": yellow_cards,
                                    "red_cards": red_cards,
                                    "suspended": False,
                                    "match_href": dropdown_href,
                                    "match_href_modal": None,
                                    "reason": "no_modal",
                                })
                            if verbose:
                                print(f"Partido (dropdown {dropdown_num}. {match_num}): OK minutos=0 (no abrió modal)", flush=True)
                            continue
                        
                        # Extraer datos del modal
                        modal_text = ""
                        try:
                            modal_text = str(page.evaluate("() => window.__cfModalLastText || ''")).strip()
                        except Exception:
                            pass
                        if not modal_text:
                            try:
                                modal_text = (modal_root_aux.inner_text(timeout=800) or "").strip()
                            except Exception:
                                pass
                        
                        minutes_val = _parse_minutes_from_modal_text(modal_text)
                        if minutes_val is None:
                            minutes_val = _parse_minutes_from_modal_label(modal_text)
                        
                        # Si no encontramos minutos, asumir 0 (pero al menos intentamos)
                        if minutes_val is None:
                            minutes_val = 0
                        
                        minutes.append(minutes_val)
                        if return_details:
                            details.append({
                                "minutes": int(minutes_val),
                                "goals": 0,  # Simplificado - en producción extraer igual que partidos normales
                                "assists": 0,
                                "key_passes": 0,
                                "missed_penalties": 0,
                                "saves": 0,
                                "penalties_saved": 0,
                                "possession_recoveries": 0,
                                "yellow_cards": yellow_cards,
                                "red_cards": red_cards,
                                "suspended": False,
                                "match_href": dropdown_href,
                                "match_href_modal": None,
                                "reason": "dropdown_inicial",
                            })
                        if verbose:
                            print(f"Partido (dropdown {dropdown_num}. {match_num}): OK minutos={minutes_val}", flush=True)
                        
                        # Cerrar modal
                        try:
                            btn = page.locator(f"xpath={close_modal_xpath}").first
                            if btn.count() > 0:
                                btn.click(timeout=1200)
                        except Exception:
                            try:
                                page.keyboard.press("Escape")
                            except Exception:
                                pass
                        try:
                            page.locator(modal_root_css).wait_for(state="hidden", timeout=2000)
                        except Exception:
                            pass
                            
                    except Exception as e:
                        if verbose:
                            print(f"[player-minutes] Error procesando partido dropdown {dropdown_num}. {match_num}: {type(e).__name__}", flush=True)
                        # En caso de error, contar como 0 para no perder el partido
                        minutes.append(0)
                        if return_details:
                            details.append({
                                "minutes": 0,
                                "goals": 0,
                                "assists": 0,
                                "key_passes": 0,
                                "missed_penalties": 0,
                                "saves": 0,
                                "penalties_saved": 0,
                                "possession_recoveries": 0,
                                "yellow_cards": 0,
                                "red_cards": 0,
                                "suspended": False,
                                "match_href": dropdown_href,
                                "match_href_modal": None,
                                "reason": "error",
                            })

        # ANTES de empezar el loop principal, analizar la estructura completa de la tabla (si idx == 0)
        # Esto mapea qué elementos son dropdowns y cuáles son partidos, procesándolos en orden
        if idx == 0:
            if verbose:
                print(f"Analizando estructura de la tabla...", flush=True)
            try:
                # Base XPath para los elementos de la tabla
                base_xpath = "/html/body/div[2]/div/div/main/div[3]/div[2]/div[1]/div[3]/div[2]/div"
                base_container = page.locator(f"xpath={base_xpath}").first
                
                if base_container.count() > 0:
                    if verbose:
                        print(f"[player-minutes] Contenedor de tabla encontrado, analizando estructura...", flush=True)
                    
                    # Mapear la estructura iterando TODOS los hijos directos del contenedor en orden de documento.
                    # Esto detecta tanto divs (dropdowns y sus paneles) como links 'a' directos (partidos individuales).
                    table_structure = []
                    skip_indices = set()  # índices 0-based de paneles de dropdown (a saltarse)

                    all_children_locator = page.locator(f"xpath={base_xpath}/*")
                    total_children = all_children_locator.count()
                    if verbose:
                        print(f"[player-minutes] Total hijos directos del contenedor: {total_children}", flush=True)

                    for i in range(total_children):
                        if i in skip_indices:
                            if verbose:
                                print(f"[player-minutes] Saltando posición {i} (panel de dropdown)", flush=True)
                            continue
                        try:
                            child = all_children_locator.nth(i)

                            # ¿Es un link directo? (partido individual hijo directo del contenedor)
                            try:
                                href_attr = child.get_attribute("href", timeout=200)
                                if href_attr and "/football/match/" in href_attr:
                                    table_structure.append(("partido_direct", i, child, None, None))
                                    if verbose:
                                        print(f"Partido detectado (link directo)", flush=True)
                                    continue
                            except Exception:
                                pass

                            # ¿Es un header de dropdown? (tiene texto "No jugó en X partidos" en ./div/div[2])
                            dropdown_text_elem = child.locator("xpath=./div/div[2]").first
                            if dropdown_text_elem.count() > 0:
                                try:
                                    text = (dropdown_text_elem.inner_text(timeout=300) or "").strip().lower()
                                    match_count_text = re.search(r'no\s+jug[oó]\s+en\s+(\d+)\s+partidos?', text, re.IGNORECASE)
                                    if match_count_text:
                                        expected_count = int(match_count_text.group(1))
                                        table_structure.append(("dropdown", i, child, expected_count, dropdown_text_elem))
                                        skip_indices.add(i + 1)  # el panel siempre es el hermano siguiente
                                        if verbose:
                                            print(f"Dropdown detectado desde texto completo: {expected_count} partidos", flush=True)
                                        continue
                                except Exception:
                                    pass

                            # ¿Tiene links de partidos anidados? (div contenedor de partido)
                            match_link_inner = child.locator("xpath=.//a[contains(@href, '/football/match/')]").first
                            if match_link_inner.count() > 0:
                                table_structure.append(("partido", i, child, None, None))
                                if verbose:
                                    print(f"Partido detectado", flush=True)

                        except Exception as e:
                            if verbose:
                                print(f"[player-minutes] Error analizando posición {i}: {type(e).__name__}", flush=True)
                    
                    if verbose:
                        print(f"[player-minutes] Estructura mapeada: {len(table_structure)} elementos encontrados", flush=True)
                    
                    # Procesar TODA la estructura en orden secuencial: dropdowns y partidos individuales
                    if verbose:
                        print(f"[player-minutes] Procesando estructura completa de la tabla en orden...", flush=True)
                    
                    dropdown_counter = 0
                    for item_type, table_position, element, expected_count, dropdown_text_elem in table_structure:
                        if len(minutes) >= limit:
                            break
                        
                        if item_type == "dropdown":
                            dropdown_counter += 1
                            try:
                                # Scroll al header para asegurarse de que React lo haya montado antes de leer bounding_box
                                try:
                                    element.scroll_into_view_if_needed(timeout=1000)
                                    page.wait_for_timeout(300)
                                except Exception:
                                    pass
                                candidate_box = dropdown_text_elem.bounding_box(timeout=800)
                                if candidate_box:
                                    dropdown_id = f"{int(candidate_box['y'])}"
                                    if dropdown_id not in processed_dropdowns:
                                        processed_dropdowns.add(dropdown_id)
                                        text = (dropdown_text_elem.inner_text(timeout=300) or "").strip().lower()
                                        
                                        if verbose:
                                            print(f"Abriendo dropdown {dropdown_counter} ({expected_count} partidos)", flush=True)
                                        
                                        dropdown_num = dropdown_counter
                                        dropdown_matches = []
                                        dropdown_start_y = candidate_box["y"]
                                        dropdown_end_y = candidate_box["y"] + candidate_box["height"]
                                        
                                        if verbose:
                                            print(f"[player-minutes] Dropdown {dropdown_num}: posición Y [{dropdown_start_y:.0f}, {dropdown_end_y:.0f}], altura: {candidate_box['height']:.0f}", flush=True)
                                        
                                        # Obtener el panel como hermano siguiente del header (más robusto que por posición absoluta).
                                        try:
                                            panel_elem = element.locator("xpath=./following-sibling::*[1]")
                                            # Fallback a posición absoluta si el following-sibling no funciona
                                            if panel_elem.count() == 0:
                                                panel_elem = all_children_locator.nth(table_position + 1)
                                            panel_accessible = panel_elem.count() > 0

                                            # Intentar leer el primer link del panel para ver si ya está expandido
                                            panel_already_open = False
                                            if panel_accessible:
                                                try:
                                                    first_link = panel_elem.locator("xpath=./a[1]").first
                                                    panel_already_open = first_link.count() > 0
                                                except Exception:
                                                    panel_already_open = False

                                            if not panel_already_open:
                                                # Abrir dropdown via JS (más robusto que locator stale)
                                                opened_successfully = False
                                                try:
                                                    js_clicked = page.evaluate(f"""
() => {{
    const base = document.evaluate(
        '{base_xpath}', document, null,
        XPathResult.FIRST_ORDERED_NODE_TYPE, null
    ).singleNodeValue;
    if (!base) return false;
    const el = base.children[{table_position}];
    if (!el) return false;
    const td = el.querySelector('div > div:nth-child(2)');
    if (td) {{ td.scrollIntoView({{block:'center'}}); td.click(); return true; }}
    el.click(); return true;
}}
""")
                                                    opened_successfully = bool(js_clicked)
                                                except Exception:
                                                    pass
                                                if verbose:
                                                    print(f"[player-minutes] Dropdown {dropdown_num}: click para abrir ({'exitoso' if opened_successfully else 'fallido'})", flush=True)
                                                if opened_successfully:
                                                    wait_ms = max(2500 if ui else 2000, expected_count * 50) if expected_count > 20 else max(1500 if ui else 1200, expected_count * 30)
                                                    page.wait_for_timeout(wait_ms)
                                                    # Polling via JS (evita stale locators): esperar hasta que el panel tenga hijos
                                                    for _poll in range(20):
                                                        try:
                                                            _panel_count = page.evaluate(f"""
() => {{
    const base = document.evaluate(
        '{base_xpath}', document, null,
        XPathResult.FIRST_ORDERED_NODE_TYPE, null
    ).singleNodeValue;
    if (!base) return 0;
    const panel = base.children[{table_position + 1}];
    return panel ? panel.querySelectorAll('a[href]').length : 0;
}}
""")
                                                            if _panel_count > 0:
                                                                break
                                                        except Exception:
                                                            pass
                                                        page.wait_for_timeout(200)
                                                    if expected_count > 20:
                                                        try:
                                                            page.keyboard.press("PageDown")
                                                            page.wait_for_timeout(500)
                                                        except Exception:
                                                            pass

                                            # Extraer hrefs del panel via JS (evita stale locators)
                                            seen_hrefs = set()
                                            if panel_accessible:
                                                if verbose:
                                                    print(f"[player-minutes] Dropdown {dropdown_num}: leyendo partidos del panel (posición {table_position + 1})", flush=True)
                                                try:
                                                    js_hrefs = page.evaluate(f"""
() => {{
    const base = document.evaluate(
        '{base_xpath}', document, null,
        XPathResult.FIRST_ORDERED_NODE_TYPE, null
    ).singleNodeValue;
    if (!base) return [];
    const panel = base.children[{table_position + 1}];
    if (!panel) return [];
    return Array.from(panel.querySelectorAll('a[href*="/football/match/"]'))
        .map(a => a.getAttribute('href'));
}}
""")
                                                except Exception:
                                                    js_hrefs = []

                                                found_count = 0
                                                for match_href in (js_hrefs or []):
                                                    if not match_href or match_href in seen_hrefs:
                                                        continue
                                                    seen_hrefs.add(match_href)
                                                    match_link = page.locator(f'a[href="{match_href}"]').first
                                                    match_card = match_link.locator("xpath=./div").first
                                                    dropdown_matches.append({"href": match_href, "card": match_card, "anchor": match_link})
                                                    found_count += 1

                                                if found_count == 0 and panel_accessible:
                                                    # Fallback: usar locator XPath si JS no encontró nada
                                                    max_attempts = max(expected_count + 30 if expected_count > 0 else 100, 100)
                                                    found_count = 0
                                                    for j in range(1, max_attempts + 1):
                                                        try:
                                                            match_link = panel_elem.locator(f"xpath=./a[{j}]").first
                                                            if match_link.count() == 0:
                                                                if j > found_count + 5:
                                                                    break
                                                                continue
                                                            match_href = match_link.get_attribute("href")
                                                            if not match_href or match_href in seen_hrefs:
                                                                continue
                                                            seen_hrefs.add(match_href)
                                                            match_card = match_link.locator("xpath=./div").first
                                                            dropdown_matches.append({"href": match_href, "card": match_card, "anchor": match_link})
                                                            found_count += 1
                                                            if expected_count > 0 and found_count >= expected_count:
                                                                break
                                                        except Exception:
                                                            continue

                                                if verbose:
                                                    print(f"[player-minutes] Dropdown {dropdown_num}: encontrados {found_count} partidos (esperados {expected_count})", flush=True)
                                                if verbose:
                                                    print(f"[player-minutes] Dropdown {dropdown_num}: extraídos {len(dropdown_matches)} partidos del panel", flush=True)
                                            else:
                                                if verbose:
                                                    print(f"[player-minutes] Dropdown {dropdown_num}: panel no encontrado en posición {table_position + 1}", flush=True)

                                        except Exception as e:
                                            if verbose:
                                                print(f"[player-minutes] Error extrayendo partidos del dropdown {dropdown_num}: {type(e).__name__}: {str(e)[:100]}", flush=True)

                                        # Procesar cada partido del dropdown (ya sea expandido o abierto)
                                        if len(dropdown_matches) > 0:
                                            if verbose:
                                                print(f"[player-minutes] Dropdown {dropdown_num}: procesando {len(dropdown_matches)} partidos...", flush=True)
                                            for match_num, dropdown_match in enumerate(dropdown_matches, 1):
                                                if len(minutes) >= limit:
                                                    if verbose:
                                                        print(f"[player-minutes] Dropdown {dropdown_num}: límite alcanzado ({len(minutes)} >= {limit}), deteniendo procesamiento", flush=True)
                                                    break
                                                if verbose:
                                                    print(f"Analizando partido {len(minutes) + 1} (dropdown {dropdown_num})", flush=True)
                                                dropdown_match["_processed"] = True
                                                _process_dropdown_match(dropdown_match, dropdown_num, match_num)
                                                initial_dropdown_matches.append(dropdown_match)
                                            if verbose:
                                                print(f"[player-minutes] Dropdown {dropdown_num}: procesados {len(dropdown_matches)} partidos", flush=True)
                                        else:
                                            if verbose:
                                                print(f"[player-minutes] Dropdown {dropdown_num}: NO hay partidos para procesar (dropdown_matches vacío)", flush=True)
                            except Exception as e:
                                if verbose:
                                    print(f"[player-minutes] Error procesando dropdown {dropdown_counter}: {type(e).__name__}", flush=True)
                        
                        elif item_type in ("partido", "partido_direct"):
                            # Procesar partido individual inmediatamente para mantener el orden correcto
                            try:
                                # partido_direct: element IS the <a> tag (direct child of base container)
                                # partido: element is a wrapper div containing the <a>
                                if item_type == "partido_direct":
                                    match_link = element
                                else:
                                    match_link = element.locator("xpath=.//a[contains(@href, '/football/match/')]").first
                                if match_link.count() > 0:
                                    href = match_link.get_attribute("href")
                                    
                                    # Verificar si ya fue procesado
                                    if href and href in processed_match_hrefs:
                                        if verbose:
                                            print(f"Partido individual: ya procesado (href duplicado), saltando: {href[:80]}", flush=True)
                                        continue
                                    
                                    # Marcar como procesado
                                    if href:
                                        processed_match_hrefs.add(href)
                                    
                                    if verbose:
                                        print(f"Analizando partido individual {len(minutes) + 1}", flush=True)
                                    
                                    # Procesar el partido usando la misma lógica del loop principal
                                    # Obtener el card
                                    card = match_link.locator("xpath=./div").first
                                    
                                    if card.count() > 0:
                                        # El contenido del card es lazy-loaded: scroll + espera para que se renderice
                                        try:
                                            match_link.scroll_into_view_if_needed(timeout=1000)
                                            page.wait_for_timeout(1000)
                                        except Exception:
                                            pass
                                        try:
                                            label = (card.inner_text(timeout=700) or "").strip()
                                        except Exception:
                                            label = ""
                                        
                                        officialish = _is_officialish_href(href)
                                        
                                        if not officialish:
                                            if verbose:
                                                print(f"Partido individual: IGNORADO (href no liga): {href[:80]}", flush=True)
                                            continue
                                        
                                        yellow_cards, red_cards = (0, 0)
                                        try:
                                            yellow_cards, red_cards = _extract_cards_from_card(card)
                                        except Exception:
                                            yellow_cards, red_cards = (0, 0)
                                        
                                        suspended = _norm(label).find("suspendido") >= 0
                                        
                                        if suspended:
                                            minutes.append(0)
                                            if return_details:
                                                details.append({
                                                    "minutes": 0,
                                                    "goals": 0,
                                                    "assists": 0,
                                                    "key_passes": 0,
                                                    "missed_penalties": 0,
                                                    "possession_recoveries": 0,
                                                    "yellow_cards": yellow_cards,
                                                    "red_cards": red_cards,
                                                    "suspended": True,
                                                    "match_href": href,
                                                    "match_href_modal": None,
                                                    "reason": "suspended",
                                                })
                                            if verbose:
                                                global_match_counter += 1
                                                print(f"Partido (partido {global_match_counter}): OK minutos=0 (Suspendido)", flush=True)
                                            continue
                                        
                                        # Verificar si no jugó
                                        try:
                                            if _DNP_HINT_RE.search(label or ""):
                                                minutes.append(0)
                                                if return_details:
                                                    details.append({
                                                        "minutes": 0,
                                                        "goals": 0,
                                                        "assists": 0,
                                                        "key_passes": 0,
                                                        "missed_penalties": 0,
                                                        "yellow_cards": yellow_cards,
                                                        "red_cards": red_cards,
                                                        "suspended": False,
                                                        "match_href": href,
                                                        "match_href_modal": None,
                                                        "reason": "dnp",
                                                    })
                                                if verbose:
                                                    global_match_counter += 1
                                                    print(f"Partido (partido {global_match_counter}): OK minutos=0", flush=True)
                                                continue
                                        except Exception:
                                            pass
                                        
                                        # Verificar si es suplente sin entrar (clase CSS absent en el card)
                                        _href_esc2 = (href or "").replace('"', '\\"')
                                        is_bench_unused = False
                                        try:
                                            is_bench_unused = bool(page.evaluate(f"""
() => {{
    const lnk = document.querySelector('a[href="{_href_esc2}"]');
    if (!lnk) return false;
    const c = lnk.querySelector('div');
    return c ? (c.className || '').includes('absent') : false;
}}
"""))
                                        except Exception:
                                            pass
                                        if is_bench_unused:
                                            minutes.append(0)
                                            if return_details:
                                                details.append({
                                                    "minutes": 0,
                                                    "goals": 0,
                                                    "assists": 0,
                                                    "key_passes": 0,
                                                    "missed_penalties": 0,
                                                    "possession_recoveries": 0,
                                                    "yellow_cards": yellow_cards,
                                                    "red_cards": red_cards,
                                                    "suspended": False,
                                                    "match_href": href,
                                                    "match_href_modal": None,
                                                    "reason": "dnp",
                                                })
                                            if verbose:
                                                global_match_counter += 1
                                                print(f"Partido (partido {global_match_counter}): OK minutos=0 (suplente sin entrar)", flush=True)
                                            continue

                                        # Extraer minutos del card
                                        card_minutes = None
                                        try:
                                            minutes_locator = match_link.locator("xpath=./div/div[6]/div")
                                            if minutes_locator.count() > 0:
                                                minutes_text = minutes_locator.inner_text(timeout=500) or ""
                                                card_minutes = _parse_minutes_from_modal_text(minutes_text)
                                                if verbose:
                                                    print(f"Partido individual: Minutos del card (XPath): {card_minutes}", flush=True)
                                        except Exception:
                                            try:
                                                card_minutes = _parse_minutes_from_modal_text(label)
                                            except Exception:
                                                pass

                                        # Si card_minutes es 0, no abrir modal
                                        if card_minutes == 0:
                                            minutes.append(0)
                                            if return_details:
                                                details.append({
                                                    "minutes": 0,
                                                    "goals": 0,
                                                    "assists": 0,
                                                    "key_passes": 0,
                                                    "missed_penalties": 0,
                                                    "yellow_cards": yellow_cards,
                                                    "red_cards": red_cards,
                                                    "suspended": False,
                                                    "match_href": href,
                                                    "match_href_modal": None,
                                                    "reason": "card_min0",
                                                })
                                            if verbose:
                                                global_match_counter += 1
                                                print(f"Partido (partido {global_match_counter}): OK minutos=0 (card muestra 0, skip modal)", flush=True)
                                            continue
                                        
                                        # Abrir modal si no se confirmó explícitamente 0 minutos desde el card.
                                        # card_minutes == None significa que el card no cargó (lazy-load); igual abrimos modal.
                                        if officialish and card_minutes != 0:
                                            if verbose:
                                                print(f"Partido individual: card_minutes={card_minutes}, abriendo modal...", flush=True)
                                            
                                            # Procesar el partido con modal (versión simplificada)
                                            try:
                                                match_link.scroll_into_view_if_needed(timeout=800)
                                                page.wait_for_timeout(300)

                                                # Click para abrir modal (con bloqueo de navegación y retry)
                                                before_url = page.url
                                                modal_open = False
                                                _href_escaped = (href or "").replace('"', '\\"')
                                                for _click_attempt in range(3):
                                                    # Bloquear navegación y usar JS click para evitar stale locators
                                                    _block_match_navigation_aux(href)
                                                    js_clicked = False
                                                    try:
                                                        js_clicked = bool(page.evaluate(f"""
() => {{
    const link = document.querySelector('a[href="{_href_escaped}"]');
    if (!link) return false;
    const cardDiv = link.querySelector('div');
    if (cardDiv) {{ cardDiv.scrollIntoView({{block:'center'}}); cardDiv.click(); return true; }}
    link.scrollIntoView({{block:'center'}}); link.click(); return true;
}}
"""))
                                                    except Exception:
                                                        pass
                                                    if not js_clicked:
                                                        try:
                                                            card.click(timeout=2500, no_wait_after=True, force=True)
                                                        except Exception:
                                                            try:
                                                                match_link.click(timeout=2500, no_wait_after=True, force=True)
                                                            except Exception:
                                                                pass

                                                    page.wait_for_timeout(200)
                                                    _unblock_match_navigation_aux()

                                                    # Si el click navegó igual (full page load), volver y reintentar
                                                    if page.url != before_url and "/football/match/" in page.url:
                                                        if verbose:
                                                            print(f"[player-minutes] partido_direct: click navegó ({page.url[:60]}), volviendo...", flush=True)
                                                        try:
                                                            page.goto(player_url, wait_until="domcontentloaded", timeout=timeout_ms)
                                                            page.wait_for_timeout(600)
                                                            _ensure_matches_list()
                                                            # Re-adquirir locators después de navegación
                                                            if href:
                                                                match_link = page.locator(f'a[href="{href}"]').first
                                                                card = match_link.locator("xpath=./div").first
                                                        except Exception:
                                                            pass
                                                        continue  # Reintentar click

                                                    # Esperar a que el modal se abra
                                                    page.wait_for_timeout(1500)

                                                    # Verificar si el modal se abrió
                                                    modal_root = page.locator(modal_root_css).first
                                                    try:
                                                        if modal_root.count() > 0 and modal_root.is_visible(timeout=800):
                                                            modal_open = True
                                                            break
                                                    except Exception:
                                                        pass

                                                    if not modal_open and _click_attempt < 2:
                                                        if verbose:
                                                            print(f"[player-minutes] partido_direct: modal no abrió (intento {_click_attempt + 1}), reintentando...", flush=True)
                                                        page.keyboard.press("Escape")
                                                        page.wait_for_timeout(400)
                                                
                                                if modal_open:
                                                    # Extraer texto del modal
                                                    modal_text = ""
                                                    try:
                                                        modal_root = page.locator(modal_root_css).first
                                                        modal_text = (modal_root.inner_text(timeout=1200) or "").strip()
                                                    except Exception:
                                                        pass

                                                    # Extraer minutos del modal
                                                    modal_minutes = _parse_minutes_from_modal_text(modal_text)
                                                    if modal_minutes is None:
                                                        modal_minutes = card_minutes  # Fallback a card_minutes
                                                    
                                                    # Extraer otros datos del modal con lógica por posición
                                                    goals, assists, key_passes, missed_penalties, saves, penalties_saved, possession_recoveries = (0, 0, 0, 0, 0, 0, 0)
                                                    _dd_pos_norm = (position or "").upper().strip()
                                                    if _dd_pos_norm == "POR":
                                                        # Portero: leer con label-based logic para no confundir "Salvadas" con "Goles"
                                                        try:
                                                            _lb1 = (page.locator(f"xpath={goals_label_xpath}").first.text_content(timeout=900) or "").strip().lower()
                                                            _vl1 = _parse_int((page.locator(f"xpath={goals_value_xpath}").first.text_content(timeout=900) or "").strip())
                                                            if _vl1 is not None:
                                                                if "salvadas" in _lb1:
                                                                    saves = max(0, int(_vl1))
                                                                elif "goles" in _lb1 and "recibidos" not in _lb1:
                                                                    goals = max(0, int(_vl1))
                                                                elif "asistencias" in _lb1:
                                                                    assists = max(0, int(_vl1))
                                                        except Exception:
                                                            pass
                                                        try:
                                                            _lb2 = (page.locator(f"xpath={assists_label_xpath}").first.text_content(timeout=900) or "").strip().lower()
                                                            _vl2 = _parse_int((page.locator(f"xpath={assists_value_xpath}").first.text_content(timeout=900) or "").strip())
                                                            if _vl2 is not None:
                                                                if "salvadas" in _lb2:
                                                                    saves = max(0, int(_vl2))
                                                                elif "goles" in _lb2 and "recibidos" not in _lb2:
                                                                    goals = max(0, int(_vl2))
                                                                elif "asistencias" in _lb2:
                                                                    assists = max(0, int(_vl2))
                                                        except Exception:
                                                            pass
                                                        # Fallback CSS card para salvadas
                                                        if saves == 0:
                                                            try:
                                                                sv = _extract_top_stat_card(modal_root, "Salvadas")
                                                                if sv is None:
                                                                    sv_t = _extract_value_after_label(modal_text, re.compile(r"^salvadas$", re.I))
                                                                    if sv_t is None:
                                                                        sv_t = _extract_value_before_label(modal_text, re.compile(r"^salvadas$", re.I))
                                                                    sv = sv_t
                                                                if sv is not None:
                                                                    saves = max(0, int(sv))
                                                            except Exception:
                                                                pass
                                                        # Fallback CSS card para penales atajados
                                                        try:
                                                            ps = _extract_top_stat_card(modal_root, "Penales atajados")
                                                            if ps is not None:
                                                                penalties_saved = max(0, int(ps))
                                                        except Exception:
                                                            pass
                                                    else:
                                                        # Jugador de campo: XPaths directos para goles/asistencias
                                                        try:
                                                            gtxt = (page.locator(f"xpath={goals_xpath_field}").first.text_content(timeout=900) or "").strip()
                                                            v = _parse_int(gtxt)
                                                            if v is not None:
                                                                goals = max(0, int(v))
                                                        except Exception:
                                                            pass
                                                        try:
                                                            atxt = (page.locator(f"xpath={assists_xpath_field}").first.text_content(timeout=900) or "").strip()
                                                            v = _parse_int(atxt)
                                                            if v is not None:
                                                                assists = max(0, int(v))
                                                        except Exception:
                                                            pass
                                                        # key_passes y missed_penalties via texto del modal
                                                        try:
                                                            kp_t = _extract_value_after_label(modal_text, re.compile(r"^pases\s+claves$", re.I))
                                                            if kp_t is not None:
                                                                key_passes = max(0, int(kp_t))
                                                        except Exception:
                                                            pass
                                                        try:
                                                            mp_t = _extract_value_after_label(modal_text, re.compile(r"^penal\s+fallado$", re.I))
                                                            if mp_t is None:
                                                                mp_t = _extract_value_before_label(modal_text, re.compile(r"^penal\s+fallado$", re.I))
                                                            if mp_t is not None:
                                                                missed_penalties = max(0, int(mp_t))
                                                        except Exception:
                                                            pass

                                                    # Recuperación de la posesión (todos los jugadores)
                                                    _pr_found = None
                                                    _PR_LABELS_DD = [
                                                        "Recuperación de la posesión",
                                                        "Recuperaciones",
                                                        "Recuperación de posesión",
                                                        "Recuperación",
                                                        "Ball recoveries",
                                                        "Recoveries",
                                                    ]
                                                    for _lbl_dd in _PR_LABELS_DD:
                                                        try:
                                                            _pr_found = _extract_list_stat(modal_root, _lbl_dd)
                                                        except Exception:
                                                            pass
                                                        if _pr_found is not None:
                                                            break
                                                    if _pr_found is None:
                                                        _PR_RES_DD = [
                                                            re.compile(r"recuperaci[oó]n\s+de\s+la\s+posesi[oó]n", re.I),
                                                            re.compile(r"recuperaci[oó]n\s+de\s+posesi[oó]n", re.I),
                                                            re.compile(r"^recuperaciones?$", re.I),
                                                            re.compile(r"^recuperaci[oó]n$", re.I),
                                                        ]
                                                        for _re_dd in _PR_RES_DD:
                                                            try:
                                                                _pr_found = _extract_value_after_label(modal_text or "", _re_dd)
                                                                if _pr_found is None:
                                                                    _pr_found = _extract_value_before_label(modal_text or "", _re_dd)
                                                            except Exception:
                                                                pass
                                                            if _pr_found is not None:
                                                                break
                                                    if _pr_found is not None:
                                                        try:
                                                            possession_recoveries = max(0, int(_pr_found))
                                                        except Exception:
                                                            pass
                                                    elif verbose:
                                                        _recup_lines_dd = [ln.strip() for ln in (modal_text or "").splitlines()
                                                                           if "recup" in ln.lower() or "recov" in ln.lower()]
                                                        if _recup_lines_dd:
                                                            print(f"[player-minutes] recuperación no parseada. Líneas: {_recup_lines_dd[:5]}", flush=True)
                                                        else:
                                                            print(f"[player-minutes] recuperación: no encontrada en modal_text (len={len(modal_text or '')})", flush=True)

                                                    # Extraer player_team_id y otros datos
                                                    player_team_id = None
                                                    try:
                                                        href_team = str(page.evaluate("""
() => {
  const root = document.getElementById('modal-root');
  if (!root) return '';
  const a = root.querySelector("a[href*='/football/team/']");
  return a ? (a.getAttribute('href') || '') : '';
}
""")).strip()
                                                        if href_team:
                                                            player_team_id = _competitor_id_from_team_href(href_team)
                                                    except Exception:
                                                        pass
                                                    
                                                    # Extraer marcador del card
                                                    card_team1_id, card_team2_id, card_g1, card_g2 = _extract_score_from_card(card)
                                                    goals_conceded = None
                                                    if player_team_id and card_team1_id and card_team2_id and card_g1 is not None and card_g2 is not None:
                                                        if player_team_id == card_team1_id:
                                                            goals_conceded = int(card_g2)
                                                        elif player_team_id == card_team2_id:
                                                            goals_conceded = int(card_g1)
                                                    
                                                    # Cerrar modal
                                                    try:
                                                        page.keyboard.press("Escape")
                                                        page.wait_for_timeout(300)
                                                    except Exception:
                                                        pass
                                                    
                                                    # Agregar a resultados
                                                    minutes.append(modal_minutes)
                                                    if return_details:
                                                        details.append({
                                                            "minutes": modal_minutes,
                                                            "goals": goals,
                                                            "assists": assists,
                                                            "key_passes": key_passes,
                                                            "missed_penalties": missed_penalties,
                                                            "saves": saves,
                                                            "penalties_saved": penalties_saved,
                                                            "possession_recoveries": possession_recoveries,
                                                            "yellow_cards": yellow_cards,
                                                            "red_cards": red_cards,
                                                            "suspended": False,
                                                            "player_team_id": player_team_id,
                                                            "score_team1_id": card_team1_id,
                                                            "score_team2_id": card_team2_id,
                                                            "score_team1_goals": card_g1,
                                                            "score_team2_goals": card_g2,
                                                            "goals_conceded": goals_conceded,
                                                            "match_href": href,
                                                            "match_href_modal": None,
                                                            "reason": "modal",
                                                        })
                                                    
                                                    if verbose:
                                                        global_match_counter += 1
                                                        print(f"Partido (partido {global_match_counter}): OK minutos={modal_minutes} goles={goals} asist={assists} kp={key_passes} mp={missed_penalties} sv={saves} ps={penalties_saved} gc={goals_conceded}", flush=True)
                                                else:
                                                    # Modal no se abrió: usar card_minutes si está disponible, sino 0
                                                    _fallback_min = card_minutes if card_minutes is not None else 0
                                                    minutes.append(_fallback_min)
                                                    if return_details:
                                                        details.append({
                                                            "minutes": _fallback_min,
                                                            "goals": 0,
                                                            "assists": 0,
                                                            "key_passes": 0,
                                                            "missed_penalties": 0,
                                                            "saves": 0,
                                                            "penalties_saved": 0,
                                                            "possession_recoveries": 0,
                                                            "yellow_cards": yellow_cards,
                                                            "red_cards": red_cards,
                                                            "suspended": False,
                                                            "match_href": href,
                                                            "match_href_modal": None,
                                                            "reason": "modal_failed",
                                                        })
                                                    if verbose:
                                                        global_match_counter += 1
                                                        print(f"Partido (partido {global_match_counter}): OK minutos={card_minutes} (modal no se abrió, usando card_minutes)", flush=True)
                                            except Exception as e:
                                                if verbose:
                                                    print(f"[player-minutes] Error procesando partido individual con modal: {type(e).__name__}: {str(e)[:100]}", flush=True)
                                                # Fallback: usar card_minutes
                                                minutes.append(card_minutes)
                                                if return_details:
                                                    details.append({
                                                        "minutes": card_minutes,
                                                        "goals": 0,
                                                        "assists": 0,
                                                        "key_passes": 0,
                                                        "missed_penalties": 0,
                                                        "saves": 0,
                                                        "penalties_saved": 0,
                                                        "possession_recoveries": 0,
                                                        "yellow_cards": yellow_cards,
                                                        "red_cards": red_cards,
                                                        "suspended": False,
                                                        "match_href": href,
                                                        "match_href_modal": None,
                                                        "reason": "modal_error",
                                                    })
                                                if verbose:
                                                    global_match_counter += 1
                                                    print(f"Partido (partido {global_match_counter}): OK minutos={card_minutes} (error procesando modal, usando card_minutes)", flush=True)
                            except Exception as e:
                                if verbose:
                                    print(f"[player-minutes] Error procesando partido individual: {type(e).__name__}: {str(e)[:100]}", flush=True)
                                pass
            except Exception as e:
                if verbose:
                    print(f"[player-minutes] Error procesando dropdowns iniciales: {type(e).__name__}", flush=True)

        # Timeout de pared para el bucle completo: máximo 3 min por jugador (headless) o 6 min (UI)
        _loop_max_secs = 360 if ui else 180
        _loop_start = time.time()

        while len(minutes) < limit and idx < max_idx:
            # Guard de tiempo: cortar si el bucle lleva demasiado tiempo
            if time.time() - _loop_start > _loop_max_secs:
                if verbose:
                    print(
                        f"[player-minutes] TIMEOUT: bucle de partidos lleva >{_loop_max_secs}s. "
                        f"Cortando con {len(minutes)} partidos procesados.",
                        flush=True,
                    )
                break

            a_list = _match_cards_exact()
            try:
                list_count = a_list.count()
            except Exception as e:
                if verbose:
                    print(f"[player-minutes] ERROR: no se pudo leer count() ({type(e).__name__}). Cortando.", flush=True)
                break
            if list_count == 0:
                stalls += 1
                if stalls > 10:
                    if verbose:
                        print("[player-minutes] corte por stalls (lista vacía repetida)", flush=True)
                    break
                _ensure_matches_list()
                try:
                    page.wait_for_timeout(450)
                except Exception:
                    pass
                continue
            if idx >= list_count:
                # Si ya llegamos al final real (no crece total), cortamos para no quedarnos en loop de load_more.
                try:
                    total_now0 = _match_count()
                except Exception:
                    total_now0 = list_count
                if total_now0 > 0 and idx >= total_now0 and list_count >= total_now0:
                    if verbose:
                        print(
                            f"[player-minutes] fin de lista (idx={idx} >= total={total_now0}). Cortando.",
                            flush=True,
                        )
                    break
                # Si estamos atascados con un listado muy chico (típico 5-6), intentamos recarga agresiva
                # y si sigue sin crecer, abortamos con error claro (evita reintentos “infinitos”).
                if list_count <= 6:
                    if stuck_last_count == list_count:
                        stuck_load_more += 1
                    else:
                        stuck_last_count = list_count
                        stuck_load_more = 0
                    if stuck_load_more >= 2:
                        if verbose:
                            print(
                                f"[player-minutes] WARNING: listado clavado en {list_count}. Forzando recarga…",
                                flush=True,
                            )
                        # reintentar recarga; umbral dinámico como al inicio
                        min_initial = max(12, min(int(limit) * 2, 40))
                        _reload_if_too_few_matches(min_count=min_initial, tries=2)
                        try:
                            a_list = _match_cards_exact()
                            list_count = a_list.count()
                        except Exception:
                            list_count = 0
                        if list_count <= 6:
                            # Limpiar route handlers antes de lanzar error
                            try:
                                context.unroute("*")
                            except Exception:
                                pass
                            raise RuntimeError(
                                f"Listado de partidos no cargó (se quedó en {list_count}). "
                                "La página parece no estar cargando el historial bajo automatización."
                            )
                # No cortamos: intentamos cargar más (scroll) y reintentar.
                target = idx + 1
                _try_load_more(target)
                _ensure_matches_list()
                try:
                    page.wait_for_timeout(250)
                except Exception:
                    pass
                a_list = _match_cards_exact()
                try:
                    list_count = a_list.count()
                except Exception:
                    break
                if list_count == 0:
                    stalls += 1
                    if stalls > 10:
                        if verbose:
                            print("[player-minutes] corte por stalls (lista vacía tras scroll)", flush=True)
                        break
                    continue
                if idx >= list_count:
                    stalls += 1
                    if stalls > 12:
                        if verbose:
                            print("[player-minutes] corte por stalls (no crece la lista)", flush=True)
                        break
                    # seguir intentando: en algunos casos el DOM tarda o la lista es virtualizada
                    continue

            # refrescar max_idx dinámicamente (la lista puede crecer al scrollear)
            total_now = _match_count()
            if scan_first is None:
                max_idx = max(max_idx, total_now)
            else:
                max_idx = min(int(scan_first), total_now)

            # ANTES de procesar el partido en idx, verificar si hay un dropdown que debería procesarse primero
            # Esto permite procesar secuencialmente: dropdown 1, partido normal, dropdown 2, etc.
            a = a_list.nth(idx)
            try:
                anchor_box = a.bounding_box(timeout=500)
            except Exception:
                anchor_box = None
            
            # Buscar dropdowns que estén ANTES del partido actual (basado en posición Y)
            # Si es el primer partido (idx=0), buscar TODOS los dropdowns al inicio de la tabla (sin restricción de posición)
            should_search_dropdowns = False
            if idx == 0:
                # Para el primer partido, buscar TODOS los dropdowns al inicio (sin restricción de posición Y)
                should_search_dropdowns = True
            elif anchor_box:
                # Para otros partidos, buscar solo dropdowns antes del partido actual
                should_search_dropdowns = True
            
            if should_search_dropdowns:
                try:
                    matches_table = page.locator(f"xpath={matches_table_xpath}").first
                    if matches_table.count() > 0:
                        dropdown_patterns = ["no jugó en", "no jugo en"]
                        seen_dropdowns_this_iteration = set()
                        dropdown_num = len(processed_dropdowns) + 1
                        
                        # Recopilar todos los candidatos a dropdowns y ordenarlos por posición Y
                        all_dropdown_candidates = []
                        
                        for pattern in dropdown_patterns:
                            candidates = matches_table.locator(f"xpath=.//*[contains(translate(., 'ÁÉÍÓÚÑ', 'aeioun'), '{pattern}')]")
                            candidate_count = min(candidates.count(), 50)
                            
                            for i in range(candidate_count):
                                candidate = candidates.nth(i)
                                try:
                                    text = (candidate.inner_text(timeout=300) or "").strip().lower()
                                    if "no jugó en" in text or "no jugo en" in text:
                                        try:
                                            candidate_box = candidate.bounding_box(timeout=300)
                                            if candidate_box:
                                                # Si es el primer partido (idx=0), procesar TODOS los dropdowns al inicio
                                                # Si no, solo procesar dropdowns que estén ANTES del partido actual
                                                should_include = False
                                                if idx == 0:
                                                    # Para el primer partido, incluir todos los dropdowns (sin restricción de posición)
                                                    should_include = True
                                                elif anchor_box and candidate_box["y"] < anchor_box["y"]:
                                                    # Para otros partidos, solo incluir si está antes
                                                    should_include = True
                                                
                                                if should_include:
                                                    dropdown_id = f"{int(candidate_box['y'])}"
                                                    # Verificar que no haya sido procesado antes
                                                    if dropdown_id not in processed_dropdowns and dropdown_id not in seen_dropdowns_this_iteration:
                                                        # Extraer número de partidos del texto
                                                        match_count_text = re.search(r'(\d+)', text)
                                                        if match_count_text:
                                                            expected_count = int(match_count_text.group(1))
                                                            all_dropdown_candidates.append((candidate, text, candidate_box, expected_count, dropdown_id))
                                        except Exception:
                                            pass
                                except Exception:
                                    continue
                        
                        # Ordenar por posición Y (de arriba hacia abajo) para procesar en orden
                        all_dropdown_candidates.sort(key=lambda x: x[2]["y"])
                        
                        # Procesar cada dropdown en orden
                        for candidate, text, candidate_box, expected_count, dropdown_id in all_dropdown_candidates:
                            if dropdown_id in processed_dropdowns:
                                continue
                            
                            seen_dropdowns_this_iteration.add(dropdown_id)
                            processed_dropdowns.add(dropdown_id)
                            
                            if verbose:
                                print(f"[player-minutes] Procesando dropdown {dropdown_num} antes del partido {idx+1}: {expected_count} partidos", flush=True)
                            
                            # Abrir el dropdown
                            def _try_open_dropdown_quick(elem) -> bool:
                                if elem.count() == 0:
                                    return False
                                try:
                                    elem.scroll_into_view_if_needed(timeout=1000)
                                    page.wait_for_timeout(100)
                                    elem.click(timeout=1500, force=True)
                                    page.wait_for_timeout(800 if ui else 500)
                                    return True
                                except Exception:
                                    try:
                                        parent = elem.locator("xpath=./parent::*").first
                                        if parent.count() > 0:
                                            parent.scroll_into_view_if_needed(timeout=1000)
                                            page.wait_for_timeout(100)
                                            parent.click(timeout=1500, force=True)
                                            page.wait_for_timeout(800 if ui else 500)
                                            return True
                                    except Exception:
                                        pass
                                return False
                            
                            if _try_open_dropdown_quick(candidate):
                                page.wait_for_timeout(600 if ui else 400)
                                
                                # Extraer partidos del dropdown abierto usando la función existente
                                try:
                                    # Usar la función _extract_matches_from_dropdown que ya existe
                                    # Pero necesitamos definirla aquí o acceder a ella
                                    dropdown_matches = []
                                    
                                    # Estrategia mejorada: buscar partidos dentro del contenedor del dropdown
                                    # Primero intentar encontrar el contenedor padre que contiene los partidos
                                    containers_to_try = []
                                    
                                    # Buscar contenedores padres del dropdown
                                    for level in range(1, 6):
                                        try:
                                            ancestor = candidate.locator(f"xpath=./ancestor::div[{level}]").first
                                            if ancestor.count() > 0:
                                                containers_to_try.append(ancestor)
                                        except Exception:
                                            continue
                                    
                                    # Buscar el siguiente hermano que podría contener los partidos
                                    try:
                                        next_sibling = candidate.locator("xpath=./following-sibling::div[1]").first
                                        if next_sibling.count() > 0:
                                            containers_to_try.append(next_sibling)
                                    except Exception:
                                        pass
                                    
                                    # Buscar partidos en cada contenedor
                                    for container in containers_to_try:
                                        try:
                                            if container.count() == 0:
                                                continue
                                            
                                            container_matches = container.locator("xpath=.//a[contains(@href, '/football/match/')]")
                                            match_count = container_matches.count()
                                            
                                            if match_count > 0 and abs(match_count - expected_count) <= 3:
                                                # Este contenedor tiene aproximadamente el número correcto de partidos
                                                seen_hrefs = set()
                                                for j in range(min(match_count, expected_count + 5)):
                                                    match_link = container_matches.nth(j)
                                                    try:
                                                        match_href = match_link.get_attribute("href")
                                                        if match_href and match_href not in seen_hrefs:
                                                            seen_hrefs.add(match_href)
                                                            match_card = match_link.locator("xpath=./div").first
                                                            dropdown_matches.append({
                                                                "href": match_href,
                                                                "card": match_card,
                                                                "anchor": match_link,
                                                            })
                                                            
                                                            if len(dropdown_matches) >= expected_count:
                                                                break
                                                    except Exception:
                                                        continue
                                                
                                                if len(dropdown_matches) >= expected_count - 2:
                                                    break
                                        except Exception:
                                            continue
                                    
                                    # Si no encontramos suficientes partidos, usar búsqueda basada en posición Y como fallback
                                    if len(dropdown_matches) < expected_count - 2:
                                        if verbose:
                                            print(f"[player-minutes] No se encontraron suficientes partidos en contenedores específicos, usando búsqueda por posición Y", flush=True)
                                        
                                        all_match_links = matches_table.locator("xpath=.//a[contains(@href, '/football/match/')]")
                                        all_match_count = all_match_links.count()
                                        
                                        dropdown_end_y = candidate_box["y"] + candidate_box["height"]
                                        seen_hrefs = set()
                                        
                                        for j in range(min(all_match_count, 100)):
                                            match_link = all_match_links.nth(j)
                                            try:
                                                match_box = match_link.bounding_box(timeout=300)
                                                if match_box and match_box["y"] > dropdown_end_y and match_box["y"] < dropdown_end_y + 500:
                                                    match_href = match_link.get_attribute("href")
                                                    if match_href and match_href not in seen_hrefs:
                                                        seen_hrefs.add(match_href)
                                                        match_card = match_link.locator("xpath=./div").first
                                                        dropdown_matches.append({
                                                            "href": match_href,
                                                            "card": match_card,
                                                            "anchor": match_link,
                                                        })
                                                        
                                                        if len(dropdown_matches) >= expected_count:
                                                            break
                                            except Exception:
                                                continue
                                    
                                    # Procesar cada partido del dropdown
                                    if len(dropdown_matches) > 0:
                                        for match_num, dropdown_match in enumerate(dropdown_matches, 1):
                                            if len(minutes) >= limit:
                                                break
                                            dropdown_match["_processed"] = True
                                            _process_dropdown_match(dropdown_match, dropdown_num, match_num)
                                            initial_dropdown_matches.append(dropdown_match)
                                        
                                        if verbose:
                                            print(f"[player-minutes] Dropdown {dropdown_num} procesado: {len(dropdown_matches)} partidos (esperados ~{expected_count})", flush=True)
                                    else:
                                        if verbose:
                                            print(f"[player-minutes] No se encontraron partidos en el dropdown {dropdown_num}", flush=True)
                                    
                                    dropdown_num += 1
                                except Exception as e:
                                    if verbose:
                                        print(f"[player-minutes] Error extrayendo partidos del dropdown: {type(e).__name__}: {str(e)[:100]}", flush=True)
                except Exception as e:
                    if verbose:
                        print(f"[player-minutes] Error buscando dropdowns antes del partido {idx+1}: {type(e).__name__}", flush=True)
            
            # IMPORTANTE: el "card root" correcto es el div hijo directo de <a> (ahí vive div[9]/img de tarjetas).
            # Usar css=div.first puede apuntar a un div interno y perder los iconos.
            card = a.locator("xpath=./div").first
            
            # Detectar y procesar dropdown de partidos adicionales (ej: "No jugó en x partidos")
            def _process_dropdown_matches(a_anchor) -> list[dict]:
                """
                Busca un dropdown debajo del partido actual que contenga partidos adicionales.
                Retorna lista de dicts con href, card y anchor para cada partido en el dropdown.
                Versión mejorada: busca más agresivamente y fuerza la apertura de dropdowns.
                """
                dropdown_matches = []
                dropdown_elem = None
                dropdown_text = ""
                
                # Variantes del texto a buscar
                dropdown_patterns = [
                    "no jugó",
                    "no jugo",
                    "no jugó en",
                    "no jugo en",
                    "partidos",
                ]
                
                def _try_open_dropdown(elem) -> bool:
                    """Intenta abrir un dropdown usando múltiples estrategias. Retorna True si parece que se abrió."""
                    if elem.count() == 0:
                        return False
                    
                    opened = False
                    # Estrategia 1: Click directo en el elemento
                    try:
                        # Hacer scroll al elemento primero
                        elem.scroll_into_view_if_needed(timeout=1000)
                        page.wait_for_timeout(200)
                        elem.click(timeout=2000, force=True)
                        page.wait_for_timeout(800 if ui else 500)
                        opened = True
                        if verbose:
                            print(f"[player-minutes] Dropdown click directo exitoso", flush=True)
                    except Exception:
                        pass
                    
                    # Estrategia 2: Click en el padre del elemento
                    if not opened:
                        try:
                            parent = elem.locator("xpath=./parent::*").first
                            if parent.count() > 0:
                                parent.scroll_into_view_if_needed(timeout=1000)
                                page.wait_for_timeout(200)
                                parent.click(timeout=2000, force=True)
                                page.wait_for_timeout(800 if ui else 500)
                                opened = True
                                if verbose:
                                    print(f"[player-minutes] Dropdown click en padre exitoso", flush=True)
                        except Exception:
                            pass
                    
                    # Estrategia 3: Click en ancestro clickeable (buscar hacia arriba)
                    if not opened:
                        for level in range(1, 5):
                            try:
                                ancestor = elem.locator(f"xpath=./ancestor::*[{level}]").first
                                if ancestor.count() > 0:
                                    ancestor.scroll_into_view_if_needed(timeout=1000)
                                    page.wait_for_timeout(200)
                                    ancestor.click(timeout=2000, force=True)
                                    page.wait_for_timeout(800 if ui else 500)
                                    opened = True
                                    if verbose:
                                        print(f"[player-minutes] Dropdown click en ancestro nivel {level} exitoso", flush=True)
                                    break
                            except Exception:
                                continue
                    
                    # Estrategia 4: Click con mouse en las coordenadas del elemento
                    if not opened:
                        try:
                            box = elem.bounding_box(timeout=1000)
                            if box:
                                x = box["x"] + box["width"] / 2
                                y = box["y"] + box["height"] / 2
                                page.mouse.click(x, y)
                                page.wait_for_timeout(800 if ui else 500)
                                opened = True
                                if verbose:
                                    print(f"[player-minutes] Dropdown click por coordenadas exitoso", flush=True)
                        except Exception:
                            pass
                    
                    return opened
                
                try:
                    # Estrategia 1: Buscar en múltiples hermanos siguientes (no solo el primero)
                    for sibling_idx in range(1, 4):
                        try:
                            next_sibling = a_anchor.locator(f"xpath=./following-sibling::*[{sibling_idx}]").first
                            if next_sibling.count() > 0:
                                # Buscar dentro del hermano un elemento que contenga texto de dropdown
                                for pattern in dropdown_patterns:
                                    candidate = next_sibling.locator(f"xpath=.//*[contains(translate(., 'ÁÉÍÓÚÑ', 'aeioun'), '{pattern}')]").first
                                    if candidate.count() > 0:
                                        try:
                                            text = (candidate.inner_text(timeout=500) or "").strip().lower()
                                            if any(p in text for p in dropdown_patterns):
                                                dropdown_elem = candidate
                                                dropdown_text = text
                                                if verbose:
                                                    print(f"[player-minutes] Dropdown detectado en hermano {sibling_idx}: '{text[:60]}'", flush=True)
                                                break
                                        except Exception:
                                            continue
                                if dropdown_elem and dropdown_elem.count() > 0:
                                    break
                        except Exception:
                            continue
                    
                    # Estrategia 2: Buscar en el contenedor padre y sus hijos
                    if not dropdown_elem or dropdown_elem.count() == 0:
                        try:
                            parent_container = a_anchor.locator("xpath=./ancestor::div[1]").first
                            if parent_container.count() > 0:
                                for pattern in dropdown_patterns:
                                    candidate = parent_container.locator(f"xpath=.//*[contains(translate(., 'ÁÉÍÓÚÑ', 'aeioun'), '{pattern}')]").first
                                    if candidate.count() > 0:
                                        try:
                                            text = (candidate.inner_text(timeout=500) or "").strip().lower()
                                            if any(p in text for p in dropdown_patterns):
                                                # Verificar que esté después del anchor actual
                                                try:
                                                    candidate_box = candidate.bounding_box(timeout=500)
                                                    anchor_box = a_anchor.bounding_box(timeout=500)
                                                    if candidate_box and anchor_box and candidate_box["y"] > anchor_box["y"]:
                                                        dropdown_elem = candidate
                                                        dropdown_text = text
                                                        if verbose:
                                                            print(f"[player-minutes] Dropdown detectado en contenedor padre: '{text[:60]}'", flush=True)
                                                        break
                                                except Exception:
                                                    pass
                                        except Exception:
                                            continue
                        except Exception:
                            pass
                    
                    # Estrategia 3: Búsqueda global en la tabla de partidos (fallback)
                    if not dropdown_elem or dropdown_elem.count() == 0:
                        try:
                            matches_table = page.locator(f"xpath={matches_table_xpath}").first
                            if matches_table.count() > 0:
                                for pattern in dropdown_patterns:
                                    candidates = matches_table.locator(f"xpath=.//*[contains(translate(., 'ÁÉÍÓÚÑ', 'aeioun'), '{pattern}')]")
                                    candidate_count = min(candidates.count(), 20)
                                    for i in range(candidate_count):
                                        candidate = candidates.nth(i)
                                        try:
                                            text = (candidate.inner_text(timeout=500) or "").strip().lower()
                                            if any(p in text for p in dropdown_patterns):
                                                # Verificar proximidad al anchor actual
                                                try:
                                                    candidate_box = candidate.bounding_box(timeout=500)
                                                    anchor_box = a_anchor.bounding_box(timeout=500)
                                                    if candidate_box and anchor_box:
                                                        # Debe estar cerca verticalmente (dentro de 500px)
                                                        if abs(candidate_box["y"] - anchor_box["y"]) < 500:
                                                            dropdown_elem = candidate
                                                            dropdown_text = text
                                                            if verbose:
                                                                print(f"[player-minutes] Dropdown detectado (búsqueda global): '{text[:60]}'", flush=True)
                                                            break
                                                except Exception:
                                                    continue
                                        except Exception:
                                            continue
                                    if dropdown_elem and dropdown_elem.count() > 0:
                                        break
                        except Exception:
                            pass
                    
                    # Si encontramos un dropdown, intentar abrirlo
                    if dropdown_elem and dropdown_elem.count() > 0:
                        if verbose:
                            print(f"[player-minutes] Intentando abrir dropdown: '{dropdown_text[:60]}'", flush=True)
                        
                        # Extraer número de partidos esperados del texto
                        expected_count = 0
                        try:
                            match_count_text = re.search(r'no\s+jug[oó]\s+en\s+(\d+)\s+partidos?', dropdown_text, re.IGNORECASE)
                            if match_count_text:
                                expected_count = int(match_count_text.group(1))
                                if verbose:
                                    print(f"[player-minutes] Dropdown espera ~{expected_count} partidos", flush=True)
                        except Exception:
                            pass
                        
                        opened = _try_open_dropdown(dropdown_elem)
                        
                        if opened:
                            # Esperar más tiempo para dropdowns grandes
                            if expected_count > 20:
                                wait_time = max(2500 if ui else 2000, expected_count * 50)
                            else:
                                wait_time = 1000 if ui else 800
                            
                            if verbose:
                                print(f"[player-minutes] Esperando {wait_time}ms para que carguen los partidos del dropdown...", flush=True)
                            page.wait_for_timeout(wait_time)
                            
                            # Para dropdowns grandes, hacer scroll adicional para activar lazy loading
                            if expected_count > 20:
                                try:
                                    page.keyboard.press("PageDown")
                                    page.wait_for_timeout(500)
                                    page.keyboard.press("PageDown")
                                    page.wait_for_timeout(500)
                                except Exception:
                                    pass
                            
                            # Obtener posición Y del dropdown para búsqueda por posición
                            dropdown_box = None
                            try:
                                dropdown_box = dropdown_elem.bounding_box(timeout=500)
                                if verbose and dropdown_box:
                                    print(f"[player-minutes] Dropdown posición Y: [{dropdown_box['y']:.0f}, {dropdown_box['y'] + dropdown_box['height']:.0f}]", flush=True)
                            except Exception:
                                pass
                            
                            # Buscar partidos dentro del dropdown abierto
                            # Estrategia 0 (NUEVA): Extraer el ID del panel dinámicamente después de abrir el dropdown
                            seen_hrefs = set()
                            
                            try:
                                panel_id = None
                                panel = None
                                
                                # PRIMERO: Buscar el panel dentro del mismo contenedor padre del dropdown
                                try:
                                    parent_container = dropdown_elem.locator("xpath=./ancestor::div[1]").first
                                    if parent_container.count() > 0:
                                        panel_in_container = parent_container.locator("xpath=.//*[contains(@id, 'react-collapsed-panel-')]").first
                                        if panel_in_container.count() > 0:
                                            try:
                                                panel_id = panel_in_container.get_attribute("id")
                                                panel = panel_in_container
                                                if verbose:
                                                    print(f"[player-minutes] Dropdown: panel encontrado dentro del contenedor padre: {panel_id}", flush=True)
                                            except Exception:
                                                pass
                                except Exception:
                                    pass
                                
                                # SEGUNDO: Si no encontramos, buscar el panel que está inmediatamente después del dropdown en el DOM
                                if not panel_id:
                                    try:
                                        # Buscar el siguiente hermano del contenedor padre
                                        parent_container = dropdown_elem.locator("xpath=./ancestor::div[1]").first
                                        if parent_container.count() > 0:
                                            next_sibling = parent_container.locator("xpath=./following-sibling::div[1]").first
                                            if next_sibling.count() > 0:
                                                panel_in_next = next_sibling.locator("xpath=.//*[contains(@id, 'react-collapsed-panel-')]").first
                                                if panel_in_next.count() > 0:
                                                    try:
                                                        panel_id = panel_in_next.get_attribute("id")
                                                        panel = panel_in_next
                                                        if verbose:
                                                            print(f"[player-minutes] Dropdown: panel encontrado en siguiente hermano: {panel_id}", flush=True)
                                                    except Exception:
                                                        pass
                                    except Exception:
                                        pass
                                
                                # TERCERO: Si aún no encontramos, buscar todos los paneles y seleccionar el más cercano
                                if not panel_id and dropdown_box:
                                    collapsed_panels = page.locator("xpath=//*[contains(@id, 'react-collapsed-panel-')]")
                                    panel_count = collapsed_panels.count()
                                    
                                    if verbose:
                                        print(f"[player-minutes] Dropdown: encontrados {panel_count} paneles con react-collapsed-panel-, buscando el más cercano...", flush=True)
                                    
                                    best_panel = None
                                    best_panel_id = None
                                    best_distance = float('inf')
                                    
                                    dropdown_y_end = dropdown_box["y"] + dropdown_box["height"]
                                    for i in range(panel_count):
                                        try:
                                            panel_candidate = collapsed_panels.nth(i)
                                            panel_box = panel_candidate.bounding_box(timeout=300)
                                            if panel_box:
                                                panel_y_start = panel_box["y"]
                                                # Solo considerar paneles que están después del dropdown
                                                if panel_y_start >= dropdown_y_end - 50:
                                                    distance = abs(panel_y_start - dropdown_y_end)
                                                    panel_id_temp = None
                                                    try:
                                                        panel_id_temp = panel_candidate.get_attribute("id")
                                                    except Exception:
                                                        panel_id_temp = None
                                                    if verbose:
                                                        print(f"[player-minutes] Dropdown: panel {i+1}: ID={panel_id_temp}, distancia={distance:.0f}px, Y={panel_y_start:.0f}", flush=True)
                                                    if distance < best_distance:
                                                        best_distance = distance
                                                        best_panel = panel_candidate
                                                        best_panel_id = panel_id_temp
                                        except Exception:
                                            continue
                                    
                                    if best_panel and best_panel_id:
                                        panel_id = best_panel_id
                                        panel = best_panel
                                        if verbose:
                                            print(f"[player-minutes] Dropdown: mejor panel seleccionado: {panel_id} (distancia: {best_distance:.0f}px)", flush=True)
                                
                                if panel and panel.count() > 0 and panel_id:
                                    
                                    if verbose:
                                        print(f"[player-minutes] Dropdown: panel ID extraído: {panel_id} (distancia: {best_distance:.0f}px)", flush=True)
                                    
                                    # Hacer scroll dentro del panel para cargar más elementos (lazy loading)
                                    try:
                                        panel.scroll_into_view_if_needed(timeout=1000)
                                        page.wait_for_timeout(300)
                                    except Exception:
                                        pass
                                    
                                    # Buscar partidos accediendo directamente por índice, sin depender de count()
                                    # Esto es necesario porque count() solo cuenta elementos visibles
                                    max_attempts = max(expected_count + 30 if expected_count > 0 else 100, 200)
                                    found_count = 0
                                    
                                    if verbose:
                                        print(f"[player-minutes] Dropdown: buscando hasta {max_attempts} partidos en el panel {panel_id}", flush=True)
                                    
                                    for j in range(1, max_attempts + 1):  # Empezar desde 1 porque los índices XPath empiezan en 1
                                        try:
                                            # Usar XPath directo con el ID del panel extraído
                                            match_link = page.locator(f"xpath=//*[@id='{panel_id}']/a[{j}]").first
                                            
                                            if match_link.count() == 0:
                                                # Si no hay más elementos, hacer scroll y esperar un poco antes de terminar
                                                if j > found_count + 5:  # Solo terminar si no encontramos nada en los últimos 5 intentos
                                                    if verbose:
                                                        print(f"[player-minutes] Dropdown: no hay más partidos en el panel (índice {j}, encontrados {found_count})", flush=True)
                                                    break
                                                
                                                # Hacer scroll para cargar más elementos
                                                if j % 10 == 0:  # Cada 10 intentos, hacer scroll
                                                    try:
                                                        panel.scroll_into_view_if_needed(timeout=500)
                                                        page.keyboard.press("PageDown")
                                                        page.wait_for_timeout(300)
                                                    except Exception:
                                                        pass
                                                continue
                                            
                                            match_href = match_link.get_attribute("href")
                                            if not match_href or match_href in seen_hrefs:
                                                continue
                                            
                                            seen_hrefs.add(match_href)
                                            match_card = match_link.locator("xpath=./div").first
                                            dropdown_matches.append({
                                                "href": match_href,
                                                "card": match_card,
                                                "anchor": match_link,
                                            })
                                            found_count += 1
                                            
                                            if verbose and found_count % 10 == 0:
                                                print(f"[player-minutes] Dropdown: encontrados {found_count} partidos hasta ahora...", flush=True)
                                            
                                            if expected_count > 0 and found_count >= expected_count:
                                                if verbose:
                                                    print(f"[player-minutes] Dropdown: encontrados {found_count} partidos (esperados {expected_count})", flush=True)
                                                break
                                            
                                            # Hacer scroll periódicamente para cargar más elementos
                                            if j % 15 == 0 and expected_count > 20:
                                                try:
                                                    panel.scroll_into_view_if_needed(timeout=500)
                                                    page.keyboard.press("PageDown")
                                                    page.wait_for_timeout(200)
                                                except Exception:
                                                    pass
                                            
                                        except Exception as e:
                                            if verbose and j <= 10:  # Solo loggear los primeros errores
                                                print(f"[player-minutes] Dropdown: error en partido {j}: {type(e).__name__}", flush=True)
                                            continue
                                    
                                    if verbose:
                                        print(f"[player-minutes] Dropdown: extraídos {len(dropdown_matches)} partidos del panel {panel_id}", flush=True)
                                else:
                                    if verbose:
                                        print(f"[player-minutes] Dropdown: no se encontró un panel válido cerca del dropdown", flush=True)
                            except Exception as e:
                                if verbose:
                                    print(f"[player-minutes] Dropdown: error buscando react-collapsed-panel-: {type(e).__name__}", flush=True)
                            
                            # Estrategia 1: Intentar múltiples contenedores posibles (solo si no encontramos suficientes)
                            if (expected_count > 0 and len(dropdown_matches) < expected_count - 2) or (expected_count == 0 and len(dropdown_matches) < 5):
                                containers_to_try = [
                                    dropdown_elem.locator("xpath=./ancestor::div[1]"),
                                    dropdown_elem.locator("xpath=./ancestor::div[2]"),
                                    dropdown_elem.locator("xpath=./ancestor::div[3]"),
                                    dropdown_elem.locator("xpath=./following-sibling::*[1]"),
                                    dropdown_elem.locator("xpath=./parent::*/following-sibling::*[1]"),
                                ]
                                
                                for container_locator in containers_to_try:
                                    try:
                                        container = container_locator.first
                                        if container.count() > 0:
                                            dropdown_matches_links = container.locator("xpath=.//a[contains(@href, '/football/match/')]")
                                            match_count = dropdown_matches_links.count()
                                            if match_count > 0:
                                                if verbose:
                                                    print(f"[player-minutes] Encontrados {match_count} partidos en dropdown (contenedor)", flush=True)
                                                for j in range(match_count):
                                                    match_link = dropdown_matches_links.nth(j)
                                                    try:
                                                        match_href = match_link.get_attribute("href")
                                                        if match_href and match_href not in seen_hrefs:
                                                            seen_hrefs.add(match_href)
                                                            match_card = match_link.locator("xpath=./div").first
                                                            dropdown_matches.append({
                                                                "href": match_href,
                                                                "card": match_card,
                                                                "anchor": match_link,
                                                            })
                                                    except Exception:
                                                        continue
                                                if len(dropdown_matches) >= expected_count - 2 if expected_count > 0 else len(dropdown_matches) > 0:
                                                    break
                                    except Exception:
                                        continue
                            
                            # Si no encontramos suficientes partidos, usar búsqueda por posición Y (fallback)
                            if (expected_count > 0 and len(dropdown_matches) < expected_count - 2) or (expected_count == 0 and len(dropdown_matches) < 5):
                                if dropdown_box:
                                    try:
                                        matches_table = page.locator(f"xpath={matches_table_xpath}").first
                                        if matches_table.count() > 0:
                                            all_match_links = matches_table.locator("xpath=.//a[contains(@href, '/football/match/')]")
                                            all_match_count = all_match_links.count()
                                            
                                            dropdown_end_y = dropdown_box["y"] + dropdown_box["height"]
                                            
                                            # Rango adaptativo según número esperado
                                            if expected_count > 0:
                                                if expected_count <= 10:
                                                    search_range = expected_count * 120
                                                else:
                                                    search_range = max(expected_count * 100, 4000)
                                            else:
                                                search_range = 4000
                                            
                                            if verbose:
                                                print(f"[player-minutes] Dropdown: buscando partidos por posición Y en rango [{dropdown_end_y:.0f}, {dropdown_end_y + search_range:.0f}]", flush=True)
                                            
                                            # Recopilar candidatos
                                            matches_with_positions = []
                                            candidates_in_range = 0
                                            candidates_filtered = 0
                                            
                                            for j in range(min(all_match_count, 500)):
                                                match_link = all_match_links.nth(j)
                                                try:
                                                    match_box = match_link.bounding_box(timeout=300)
                                                    if match_box:
                                                        match_href = match_link.get_attribute("href")
                                                        if match_href:
                                                            # Verificar si está en el rango
                                                            if match_box["y"] > dropdown_end_y and match_box["y"] < dropdown_end_y + search_range:
                                                                candidates_in_range += 1
                                                                if match_href not in seen_hrefs:
                                                                    matches_with_positions.append((match_link, match_box["y"], match_href))
                                                                else:
                                                                    candidates_filtered += 1
                                                except Exception:
                                                    continue
                                            
                                            if verbose:
                                                print(f"[player-minutes] Dropdown: {candidates_in_range} partidos en rango, {candidates_filtered} ya procesados, {len(matches_with_positions)} nuevos candidatos", flush=True)
                                            
                                            # Ordenar por posición Y
                                            matches_with_positions.sort(key=lambda x: x[1])
                                            
                                            # Tomar los primeros N partidos
                                            limit = expected_count if expected_count > 0 else len(matches_with_positions)
                                            for match_link, match_y, match_href in matches_with_positions[:limit]:
                                                seen_hrefs.add(match_href)
                                                match_card = match_link.locator("xpath=./div").first
                                                dropdown_matches.append({
                                                    "href": match_href,
                                                    "card": match_card,
                                                    "anchor": match_link,
                                                })
                                            
                                            if verbose:
                                                print(f"[player-minutes] Dropdown: encontrados {len(dropdown_matches)} partidos totales (por posición Y: {len(matches_with_positions)} candidatos nuevos, agregados {min(limit, len(matches_with_positions))})", flush=True)
                                    except Exception as e:
                                        if verbose:
                                            print(f"[player-minutes] Error en búsqueda por posición Y: {type(e).__name__}", flush=True)
                        else:
                            if verbose:
                                print(f"[player-minutes] No se pudo abrir el dropdown después de múltiples intentos", flush=True)
                    
                except Exception as e:
                    if verbose:
                        print(f"[player-minutes] Error buscando dropdown: {type(e).__name__}: {str(e)[:100]}", flush=True)
                
                return dropdown_matches
            
            idx += 1
            clicks += 1
            if clicks > max_clicks:
                if verbose:
                    print("[player-minutes] corte por max_clicks (protección anti-loop)", flush=True)
                break
            href = None
            try:
                href = a.get_attribute("href")
            except Exception:
                href = None
            
            # Verificar si este partido ya fue procesado (evitar duplicados)
            if href and href in processed_match_hrefs:
                if verbose:
                    print(f"Partido {idx}: ya procesado (href duplicado), saltando: {href[:80]}", flush=True)
                continue
            
            # Marcar como procesado (se marcará definitivamente cuando se agregue a minutes)
            if href:
                processed_match_hrefs.add(href)
            
            officialish = _is_officialish_href(href)
            if verbose:
                print(f"Partido {idx}: intentando...", flush=True)
            try:
                label = (card.inner_text(timeout=700) or "").strip()
            except Exception:
                label = ""
            stalls = 0
            if verbose and label:
                print(f"Partido {idx}: card='{label[:120]}'", flush=True)

            yellow_cards, red_cards = (0, 0)
            try:
                yellow_cards, red_cards = _extract_cards_from_card(card)
            except Exception:
                yellow_cards, red_cards = (0, 0)
            suspended = _norm(label).find("suspendido") >= 0

            # Filtro principal: SOLO contamos partidos cuyo href parezca de liga/competición oficial.
            # Si no cumple, ignoramos sin clickear (más rápido y evita falsos positivos).
            if not officialish:
                # Extraer y guardar el slug de competición omitido
                competition_slug = _extract_competition_slug(href)
                if competition_slug:
                    _save_omitted_competition(competition_slug, player_name)
                
                if verbose:
                    extra = f" href='{(href or '')[:80]}'" if href else ""
                    slug_info = f" (competition: {competition_slug})" if competition_slug else ""
                    print(f"Partido {idx}: IGNORADO (href no liga){slug_info}{extra}", flush=True)
                continue

            # Si dice "Suspendido", es 0 puntos para ese partido (no abrir modal).
            if suspended:
                minutes.append(0)
                if return_details:
                    details.append(
                        {
                            "minutes": 0,
                            "goals": 0,
                            "assists": 0,
                            "key_passes": 0,
                            "missed_penalties": 0,
                            "possession_recoveries": 0,
                            "yellow_cards": yellow_cards,
                            "red_cards": red_cards,
                            "suspended": True,
                            "match_href": href,
                            "match_href_modal": None,
                            "reason": "suspended",
                        }
                    )
                if verbose:
                    global_match_counter += 1
                    print(f"Partido (partido {global_match_counter}): OK minutos=0 (Suspendido)", flush=True)
                continue

            # Atajo: si el card indica que no jugó (lesionado/suplente/no convocado/etc), contamos 0 sin modal.
            # OJO: esto debe ir antes del click/detección para evitar demoras.
            try:
                if _DNP_HINT_RE.search(label or ""):
                    minutes.append(0)
                    if return_details:
                        details.append(
                            {
                                "minutes": 0,
                                "goals": 0,
                                "assists": 0,
                                "key_passes": 0,
                                "missed_penalties": 0,
                                "yellow_cards": yellow_cards,
                                "red_cards": red_cards,
                                "suspended": False,
                                "match_href": href,
                                "match_href_modal": None,
                                "reason": "dnp",
                            }
                        )
                    if verbose:
                        global_match_counter += 1
                        print(f"Partido (partido {global_match_counter}): OK minutos=0", flush=True)
                    continue
            except Exception:
                pass

            # Extraer minutos del card usando XPath específico: /div/div[6]/div relativo al anchor
            card_minutes = None
            try:
                # Intentar extraer minutos del XPath específico del card
                minutes_locator = a.locator("xpath=./div/div[6]/div")
                if minutes_locator.count() > 0:
                    minutes_text = minutes_locator.inner_text(timeout=500) or ""
                    card_minutes = _parse_minutes_from_modal_text(minutes_text)
                    if verbose:
                        print(f"Partido {idx}: Minutos del card (XPath): {card_minutes}", flush=True)
            except Exception as e:
                if verbose:
                    print(f"Partido {idx}: No se pudieron extraer minutos del card (XPath): {type(e).__name__}", flush=True)
                # Fallback: intentar parsear desde el label completo
                try:
                    card_minutes = _parse_minutes_from_modal_text(label)
                except Exception:
                    pass
            
            # Si los minutos del card son 0, no intentar abrir modal
            if card_minutes == 0:
                minutes.append(0)
                if return_details:
                    details.append(
                        {
                            "minutes": 0,
                            "goals": 0,
                            "assists": 0,
                            "key_passes": 0,
                            "missed_penalties": 0,
                            "yellow_cards": yellow_cards,
                            "red_cards": red_cards,
                            "suspended": False,
                            "match_href": href,
                            "match_href_modal": None,
                            "reason": "card_min0",
                        }
                    )
                if verbose:
                    global_match_counter += 1
                    print(f"Partido (partido {global_match_counter}): OK minutos=0 (card muestra 0, skip modal)", flush=True)
                continue
            
            # Si card_minutes > 0 y es oficial, necesitamos abrir el modal obligatoriamente
            must_open_modal = (card_minutes is not None and card_minutes > 0) and officialish
            try:
                a.scroll_into_view_if_needed(timeout=800)
            except Exception:
                pass

            before_url = page.url
            if debug_screens and idx == 3:
                try:
                    out_dir = Path("output")
                    out_dir.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(out_dir / "before_click_partido_3.png"), full_page=True)
                    if verbose:
                        print("Screenshot: output/before_click_partido_3.png", flush=True)
                except Exception:
                    pass

            def _click_target() -> None:
                # IMPORTANTE: abrir en nueva pestaña navega, pero click directo abre modal.
                # En 365Scores suele ser un handler JS en el "card" (a[n]/div). Preferimos disparar eventos ahí.
                try:
                    if card.count() > 0:
                        if ui:
                            # En modo UI: un solo click rápido y SIN esperar navegación.
                            # (Esperar navegación puede costar 10-15s por partido cuando no hay modal)
                            card.click(timeout=1400, delay=90, no_wait_after=True)
                        else:
                            card.click(timeout=2500, no_wait_after=True, force=True)
                        return
                except Exception:
                    pass
                # Fallback: click en <a>
                try:
                    if ui:
                        a.click(timeout=1400, delay=80, no_wait_after=True)
                    else:
                        a.click(timeout=2500, no_wait_after=True, force=True)
                    return
                except Exception:
                    pass
                # Fallback final: click por coordenadas (mouse)
                try:
                    box = a.bounding_box()
                    if box:
                        page.mouse.click(
                            box["x"] + (box["width"] / 2),
                            box["y"] + (box["height"] / 2),
                        )
                except Exception:
                    pass

            def _block_match_navigation(href_to_block: str | None) -> None:
                """
                Bloquea navegación a páginas de partido (/football/match/...) durante el click,
                para imitar el "click directo" que abre modal y evitar que el <a> navegue.
                """
                try:
                    page.evaluate(
                        """
(href) => {
  const shouldBlock = (u) => typeof u === 'string' && u.includes('/football/match/');
  // Backup
  window.__cfNavBk = window.__cfNavBk || {
    pushState: history.pushState,
    replaceState: history.replaceState,
  };
  // Patch history
  history.pushState = function(state, title, url) {
    if (shouldBlock(url)) return;
    return window.__cfNavBk.pushState.apply(this, arguments);
  };
  history.replaceState = function(state, title, url) {
    if (shouldBlock(url)) return;
    return window.__cfNavBk.replaceState.apply(this, arguments);
  };
  // Prevent default click on the target <a>
  window.__cfPreventClick = (e) => {
    const a = e.target && e.target.closest ? e.target.closest('a') : null;
    if (!a) return;
    const h = a.getAttribute('href');
    // OJO: NO hacemos stopPropagation para no romper handlers JS que abren el modal.
    if ((href && h === href) || (!href && shouldBlock(h))) {
      e.preventDefault();
    }
  };
  document.addEventListener('click', window.__cfPreventClick, true);
}
""",
                        href_to_block,
                    )
                except Exception:
                    pass

            def _unblock_match_navigation() -> None:
                try:
                    page.evaluate(
                        """
() => {
  if (window.__cfNavBk) {
    history.pushState = window.__cfNavBk.pushState;
    history.replaceState = window.__cfNavBk.replaceState;
  }
  if (window.__cfPreventClick) {
    document.removeEventListener('click', window.__cfPreventClick, true);
  }
  delete window.__cfPreventClick;
}
"""
                    )
                except Exception:
                    pass

            # Click “real” pero bloqueando navegación del <a> (clave para no “perder” la tabla).
            # En modo UI usamos SOLO preventDefault (sin stopPropagation) para mantener el handler del modal.
            popup = None
            # Reset de estado del observer por partido (para no reutilizar snapshot viejo).
            try:
                page.evaluate(
                    "() => { window.__cfModalSeen = false; window.__cfModalLastText = ''; window.__cfModalLastHTML = ''; }"
                )
            except Exception:
                pass
            _block_match_navigation(href)
            try:
                # popups suelen abrir inmediato; si esperamos demasiado, enlentecemos los "sin modal"
                with page.expect_popup(timeout=180) as pop:
                    if verbose and idx == 1:
                        print(f"Partido {idx}: Haciendo click...", flush=True)
                    _click_target()
                popup = pop.value
                if verbose and idx == 1:
                    print(f"Partido {idx}: Popup detectado", flush=True)
            except PlaywrightTimeoutError:
                popup = None
                try:
                    if verbose and idx == 1:
                        print(f"Partido {idx}: No popup, reintentando click...", flush=True)
                    _click_target()
                    # Para el primer partido, dar más tiempo después del click
                    if idx == 1:
                        try:
                            page.wait_for_timeout(300)
                        except Exception:
                            pass
                except Exception as e:
                    if verbose:
                        print(f"Partido {idx}: IGNORADO (click falló: {type(e).__name__})", flush=True)
                    _unblock_match_navigation()
                    continue
            _unblock_match_navigation()
            
            # Para el primer partido, dar tiempo extra después del click para que el modal se abra
            if idx == 1:
                try:
                    page.wait_for_timeout(200)
                except Exception:
                    pass

            if popup is not None:
                try:
                    popup.close()
                except Exception:
                    pass
                # Si el href es de liga, igual lo contabilizamos como 0 (no hay modal accesible por click directo).
                minutes.append(0)
                if return_details:
                    details.append(
                        {
                            "minutes": 0,
                            "goals": 0,
                            "assists": 0,
                            "key_passes": 0,
                            "missed_penalties": 0,
                            "possession_recoveries": 0,
                            "yellow_cards": yellow_cards,
                            "red_cards": red_cards,
                            "suspended": False,
                            "match_href": href,
                            "match_href_modal": None,
                            "reason": "popup",
                        }
                    )
                if verbose:
                    global_match_counter += 1
                    print(f"Partido (partido {global_match_counter}): OK minutos=0 (popup/nueva pestaña)", flush=True)
                continue

            # Pausa opcional (desactivada por defecto)
            if ui and pause_on and pause_ms and idx == pause_on:
                if verbose:
                    print(f"[player-minutes] PAUSA {pause_ms}ms en Partido {idx}…", flush=True)
                try:
                    page.wait_for_timeout(pause_ms)
                except Exception:
                    pass

            def _close_ad_overlay() -> bool:
                """
                Cierra overlays de publicidad que a veces se abren al clickear el partido y bloquean el modal real.
                Devuelve True si cerró algo.
                """
                # No cerrar nada si el modal apareció (si no, podemos cerrar el propio modal con la "×").
                try:
                    if bool(page.evaluate("() => window.__cfModalSeen === true")):
                        return False
                except Exception:
                    pass
                # Botones típicos: "×" / "✕" / aria-label close
                candidates = [
                    page.locator("button[aria-label='Close']"),
                    page.locator("button[aria-label='close']"),
                    page.locator("button[aria-label='Cerrar']"),
                    page.locator("button[aria-label='cerrar']"),
                    page.locator("text=✕").first,
                    page.locator("text=×").first,
                ]
                for loc in candidates:
                    try:
                        if loc.count() > 0 and loc.first.is_visible(timeout=200):
                            loc.first.click(timeout=800)
                            return True
                    except Exception:
                        pass
                # A veces el ad muestra "Visitar sitio" (overlay visible)
                try:
                    if page.get_by_text("Visitar sitio").is_visible(timeout=200):
                        # intentar cerrar con '×' cerca
                        x = page.locator("text=×").first
                        if x.count() > 0:
                            x.click(timeout=800)
                            return True
                except Exception:
                    pass
                return False

            # --- Modal: detección rápida (para no demorarnos en partidos sin modal) ---
            # Si el card trae rating (ej: 6.6), suele ser un partido con modal/datos: esperamos un poco más.
            likely_has_modal = bool(_RATING_HINT_RE.search(label or ""))
            
            # Para el primer partido, usar timeout más largo (a veces tarda más en cargar)
            if idx == 1:
                modal_timeout_base = max(modal_quick_wait_slow_ms, 1500) if likely_has_modal else max(modal_quick_wait_fast_ms, 800)
                if verbose:
                    print(f"Partido {idx}: Usando timeout extendido para primer partido: {modal_timeout_base}ms", flush=True)
            else:
                modal_timeout_base = modal_quick_wait_slow_ms if likely_has_modal else modal_quick_wait_fast_ms

            def _modal_open_quick(timeout_ms: int) -> bool:
                """
                Verifica si el modal se abrió, esperando tanto a que se vea como a que tenga contenido.
                En modo headless, es más agresivo con las verificaciones.
                """
                try:
                    # Esperar a que el modal se vea
                    page.wait_for_function("() => window.__cfModalSeen === true", timeout=timeout_ms)
                    # Dar tiempo extra para que el contenido se cargue (más tiempo en headless)
                    extra_wait = 200 if ui else 300
                    try:
                        page.wait_for_timeout(extra_wait)
                    except Exception:
                        pass
                    # Verificar que el modal realmente tiene contenido (no solo se vio brevemente)
                    has_content = page.evaluate(
                        """() => {
                        const root = document.getElementById('modal-root');
                        if (!root) return false;
                        const txt = (root.innerText || '').trim();
                        return txt.length > 10 || (window.__cfModalLastText && window.__cfModalLastText.length > 10);
                    }"""
                    )
                    if has_content:
                        return True
                except Exception:
                    pass
                
                # Fallback más agresivo: verificar directamente si el modal está visible
                # Intentar múltiples veces con pequeños delays (el modal puede aparecer/desaparecer rápido)
                for attempt in range(3):
                    try:
                        modal_root_check = page.locator(modal_root_css).first
                        if modal_root_check.count() > 0:
                            check_timeout = 600 if not ui else 500
                            if modal_root_check.is_visible(timeout=check_timeout):
                                # Si está visible, dar tiempo para que el contenido se cargue y verificar
                                try:
                                    page.wait_for_timeout(200 if ui else 300)
                                except Exception:
                                    pass
                                # Verificar que tiene contenido y forzar captura
                                has_content_now = page.evaluate("""
() => {
  const root = document.getElementById('modal-root');
  if (!root) return false;
  const txt = (root.innerText || '').trim();
  if (txt.length > 10) {
    window.__cfModalLastText = txt;
    window.__cfModalLastHTML = root.innerHTML || "";
    window.__cfModalSeen = true;
    return true;
  }
  return false;
}
""")
                                if has_content_now:
                                    return True
                    except Exception:
                        if attempt < 2:
                            try:
                                page.wait_for_timeout(100)
                            except Exception:
                                pass
                        continue
                return False

            # 1) Si NO abrió modal rápido, recién ahí intentamos cerrar overlay y reintentar 1 vez.
            # Atajo: si el card dice "Estadísticas no disponibles", no habrá modal => contamos 0.
            if _norm(label).find("estadisticas no disponibles") >= 0:
                minutes.append(0)
                if return_details:
                    details.append(
                        {
                            "minutes": 0,
                            "goals": 0,
                            "assists": 0,
                            "key_passes": 0,
                            "missed_penalties": 0,
                            "possession_recoveries": 0,
                            "yellow_cards": yellow_cards,
                            "red_cards": red_cards,
                            "suspended": False,
                            "match_href": href,
                            "match_href_modal": None,
                            "reason": "no_stats",
                        }
                    )
                if verbose:
                    global_match_counter += 1
                    print(f"Partido (partido {global_match_counter}): OK minutos=0 (estadísticas no disponibles)", flush=True)
                continue

            modal_open = _modal_open_quick(modal_timeout_base)
            if verbose and idx == 1:
                print(f"Partido {idx}: Resultado detección modal: {modal_open}", flush=True)
            
            # Si must_open_modal es True, ser más agresivo con los reintentos
            max_retries = 5 if must_open_modal else 2
            retry_count = 0
            
            while not modal_open and retry_count < max_retries:
                retry_count += 1
                if verbose:
                    print(f"Partido {idx}: Reintento {retry_count}/{max_retries} para abrir modal...", flush=True)
                
                did_close = False
                try:
                    did_close = _close_ad_overlay()
                except Exception:
                    did_close = False
                
                # Reset completo
                try:
                    page.evaluate(
                        "() => { window.__cfModalSeen = false; window.__cfModalLastText = ''; window.__cfModalLastHTML = ''; }"
                    )
                except Exception:
                    pass
                
                # Hacer click nuevamente
                try:
                    _block_match_navigation(href)
                    _click_target()
                except Exception:
                    pass
                finally:
                    _unblock_match_navigation()
                
                # Esperar más tiempo en cada reintento si must_open_modal
                retry_timeout = modal_quick_wait_slow_ms * (2 if must_open_modal else 1) * retry_count
                if not ui and must_open_modal:
                    retry_timeout = max(retry_timeout, 2000)  # Mínimo 2 segundos en headless
                
                modal_open = _modal_open_quick(retry_timeout)
                
                if modal_open:
                    break
                
                # Si aún no se detectó, intentar verificar directamente si el modal está visible
                # Esto es especialmente importante para el primer partido que a veces falla
                if not modal_open:
                    # Para el primer partido, dar más tiempo y verificar más agresivamente
                    check_timeout = 1200 if idx == 1 else 800
                    try:
                        modal_root_check = page.locator(modal_root_css).first
                        if modal_root_check.count() > 0:
                            # Intentar múltiples veces con pequeños delays (el modal puede aparecer/desaparecer rápido)
                            for attempt in range(3):
                                try:
                                    if modal_root_check.is_visible(timeout=check_timeout // 3):
                                        if verbose:
                                            print(f"Partido {idx}: Modal detectado por verificación directa (intento {attempt+1})", flush=True)
                                        modal_open = True
                                        # Forzar captura del texto ahora que sabemos que está visible
                                        try:
                                            page.wait_for_timeout(300)  # Dar tiempo para que el contenido se cargue
                                            page.evaluate(
                                                """
() => {
  const root = document.getElementById('modal-root');
  if (root) {
    const txt = (root.innerText || '').trim();
    if (txt) {
      window.__cfModalLastText = txt;
      window.__cfModalLastHTML = root.innerHTML || "";
      window.__cfModalSeen = true;
    }
  }
}
"""
                                            )
                                        except Exception:
                                            pass
                                        break
                                except Exception:
                                    if attempt < 2:
                                        try:
                                            page.wait_for_timeout(100)
                                        except Exception:
                                            pass
                                    continue
                    except Exception:
                        pass
                    
                    # Último intento: verificar si el modal está en el DOM aunque no sea visible
                    if not modal_open and idx == 1:
                        try:
                            has_modal_in_dom = page.evaluate("""
() => {
  const root = document.getElementById('modal-root');
  if (!root) return false;
  const children = root.children;
  return children && children.length > 0;
}
""")
                            if has_modal_in_dom:
                                if verbose:
                                    print(f"Partido {idx}: Modal encontrado en DOM, forzando captura...", flush=True)
                                try:
                                    page.wait_for_timeout(400)
                                    modal_text_forced = page.evaluate("""
() => {
  const root = document.getElementById('modal-root');
  if (root) {
    const txt = (root.innerText || '').trim();
    if (txt && txt.length > 10) {
      window.__cfModalLastText = txt;
      window.__cfModalLastHTML = root.innerHTML || "";
      window.__cfModalSeen = true;
      return true;
    }
  }
  return false;
}
""")
                                    if modal_text_forced:
                                        modal_open = True
                                except Exception:
                                    pass
                        except Exception:
                            pass

            # Si el click navegó, ignoramos inmediatamente (sin esperar modal)
            try:
                page.wait_for_timeout(120)
            except Exception:
                pass
            # Solo consideramos "navegación sin modal" si intenta ir a /football/match/
            # (cambios de hash #id=... en el player_url NO cuentan como navegación)
            if page.url != before_url and "/football/match/" in page.url:
                # Si navegó a match, no tenemos modal. Como el href ya pasó el filtro de liga, contamos 0.
                minutes.append(0)
                if return_details:
                    details.append(
                        {
                            "minutes": 0,
                            "goals": 0,
                            "assists": 0,
                            "key_passes": 0,
                            "missed_penalties": 0,
                            "possession_recoveries": 0,
                            "yellow_cards": yellow_cards,
                            "red_cards": red_cards,
                            "suspended": False,
                            "match_href": href,
                            "match_href_modal": None,
                            "reason": "nav_no_modal",
                        }
                    )
                if verbose:
                    global_match_counter += 1
                    print(f"Partido (partido {global_match_counter}): OK minutos=0 (navegación sin modal)", flush=True)
                try:
                    reloads += 1
                    if reloads > max_reloads:
                        if verbose:
                            print("[player-minutes] corte por max_reloads (protección anti-loop)", flush=True)
                        break
                    page.goto(player_url, wait_until="domcontentloaded", timeout=timeout_ms)
                    _install_modal_observer()
                    try:
                        page.wait_for_timeout(600)
                    except Exception:
                        pass
                    _ensure_matches_list()
                except Exception:
                    pass
                continue

            if debug_screens and idx == 3:
                try:
                    out_dir = Path("output")
                    out_dir.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(out_dir / "after_click_partido_3.png"), full_page=True)
                    if verbose:
                        print("Screenshot: output/after_click_partido_3.png", flush=True)
                except Exception:
                    pass

            # --- Modal: confirmación mínima (si el observer no corrió, chequeo rápido de visibilidad) ---
            modal_root = page.locator(modal_root_css).first
            if not modal_open:
                try:
                    if modal_root.is_visible(timeout=350):
                        modal_open = True
                except Exception:
                    pass

            if not modal_open:
                # Si must_open_modal es True, reportar como error
                if must_open_modal:
                    if verbose:
                        print(f"Partido {idx}: ERROR - Modal requerido pero no se abrió después de {max_retries} intentos", flush=True)
                    
                    # Aún así, contar como 0 para no trabar el proceso
                    minutes.append(0)
                    if return_details:
                        details.append(
                            {
                                "minutes": 0,
                                "goals": 0,
                                "assists": 0,
                                "key_passes": 0,
                                "missed_penalties": 0,
                                "possession_recoveries": 0,
                                "yellow_cards": yellow_cards,
                                "red_cards": red_cards,
                                "suspended": False,
                                "match_href": href,
                                "match_href_modal": None,
                                "reason": "error_modal_required",
                                "card_minutes": card_minutes,
                            }
                        )
                    continue
                else:
                    # Partido oficial pero no abrió modal (flaky automation / overlay): lo contamos como 0 para no trabarnos.
                    minutes.append(0)
                    if return_details:
                        details.append(
                            {
                                "minutes": 0,
                                "goals": 0,
                                "assists": 0,
                                "key_passes": 0,
                                "missed_penalties": 0,
                                "possession_recoveries": 0,
                                "yellow_cards": yellow_cards,
                                "red_cards": red_cards,
                                "suspended": False,
                                "match_href": href,
                                "match_href_modal": None,
                                "reason": "no_modal",
                            }
                        )
                    if verbose:
                        global_match_counter += 1
                        print(f"Partido (partido {global_match_counter}): OK minutos=0 (no abrió modal)", flush=True)
                    continue

            if verbose:
                print(f"Partido {idx}: MODAL ABIERTO", flush=True)

            # Regla de oficialidad por LINK REAL del modal ("Datos del partido"):
            # incluso si el <a> del listado no trae el slug de competición, el footer del modal sí lo trae.
            # Si NO contiene league/liga/first-division/primera-division, lo ignoramos aunque haya modal.
            modal_match_href = None
            try:
                # Primero por texto (más estable)
                lnk = modal_root.get_by_role("link", name=re.compile(r"datos del partido|match data|match details", re.I)).first
                if lnk.count() > 0:
                    modal_match_href = lnk.get_attribute("href")
            except Exception:
                modal_match_href = None
            if not modal_match_href:
                try:
                    lnk2 = modal_root.locator("css=a[href*='/football/match/']").first
                    if lnk2.count() > 0:
                        modal_match_href = lnk2.get_attribute("href")
                except Exception:
                    modal_match_href = None

            if modal_match_href and not _is_officialish_href(modal_match_href):
                if verbose:
                    print(
                        f"Partido {idx}: IGNORADO (modal href no liga) href='{modal_match_href[:120]}'",
                        flush=True,
                    )
                # cerrar modal y seguir
                closed = False
                try:
                    btn = page.locator(f"xpath={close_modal_xpath}").first
                    if btn.count() > 0:
                        btn.click(timeout=1200)
                        closed = True
                except Exception:
                    closed = False
                if not closed:
                    try:
                        page.keyboard.press("Escape")
                    except Exception:
                        pass
                try:
                    page.locator(modal_root_css).wait_for(state="hidden", timeout=2500)
                except Exception:
                    try:
                        page.mouse.click(10, 10)
                    except Exception:
                        pass
                continue

            # Debug offline: guardar HTML del modal-root (para inspeccionar sin DevTools)
            modal_text = ""
            # Siempre intentar capturar texto del modal (aunque debug_screens=false) para fallbacks robustos.
            try:
                modal_text = str(page.evaluate("() => window.__cfModalLastText || ''")).strip()
            except Exception:
                modal_text = ""
            if not modal_text:
                try:
                    modal_text = (modal_root.inner_text(timeout=1200) or "").strip()
                except Exception:
                    modal_text = ""

            modal_html = ""
            try:
                modal_html = str(page.evaluate("() => window.__cfModalLastHTML || ''")).strip()
            except Exception:
                modal_html = ""
            if not modal_html:
                try:
                    modal_html = (modal_root.inner_html(timeout=1200) or "").strip()
                except Exception:
                    modal_html = ""

            # Equipo del jugador en este partido: tomarlo desde el logo del header del modal.
            # El XPath fijo varía entre modales; usamos el primer logo de equipo dentro del modal que apunte a /football/team/.
            player_team_id = None
            try:
                # Usar JS para evitar timeouts cuando el locator está vacío (Playwright puede esperar y fallar).
                href_team = str(
                    page.evaluate(
                        """
() => {
  const root = document.getElementById('modal-root');
  if (!root) return '';
  // Preferir el link del header (logo del equipo del jugador)
  const a1 = root.querySelector("a[class*='header_logo_container'][href*='/football/team/']");
  const a2 = root.querySelector("a[href*='/football/team/']");
  const a = a1 || a2;
  return a ? (a.getAttribute('href') || '') : '';
}
"""
                    )
                ).strip()
                if href_team:
                    player_team_id = _competitor_id_from_team_href(href_team)
                if not player_team_id:
                    img_src = str(
                        page.evaluate(
                            """
() => {
  const root = document.getElementById('modal-root');
  if (!root) return '';
  const img =
    root.querySelector("a[class*='header_logo_container'] img[src*='/Competitors/']") ||
    root.querySelector("a[href*='/football/team/'] img[src*='/Competitors/']");
  return img ? (img.getAttribute('src') || '') : '';
}
"""
                        )
                    ).strip()
                    if img_src:
                        player_team_id = _competitor_id_from_img_src(img_src)
                if verbose and not player_team_id:
                    print(f"[player-minutes] WARN: no pude inferir player_team_id (href='{href_team}')", flush=True)
            except Exception:
                player_team_id = None
            # Fallback final: parsear desde HTML del modal (capturado por observer), incluso si el DOM se cerró rápido.
            if not player_team_id:
                try:
                    player_team_id = _competitor_id_from_modal_html(modal_html)
                except Exception:
                    player_team_id = None

            # Marcador del partido desde la tabla (card del listado): logos + goles.
            card_team1_id = None
            card_team2_id = None
            card_g1 = None
            card_g2 = None
            try:
                card_team1_id, card_team2_id, card_g1, card_g2 = _extract_score_from_card(card)
            except Exception:
                pass

            goals_conceded = None
            goals_for_team = None
            goals_against_team = None
            if player_team_id and card_team1_id and card_team2_id and card_g1 is not None and card_g2 is not None:
                if player_team_id == card_team1_id:
                    goals_for_team = int(card_g1)
                    goals_against_team = int(card_g2)
                elif player_team_id == card_team2_id:
                    goals_for_team = int(card_g2)
                    goals_against_team = int(card_g1)
                if goals_against_team is not None:
                    goals_conceded = int(goals_against_team)
            if debug_screens:
                try:
                    out_dir = Path("output")
                    out_dir.mkdir(parents=True, exist_ok=True)
                    # Preferimos el snapshot capturado por el observer (puede haber cerrado ya).
                    html = str(page.evaluate("() => window.__cfModalLastHTML || ''")).strip()
                    if not html:
                        html = (modal_root.inner_html(timeout=1200) or "").strip()
                    if not modal_text:
                        try:
                            modal_text = (modal_root.inner_text(timeout=1200) or "").strip()
                        except Exception:
                            pass
                    (out_dir / f"modal_partido_{idx}.html").write_text(html, encoding="utf-8")
                    (out_dir / f"modal_partido_{idx}.txt").write_text(modal_text, encoding="utf-8")
                    if verbose:
                        print(f"Partido {idx}: dump=output/modal_partido_{idx}.html", flush=True)
                except Exception:
                    pass

            # --- Minutos: primero XPath exacto, luego fallback por texto del modal ---
            minutes_val = None
            try:
                txt = (page.locator(f"xpath={minutes_xpath}").first.text_content(timeout=1200) or "").strip()
                minutes_val = _parse_minutes(txt)
                if verbose and minutes_val is not None:
                    print(f"[player-minutes] Minutos extraídos por XPath: {minutes_val}", flush=True)
            except Exception:
                minutes_val = None

            # Fallback 1: buscar por label dentro del modal-root (más robusto que XPath)
            if minutes_val is None:
                try:
                    # buscamos el label "Minutos jugados" y parseamos cualquier patrón "NN'"
                    label = modal_root.get_by_text(re.compile(r"minutos\s+jugados", re.I)).first
                    if label.count() > 0:
                        # intentamos texto del contenedor completo
                        t = (modal_root.inner_text(timeout=1200) or "").strip()
                        minutes_val = _parse_minutes_from_modal_text(t)
                        if verbose and minutes_val is not None:
                            print(f"[player-minutes] Minutos extraídos por label: {minutes_val}", flush=True)
                except Exception:
                    pass

            # Fallback 2: si el modal abrió y cerró, intentamos con el último texto capturado por observer
            if minutes_val is None:
                try:
                    if not modal_text:
                        modal_text = (modal_root.inner_text(timeout=1200) or "").strip()
                except Exception:
                    modal_text = ""
                if not modal_text:
                    try:
                        modal_text = str(page.evaluate("() => window.__cfModalLastText || ''")).strip()
                    except Exception:
                        modal_text = ""
                
                if modal_text:
                    minutes_val = _parse_minutes_from_modal_text(modal_text)
                    if verbose and minutes_val is not None:
                        print(f"[player-minutes] Minutos extraídos por modal_text: {minutes_val}", flush=True)
                    if minutes_val is None:
                        minutes_val = _parse_minutes_from_modal_label(modal_text)
                        if verbose and minutes_val is not None:
                            print(f"[player-minutes] Minutos extraídos por modal_label: {minutes_val}", flush=True)
                    
                    # Fallback adicional: buscar cualquier número seguido de apóstrofe en el texto completo
                    if minutes_val is None:
                        # Buscar patrón más flexible: cualquier número de 1-3 dígitos seguido de apóstrofe o espacio
                        flexible_match = re.search(r"(\d{1,3})[''′]\s*$|(\d{1,3})\s*min", modal_text, re.IGNORECASE)
                        if flexible_match:
                            minutes_val = int(flexible_match.group(1) or flexible_match.group(2))
                            if 0 <= minutes_val <= 130:
                                if verbose:
                                    print(f"[player-minutes] Minutos extraídos por patrón flexible: {minutes_val}", flush=True)
                            else:
                                minutes_val = None
                    
                    # Último fallback: buscar el primer número de 1-3 dígitos que esté cerca de "minuto" o "jugado"
                    if minutes_val is None:
                        context_match = re.search(r"(?:minuto|jugado)[^0-9]{0,20}(\d{1,3})|(\d{1,3})[^0-9]{0,20}(?:minuto|jugado)", modal_text, re.IGNORECASE)
                        if context_match:
                            minutes_val = int(context_match.group(1) or context_match.group(2))
                            if 0 <= minutes_val <= 130:
                                if verbose:
                                    print(f"[player-minutes] Minutos extraídos por contexto: {minutes_val}", flush=True)
                            else:
                                minutes_val = None
                
                if minutes_val is None and verbose:
                    # Debug: mostrar un fragmento del texto del modal para diagnóstico
                    preview = modal_text[:200] if modal_text else "(sin texto)"
                    print(f"[player-minutes] WARN: No se pudieron extraer minutos. Preview del modal: {preview}", flush=True)

            # --- Stats adicionales (goles/asistencias/pases claves) ---
            goals_val = 0
            assists_val = 0
            key_passes_val = 0
            missed_penalties_val = 0
            saves_val = 0
            penalties_saved_val = 0
            possession_recoveries_val = 0
            if minutes_val is not None:
                pos_norm = (position or "").upper().strip()
                
                # Para porteros, NO extraer goles/asistencias (solo saves/penalties_saved)
                # Para otros jugadores, extraer goles/asistencias normalmente
                if pos_norm != "POR":
                    # Goles/Asistencias: primero por "top stat cards" (más estable, mismo estilo que Min).
                    try:
                        v = _extract_top_stat_card(modal_root, "Goles")
                        if v is not None:
                            goals_val = max(0, int(v))
                    except Exception:
                        pass
                    try:
                        v = _extract_top_stat_card(modal_root, "Asistencias")
                        if v is not None:
                            assists_val = max(0, int(v))
                    except Exception:
                        pass

                    # Luego por XPaths (por si el layout no usa cards estándar).
                    try:
                        # XPaths son ABSOLUTOS (arrancan en //*[@id='modal-root']...), así que hay que evaluarlos desde page.
                        if goals_val == 0:
                            gtxt = (page.locator(f"xpath={goals_xpath_field}").first.text_content(timeout=900) or "").strip()
                            v = _parse_int(gtxt)
                            if v is not None:
                                goals_val = max(0, int(v))
                    except Exception:
                        pass
                    try:
                        if assists_val == 0:
                            atxt = (page.locator(f"xpath={assists_xpath_field}").first.text_content(timeout=900) or "").strip()
                            v = _parse_int(atxt)
                            if v is not None:
                                assists_val = max(0, int(v))
                    except Exception:
                        pass

                    # Variante B: validar label y leer valor (algunas veces el label/value están invertidos)
                    try:
                        if goals_val == 0:
                            glab = (page.locator(f"xpath={goals_label_xpath}").first.text_content(timeout=650) or "").strip()
                            if _norm(glab) == _norm("Goles"):
                                gval = (page.locator(f"xpath={goals_value_xpath}").first.text_content(timeout=650) or "").strip()
                                v = _parse_int(gval)
                                if v is not None:
                                    goals_val = max(0, int(v))
                    except Exception:
                        pass

                    # Variante C: full XPath (valor) reportado por el user
                    try:
                        if goals_val == 0:
                            gval2 = (page.locator(f"xpath={goals_full_xpath_value}").first.text_content(timeout=650) or "").strip()
                            v = _parse_int(gval2)
                            if v is not None:
                                goals_val = max(0, int(v))
                    except Exception:
                        pass
                    try:
                        if assists_val == 0:
                            alab = (page.locator(f"xpath={assists_label_xpath}").first.text_content(timeout=650) or "").strip()
                            if _norm(alab) == _norm("Asistencias"):
                                aval = (page.locator(f"xpath={assists_value_xpath}").first.text_content(timeout=650) or "").strip()
                                v = _parse_int(aval)
                                if v is not None:
                                    assists_val = max(0, int(v))
                    except Exception:
                        pass

                    # Fallback extra por texto del modal (mismo estilo que minutos / "Pases claves"):
                    # "Goles\n1" y "Asistencias\n0"
                    try:
                        if goals_val == 0:
                            gv = _extract_value_after_label(modal_text or "", re.compile(r"^goles$", re.I))
                            if gv is not None:
                                goals_val = max(0, int(gv))
                    except Exception:
                        pass
                    try:
                        if assists_val == 0:
                            av = _extract_value_after_label(modal_text or "", re.compile(r"^asistencias$", re.I))
                            if av is not None:
                                assists_val = max(0, int(av))
                    except Exception:
                        pass
                    # Variante invertida (valor antes del label): "1\nGoles"
                    try:
                        if goals_val == 0:
                            gv = _extract_value_before_label(modal_text or "", re.compile(r"^goles$", re.I))
                            if gv is not None:
                                goals_val = max(0, int(gv))
                    except Exception:
                        pass
                    try:
                        if assists_val == 0:
                            av = _extract_value_before_label(modal_text or "", re.compile(r"^asistencias$", re.I))
                            if av is not None:
                                assists_val = max(0, int(av))
                    except Exception:
                        pass

                # --- Portero: leer labels de las top stat cards para determinar qué estadística es cada una
                # Estructura: div[1] = minutos, div[2] = (1a=valor, 1b=label), div[3] = (2a=valor, 2b=label)
                if pos_norm == "POR":
                    # Inicializar todas las estadísticas a 0
                    goals_val = 0
                    assists_val = 0
                    saves_val = 0
                    penalties_saved_val = 0
                    
                    try:
                        # Leer 1b (label de la primera card)
                        label_1b_xpath = "//*[@id='modal-root']/div/div[2]/div/div[2]/div[1]/div[2]/div[2]/div[2]/div[3]"
                        value_1a_xpath = "//*[@id='modal-root']/div/div[2]/div/div[2]/div[1]/div[2]/div[2]/div[2]/div[2]"
                        
                        label_1b_locator = modal_root.locator(f"xpath={label_1b_xpath}").first
                        if label_1b_locator.count() > 0:
                            label_1b_text = (label_1b_locator.inner_text(timeout=500) or "").strip().lower()
                            value_1a_locator = modal_root.locator(f"xpath={value_1a_xpath}").first
                            if value_1a_locator.count() > 0:
                                value_1a_text = (value_1a_locator.inner_text(timeout=500) or "").strip()
                                value_1a = _parse_int(value_1a_text)
                                
                                if value_1a is not None:
                                    # Asignar según el label
                                    if "salvadas" in label_1b_text:
                                        saves_val = max(0, int(value_1a))
                                    elif "goles" in label_1b_text and "recibidos" not in label_1b_text:
                                        # Goles puede venir como "3(1Pen)", tomar solo el primer número
                                        goals_val = max(0, int(value_1a))
                                    elif "asistencias" in label_1b_text:
                                        assists_val = max(0, int(value_1a))
                                    elif "penales atajados" in label_1b_text or "penal atajado" in label_1b_text:
                                        # Penales atajados puede venir como "1/2", _parse_int ya toma solo el numerador
                                        penalties_saved_val = max(0, int(value_1a))
                                    # "Goles recibidos" no se asigna aquí (se calcula después desde el marcador)
                    except Exception:
                        pass
                    
                    try:
                        # Leer 2b (label de la segunda card)
                        label_2b_xpath = "//*[@id='modal-root']/div/div[2]/div/div[2]/div[1]/div[2]/div[2]/div[3]/div[3]"
                        value_2a_xpath = "//*[@id='modal-root']/div/div[2]/div/div[2]/div[1]/div[2]/div[2]/div[3]/div[2]"
                        
                        label_2b_locator = modal_root.locator(f"xpath={label_2b_xpath}").first
                        if label_2b_locator.count() > 0:
                            label_2b_text = (label_2b_locator.inner_text(timeout=500) or "").strip().lower()
                            value_2a_locator = modal_root.locator(f"xpath={value_2a_xpath}").first
                            if value_2a_locator.count() > 0:
                                value_2a_text = (value_2a_locator.inner_text(timeout=500) or "").strip()
                                value_2a = _parse_int(value_2a_text)
                                
                                if value_2a is not None:
                                    # Asignar según el label
                                    if "salvadas" in label_2b_text:
                                        saves_val = max(0, int(value_2a))
                                    elif "goles" in label_2b_text and "recibidos" not in label_2b_text:
                                        # Goles puede venir como "3(1Pen)", tomar solo el primer número
                                        goals_val = max(0, int(value_2a))
                                    elif "asistencias" in label_2b_text:
                                        assists_val = max(0, int(value_2a))
                                    elif "penales atajados" in label_2b_text or "penal atajado" in label_2b_text:
                                        # Penales atajados puede venir como "1/2", _parse_int ya toma solo el numerador
                                        penalties_saved_val = max(0, int(value_2a))
                                    # "Goles recibidos" no se asigna aquí (se calcula después desde el marcador)
                    except Exception:
                        pass
                    
                    # Fallback: si no se encontró con XPaths específicos, intentar con métodos anteriores
                    if saves_val == 0:
                        try:
                            sv = _extract_top_stat_card(modal_root, "Salvadas")
                            if sv is None and modal_html:
                                sv = _extract_top_stat_card_from_html(modal_html, "Salvadas")
                            if sv is not None:
                                saves_val = max(0, int(sv))
                        except Exception:
                            pass
                    # Fallback por texto del modal
                    if saves_val == 0:
                        try:
                            sv_txt = _extract_value_after_label(modal_text or "", re.compile(r"^salvadas$", re.I))
                            if sv_txt is None:
                                sv_txt = _extract_value_before_label(modal_text or "", re.compile(r"^salvadas$", re.I))
                            if sv_txt is not None:
                                saves_val = max(0, int(sv_txt))
                        except Exception:
                            pass
                    
                    if penalties_saved_val == 0:
                        try:
                            ps = _extract_top_stat_card(modal_root, "Penales atajados")
                            if ps is None and modal_html:
                                ps = _extract_top_stat_card_from_html(modal_html, "Penales atajados")
                            if ps is not None:
                                penalties_saved_val = max(0, int(ps))
                            else:
                                ps_txt = _extract_value_after_label(modal_text or "", re.compile(r"^penales\s+atajados$", re.I))
                                if ps_txt is None:
                                    ps_txt = _extract_value_before_label(modal_text or "", re.compile(r"^penales\s+atajados$", re.I))
                                if ps_txt is not None:
                                    penalties_saved_val = max(0, int(ps_txt))
                        except Exception:
                            pass

                # Penal fallado: suele venir en tabla label/value (ej: "Penal fallado" -> "1")
                try:
                    mp = _extract_gk_stat(modal_root, "Penal fallado")
                    if mp is not None:
                        missed_penalties_val = max(0, int(mp))
                except Exception:
                    missed_penalties_val = 0
                # Fallback por texto del modal (puede venir como "Penal fallado\n1" o "1\nPenal fallado")
                try:
                    if missed_penalties_val == 0:
                        v = _extract_value_after_label(modal_text or "", re.compile(r"^penal\s+fallado$", re.I))
                        if v is not None:
                            missed_penalties_val = max(0, int(v))
                except Exception:
                    pass
                try:
                    if missed_penalties_val == 0:
                        v = _extract_value_before_label(modal_text or "", re.compile(r"^penal\s+fallado$", re.I))
                        if v is not None:
                            missed_penalties_val = max(0, int(v))
                except Exception:
                    pass

                # Pases claves: buscar en texto del modal (suele venir como "Pases claves\\nN")
                try:
                    if not modal_text:
                        modal_text = (modal_root.inner_text(timeout=1200) or "").strip()
                except Exception:
                    pass
                try:
                    kp = _extract_value_after_label(modal_text or "", re.compile(r"^pases\s+claves$", re.I))
                    if kp is not None:
                        key_passes_val = max(0, int(kp))
                except Exception:
                    key_passes_val = 0

                # Recuperación de la posesión: varios labels posibles según versión de 365scores
                try:
                    _PR_LABELS = [
                        "Recuperación de la posesión",
                        "Recuperaciones",
                        "Recuperación de posesión",
                        "Recuperación",
                        "Ball recoveries",
                        "Recoveries",
                    ]
                    pr = None
                    for _lbl in _PR_LABELS:
                        try:
                            pr = _extract_list_stat(modal_root, _lbl)
                        except Exception as _e_ls:
                            if verbose:
                                print(f"[player-minutes] _extract_list_stat({_lbl!r}) excepción: {_e_ls}", flush=True)
                        if pr is not None:
                            break
                    if pr is None:
                        # Asegurar que tenemos el texto del modal
                        if not modal_text:
                            try:
                                modal_text = (modal_root.inner_text(timeout=1500) or "").strip()
                            except Exception:
                                pass
                        # Debug: imprimir texto completo del modal en verbose (primer partido)
                        if verbose:
                            print(f"[player-minutes] modal_text (primeros 600 chars):\n{(modal_text or '')[:600]}", flush=True)
                        # Fallback por texto del modal (después/antes del label)
                        _PR_RES = [
                            re.compile(r"recuperaci[oó]n\s+de\s+la\s+posesi[oó]n", re.I),
                            re.compile(r"recuperaci[oó]n\s+de\s+posesi[oó]n", re.I),
                            re.compile(r"^recuperaciones?$", re.I),
                            re.compile(r"^recuperaci[oó]n$", re.I),
                        ]
                        for _re in _PR_RES:
                            try:
                                pr = _extract_value_after_label(modal_text or "", _re)
                                if pr is None:
                                    pr = _extract_value_before_label(modal_text or "", _re)
                            except Exception as _e_re:
                                if verbose:
                                    print(f"[player-minutes] regex fallback excepción: {_e_re}", flush=True)
                            if pr is not None:
                                break
                    if pr is not None:
                        possession_recoveries_val = max(0, int(pr))
                        if verbose:
                            print(f"[player-minutes] possession_recoveries encontrado: {pr}", flush=True)
                    else:
                        # Debug: mostrar qué líneas del modal contienen "recup" para identificar el label real
                        _recup_lines = [ln.strip() for ln in (modal_text or "").splitlines()
                                        if "recup" in ln.lower() or "recov" in ln.lower()]
                        if _recup_lines:
                            print(f"[player-minutes] recuperación no parseada. Líneas relevantes del modal: {_recup_lines[:5]}", flush=True)
                        else:
                            print("[player-minutes] recuperación: no se encontró ninguna línea con 'recup'/'recov' en el modal", flush=True)
                except Exception as _e_pr:
                    possession_recoveries_val = 0
                    if verbose:
                        print(f"[player-minutes] excepción en bloque possession_recoveries: {_e_pr}", flush=True)

            if minutes_val is not None:
                minutes.append(minutes_val)
                if return_details:
                    details.append(
                        {
                            "minutes": int(minutes_val),
                            "goals": int(goals_val),
                            "assists": int(assists_val),
                            "key_passes": int(key_passes_val),
                            "missed_penalties": int(missed_penalties_val),
                            "saves": int(saves_val),
                            "penalties_saved": int(penalties_saved_val),
                            "possession_recoveries": int(possession_recoveries_val),
                            "yellow_cards": yellow_cards,
                            "red_cards": red_cards,
                            "suspended": False,
                            "player_team_id": player_team_id,
                            "score_team1_id": card_team1_id,
                            "score_team2_id": card_team2_id,
                            "score_team1_goals": card_g1,
                            "score_team2_goals": card_g2,
                            "goals_conceded": goals_conceded,
                            "match_href": href,
                            "match_href_modal": modal_match_href,
                            "reason": "modal",
                        }
                    )
                if verbose:
                    global_match_counter += 1
                    print(
                        f"Partido (partido {global_match_counter}): OK minutos={minutes_val} goles={goals_val} asist={assists_val} kp={key_passes_val} mp={missed_penalties_val} sv={saves_val} ps={penalties_saved_val} gc={goals_conceded}",
                        flush=True,
                    )
            else:
                # Si abrió modal pero no logramos leer minutos, contamos 0 (evita perder el partido oficial).
                minutes.append(0)
                if return_details:
                    details.append(
                        {
                            "minutes": 0,
                            "goals": int(goals_val),
                            "assists": int(assists_val),
                            "key_passes": int(key_passes_val),
                            "missed_penalties": int(missed_penalties_val),
                            "saves": int(saves_val),
                            "penalties_saved": int(penalties_saved_val),
                            "possession_recoveries": int(possession_recoveries_val),
                            "yellow_cards": yellow_cards,
                            "red_cards": red_cards,
                            "suspended": False,
                            "match_href": href,
                            "match_href_modal": modal_match_href,
                            "reason": "modal_no_minutes",
                        }
                    )
                if verbose:
                    global_match_counter += 1
                    print(
                        f"Partido (partido {global_match_counter}): OK minutos=0 (modal sin minutos) goles={goals_val} asist={assists_val} kp={key_passes_val} mp={missed_penalties_val}",
                        flush=True,
                    )
                if debug_screens:
                    try:
                        out_dir = Path("output")
                        out_dir.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=str(out_dir / f"modal_open_partido_{idx}.png"), full_page=True)
                        print(f"Partido {idx}: screenshot=output/modal_open_partido_{idx}.png", flush=True)
                    except Exception:
                        pass

            # cerrar modal
            closed = False
            try:
                btn = page.locator(f"xpath={close_modal_xpath}").first
                if btn.count() > 0:
                    btn.click(timeout=1200)
                    closed = True
            except Exception:
                closed = False
            if not closed:
                try:
                    page.keyboard.press("Escape")
                except Exception:
                    pass
            try:
                page.locator(modal_root_css).wait_for(state="hidden", timeout=2500)
            except Exception:
                # click afuera
                try:
                    page.mouse.click(10, 10)
                except Exception:
                    pass
            
            # Procesar dropdown de partidos adicionales (ej: "No jugó en x partidos")
            try:
                dropdown_matches = _process_dropdown_matches(a)
                if len(dropdown_matches) > 0:
                    if verbose:
                        print(f"[player-minutes] Procesando {len(dropdown_matches)} partidos del dropdown...", flush=True)
                    for dropdown_idx, dropdown_match in enumerate(dropdown_matches):
                        dropdown_href = dropdown_match.get("href")
                        dropdown_card = dropdown_match.get("card")
                        dropdown_anchor = dropdown_match.get("anchor")
                        if not dropdown_href or not dropdown_card:
                            continue
                        # Procesar cada partido del dropdown como si fuera un partido normal
                        # (pero sin abrir modal, ya que son partidos donde no jugó = 0 minutos)
                        try:
                            dropdown_label = (dropdown_card.inner_text(timeout=500) or "").strip()
                        except Exception:
                            dropdown_label = ""
                        # Estos partidos del dropdown son donde no jugó, así que siempre 0 minutos
                        minutes.append(0)
                        if return_details:
                            details.append(
                                {
                                    "minutes": 0,
                                    "goals": 0,
                                    "assists": 0,
                                    "key_passes": 0,
                                    "missed_penalties": 0,
                                    "saves": 0,
                                    "penalties_saved": 0,
                                    "possession_recoveries": 0,
                                    "yellow_cards": 0,
                                    "red_cards": 0,
                                    "suspended": False,
                                    "match_href": dropdown_href,
                                    "match_href_modal": None,
                                    "reason": "dropdown_no_jugo",
                                }
                            )
                        if verbose:
                            print(f"Partido {idx} (dropdown {dropdown_idx+1}): OK minutos=0 (no jugó)", flush=True)
                        # Si ya alcanzamos el límite, salir
                        if len(minutes) >= limit:
                            break
            except Exception as e:
                if verbose:
                    print(f"[player-minutes] Error procesando dropdown: {type(e).__name__}", flush=True)

        browser.close()

    return details if return_details else minutes


def scrape_player_last30_minutes_by_name(
    *,
    standings_url: str,
    team_name: str,
    player_name: str,
    headless: bool,
    timeout_ms: int,
    limit: int = 30,
) -> dict[str, Any]:
    team_url = resolve_team_url_from_standings(
        standings_url=standings_url, team_name=team_name, headless=headless, timeout_ms=timeout_ms
    )
    player_url = resolve_player_url_from_team_squad(
        team_url=team_url, player_name=player_name, headless=headless, timeout_ms=timeout_ms
    )
    mins = scrape_last_match_minutes(
        player_url=player_url, limit=limit, headless=headless, timeout_ms=timeout_ms, player_name=player_name
    )
    return {
        "team_url": team_url,
        "player_url": player_url,
        "player_name": player_name,
        "team_name": team_name,
        "minutes": mins,
        "count": len(mins),
    }

