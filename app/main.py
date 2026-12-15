"""Entry point FastAPI: API + dashboard statica + scheduler, tutto in un processo."""
import base64
import logging
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from . import config, db, paths  # noqa: F401  (config carica anche config.env)
from .api import router
from .scheduler import scheduler

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("radar")
WEB = paths.resource_dir() / "web"      # funziona sia da sorgente sia dentro l'exe PyInstaller


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init()
    scheduler.start()
    log.info("Radar Usato pronto (dati in %s)", paths.data_dir())
    yield
    await scheduler.stop()


class BasicAuth:
    """Protezione opzionale (APP_USER/APP_PASSWORD). ASGI puro per non interferire con lo streaming SSE."""

    def __init__(self, app, user: str, password: str) -> None:
        self.app, self.user, self.password = app, user, password

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        auth = dict(scope["headers"]).get(b"authorization", b"").decode()
        if auth.startswith("Basic "):
            try:
                u, _, p = base64.b64decode(auth[6:]).decode().partition(":")
                if secrets.compare_digest(u, self.user) and secrets.compare_digest(p, self.password):
                    return await self.app(scope, receive, send)
            except Exception:  # noqa: BLE001
                pass
        await Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Radar Usato"'})(scope, receive, send)


app = FastAPI(title="Radar Usato", lifespan=lifespan)
app.include_router(router, prefix="/api")
app.mount("/", StaticFiles(directory=WEB, html=True), name="web")

if os.environ.get("APP_USER") and os.environ.get("APP_PASSWORD"):
    app.add_middleware(BasicAuth, user=os.environ["APP_USER"], password=os.environ["APP_PASSWORD"])
