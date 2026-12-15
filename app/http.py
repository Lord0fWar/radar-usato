"""Client HTTP "educato": rate limiting per piattaforma, backoff esponenziale con jitter,
rispetto di Retry-After. Gli errori diventano AdapterError con un messaggio leggibile."""
import asyncio
import logging
import os
import random
import time
from pathlib import Path

import httpx

log = logging.getLogger("radar.http")


class AdapterError(Exception):
    """Errore generico di una piattaforma (rete, layout cambiato, risposta inattesa)."""


class BlockedError(AdapterError):
    """La piattaforma ci sta bloccando (403, captcha, anti-bot): serve una pausa lunga."""


class SearchError(AdapterError):
    """Problema della singola ricerca (es. slug inesistente): non mette in pausa la piattaforma."""


class AuthRequiredError(AdapterError):
    """Serve un nuovo accesso (es. sessione Facebook scaduta): la piattaforma resta ferma finché non lo rifai."""


class RateLimiter:
    """Distanzia le richieste verso lo stesso sito di almeno `gap` secondi."""

    def __init__(self, gap: float) -> None:
        self.gap = gap
        self._last = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            delay = self._last + self.gap - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            self._last = time.monotonic()


async def fetch(client: httpx.AsyncClient, limiter: RateLimiter, platform: str,
                method: str, url: str, *, retries: int = 3, **kw) -> httpx.Response:
    """Ritenta su errori di rete, 429 e 5xx con backoff 3s, 6s, 12s... (+jitter).
    401/403/404 e simili vengono restituiti all'adapter, che sa cosa significano."""
    last = "errore sconosciuto"
    for attempt in range(retries + 1):
        await limiter.wait()
        wait = None
        try:
            r = await client.request(method, url, **kw)
        except httpx.HTTPError as e:
            last = f"errore di rete ({e.__class__.__name__})"
        else:
            if r.status_code != 429 and r.status_code < 500:
                return r
            last = f"HTTP {r.status_code}"
            ra = r.headers.get("retry-after", "")
            if ra.isdigit():
                wait = min(int(ra), 120)
        if attempt == retries:
            break
        delay = wait or min(3 * 2 ** attempt, 60) + random.uniform(0, 1.5)
        log.warning("[%s] %s, nuovo tentativo tra %.0fs (%d/%d)", platform, last, delay, attempt + 1, retries)
        await asyncio.sleep(delay)
    raise AdapterError(f"{last} dopo {retries + 1} tentativi")


def dump(platform: str, text: str, ext: str = "html") -> None:
    """Con DEBUG_DUMP=1 salva l'ultima risposta grezza: utile quando un sito cambia layout."""
    if os.environ.get("DEBUG_DUMP") != "1":
        return
    from . import paths
    d = paths.data_dir() / "debug"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{platform}.{ext}").write_text(text, encoding="utf-8")
