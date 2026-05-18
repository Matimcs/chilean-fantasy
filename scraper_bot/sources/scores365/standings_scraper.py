from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError


@dataclass(frozen=True)
class StandingRow:
    rank: int
    name: str
    logo_url: str | None
    played: int | None
    goals: str | None
    goal_diff: str | None
    points: int | None
    wins: int | None
    draws: int | None
    losses: int | None
    next_opponent_logo_url: str | None


def _load_xpaths() -> dict[str, Any]:
    p = Path(__file__).with_name("xpaths_standings.yaml")
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def _text_or_none(locator) -> str | None:
    try:
        t = locator.text_content()
        if t is None:
            return None
        t = t.strip()
        return t if t else None
    except Exception:
        return None


def _attr_or_none(locator, attr: str) -> str | None:
    try:
        v = locator.get_attribute(attr)
        if v is None:
            return None
        v = v.strip()
        return v if v else None
    except Exception:
        return None


def _int_or_none(s: str | None) -> int | None:
    if s is None:
        return None
    try:
        return int(s)
    except ValueError:
        return None


def scrape_standings(
    *,
    url: str,
    headless: bool,
    timeout_ms: int,
    as_of: date | None,
) -> dict[str, Any]:
    """
    Scrapea tabla de posiciones desde 365Scores usando Playwright (XPath).
    No implementa bypass de anti-bot; es para testing.
    """
    x = _load_xpaths()
    table_xpath = x["table"]["table_xpath"]
    rows_xpath = x["table"]["rows_xpath"]
    rel = x["row_fields_relative"]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(
            locale="es-CL",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36",
        )
        page = context.new_page()

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            # Esperar tabla
            page.locator(f"xpath={table_xpath}").wait_for(state="visible", timeout=timeout_ms)
        except PlaywrightTimeoutError as e:
            browser.close()
            raise RuntimeError(
                "No se encontró la tabla (timeout). Puede que el sitio bloquee headless o cambió el DOM."
            ) from e

        rows = page.locator(f"xpath={rows_xpath}")
        count = rows.count()

        out_rows: list[StandingRow] = []
        for i in range(count):
            tr = rows.nth(i)
            # Filtrar filas que no tienen suficientes celdas
            if tr.locator("xpath=./td").count() < 7:
                continue

            name = _text_or_none(tr.locator(f"xpath={rel['name']}")) or ""
            if not name:
                continue

            rank = _int_or_none(_text_or_none(tr.locator(f"xpath={rel['position']}"))) or (
                len(out_rows) + 1
            )
            logo = _attr_or_none(tr.locator(f"xpath={rel['logo']}"), "src")
            played = _int_or_none(_text_or_none(tr.locator(f"xpath={rel['played']}")))
            goals = _text_or_none(
                tr.locator(f"xpath={rel['goals']}")
            )  # suele venir "GF:GA" o similar
            gd = _text_or_none(tr.locator(f"xpath={rel['goal_diff']}"))
            pts = _int_or_none(_text_or_none(tr.locator(f"xpath={rel['points']}")))
            wins = _int_or_none(_text_or_none(tr.locator(f"xpath={rel['wins']}")))
            draws = _int_or_none(_text_or_none(tr.locator(f"xpath={rel['draws']}")))
            losses = _int_or_none(_text_or_none(tr.locator(f"xpath={rel['losses']}")))
            next_logo = _attr_or_none(tr.locator(f"xpath={rel['next_opponent_logo']}"), "src")

            out_rows.append(
                StandingRow(
                    rank=rank,
                    name=name,
                    logo_url=logo,
                    played=played,
                    goals=goals,
                    goal_diff=gd,
                    points=pts,
                    wins=wins,
                    draws=draws,
                    losses=losses,
                    next_opponent_logo_url=next_logo,
                )
            )

        browser.close()

    return {
        "source": "365scores",
        "url": url,
        "as_of": (as_of.isoformat() if as_of else None),
        "standings": [r.__dict__ for r in sorted(out_rows, key=lambda r: r.rank)],
        "count": len(out_rows),
    }

