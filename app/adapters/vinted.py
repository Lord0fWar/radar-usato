"""Vinted — NON ufficiale. L'endpoint JSON del catalogo richiede il cookie di sessione anonima che il sito
assegna alla prima visita: lo otteniamo dalla home e lo riusiamo (e rinnoviamo se scade).
Vinted ha protezioni anti-bot: possono rispondere 403 anche con richieste sensibili. In quel caso
lo scheduler mette la piattaforma in pausa con backoff (vedi README). La lista non include la località."""
import re
from datetime import datetime, timezone

from ..http import dump
from . import register
from .base import AdapterError, BaseAdapter, BlockedError, Listing, Query

BASE = "https://www.vinted.it"


def _price(p) -> float | None:
    if isinstance(p, dict):
        p = p.get("amount")
    try:
        return float(str(p).replace(",", "."))
    except (TypeError, ValueError):
        return None


def parse_items(data: dict) -> list[Listing]:
    out = []
    for it in data.get("items", []):
        photo = it.get("photo") or {}
        ts = (photo.get("high_resolution") or {}).get("timestamp")
        url = it.get("url") or ""
        if url.startswith("/"):
            url = BASE + url
        price = _price(it.get("price"))
        cur = (it.get("price") or {}).get("currency_code") if isinstance(it.get("price"), dict) else None
        extra = ", ".join(x for x in (it.get("brand_title"), it.get("size_title")) if x)
        out.append(Listing(
            platform="vinted", external_id=str(it["id"]),
            title=it.get("title", "") + (f" [{extra}]" if extra else ""),
            price=price, currency=cur or it.get("currency") or "EUR", url=url or f"{BASE}/items/{it['id']}",
            image_url=photo.get("url"), location=None,
            published_at=datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds") if ts else None,
        ))
    return out


@register
class VintedAdapter(BaseAdapter):
    name = "vinted"
    label = "Vinted"
    default_interval_min = 20
    min_interval_min = 10
    min_request_gap = 8.0
    notes = "Non ufficiale. Ignora categoria e area (filtra solo per parole chiave e prezzo)."

    async def _bootstrap(self) -> None:
        r = await self.request("GET", BASE + "/", headers={**self.browser_headers(), "Accept": "text/html"})
        if r.status_code in (403, 429) or re.search(r"datadome|captcha", r.text[:4000], re.I):
            raise BlockedError(f"Vinted blocca la sessione iniziale (HTTP {r.status_code})")

    async def search(self, q: Query) -> list[Listing]:
        if not self.client.cookies:
            await self._bootstrap()
        params = {"search_text": q.keywords, "order": "newest_first", "per_page": str(min(q.limit, 48)), "page": "1"}
        if q.min_price is not None:
            params["price_from"] = f"{q.min_price:g}"
        if q.max_price is not None:
            params["price_to"] = f"{q.max_price:g}"
        headers = {**self.browser_headers(), "Accept": "application/json, text/plain, */*", "Referer": BASE + "/catalog"}
        for attempt in (1, 2):
            r = await self.request("GET", BASE + "/api/v2/catalog/items", params=params, headers=headers)
            if r.status_code == 401 and attempt == 1:     # sessione scaduta: rinnova il cookie e riprova una volta
                self.client.cookies.clear()
                await self._bootstrap()
                continue
            break
        dump(self.name, r.text, "json")
        if r.status_code in (401, 403):
            raise BlockedError(f"Vinted ha negato l'accesso (HTTP {r.status_code})")
        if r.status_code != 200:
            raise AdapterError(f"Vinted HTTP {r.status_code}")
        try:
            return parse_items(r.json())[: q.limit]
        except ValueError:
            raise AdapterError("risposta di Vinted non in formato JSON")
