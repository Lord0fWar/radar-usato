"""Smistamento delle notifiche sui canali scelti per la ricerca. Un canale che fallisce non blocca gli altri."""
import logging

from ..events import broker

log = logging.getLogger("radar.notify")


def fmt_price(v: float | None, cur: str = "EUR") -> str:
    if v is None:
        return "n.d."
    s = f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}"
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s} €" if cur == "EUR" else f"{s} {cur}"


def fmt_disc(d: float) -> str:
    return ("−" if d >= 0 else "+") + f"{abs(d):.0f}%"


async def dispatch(search: dict, alert: dict) -> dict[str, str]:
    """Ritorna {canale: 'ok' | messaggio d'errore}."""
    from . import email, telegram, toast
    results: dict[str, str] = {}
    for ch in search["channels"]:
        try:
            if ch == "telegram":
                await telegram.send(alert)
            elif ch == "email":
                await email.send(alert)
            elif ch == "toast":
                await toast.send(alert)
            elif ch == "browser":
                broker.publish("alert", alert)   # la dashboard aperta mostra la notifica del browser
            else:
                continue
            results[ch] = "ok"
        except Exception as e:  # noqa: BLE001 — isoliamo ogni canale
            log.error("notifica %s fallita: %s", ch, e)
            results[ch] = str(e)
    return results
