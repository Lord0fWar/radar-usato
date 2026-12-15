"""Capoluoghi italiani: nome -> regione, slug provincia, coordinate. Serve a tradurre una sola «città»
inserita dall'utente nei parametri di ogni piattaforma (path di Subito, sottodominio di Bakeca,
latitudine/longitudine di Wallapop). Coordinate approssimate: bastano per ricerche con raggio."""
import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Place:
    name: str
    region: str          # slug regione (vuoto se sono coordinate libere)
    prov: str            # slug provincia/città per gli URL
    lat: float
    lon: float


_DATA = {
    "abruzzo": [("L'Aquila", 42.35, 13.40), ("Teramo", 42.66, 13.70), ("Pescara", 42.46, 14.21), ("Chieti", 42.35, 14.17)],
    "basilicata": [("Potenza", 40.64, 15.80), ("Matera", 40.67, 16.60)],
    "calabria": [("Catanzaro", 38.91, 16.59), ("Cosenza", 39.30, 16.25), ("Crotone", 39.08, 17.12),
                 ("Reggio Calabria", 38.11, 15.65), ("Vibo Valentia", 38.68, 16.10)],
    "campania": [("Napoli", 40.85, 14.27), ("Salerno", 40.68, 14.77), ("Caserta", 41.07, 14.33),
                 ("Avellino", 40.91, 14.79), ("Benevento", 41.13, 14.78)],
    "emilia-romagna": [("Bologna", 44.49, 11.34), ("Modena", 44.65, 10.93), ("Parma", 44.80, 10.33),
                       ("Reggio Emilia", 44.70, 10.63), ("Piacenza", 45.05, 9.69), ("Ferrara", 44.84, 11.62),
                       ("Ravenna", 44.42, 12.20), ("Forlì", 44.22, 12.04), ("Rimini", 44.06, 12.57)],
    "friuli-venezia-giulia": [("Trieste", 45.65, 13.78), ("Udine", 46.06, 13.24), ("Pordenone", 45.96, 12.66),
                              ("Gorizia", 45.94, 13.62)],
    "lazio": [("Roma", 41.90, 12.50), ("Latina", 41.47, 12.90), ("Frosinone", 41.64, 13.34),
              ("Viterbo", 42.42, 12.11), ("Rieti", 42.40, 12.86)],
    "liguria": [("Genova", 44.41, 8.93), ("La Spezia", 44.10, 9.82), ("Savona", 44.31, 8.48), ("Imperia", 43.89, 8.03)],
    "lombardia": [("Milano", 45.46, 9.19), ("Bergamo", 45.70, 9.67), ("Brescia", 45.54, 10.22), ("Como", 45.81, 9.09),
                  ("Cremona", 45.13, 10.02), ("Lecco", 45.86, 9.40), ("Lodi", 45.31, 9.50), ("Mantova", 45.16, 10.79),
                  ("Monza", 45.58, 9.27), ("Pavia", 45.19, 9.16), ("Sondrio", 46.17, 9.87), ("Varese", 45.82, 8.83)],
    "marche": [("Ancona", 43.62, 13.52), ("Ascoli Piceno", 42.85, 13.58), ("Fermo", 43.16, 13.72),
               ("Macerata", 43.30, 13.45), ("Pesaro", 43.91, 12.91)],
    "molise": [("Campobasso", 41.56, 14.66), ("Isernia", 41.59, 14.23)],
    "piemonte": [("Torino", 45.07, 7.69), ("Alessandria", 44.91, 8.61), ("Asti", 44.90, 8.21), ("Biella", 45.57, 8.05),
                 ("Cuneo", 44.38, 7.54), ("Novara", 45.45, 8.62), ("Verbania", 45.92, 8.55), ("Vercelli", 45.32, 8.42)],
    "puglia": [("Bari", 41.12, 16.87), ("Barletta", 41.32, 16.28), ("Brindisi", 40.63, 17.94), ("Foggia", 41.46, 15.55),
               ("Lecce", 40.35, 18.17), ("Taranto", 40.47, 17.24)],
    "sardegna": [("Cagliari", 39.22, 9.12), ("Sassari", 40.73, 8.56), ("Nuoro", 40.32, 9.33), ("Oristano", 39.90, 8.59)],
    "sicilia": [("Palermo", 38.12, 13.36), ("Catania", 37.50, 15.09), ("Messina", 38.19, 15.55), ("Siracusa", 37.08, 15.29),
                ("Ragusa", 36.93, 14.73), ("Agrigento", 37.31, 13.58), ("Caltanissetta", 37.49, 14.06),
                ("Enna", 37.57, 14.28), ("Trapani", 38.02, 12.51)],
    "toscana": [("Firenze", 43.77, 11.26), ("Pisa", 43.72, 10.40), ("Livorno", 43.55, 10.31), ("Lucca", 43.84, 10.50),
                ("Arezzo", 43.46, 11.88), ("Siena", 43.32, 11.33), ("Grosseto", 42.76, 11.11), ("Pistoia", 43.93, 10.92),
                ("Prato", 43.88, 11.10), ("Massa", 44.04, 10.14)],
    "trentino-alto-adige": [("Trento", 46.07, 11.12), ("Bolzano", 46.50, 11.35)],
    "umbria": [("Perugia", 43.11, 12.39), ("Terni", 42.56, 12.64)],
    "valle-d-aosta": [("Aosta", 45.74, 7.32)],
    "veneto": [("Venezia", 45.44, 12.33), ("Verona", 45.44, 10.99), ("Padova", 45.41, 11.88), ("Vicenza", 45.55, 11.55),
               ("Treviso", 45.67, 12.24), ("Belluno", 46.14, 12.22), ("Rovigo", 45.07, 11.79)],
}
# dove lo slug della provincia nei portali differisce dal nome del capoluogo
_PROV = {"forli": "forli-cesena", "pesaro": "pesaro-e-urbino", "massa": "massa-carrara", "verbania": "verbano-cusio-ossola",
         "barletta": "barletta-andria-trani", "monza": "monza-e-brianza", "l-aquila": "l-aquila"}

REGIONS = set(_DATA)


def slugify(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


CITIES: dict[str, Place] = {}
for _reg, _cities in _DATA.items():
    for _n, _la, _lo in _cities:
        _s = slugify(_n)
        CITIES[_s] = Place(_n, _reg, _PROV.get(_s, _s), _la, _lo)

_COORD = re.compile(r"^\s*(-?\d{1,2}(?:\.\d+)?)\s*[,;]\s*(-?\d{1,3}(?:\.\d+)?)\s*$")


def is_region(text: str) -> bool:
    return slugify(text) in REGIONS


def resolve(text: str | None) -> Place | None:
    """«Roma» -> Place; «41.9,12.5» -> Place con solo coordinate; altro -> None."""
    t = (text or "").strip()
    if not t or "/" in t:
        return None
    if m := _COORD.match(t):
        return Place("coordinate", "", "", float(m.group(1)), float(m.group(2)))
    return CITIES.get(slugify(t))
