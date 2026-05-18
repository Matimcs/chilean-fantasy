"""
Corrección masiva de nombres de jugadores.
Visita la página de cada jugador en 365scores, extrae el nombre completo del h1,
y actualiza player_name en el JSON si es diferente al almacenado.
NO renombra los archivos para evitar duplicados.

Uso:
    python fix_player_names.py              # solo jugadores sin acentos / con errores
    python fix_player_names.py --all        # todos los jugadores
    python fix_player_names.py --dry-run    # muestra cambios sin aplicarlos
    python fix_player_names.py --retry      # solo reintenta los que fallaron la vez anterior
"""
import argparse
import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

PLAYERS_DIR = Path(__file__).parent / "output" / "players"
ERRORS_FILE  = Path(__file__).parent / "output" / "fix_names_errors.json"
HEADLESS = True


def _has_special_chars(name: str) -> bool:
    """True si el nombre tiene caracteres especiales VÁLIDOS (acentos reales).
    Excluye U+FFFD (carácter de reemplazo) que indica corrupción."""
    return any(ord(c) > 127 and c != "�" for c in name)


def _needs_fix(name: str) -> bool:
    """True si el nombre necesita corrección: sin acentos, tiene U+FFFD, o está abreviado."""
    has_replacement = "�" in name
    is_abbreviated  = bool(re.match(r"^[A-Za-z]\.", name.strip()))
    return has_replacement or is_abbreviated or not _has_special_chars(name)


def _extract_name_from_page(page, url: str) -> str | None:
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
    except Exception:
        return None

    try:
        page.wait_for_load_state("networkidle", timeout=6000)
    except Exception:
        pass

    for css in (
        "h1[class*='competitor_name']",
        "h1[class*='competitorName']",
        "h1[class*='player']",
        "div[class*='competitor_name'] h1",
        "div[class*='competitorName'] h1",
        "h1",
    ):
        try:
            el = page.locator(f"css={css}").first
            if el.count() > 0:
                el.wait_for(state="visible", timeout=5000)
                txt = (el.inner_text(timeout=5000) or "").strip()
                if txt and len(txt) > 2 and "365" not in txt and "�" not in txt:
                    return txt
        except Exception:
            pass

    # Fallback: título de la página
    try:
        title = page.title() or ""
        name = re.split(r"\s*[\|\-–]\s*", title)[0].strip()
        if name and len(name) > 2 and "365" not in name and "score" not in name.lower() and "�" not in name:
            return name
    except Exception:
        pass

    return None


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser()
    parser.add_argument("--all",     action="store_true", help="Procesar todos los jugadores")
    parser.add_argument("--dry-run", action="store_true", help="Solo mostrar cambios sin guardar")
    parser.add_argument("--retry",   action="store_true", help="Reintentar solo los que fallaron antes")
    args = parser.parse_args()

    all_files = sorted(PLAYERS_DIR.glob("*.json"))

    # ── Cargar candidatos ──────────────────────────────────────────────────────
    if args.retry:
        # Leer lista de fallos de la ejecución anterior
        if not ERRORS_FILE.exists():
            print("No hay archivo de errores previos. Ejecuta sin --retry primero.")
            return
        error_ids = set(json.loads(ERRORS_FILE.read_text(encoding="utf-8")))
        print(f"Reintentando {len(error_ids)} jugadores fallidos anteriores...")
    else:
        error_ids = None

    candidates = []
    for f in all_files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        pid  = d.get("player_id")
        name = d.get("player_name", "")
        url  = d.get("player_url", "")
        if not url:
            continue
        if error_ids is not None:
            if pid in error_ids:
                candidates.append((f, d, name, url, pid))
        elif args.all or _needs_fix(name):
            candidates.append((f, d, name, url, pid))

    print(f"Jugadores a revisar: {len(candidates)}")
    if args.dry_run:
        print("MODO DRY-RUN: no se guardarán cambios\n")

    changed   = 0
    unchanged = 0
    failed    = 0
    failed_ids = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=HEADLESS)
        page    = browser.new_page()

        for i, (f, data, old_name, url, pid) in enumerate(candidates, 1):
            print(f"[{i}/{len(candidates)}] {old_name}", end=" ... ", flush=True)

            new_name = _extract_name_from_page(page, url)

            if not new_name:
                print("ERROR: no se pudo extraer nombre")
                failed += 1
                failed_ids.append(pid)
                continue

            if new_name == old_name:
                print("sin cambio")
                unchanged += 1
                continue

            print(f'"{old_name}" -> "{new_name}"')

            if not args.dry_run:
                data["player_name"] = new_name
                f.write_text(
                    json.dumps(data, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            changed += 1

        browser.close()

    # ── Guardar / limpiar archivo de errores ───────────────────────────────────
    if not args.dry_run:
        if failed_ids:
            ERRORS_FILE.write_text(
                json.dumps(failed_ids, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            print(f"\nIDs fallidos guardados en: {ERRORS_FILE.name}")
        elif ERRORS_FILE.exists():
            ERRORS_FILE.unlink()   # todos resueltos, limpiar
            print("\nArchivo de errores eliminado (todos resueltos).")

    print(f"\nResultado: {changed} actualizados · {unchanged} sin cambio · {failed} fallidos.")
    if failed_ids:
        print(f"Para reintentar los {failed} fallidos: python fix_player_names.py --retry")
    if args.dry_run and changed > 0:
        print("(dry-run: ejecutar sin --dry-run para aplicar los cambios)")


if __name__ == "__main__":
    main()
