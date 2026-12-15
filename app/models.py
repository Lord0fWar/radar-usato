"""Schemi di validazione dell'API."""
from pydantic import BaseModel, Field


class SearchIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    keywords: str = Field(min_length=1, max_length=200)
    include_terms: str = ""                 # termini obbligatori nel titolo (separati da virgola)
    exclude_terms: str = ""                 # parole da escludere (separate da virgola)
    category: str = ""
    location: str = ""                      # città ("Roma"), coordinate ("41.9,12.5") o, per Subito, "lazio/roma"
    radius_km: int | None = Field(None, ge=1, le=500)   # usato dove la piattaforma lo supporta (Wallapop)
    min_price: float | None = Field(None, ge=0)
    max_price: float | None = Field(None, ge=0)
    deal_discount_pct: float | None = Field(None, gt=0, le=95)
    median_days: int = Field(30, ge=1, le=365)
    platforms: list[str] = []
    intervals: dict[str, int] = {}          # override per piattaforma, minuti
    channels: list[str] = ["telegram"]
    enabled: bool = True


class PlatformIn(BaseModel):
    enabled: bool | None = None
    interval: int | None = Field(None, ge=1, le=1440)


class SettingsIn(BaseModel):
    values: dict[str, str]


class ToggleIn(BaseModel):
    value: bool
