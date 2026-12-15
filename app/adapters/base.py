"""Interfaccia comune delle piattaforme.

Per aggiungerne una (es. Wallapop): crea adapters/wallapop.py con una sottoclasse di
BaseAdapter decorata con @register. Viene caricata automaticamente, compare nelle
impostazioni e nelle ricerche, e lo scheduler la gestisce senza altre modifiche.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx

from .. import config
from ..http import (AdapterError, AuthRequiredError, BlockedError, RateLimiter,  # noqa: F401  (riesportati)
                    SearchError, fetch)


@dataclass
class Listing:
    platform: str
    external_id: str
    title: str
    price: float | None
    url: str
    currency: str = "EUR"
    image_url: str | None = None
    location: str | None = None
    published_at: str | None = None


@dataclass
class Query:
    keywords: str
    category: str = ""            # chiave generica (vedi categories.py)
    location: str = ""            # città, coordinate o slug: ogni adapter lo interpreta (vedi geo.py)
    radius_km: int | None = None
    min_price: float | None = None
    max_price: float | None = None
    limit: int = 40

    @classmethod
    def from_search(cls, s: dict) -> "Query":
        return cls(keywords=s["keywords"], category=s["category"], location=s["location"], radius_km=s.get("radius_km"),
                   min_price=s["min_price"], max_price=s["max_price"])


class BaseAdapter(ABC):
    name = ""                      # id tecnico: "subito"
    label = ""                     # nome mostrato: "Subito.it"
    official = False               # True se usa un'API ufficiale
    default_interval_min = 15      # intervallo di default tra due controlli della stessa ricerca
    min_interval_min = 5           # minimo consentito (protezione anti-ban)
    min_request_gap = 3.0          # secondi minimi tra due richieste HTTP verso il sito
    notes = ""                     # nota mostrata nelle impostazioni
    default_enabled = True         # False = parte disattivata finché non la attivi tu (piattaforme a rischio)
    supports_login = False         # True = serve un accesso interattivo (vedi login())

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None
        self.limiter = RateLimiter(self.min_request_gap)

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=20, follow_redirects=True)
        return self._client

    def browser_headers(self) -> dict:
        return {"User-Agent": config.get("user_agent"), "Accept-Language": "it-IT,it;q=0.9,en;q=0.5"}

    async def request(self, method: str, url: str, **kw) -> httpx.Response:
        return await fetch(self.client, self.limiter, self.name, method, url, **kw)

    def configured(self) -> bool:
        """False se mancano credenziali: la piattaforma viene saltata senza errori."""
        return True

    login_status = ""              # testo mostrato in dashboard durante/dopo il login

    async def login(self) -> None:
        raise NotImplementedError

    async def logout(self) -> None:
        raise NotImplementedError

    @abstractmethod
    async def search(self, q: Query) -> list[Listing]:
        """Restituisce gli annunci più recenti per la query. Solleva AdapterError/BlockedError."""

    async def aclose(self) -> None:
        if self._client:
            await self._client.aclose()
