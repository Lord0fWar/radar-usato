"""Scheduler interno: un task asincrono per piattaforma, così una piattaforma lenta o bloccata
non ferma le altre. Ogni giro (30 s) controlla quali ricerche sono "scadute" rispetto al loro intervallo.

Protezioni anti-ban:
- intervallo minimo per piattaforma (min_interval_min) e distanza minima tra richieste (min_request_gap)
- pausa casuale di 2-6 s tra una ricerca e l'altra sulla stessa piattaforma
- backoff esponenziale sugli errori: 2, 4, 8... min (max 6 h); se il sito ci blocca (403/captcha) si parte da 15 min
"""
import asyncio
import logging
import random
import time
from datetime import datetime, timedelta, timezone

from . import config, db, pipeline
from .adapters import ADAPTERS
from .adapters.base import AdapterError, AuthRequiredError, BlockedError, Query, SearchError

log = logging.getLogger("radar.scheduler")
TICK = 30
MAX_PAUSE = 6 * 3600


class Runner:
    def __init__(self, adapter) -> None:
        self.adapter = adapter
        self.wake = asyncio.Event()
        self.failures = 0
        self.paused_until = 0.0
        self.state = "idle"             # idle | running | ok | error | paused | disabled | unconfigured
        self.last_ok: str | None = None
        self.last_error: str | None = None


class Scheduler:
    def __init__(self) -> None:
        self.runners: dict[str, Runner] = {}
        self.tasks: list[asyncio.Task] = []
        self.force: set[tuple[int, str]] = set()
        self.paused = False                     # pausa manuale (tray o dashboard)
        self.listeners: list = []               # callback(paused: bool), usati dall'icona nella tray

    def set_paused(self, paused: bool) -> None:
        self.paused = paused
        log.info("monitoraggio %s", "IN PAUSA" if paused else "ripreso")
        for fn in self.listeners:
            try:
                fn(paused)
            except Exception:  # noqa: BLE001
                log.exception("listener pausa")

    def start(self) -> None:
        for name, adapter in ADAPTERS.items():
            r = self.runners[name] = Runner(adapter)
            self.tasks.append(asyncio.create_task(self._loop(r), name=f"platform-{name}"))
        log.info("scheduler avviato: %s", ", ".join(ADAPTERS))

    async def stop(self) -> None:
        for t in self.tasks:
            t.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        for a in ADAPTERS.values():
            await a.aclose()

    def run_now(self, sid: int) -> None:
        s = db.get_search(sid)
        for p in (s["platforms"] if s else []):
            self.force.add((sid, p))
            if p in self.runners:
                self.runners[p].wake.set()

    def status(self, name: str) -> dict:
        r = self.runners.get(name)
        if not r:
            return {"state": "idle"}
        paused = r.paused_until > time.time()
        until = datetime.fromtimestamp(r.paused_until, timezone.utc).isoformat(timespec="seconds") if paused else None
        return {"state": "paused" if paused else r.state, "last_ok": r.last_ok, "last_error": r.last_error,
                "failures": r.failures, "paused_until": until}

    # ------------------------------------------------------------------
    async def _loop(self, r: Runner) -> None:
        while True:
            try:
                await asyncio.wait_for(r.wake.wait(), timeout=TICK)
            except asyncio.TimeoutError:
                pass
            r.wake.clear()
            try:
                await self._tick(r)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 — il loop non deve mai morire
                log.exception("[%s] errore imprevisto nel ciclo", r.adapter.name)

    def _due(self, s: dict, a, cfg: dict) -> bool:
        st = db.get_state(s["id"], a.name)
        if not st or not st["last_run"]:
            return True
        minutes = max(s["intervals"].get(a.name) or cfg["interval"], a.min_interval_min)
        return st["last_run"] <= db.ago(seconds=minutes * 60)

    async def _tick(self, r: Runner) -> None:
        a = r.adapter
        if self.paused:
            return
        cfg = config.platform_cfg(a.name, a.default_interval_min, a.default_enabled)
        if not cfg["enabled"]:
            r.state = "disabled"
            return
        if not a.configured():
            r.state = "unconfigured"
            return
        if time.time() < r.paused_until:
            return
        for s in db.list_searches(only_enabled=True):
            if a.name not in s["platforms"]:
                continue
            key = (s["id"], a.name)
            if key in self.force:
                self.force.discard(key)
            elif not self._due(s, a, cfg):
                continue
            await self._run_search(r, s)
            if time.time() < r.paused_until:
                break                                   # piattaforma in pausa: smetto di insistere
            await asyncio.sleep(random.uniform(2, 6))
        if r.state == "running":
            r.state = "ok"

    async def _run_search(self, r: Runner, s: dict) -> None:
        a = r.adapter
        r.state = "running"
        try:
            items = await a.search(Query.from_search(s))
            await pipeline.process(s, a.name, items)
        except SearchError as e:                 # errore della singola ricerca: la piattaforma non si ferma
            r.state = "ok"
            db.set_state(s["id"], a.name, "error", str(e))
            log.warning("[%s] ricerca «%s»: %s", a.name, s["name"], e)
        except AuthRequiredError as e:           # serve un nuovo accesso: configured() diventa False
            r.last_error, r.state = str(e), "unconfigured"
            db.set_state(s["id"], a.name, "error", str(e))
            log.warning("[%s] %s", a.name, e)
        except Exception as e:  # noqa: BLE001
            blocked = isinstance(e, BlockedError)
            msg = str(e) if isinstance(e, AdapterError) else f"{e.__class__.__name__}: {e}"
            if not isinstance(e, AdapterError):
                log.exception("[%s] errore inatteso", a.name)
            r.failures += 1
            base = 900 if blocked else 120
            pause = min(base * 2 ** (r.failures - 1), MAX_PAUSE)
            r.paused_until = time.time() + pause
            r.last_error, r.state = msg, "error"
            db.set_state(s["id"], a.name, "error", msg)
            log.warning("[%s] %s%s — pausa %d min (errori consecutivi: %d)", a.name,
                        "BLOCCATO: " if blocked else "", msg, pause // 60, r.failures)
        else:
            r.failures, r.last_error, r.state = 0, None, "ok"
            r.last_ok = db.now()
            db.set_state(s["id"], a.name, "ok", None, seeded=True)


scheduler = Scheduler()
