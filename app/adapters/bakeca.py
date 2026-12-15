"""Bakeca.it — NON ufficiale. Le pagine dei risultati incorporano dati strutturati schema.org (JSON-LD) per
ogni annuncio (nome, prezzo, località, data): li leggiamo da lì. URL osservati:
  https://{citta}.bakeca.it/annunci/{sezione}?keyword=...   e   https://www.bakeca.it/annunci/{sezione}/luogo/{regione}/?keyword=...
Bakeca è dietro Cloudflare: da un IP domestico di solito risponde, da server/datacenter spesso no.
Sezione verificata: telefonia-accessori. Per le altre categorie si cerca in tutto il sito."""
import hashlib
import html as htmllib
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlencode, urljoin

from .. import categories, geo, matching
from ..http import dump
from . import register
from .base import AdapterError, BaseAdapter, BlockedError, Listing, Query, SearchError

_LD = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I)
_A = re.compile(r'<a\s[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', re.S | re.I)
_TAGS = re.compile(r"<[^>]+>")
_BLOCK = ("just a moment", "cf-chl", "attention required", "cloudflare")


def _nodes(o):
    """Nodi schema.org che descrivono un annuncio: hanno 'name' e 'offers'."""
    if isinstance(o, dict):
        if "name" in o and "offers" in o:
            yield o
            return
        for v in o.values():
            yield from _nodes(v)
    elif isinstance(o, list):
        for v in o:
            yield from _nodes(v)


def _first(x):
    return x[0] if isinstance(x, list) and x else x


def _anchors(page: str, base: str) -> list[tuple[str, str]]:
    out = []
    for href, inner in _A.findall(page):
        text = matching.norm(htmllib.unescape(_TAGS.sub(" ", inner)))
        if text:
            out.append((matching.norm(text), urljoin(base, htmllib.unescape(href))))
    return out


def parse_page(page: str, base: str = "https://www.bakeca.it/") -> list[Listing]:
    nodes = []
    for m in _LD.finditer(page):
        try:
            nodes.extend(_nodes(json.loads(htmllib.unescape(m.group(1)) if "&quot;" in m.group(1) else m.group(1))))
        except json.JSONDecodeError:
            continue
    if not nodes:
        if any(k in page[:6000].lower() for k in _BLOCK):
            raise BlockedError("Bakeca ha mostrato la pagina di verifica di Cloudflare")
        raise AdapterError("nessun annuncio strutturato trovato: il layout di Bakeca potrebbe essere cambiato")
    anchors = None
    out, seen, no_url = [], set(), 0
    for n in nodes:
        offers = _first(n.get("offers")) or {}
        title = str(n.get("name", "")).strip()
        url = n.get("url") or n.get("@id") or offers.get("url")
        if not url:                                        # ripiego: cerca il link dal titolo
            anchors = anchors if anchors is not None else _anchors(page, base)
            key = matching.norm(title)[:40]
            url = next((h for t, h in anchors if key and key in t), None)
        if not url:
            no_url += 1
            continue
        url = urljoin(base, url)
        ext = str(n.get("productID") or hashlib.sha1(url.encode()).hexdigest()[:16])
        if ext in seen:
            continue
        seen.add(ext)
        try:
            price = float(str(offers.get("price")).replace(",", "."))
        except ValueError:
            price = None
        addr = ((offers.get("areaServed") or {}).get("address") or {})
        img = _first(n.get("image"))
        out.append(Listing(
            platform="bakeca", external_id=ext, title=title, price=price, url=url,
            currency=offers.get("priceCurrency") or "EUR",
            image_url=img.get("url") if isinstance(img, dict) else img,
            location=addr.get("addressLocality"), published_at=offers.get("availabilityStarts")))
    if not out and no_url:
        raise AdapterError("annunci trovati ma senza link: il layout di Bakeca potrebbe essere cambiato")
    return out


@register
class BakecaAdapter(BaseAdapter):
    name = "bakeca"
    label = "Bakeca"
    default_interval_min = 20
    min_interval_min = 10
    min_request_gap = 8.0
    notes = "Non ufficiale. Area: città (sottodominio) o regione. Il prezzo si filtra in locale. Include anche i negozi."

    def build_url(self, q: Query) -> tuple[str, dict]:
        section = categories.for_platform(q.category, "bakeca")
        path = f"/annunci/{section}" if section else "/annunci"
        place = geo.resolve(q.location)
        if place and place.region:
            url = f"https://{geo.slugify(place.name)}.bakeca.it{path}/"
        elif q.location and geo.is_region(q.location):
            url = f"https://www.bakeca.it{path}/luogo/{geo.slugify(q.location)}/"
        else:
            url = f"https://www.bakeca.it{path}/"
        return url, {"keyword": q.keywords}

    async def search(self, q: Query) -> list[Listing]:
        url, params = self.build_url(q)
        r = await self.request("GET", url + "?" + urlencode(params), headers={
            **self.browser_headers(), "Accept": "text/html,application/xhtml+xml"})
        dump(self.name, r.text)
        if r.status_code in (401, 403):
            raise BlockedError(f"Bakeca ha negato l'accesso (HTTP {r.status_code})")
        if r.status_code == 404:
            raise SearchError("pagina non trovata: controlla città/categoria della ricerca")
        if r.status_code != 200:
            raise AdapterError(f"Bakeca HTTP {r.status_code}")
        return parse_page(r.text, str(r.url))[: q.limit]
