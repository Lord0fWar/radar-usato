"""Percorsi e file di default. Solo pathlib: nessun separatore o cartella scritti a mano."""
import os
import sys
from pathlib import Path

APP_NAME = "RadarUsato"


def frozen() -> bool:
    """True quando gira come eseguibile PyInstaller."""
    return bool(getattr(sys, "frozen", False))


def resource_dir() -> Path:
    """Cartella che contiene web/: dentro l'exe (_MEIPASS) oppure la radice del progetto."""
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) if base else Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    """%APPDATA%\\RadarUsato (sovrascrivibile con RADAR_HOME). Creata se manca."""
    custom = os.environ.get("RADAR_HOME")
    if custom:
        p = Path(custom)
    else:
        root = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        p = Path(root) / APP_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def db_path() -> Path:
    return data_dir() / "radar.db"


def config_file() -> Path:
    return data_dir() / "config.env"


def log_file() -> Path:
    d = data_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d / "radar.log"


DEFAULT_CONFIG = """\
# Radar Usato - configurazione (si legge all'avvio).
# Quasi tutto si può impostare dalla dashboard (Impostazioni): i valori salvati lì
# hanno la precedenza su questo file. Le righe che iniziano con # sono commenti.

# Porta della dashboard (http://localhost:PORTA)
RADAR_PORT=8080

# Protezione della dashboard con utente/password (consigliata se attivi l'accesso dalla rete locale)
# APP_USER=admin
# APP_PASSWORD=scegli-una-password

# Telegram
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=

# Email (SMTP). SMTP_SECURITY: starttls | ssl | none
SMTP_HOST=
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=
SMTP_TO=

# eBay Browse API (developer.ebay.com)
EBAY_CLIENT_ID=
EBAY_CLIENT_SECRET=
EBAY_MARKETPLACE=EBAY_IT
EBAY_ITEM_COUNTRY=IT
EBAY_CONDITIONS=USED
EBAY_BUYING_OPTIONS=FIXED_PRICE

# Avanzate
# LOG_LEVEL=INFO
# DEBUG_DUMP=1     salva l'ultima risposta grezza dei siti in <cartella dati>\\debug
"""


def ensure_default_config() -> bool:
    """Crea config.env alla prima esecuzione. True se è stato creato ora."""
    f = config_file()
    if f.exists():
        return False
    f.write_text(DEFAULT_CONFIG, encoding="utf-8")
    return True
