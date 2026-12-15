"""Configurazione. Priorità: valore salvato dal pannello web (DB) > variabile d'ambiente / .env > default."""
import os
from pathlib import Path


def _load_dotenv(path) -> None:
    """Mini-parser di .env (evita una dipendenza). Le variabili d'ambiente reali hanno la precedenza."""
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


from . import paths  # noqa: E402

_load_dotenv(paths.config_file())      # %APPDATA%\\RadarUsato\\config.env
_load_dotenv(Path(".env"))             # comodo in sviluppo

from . import db  # noqa: E402  (dopo il caricamento della configurazione)

UA_DEFAULT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/126.0.0.0 Safari/537.36")

# chiave -> (default, è_segreto). La variabile d'ambiente corrispondente è la chiave in maiuscolo.
SPECS: dict[str, tuple[str, bool]] = {
    "telegram_bot_token": ("", True),
    "telegram_chat_id": ("", False),
    "smtp_host": ("", False),
    "smtp_port": ("587", False),
    "smtp_security": ("starttls", False),
    "smtp_user": ("", False),
    "smtp_password": ("", True),
    "smtp_from": ("", False),
    "smtp_to": ("", False),
    "ebay_client_id": ("", False),
    "ebay_client_secret": ("", True),
    "ebay_marketplace": ("EBAY_IT", False),
    "ebay_item_country": ("IT", False),
    "ebay_conditions": ("USED", False),
    "ebay_buying_options": ("FIXED_PRICE", False),
    "user_agent": (UA_DEFAULT, False),
    "lan_access": ("0", False),          # 1 = ascolta su tutte le interfacce (richiede riavvio)
    "open_browser": ("1", False),        # apri la dashboard a ogni avvio manuale
    "facebook_show_browser": ("0", False),   # 1 = mostra la finestra di Edge durante le scansioni (debug)
}
MASK = "••••••••"


def get(key: str) -> str:
    v = db.get_setting(key)
    if v not in (None, ""):
        return v
    return os.environ.get(key.upper()) or SPECS[key][0]


def flag(key: str) -> bool:
    return get(key).strip().lower() in ("1", "true", "yes", "si", "sì", "on")


def view() -> dict:
    """Impostazioni per il pannello: i segreti non escono mai in chiaro."""
    out = {}
    for k, (default, secret) in SPECS.items():
        v = get(k)
        out[k] = {"value": MASK if (secret and v) else v, "secret": secret, "set": bool(v)}
    return out


def update(values: dict[str, str]) -> None:
    for k, v in values.items():
        if k not in SPECS or (SPECS[k][1] and v == MASK):
            continue
        db.set_setting(k, v.strip())


# ---- impostazioni per piattaforma (attiva/disattiva + intervallo di default in minuti)
def platform_cfg(name: str, default_interval: int, default_enabled: bool = True) -> dict:
    en = db.get_setting(f"platform.{name}.enabled")
    iv = db.get_setting(f"platform.{name}.interval")
    return {"enabled": default_enabled if en is None else en != "0",
            "interval": int(iv) if iv else default_interval}


def set_platform_cfg(name: str, enabled: bool | None = None, interval: int | None = None) -> None:
    if enabled is not None:
        db.set_setting(f"platform.{name}.enabled", "1" if enabled else "0")
    if interval is not None:
        db.set_setting(f"platform.{name}.interval", str(interval))
