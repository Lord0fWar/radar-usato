"""Persistenza SQLite (solo libreria standard).

Una sola connessione condivisa protetta da un lock: le query sono brevi e
l'app è single-user, quindi è più semplice e robusto di un pool. WAL attivo
per non bloccare le letture della dashboard durante le scritture dello scheduler.
Tutte le date sono stringhe ISO-8601 in UTC (confrontabili come testo).
"""
import json
import os
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS searches (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  keywords TEXT NOT NULL,
  include_terms TEXT NOT NULL DEFAULT '',
  exclude_terms TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL DEFAULT '',
  location TEXT NOT NULL DEFAULT '',
  radius_km INTEGER,
  min_price REAL,
  max_price REAL,
  deal_discount_pct REAL,
  median_days INTEGER NOT NULL DEFAULT 30,
  platforms TEXT NOT NULL DEFAULT '[]',
  intervals TEXT NOT NULL DEFAULT '{}',
  channels TEXT NOT NULL DEFAULT '["telegram"]',
  enabled INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS listings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  search_id INTEGER NOT NULL REFERENCES searches(id) ON DELETE CASCADE,
  platform TEXT NOT NULL,
  external_id TEXT NOT NULL,
  title TEXT NOT NULL,
  price REAL,
  currency TEXT NOT NULL DEFAULT 'EUR',
  url TEXT NOT NULL,
  image_url TEXT,
  location TEXT,
  published_at TEXT,
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  market_price REAL,
  discount_pct REAL,
  is_deal INTEGER NOT NULL DEFAULT 0,
  notified INTEGER NOT NULL DEFAULT 0,
  baseline INTEGER NOT NULL DEFAULT 0,   -- 1 = visto nella prima scansione (serve solo da base di mercato)
  UNIQUE(search_id, platform, external_id)   -- deduplica
);
CREATE INDEX IF NOT EXISTS idx_listings_search ON listings(search_id, first_seen);
CREATE INDEX IF NOT EXISTS idx_listings_seen ON listings(first_seen);
CREATE TABLE IF NOT EXISTS price_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
  price REAL,
  seen_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ph_listing ON price_history(listing_id);
