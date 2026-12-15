"""Stima del prezzo di mercato: mediana dei prezzi degli annunci simili recenti.
La mediana (non la media) è robusta ai prezzi "civetta" da 1 € e agli outlier."""
from statistics import median

MIN_SAMPLE = 5  # sotto questa soglia la stima non è affidabile e non si calcola lo sconto


def estimate(sample: list[float], min_sample: int = MIN_SAMPLE) -> float | None:
    xs = [p for p in sample if p and p > 0]
    return round(median(xs), 2) if len(xs) >= min_sample else None


def discount_pct(price: float | None, market: float | None) -> float | None:
    """Positivo = più economico del mercato."""
    if price is None or not market:
        return None
    return round((market - price) / market * 100, 1)
