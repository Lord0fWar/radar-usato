"""Email via SMTP (smtplib in un thread, per non bloccare il loop asincrono)."""
import asyncio
import smtplib
import ssl
from email.message import EmailMessage
from html import escape as e

from .. import config
from . import fmt_disc, fmt_price
from .telegram import NotifyError


def _build(a: dict, sender: str, to: str) -> EmailMessage:
    price = fmt_price(a["price"], a["currency"])
    disc = ""
    if a.get("discount_pct") is not None and a.get("market_price"):
        disc = f" ({fmt_disc(a['discount_pct'])} vs mercato {fmt_price(a['market_price'], a['currency'])})"
    msg = EmailMessage()
    msg["Subject"] = f"[Radar Usato] {a['title']} — {price}{disc}"
    msg["From"], msg["To"] = sender, to
    msg.set_content(f"{a['title']}\n{price}{disc}\n{a.get('location') or ''}\n"
                    f"{a['platform_label']} — ricerca: {a['search_name']}\n{a['url']}\n")
    img = f'<p><img src="{e(a["image_url"], quote=True)}" style="max-width:320px;border-radius:8px"></p>' if a.get("image_url") else ""
    msg.add_alternative(
        f'<div style="font-family:system-ui,sans-serif;max-width:520px">{img}'
        f'<h2 style="margin:0 0 6px">{e(a["title"])}</h2>'
        f'<p style="font-size:20px;margin:0 0 6px"><b>{e(price)}</b>{e(disc)}</p>'
        f'<p style="margin:0 0 12px;color:#555">{e(a.get("location") or "")} — {e(a["platform_label"])} '
        f'(ricerca: {e(a["search_name"])})</p>'
        f'<p><a href="{e(a["url"], quote=True)}">Apri l\'annuncio</a></p></div>', subtype="html")
    return msg


def _send_sync(msg: EmailMessage) -> None:
    host, security = config.get("smtp_host"), config.get("smtp_security").lower()
    port = int(config.get("smtp_port") or 587)
    s = smtplib.SMTP_SSL(host, port, timeout=20, context=ssl.create_default_context()) if security == "ssl" \
        else smtplib.SMTP(host, port, timeout=20)
    try:
        if security == "starttls":
            s.starttls(context=ssl.create_default_context())
        if config.get("smtp_user"):
            s.login(config.get("smtp_user"), config.get("smtp_password"))
        s.send_message(msg)
    finally:
        try:
            s.quit()
        except Exception:  # noqa: BLE001
            pass


async def send(alert: dict) -> None:
    host, to = config.get("smtp_host"), config.get("smtp_to")
    sender = config.get("smtp_from") or config.get("smtp_user")
    if not host or not to or not sender:
        raise NotifyError("SMTP non configurato (host, mittente o destinatario mancanti)")
    msg = _build(alert, sender, to)
    try:
        await asyncio.to_thread(_send_sync, msg)
    except (smtplib.SMTPException, OSError) as ex:
        raise NotifyError(f"invio email fallito: {ex}")
