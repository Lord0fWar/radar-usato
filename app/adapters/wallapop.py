"""Wallapop (Italia: it.wallapop.com) — NON ufficiale. Usa l'API JSON che il sito stesso interroga.
Supporta posizione + raggio (parametri latitudine/longitudine/distanza). L'API non è documentata e può
cambiare o bloccare senza preavviso: in tal caso la piattaforma va in pausa con backoff e l'errore è visibile."""
from datetime import datetime, timezone

from .. import geo
from ..http import dump
from . import register
from .base import AdapterError, BaseAdapter, BlockedError, Listing, Query

URL = "https://api.wallapop.com/api/v3/search"
SITE = "https://it.wallapop.com"


def _walk(o):
    """Annunci = dict con 'web_slug' e 'title' (resiste a cambi nel percorso JSON)."""
    if isinstance(o, dict):
        if "web_slug" in o and "title" in o:
            yield o
            return
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


def _ts(v) -> str | None:
    try:
        n = float(v)
        n = n / 1000 if n > 1e11 else n          # millisecondi o secondi
        return datetime.fromtimestamp(n, timezone.utc).isoformat(timespec="seconds")
    except (TypeError, ValueError):
        return v if isinstance(v, str) else None


def parse(data: dict) -> list[Listing]:
    out, seen = [], set()
    for it in _walk(data):
        iid = str(it.get("id") or it["web_slug"])
        if iid in seen:
            continue
        seen.add(iid)
        p = it.get("price")
        cur = it.get("currency")
        if isinstance(p, dict):
            cur = p.get("currency") or cur
            p = p.get("amount")
        try:
            price = float(p)
        except (TypeError, ValueError):
            price = None
        loc = it.get("location") or {}
        where = ", ".join(x for x in (loc.get("city"), loc.get("postal_code")) if x) or None
        imgs = it.get("images") or []
        urls = (imgs[0].get("urls") if imgs and isinstance(imgs[0], dict) else None) or {}
        img = urls.get("big") or urls.get("medium") or urls.get("small") or (it.get("image") or {}).get("original")
        out.append(Listing(
            platform="wallapop", external_id=iid, title=str(it.get("title", "")), price=price,
            currency=cur or "EUR", url=f"{SITE}/item/{it['web_slug']}", image_url=img, location=where,
            published_at=_ts(it.get("created_at") or it.get("creation_date") or it.get("modified_at"))))
    return out


@register
class WallapopAdapter(BaseAdapter):
    name = "wallapop"
    label = "Wallapop"
    default_interval_min = 20
    min_interval_min = 10
    min_request_gap = 8.0
    notes = "Non ufficiale. Area: città o «lat,lon» + raggio in km. Ignora la categoria (solo parola chiave)."

    async def search(self, q: Query) -> list[Listing]:
        params = {"source": "search_box", "keywords": q.keywords, "order_by": "newest"}
        if place := geo.resolve(q.location):
            params["latitude"], params["longitude"] = f"{place.lat:.5f}", f"{place.lon:.5f}"
            if q.radius_km:
                params["distance_in_km"] = str(q.radius_km)
        if q.min_price is not None:
            params["min_sale_price"] = f"{q.min_price:g}"
        if q.max_price is not None:
            params["max_sale_price"] = f"{q.max_price:g}"
        r = await self.request("GET", URL, params=params, headers={
            **self.browser_headers(), "Accept": "application/json, text/plain, */*",
            "Origin": SITE, "Referer": SITE + "/", "X-DeviceOS": "0", "X-Platform": "web"})
        dump(self.name, r.text, "json")
        if r.status_code in (401, 403):
            raise BlockedError(f"Wallapop ha negato l'accesso (HTTP {r.status_code})")
        if r.status_code != 200:
            raise AdapterError(f"Wallapop HTTP {r.status_code}")
        try:
            return parse(r.json())[: q.limit]
        except ValueError:
            raise AdapterError("risposta di Wallapop non in formato JSON")