CREATE TABLE IF NOT EXISTS market_snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  search_id INTEGER NOT NULL REFERENCES searches(id) ON DELETE CASCADE,
  median REAL NOT NULL,
  sample INTEGER NOT NULL,
  taken_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS search_state (
  search_id INTEGER NOT NULL REFERENCES searches(id) ON DELETE CASCADE,
  platform TEXT NOT NULL,
  last_run TEXT,
  last_status TEXT,
  last_error TEXT,
  seeded INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (search_id, platform)
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
"""

SEARCH_COLS = ["name", "keywords", "include_terms", "exclude_terms", "category", "location", "radius_km",
               "min_price", "max_price", "deal_discount_pct", "median_days",
               "platforms", "intervals", "channels", "enabled"]
JSON_COLS = {"platforms", "intervals", "channels"}
LISTING_COLS = ["search_id", "platform", "external_id", "title", "price", "currency", "url",
                "image_url", "location", "published_at", "first_seen", "last_seen",
                "market_price", "discount_pct", "is_deal", "notified", "baseline"]


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ago(days: float = 0, seconds: float = 0) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days, seconds=seconds)).isoformat(timespec="seconds")


def init(path: str | None = None) -> None:
    global _conn
    from . import paths
    path = path or os.environ.get("DB_PATH") or str(paths.db_path())
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with _lock:
        if _conn:
            _conn.close()
        _conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA foreign_keys=ON")
        _conn.executescript(SCHEMA)
        _migrate()


def _migrate() -> None:
    """Aggiorna i database creati da versioni precedenti (aggiunge colonne mancanti)."""
    cols = {r["name"] for r in _conn.execute("PRAGMA table_info(searches)")}
    if "radius_km" not in cols:
        _conn.execute("ALTER TABLE searches ADD COLUMN radius_km INTEGER")


def q(sql: str, args=()) -> list[dict]:
    with _lock:
        return [dict(r) for r in _conn.execute(sql, args).fetchall()]


def q1(sql: str, args=()) -> dict | None:
    rows = q(sql, args)
    return rows[0] if rows else None


def x(sql: str, args=()) -> int:
    with _lock:
        return _conn.execute(sql, args).lastrowid


# ---------------------------------------------------------------- ricerche
def _search(row: dict | None) -> dict | None:
    if not row:
        return None
    for c in JSON_COLS:
        row[c] = json.loads(row[c])
    row["enabled"] = bool(row["enabled"])
    return row


def list_searches(only_enabled: bool = False) -> list[dict]:
    sql = "SELECT * FROM searches" + (" WHERE enabled=1" if only_enabled else "") + " ORDER BY id"
    return [_search(r) for r in q(sql)]


def get_search(sid: int) -> dict | None:
    return _search(q1("SELECT * FROM searches WHERE id=?", (sid,)))


def save_search(data: dict, sid: int | None = None) -> int:
    vals = [json.dumps(data[c]) if c in JSON_COLS else (int(data[c]) if c == "enabled" else data[c])
            for c in SEARCH_COLS]
    if sid is None:
        cols = ",".join(SEARCH_COLS + ["created_at"])
        return x(f"INSERT INTO searches ({cols}) VALUES ({','.join('?' * (len(SEARCH_COLS) + 1))})", vals + [now()])
    sets = ",".join(f"{c}=?" for c in SEARCH_COLS)
    x(f"UPDATE searches SET {sets} WHERE id=?", vals + [sid])
    return sid


def delete_search(sid: int) -> None:
    x("DELETE FROM searches WHERE id=?", (sid,))


# ---------------------------------------------------------------- annunci
def get_listing(sid: int, platform: str, ext_id: str) -> dict | None:
    return q1("SELECT * FROM listings WHERE search_id=? AND platform=? AND external_id=?", (sid, platform, ext_id))


def get_listing_by_id(lid: int) -> dict | None:
    return q1("SELECT l.*, s.name AS search_name FROM listings l JOIN searches s ON s.id=l.search_id WHERE l.id=?", (lid,))


def insert_listing(d: dict) -> int:
    cols = ",".join(LISTING_COLS)
    return x(f"INSERT INTO listings ({cols}) VALUES ({','.join('?' * len(LISTING_COLS))})", [d.get(c) for c in LISTING_COLS])


def update_listing(lid: int, **f) -> None:
    f = {k: v for k, v in f.items() if k in LISTING_COLS}
    if f:
        x(f"UPDATE listings SET {','.join(k + '=?' for k in f)} WHERE id=?", [*f.values(), lid])


def recent_prices(sid: int, days: int) -> list[tuple[int, float]]:
    """Prezzi (id, prezzo) degli annunci della ricerca visti negli ultimi N giorni."""
    rows = q("SELECT id, price FROM listings WHERE search_id=? AND price>0 AND first_seen>=?", (sid, ago(days)))
    return [(r["id"], r["price"]) for r in rows]


def list_listings(search_id=None, platform=None, deals_only=False, include_baseline=False,
                  limit=40, before_id=None) -> list[dict]:
    where, args = [], []
    if search_id:
        where.append("l.search_id=?"); args.append(search_id)
    if platform:
        where.append("l.platform=?"); args.append(platform)
    if deals_only:
        where.append("l.is_deal=1")
    if not include_baseline:
        where.append("l.baseline=0")
    if before_id:
        where.append("l.id<?"); args.append(before_id)
    w = ("WHERE " + " AND ".join(where)) if where else ""
    return q(f"SELECT l.*, s.name AS search_name FROM listings l JOIN searches s ON s.id=l.search_id "
             f"{w} ORDER BY l.id DESC LIMIT ?", [*args, limit])


def add_price_point(lid: int, price: float | None) -> None:
    x("INSERT INTO price_history (listing_id, price, seen_at) VALUES (?,?,?)", (lid, price, now()))


def price_history(lid: int) -> list[dict]:
    return q("SELECT price, seen_at FROM price_history WHERE listing_id=? ORDER BY id", (lid,))


def add_market_snapshot(sid: int, median: float, sample: int, min_gap_s: int = 1800) -> None:
    last = q1("SELECT taken_at FROM market_snapshots WHERE search_id=? ORDER BY id DESC LIMIT 1", (sid,))
    if last and last["taken_at"] > ago(seconds=min_gap_s):
        return
    x("INSERT INTO market_snapshots (search_id, median, sample, taken_at) VALUES (?,?,?,?)",
      (sid, median, sample, now()))


def market_history(sid: int, limit: int = 200) -> list[dict]:
    rows = q("SELECT median, sample, taken_at FROM market_snapshots WHERE search_id=? ORDER BY id DESC LIMIT ?", (sid, limit))
    return rows[::-1]


# ---------------------------------------------------------------- stato scansioni
def get_state(sid: int, platform: str) -> dict | None:
    return q1("SELECT * FROM search_state WHERE search_id=? AND platform=?", (sid, platform))


def is_seeded(sid: int, platform: str) -> bool:
    st = get_state(sid, platform)
    return bool(st and st["seeded"])


def set_state(sid: int, platform: str, status: str, error: str | None = None, seeded: bool = False) -> None:
    x("""INSERT INTO search_state (search_id, platform, last_run, last_status, last_error, seeded)
         VALUES (?,?,?,?,?,?)
         ON CONFLICT(search_id, platform) DO UPDATE SET
           last_run=excluded.last_run, last_status=excluded.last_status,
           last_error=excluded.last_error, seeded=MAX(seeded, excluded.seeded)""",
      (sid, platform, now(), status, error, int(seeded)))


def states_for(sid: int) -> dict:
    return {r["platform"]: r for r in q("SELECT * FROM search_state WHERE search_id=?", (sid,))}


# ---------------------------------------------------------------- impostazioni
def get_setting(key: str) -> str | None:
    r = q1("SELECT value FROM settings WHERE key=?", (key,))
    return r["value"] if r else None


def set_setting(key: str, value: str) -> None:
    x("INSERT INTO settings (key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


# ---------------------------------------------------------------- statistiche
def stats(days: int = 14) -> dict:
    c = "COUNT(*) found, COALESCE(SUM(is_deal),0) deals, COALESCE(SUM(notified),0) notified"
    return {
        "totals": q1(f"SELECT {c} FROM listings WHERE baseline=0"),
        "by_platform": q(f"SELECT platform, {c} FROM listings WHERE baseline=0 GROUP BY platform"),
        "by_search": q("SELECT s.id, s.name, COUNT(l.id) found, COALESCE(SUM(l.is_deal),0) deals "
                       "FROM searches s LEFT JOIN listings l ON l.search_id=s.id AND l.baseline=0 "
                       "GROUP BY s.id ORDER BY s.name"),
        "by_day": q(f"SELECT substr(first_seen,1,10) day, {c} FROM listings "
                    "WHERE baseline=0 AND first_seen>=? GROUP BY day ORDER BY day", (ago(days),)),
    }
