"""Notifica toast nativa di Windows 10/11 (compare sul PC che esegue Radar Usato)."""
import asyncio
import hashlib
import time

import httpx

from .. import paths, windows
from . import fmt_disc, fmt_price
from .telegram import NotifyError


async def _image(url: str | None):
    """Scarica la miniatura in locale (i toast desktop leggono meglio i file locali). Mai bloccante."""
    if not url:
        return None
    cache = paths.data_dir() / "toast-cache"
    cache.mkdir(exist_ok=True)
    now = time.time()
    for f in cache.glob("*"):                                   # pulizia: file più vecchi di 1 giorno
        if now - f.stat().st_mtime > 86400:
            f.unlink(missing_ok=True)
    dest = cache / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".jpg")
    if dest.exists():
        return dest
    try:
        async with httpx.AsyncClient(timeout=8, follow_redirects=True) as c:
            r = await c.get(url)
        if r.status_code == 200 and len(r.content) < 3_000_000:
            dest.write_bytes(r.content)
            return dest
    except httpx.HTTPError:
        pass
    return None


def lines_for(a: dict) -> list[str]:
    price = fmt_price(a["price"], a["currency"])
    if a.get("discount_pct") is not None and a.get("market_price"):
        price += f"  ({fmt_disc(a['discount_pct'])} vs mercato {fmt_price(a['market_price'], a['currency'])})"
    where = " - ".join(x for x in (a.get("location"), a.get("platform_label")) if x)
    return [price, where]


async def send(alert: dict) -> None:
    if not windows.IS_WIN:
        raise NotifyError("Le notifiche toast funzionano solo su Windows")
    img = await _image(alert.get("image_url"))
    try:
        await asyncio.to_thread(windows.show_toast, alert["title"], lines_for(alert), alert.get("url"), img)
    except Exception as e:  # noqa: BLE001
        raise NotifyError(f"toast fallito: {e}")
