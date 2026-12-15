"""eBay — API UFFICIALE Browse API (OAuth2 client-credentials, gratuita).
Doc: https://developer.ebay.com/api-docs/buy/browse/resources/item_summary/methods/search
"""
import time

from .. import categories, config
from . import register
from .base import AdapterError, BaseAdapter, BlockedError, Listing, Query

TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
SEARCH_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"


@register
class EbayAdapter(BaseAdapter):
    name = "ebay"
    label = "eBay"
    official = True
    default_interval_min = 10
    min_interval_min = 2
    min_request_gap = 1.0
    notes = "API ufficiale. Richiede Client ID e Client Secret (vedi README)."

    def __init__(self) -> None:
        super().__init__()
        self._token: str | None = None
        self._token_exp = 0.0

    def configured(self) -> bool:
        return bool(config.get("ebay_client_id") and config.get("ebay_client_secret"))

    async def _get_token(self) -> str:
        if self._token and time.time() < self._token_exp - 60:
            return self._token
        r = await self.request(
            "POST", TOKEN_URL,
            auth=(config.get("ebay_client_id"), config.get("ebay_client_secret")),
            data={"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"},
        )
        if r.status_code != 200:
            raise AdapterError(f"autenticazione eBay fallita (HTTP {r.status_code}): controlla Client ID/Secret "
                               f"e di usare le chiavi Production. {r.text[:200]}")
        j = r.json()
        self._token = j["access_token"]
        self._token_exp = time.time() + int(j.get("expires_in", 7200))
        return self._token

    def _filters(self, q: Query) -> str:
        f = []
        if q.min_price is not None or q.max_price is not None:
            lo = "" if q.min_price is None else f"{q.min_price:g}"
            hi = "" if q.max_price is None else f"{q.max_price:g}"
            f.append(f"price:[{lo}..{hi}]")
            f.append("priceCurrency:EUR")
        if c := config.get("ebay_item_country"):
            f.append(f"itemLocationCountry:{c}")
        if c := config.get("ebay_conditions"):
            f.append(f"conditions:{{{c}}}")
        if c := config.get("ebay_buying_options"):
            f.append(f"buyingOptions:{{{c}}}")
        return ",".join(f)

    async def search(self, q: Query) -> list[Listing]:
        token = await self._get_token()
        params = {"q": q.keywords, "sort": "newlyListed", "limit": str(min(q.limit, 50))}
        if cat := categories.for_platform(q.category, "ebay"):
            params["category_ids"] = cat
        if flt := self._filters(q):
            params["filter"] = flt
        r = await self.request("GET", SEARCH_URL, params=params, headers={
            "Authorization": f"Bearer {token}",
            "X-EBAY-C-MARKETPLACE-ID": config.get("ebay_marketplace"),
            "User-Agent": "RadarUsato/1.0 (self-hosted)",
        })
        if r.status_code == 401:
            self._token = None
            raise AdapterError("token eBay rifiutato (riprovo al prossimo giro)")
        if r.status_code == 403:
            raise BlockedError(f"eBay ha negato l'accesso (HTTP 403): {r.text[:200]}")
        if r.status_code != 200:
            raise AdapterError(f"eBay HTTP {r.status_code}: {r.text[:300]}")
        return [x for x in map(self._parse, r.json().get("itemSummaries", [])) if x]

    @staticmethod
    def _parse(it: dict) -> Listing | None:
        try:
            price = float(it["price"]["value"])
            cur = it["price"].get("currency", "EUR")
        except (KeyError, ValueError, TypeError):
            return None
        loc = it.get("itemLocation") or {}
        where = ", ".join(x for x in (loc.get("city"), loc.get("postalCode"), loc.get("country")) if x)
        return Listing(
            platform="ebay", external_id=it["itemId"], title=it.get("title", ""), price=price, currency=cur,
            url=it.get("itemWebUrl", ""), image_url=(it.get("image") or {}).get("imageUrl"),
            location=where or None, published_at=it.get("itemCreationDate"),
        )
