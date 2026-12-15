"""Categorie generiche -> identificativi specifici di ogni piattaforma.
Modifica liberamente: se uno slug non esiste, la scansione segnala l'errore nei log.
Bakeca: verificata solo la sezione telefonia; per le altre categorie si cerca in tutto il sito.
Wallapop e Vinted: solo parola chiave (nessuna mappatura)."""
CATEGORIES: dict[str, dict[str, str]] = {
    "": {"label": "Tutte le categorie"},
    "fotografia": {"label": "Fotografia", "subito": "fotografia", "ebay": "625"},
    "informatica": {"label": "Informatica", "subito": "informatica", "ebay": "58058"},
    "telefonia": {"label": "Telefonia e smartphone", "subito": "telefonia", "ebay": "15032", "bakeca": "telefonia-accessori"},
    "videogiochi": {"label": "Console e videogiochi", "subito": "console-e-videogiochi", "ebay": "1249"},
    "audio_video": {"label": "Audio e video", "subito": "audio-video", "ebay": "293"},
    "auto": {"label": "Auto", "subito": "auto", "ebay": "6000"},
    "moto": {"label": "Moto e scooter", "subito": "moto-e-scooter", "ebay": "6000"},
    "abbigliamento": {"label": "Abbigliamento e accessori", "subito": "abbigliamento-e-accessori", "ebay": "11450"},
    "libri": {"label": "Libri e riviste", "subito": "libri-e-riviste", "ebay": "267"},
    "strumenti_musicali": {"label": "Strumenti musicali", "subito": "strumenti-musicali", "ebay": "619"},
    "sport": {"label": "Sport", "subito": "sport", "ebay": "888"},
    "casa": {"label": "Arredamento e casalinghi", "subito": "arredamento-casalinghi", "ebay": "11700"},
}


def for_platform(key: str, platform: str) -> str | None:
    return CATEGORIES.get(key, {}).get(platform)
