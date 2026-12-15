"""API REST + stream live (SSE) usate dalla dashboard."""
import asyncio
import json
import os

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from . import config, db, paths, sysinfo, windows
from .version import __version__
from .adapters import ADAPTERS
from .categories import CATEGORIES
from .events import broker
from .models import PlatformIn, SearchIn, SettingsIn, ToggleIn
from .notifiers import dispatch, email, telegram
from .scheduler import scheduler

router = APIRouter()
CHANNELS = {"telegram", "email", "toast", "browser"}
_tasks: set = set()


def _validate(s: SearchIn) -> dict:
    if not s.platforms:
        raise HTTPException(422, "Seleziona almeno una piattaforma")
    if bad := [p for p in s.platforms if p not in ADAPTERS]:
        raise HTTPException(422, f"Piattaforma sconosciuta: {', '.join(bad)}")
    if s.category not in CATEGORIES:
        raise HTTPException(422, "Categoria sconosciuta")
    if not set(s.channels) <= CHANNELS:
        raise HTTPException(422, "Canale di notifica sconosciuto")
    if s.min_price is not None and s.max_price is not None and s.min_price > s.max_price:
        raise HTTPException(422, "Il prezzo minimo supera il massimo")
    d = s.model_dump()
    d["intervals"] = {p: max(int(m), ADAPTERS[p].min_interval_min)       # mai sotto il minimo anti-ban
                      for p, m in s.intervals.items() if p in ADAPTERS and m}
    return d


def _with_state(s: dict) -> dict:
    s["state"] = db.states_for(s["id"])
    return s


@router.get("/health")
def health():
    return {"ok": True}


@router.get("/categories")
def categories():
    return {k: v["label"] for k, v in CATEGORIES.items()}


# ------------------------------------------------------------- ricerche
@router.get("/searches")
def list_searches():
    return [_with_state(s) for s in db.list_searches()]


@router.post("/searches", status_code=201)
def create_search(body: SearchIn):
    sid = db.save_search(_validate(body))
    scheduler.run_now(sid)
    return _with_state(db.get_search(sid))


@router.put("/searches/{sid}")
def update_search(sid: int, body: SearchIn):
    if not db.get_search(sid):
        raise HTTPException(404, "Ricerca non trovata")
    db.save_search(_validate(body), sid)
    scheduler.run_now(sid)
    return _with_state(db.get_search(sid))


@router.delete("/searches/{sid}", status_code=204)
def delete_search(sid: int):
    db.delete_search(sid)


@router.post("/searches/{sid}/run", status_code=202)
def run_search(sid: int):
    if not db.get_search(sid):
        raise HTTPException(404, "Ricerca non trovata")
    scheduler.run_now(sid)
    return {"queued": True}


# ------------------------------------------------------------- annunci
@router.get("/listings")
def listings(search_id: int | None = None, platform: str | None = None, deals_only: bool = False,
             include_baseline: bool = False, limit: int = 40, before_id: int | None = None):
    rows = db.list_listings(search_id, platform, deals_only, include_baseline, min(limit, 100), before_id)
    for r in rows:
        r["platform_label"] = ADAPTERS[r["platform"]].label if r["platform"] in ADAPTERS else r["platform"]
        r["is_deal"] = bool(r["is_deal"])
    return rows


@router.get("/listings/{lid}/history")
def history(lid: int):
    row = db.get_listing_by_id(lid)
    if not row:
        raise HTTPException(404, "Annuncio non trovato")
    return {"prices": db.price_history(lid), "market": db.market_history(row["search_id"]),
            "market_price": row["market_price"], "price": row["price"], "first_seen": row["first_seen"]}


@router.get("/stats")
def stats():
    s = db.stats()
    for r in s["by_platform"]:
        r["label"] = ADAPTERS[r["platform"]].label if r["platform"] in ADAPTERS else r["platform"]
    return s


