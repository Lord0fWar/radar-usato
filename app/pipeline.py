"""Cuore della logica: da risultati grezzi di una piattaforma a annunci salvati, sconto, notifiche.

Regole:
- Prima scansione di una coppia (ricerca, piattaforma): gli annunci vengono salvati come "baseline"
  (servono a stimare il mercato) ma NON generano notifiche né finiscono nel flusso live.
- Annuncio nuovo: sconto = (mediana - prezzo) / mediana, con la mediana calcolata sugli annunci della
  stessa ricerca visti negli ultimi N giorni (escluso l'annuncio stesso). Servono almeno 5 campioni.
- Notifica: se la regola "occasione" è impostata, solo quando lo sconto la raggiunge; altrimenti ogni nuovo annuncio.
- Annuncio già noto con prezzo cambiato: storico aggiornato; se è sceso e ora è un'occasione, si notifica.
"""
import logging

from . import db, matching, notifiers, pricing
from .adapters import ADAPTERS
from .events import broker

log = logging.getLogger("radar.pipeline")


def feed_item(row: dict, label: str) -> dict:
    d = dict(row)
    d["platform_label"] = label
    d["is_deal"] = bool(d["is_deal"])
    return d


def make_alert(row: dict, label: str, search: dict) -> dict:
    return {"listing_id": row["id"], "title": row["title"], "price": row["price"], "currency": row["currency"],
            "market_price": row["market_price"], "discount_pct": row["discount_pct"], "location": row["location"],
            "url": row["url"], "image_url": row["image_url"], "platform": row["platform"],
            "platform_label": label, "search_name": search["name"], "is_deal": bool(row["is_deal"])}


async def _notify(search: dict, row: dict, label: str, out: dict) -> None:
    results = await notifiers.dispatch(search, make_alert(row, label, search))
    if any(v == "ok" for v in results.values()):
        db.update_listing(row["id"], notified=1)
        out["alerts"] += 1


async def process(search: dict, platform: str, items: list) -> dict:
    label = ADAPTERS[platform].label if platform in ADAPTERS else platform
    sid, rule = search["id"], search["deal_discount_pct"]
    seeded = db.is_seeded(sid, platform)
    now = db.now()

    # deduplica nel batch + filtri locali (esclusioni, budget)
    uniq = {l.external_id: l for l in items if matching.matches(search, l)}
    stored = db.recent_prices(sid, search["median_days"])
    new, old = [], []
    for l in uniq.values():
        row = db.get_listing(sid, platform, l.external_id)
        (old if row else new).append((l, row))
    batch_prices = {l.external_id: l.price for l, _ in new if l.price}
    out = {"seen": len(items), "matched": len(uniq), "new": 0, "alerts": 0}

    def market(own_id=None, own_ext=None):
        sample = [p for i, p in stored if i != own_id] + [p for k, p in batch_prices.items() if k != own_ext]
        return pricing.estimate(sample)

    def judge(price, mkt):
        disc = pricing.discount_pct(price, mkt)
        return disc, bool(rule is not None and disc is not None and disc >= rule)

    for l, _ in new:
        mkt = market(own_ext=l.external_id)
        disc, is_deal = judge(l.price, mkt)
        rid = db.insert_listing({
            "search_id": sid, "platform": platform, "external_id": l.external_id, "title": l.title,
            "price": l.price, "currency": l.currency, "url": l.url, "image_url": l.image_url,
            "location": l.location, "published_at": l.published_at, "first_seen": now, "last_seen": now,
            "market_price": mkt, "discount_pct": disc, "is_deal": int(is_deal), "notified": 0,
            "baseline": 0 if seeded else 1})
        db.add_price_point(rid, l.price)
        out["new"] += 1
        if not seeded:
            continue
        row = db.get_listing_by_id(rid)
        broker.publish("listing", feed_item(row, label))
        if rule is None or is_deal:
            await _notify(search, row, label, out)

    for l, row in old:
        if l.price is not None and l.price != row["price"]:
            db.add_price_point(row["id"], l.price)
            mkt = market(own_id=row["id"])
            disc, is_deal = judge(l.price, mkt)
            db.update_listing(row["id"], price=l.price, market_price=mkt, discount_pct=disc,
                              is_deal=int(is_deal), last_seen=now)
            if is_deal and l.price < (row["price"] or 0) and not row["notified"]:
                await _notify(search, db.get_listing_by_id(row["id"]), label, out)
        else:
            db.update_listing(row["id"], last_seen=now)

    sample = [p for _, p in stored] + list(batch_prices.values())
    if (m := pricing.estimate(sample)):
        db.add_market_snapshot(sid, m, len([p for p in sample if p > 0]))
    log.info("[%s] «%s»: %d letti, %d filtrati, %d nuovi, %d notifiche%s", platform, search["name"],
             out["seen"], out["matched"], out["new"], out["alerts"], "" if seeded else " (scansione iniziale)")
    return out
