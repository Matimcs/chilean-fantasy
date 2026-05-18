from __future__ import annotations

import json
import time
from typing import Any

from playwright.sync_api import sync_playwright  # noqa: F401 (keeps deps aligned)


def post_json(
    *,
    base_url: str,
    admin_key: str,
    path: str,
    payload: dict[str, Any],
    retries: int = 3,
    backoff_seconds: float = 1.0,
) -> dict[str, Any]:
    """
    Envía el JSON al backend (admin ingest). Usamos urllib para evitar deps extra.
    """
    import urllib.request
    import urllib.error

    url = base_url.rstrip("/") + path
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    last_err: Exception | None = None

    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(
                url,
                data=data,
                method="POST",
                headers={
                    "Content-Type": "application/json; charset=utf-8",
                    "X-Admin-Key": admin_key,
                },
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read().decode("utf-8")
                return json.loads(body) if body else {"ok": True}
        except urllib.error.HTTPError as e:
            # Mostrar body del error (si existe) para debug rápido
            try:
                details = e.read().decode("utf-8")
            except Exception:
                details = ""
            last_err = RuntimeError(
                f"HTTP {e.code} al enviar al backend. Body: {details[:1500]}"
            )
        except Exception as e:
            last_err = e

        if attempt < retries:
            time.sleep(backoff_seconds * attempt)

    raise last_err or RuntimeError("Falló el POST al backend por un error desconocido.")

