"""Bot Telegram (Bot API ufficiale)."""
import logging
from html import escape as e

import httpx

from .. import config
from . import fmt_disc, fmt_price

log = logging.getLogger("radar.telegram")


class NotifyError(Exception):
    pass


def render(a: dict) -> str:
    price = f"💶 <b>{e(fmt_price(a['price'], a['currency']))}</b>"
    if a.get("discount_pct") is not None and a.get("market_price"):
        price += f"  ({e(fmt_disc(a['discount_pct']))} vs mercato {e(fmt_price(a['market_price'], a['currency']))})"
    lines = [f"🔔 <b>{e(a['title'])}</b>", price]
    if a.get("location"):
        lines.append(f"📍 {e(a['location'])}")
    lines.append(f"🛒 {e(a['platform_label'])}   🔎 {e(a['search_name'])}")
    lines.append(f'<a href="{e(a["url"], quote=True)}">Apri l\'annuncio</a>')
    return "\n".join(lines)


async def _call(client: httpx.AsyncClient, token: str, method: str, payload: dict) -> dict:
    r = await client.post(f"https://api.telegram.org/bot{token}/{method}", json=payload)
    j = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if not j.get("ok"):
        raise NotifyError(j.get("description") or f"HTTP {r.status_code}")
    return j


async def send(alert: dict) -> None:
    token, chat = config.get("telegram_bot_token"), config.get("telegram_chat_id")
    if not token or not chat:
        raise NotifyError("Telegram non configurato (token o chat id mancanti)")
    text = render(alert)
    async with httpx.AsyncClient(timeout=15) as c:
        if alert.get("image_url"):
            try:  # sendPhoto: caption max 1024 caratteri; Telegram deve poter scaricare l'immagine
                await _call(c, token, "sendPhoto", {"chat_id": chat, "photo": alert["image_url"],
                                                    "caption": text[:1024], "parse_mode": "HTML"})
                return
            except NotifyError as ex:
                log.warning("sendPhoto fallita (%s): ripiego su messaggio di testo", ex)
        await _call(c, token, "sendMessage", {"chat_id": chat, "text": text, "parse_mode": "HTML"})


async def detect_chats() -> list[dict]:
    """Aiuta a trovare il chat id: scrivi un messaggio al bot, poi leggi gli aggiornamenti."""
    token = config.get("telegram_bot_token")
    if not token:
        raise NotifyError("Imposta prima il token del bot")
    async with httpx.AsyncClient(timeout=15) as c:
        j = await _call(c, token, "getUpdates", {"limit": 50})
    chats = {}
    for u in j.get("result", []):
        m = u.get("message") or u.get("channel_post") or u.get("my_chat_member") or {}
        ch = m.get("chat")
        if ch:
            chats[ch["id"]] = {"id": ch["id"], "name": ch.get("title") or ch.get("username") or ch.get("first_name", "")}
    return list(chats.values())