# ------------------------------------------------------------- piattaforme e impostazioni
@router.get("/platforms")
def platforms():
    out = []
    for a in ADAPTERS.values():
        cfg = config.platform_cfg(a.name, a.default_interval_min, a.default_enabled)
        out.append({"name": a.name, "label": a.label, "official": a.official, "notes": a.notes,
                    "supports_login": a.supports_login, "login_status": a.login_status,
                    "configured": a.configured(), "enabled": cfg["enabled"], "interval": cfg["interval"],
                    "default_interval": a.default_interval_min, "min_interval": a.min_interval_min,
                    **scheduler.status(a.name)})
    return out


@router.put("/platforms/{name}")
def set_platform(name: str, body: PlatformIn):
    a = ADAPTERS.get(name)
    if not a:
        raise HTTPException(404, "Piattaforma sconosciuta")
    interval = None if body.interval is None else max(body.interval, a.min_interval_min)
    config.set_platform_cfg(name, body.enabled, interval)
    return {"ok": True, "interval": interval}


@router.post("/platforms/{name}/login", status_code=202)
async def platform_login(name: str):
    a = ADAPTERS.get(name)
    if not a or not a.supports_login:
        raise HTTPException(404, "Questa piattaforma non richiede un accesso")
    t = asyncio.create_task(a.login())          # il browser si apre sul PC che esegue Radar Usato
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)
    return {"started": True}


@router.post("/platforms/{name}/logout", status_code=204)
async def platform_logout(name: str):
    a = ADAPTERS.get(name)
    if not a or not a.supports_login:
        raise HTTPException(404, "Piattaforma sconosciuta")
    await a.logout()


# ------------------------------------------------------------- sistema (Windows)
@router.get("/system/info")
def system_info():
    port = os.environ.get("RADAR_PORT", "8080")
    return {"version": __version__, "data_dir": str(paths.data_dir()), "is_windows": windows.IS_WIN,
            "paused": scheduler.paused, "autostart": windows.autostart_enabled(),
            "lan_access": config.flag("lan_access"), "port": port,
            "urls": [f"http://{ip}:{port}" for ip in sysinfo.local_ips()],
            "has_password": bool(os.environ.get("APP_PASSWORD"))}


@router.put("/system/autostart")
def set_autostart(body: ToggleIn):
    try:
        windows.set_autostart(body.value)
    except RuntimeError as e:
        raise HTTPException(400, str(e))
    return {"autostart": windows.autostart_enabled()}


@router.put("/system/monitoring")
def set_monitoring(body: ToggleIn):
    scheduler.set_paused(body.value)
    return {"paused": scheduler.paused}


@router.get("/settings")
def get_settings():
    return config.view()


@router.put("/settings")
def put_settings(body: SettingsIn):
    config.update(body.values)
    return config.view()


_SAMPLE = {"listing_id": 0, "title": "Annuncio di prova — Canon EOS 5D Mark IV", "price": 1190.0, "currency": "EUR",
           "market_price": 1600.0, "discount_pct": 25.6, "location": "Roma (RM)", "url": "https://example.com/",
           "image_url": None, "platform": "test", "platform_label": "Test", "search_name": "Notifica di prova",
           "is_deal": True}


@router.post("/settings/test/{channel}")
async def test_channel(channel: str):
    if channel not in CHANNELS:
        raise HTTPException(404, "Canale sconosciuto")
    res = await dispatch({"channels": [channel]}, _SAMPLE)
    return {"ok": res.get(channel) == "ok", "detail": res.get(channel)}


@router.get("/telegram/detect-chat")
async def detect_chat():
    try:
        return {"chats": await telegram.detect_chats()}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, str(e))


# ------------------------------------------------------------- live (SSE)
@router.get("/stream")
async def stream(request: Request):
    q = broker.subscribe()

    async def gen():
        try:
            yield "retry: 5000\n\n"
            while True:
                try:
                    event, data = await asyncio.wait_for(q.get(), 15)
                except asyncio.TimeoutError:
                    if await request.is_disconnected():
                        break
                    yield ": ping\n\n"          # keep-alive
                    continue
                yield f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"
        finally:
            broker.unsubscribe(q)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
