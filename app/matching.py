"""Filtri locali sul titolo: i siti non rispettano sempre le esclusioni, quindi si rifà il controllo qui."""
import re
import unicodedata


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def split_terms(s: str) -> list[str]:
    return [t for t in (norm(p).strip() for p in re.split(r"[,\n;]", s or "")) if t]


def _has(text: str, term: str) -> bool:
    # confine di parola: "rotto" non deve scattare su "corrotto"
    return re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text) is not None


def matches(search: dict, listing) -> bool:
    title = norm(listing.title)
    if any(_has(title, t) for t in split_terms(search["exclude_terms"])):
        return False
    if not all(_has(title, t) for t in split_terms(search["include_terms"])):
        return False
    if listing.price is None:
        # senza prezzo non si può né stimare lo sconto né rispettare il budget
        return False
    if search["max_price"] is not None and listing.price > search["max_price"]:
        return False
    if search["min_price"] is not None and listing.price < search["min_price"]:
        return False
    return True
