"""Subito.it — NON ufficiale. Scarica la pagina dei risultati (ordinata per data) ed estrae il JSON
Next.js incorporato (<script id="__NEXT_DATA__">). Il parser cerca gli annunci ricorsivamente invece di
seguire un percorso fisso, così resiste a piccoli cambi di struttura. Se Subito cambia layout o attiva
protezioni anti-bot l'errore compare nei log e nelle impostazioni (vedi README, sezione Limiti)."""
import json
import re
from urllib.parse import urlencode

from .. import categories, geo
from ..http import dump
from . import register
from .base import AdapterError, BaseAdapter, BlockedError, Listing, Query, SearchError

_NEXT = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
_ANTIBOT = ("captcha", "datadome", "pardon our interruption", "access denied")


def _walk(o):
    """Genera tutti i dict che sembrano annunci (hanno 'subject' e 'urls')."""
    if isinstance(o, dict):
        if "subject" in o and "urls" in o:
            yield o
            return
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


def _feature(item: dict, uri: str) -> dict | None:
    feats = item.get("features")
    f = None
    if isinstance(feats, dict):
        f = feats.get(uri)
    elif isinstance(feats, list):
        f = next((x for x in feats if isinstance(x, dict) and x.get("uri") == uri), None)
    vals = (f or {}).get("values") or []
    return vals[0] if vals else None


def _price(item: dict) -> float | None:
    v = _feature(item, "/price")
    if not v:
        return None
    try:
        return float(str(v["key"]))             # "key" è il numero pulito, es. "450"
    except (KeyError, ValueError):
        pass
    s = str(v.get("value", "")).replace("€", "").strip()   # "1.200 €" -> formato italiano
    try:
        return float(s.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def _image(item: dict) -> str | None:
    for img in item.get("images") or []:
        scales = img.get("scale") or []
        if scales:
            s = scales[-1]
            return s.get("secureuri") or s.get("uri")
        if img.get("cdnBaseUrl"):
            return img["cdnBaseUrl"]
    return None


def _location(item: dict) -> str | None:
    geo = item.get("geo") or {}
    town = (geo.get("town") or {}).get("value") or (geo.get("city") or {}).get("value")
    prov = (geo.get("city") or {}).get("shortName")
    if town and prov and town != prov:
        return f"{town} ({prov})"
    return town or (geo.get("region") or {}).get("value")


def _ext_id(item: dict, url: str) -> str | None:
    urn = str(item.get("urn", ""))
    if urn.startswith("id:ad:"):
        return urn.split(":")[2]
    m = re.search(r"-(\d+)\.htm", url)
    return m.group(1) if m else None


def parse_page(html: str) -> list[Listing]:
    m = _NEXT.search(html)
    if not m:
        low = html[:5000].lower()
        if any(k in low for k in _ANTIBOT):
            raise BlockedError("Subito ha mostrato una pagina anti-bot/captcha")
        raise AdapterError("dati Next.js non trovati: il layout di Subito potrebbe essere cambiato")
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError as e:
        raise AdapterError(f"JSON di Subito non valido: {e}")
    out, seen = [], set()
    for it in _walk(data):
        if (it.get("type") or {}).get("key") == "u":     # "cercasi": non è una vendita
            continue
        url = (it.get("urls") or {}).get("default", "")
        ext = _ext_id(it, url)
        if not ext or ext in seen or not url:
            continue
        seen.add(ext)
        out.append(Listing(
            platform="subito", external_id=ext, title=str(it.get("subject", "")), price=_price(it), url=url,
            image_url=_image(it), location=_location(it),
            published_at=(it.get("dates") or {}).get("display_iso8601"),
        ))
    return out


@register
class SubitoAdapter(BaseAdapter):
    name = "subito"
    label = "Subito.it"
    default_interval_min = 15
    min_interval_min = 5
    min_request_gap = 6.0
    notes = "Non ufficiale (scraping). Area: città (provincia intera), regione o regione/provincia. Raggio non supportato."

    @staticmethod
    def _area(location: str) -> list[str]:
        """«Roma» -> [lazio, roma]; «lazio» -> [lazio]; «lazio/roma» invariato."""
        loc = (location or "").strip("/ ").lower()
        if "/" in loc:
            return [p for p in loc.split("/") if p]
        if place := geo.resolve(loc):
            return [place.region, place.prov] if place.region else []
        return [geo.slugify(loc)] if loc else []

    def build_url(self, q: Query) -> tuple[str, dict]:
        parts = self._area(q.location)
        region = parts[0] if parts else "italia"
        cat = categories.for_platform(q.category, "subito") or "usato"
        path = f"https://www.subito.it/annunci-{region}/vendita/{cat}/" + "".join(f"{p}/" for p in parts[1:])
        params = {"q": q.keywords, "order": "datedesc"}
        if q.min_price is not None:
            params["ps"] = f"{q.min_price:g}"
        if q.max_price is not None:
            params["pe"] = f"{q.max_price:g}"
        return path, params

    async def search(self, q: Query) -> list[Listing]:
        url, params = self.build_url(q)
        r = await self.request("GET", url + "?" + urlencode(params), headers={
            **self.browser_headers(), "Accept": "text/html,application/xhtml+xml"})
        dump(self.name, r.text)
        if r.status_code in (401, 403):
            raise BlockedError(f"Subito ha negato l'accesso (HTTP {r.status_code})")
        if r.status_code == 404:
            raise SearchError("pagina non trovata: controlla categoria e area della ricerca")
        if r.status_code != 200:
            raise AdapterError(f"Subito HTTP {r.status_code}")
        return parse_page(r.text)[: q.limit]
