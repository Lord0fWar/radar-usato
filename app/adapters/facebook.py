"""Facebook Marketplace — SPERIMENTALE, disattivata di default.

Non esiste alcuna API pubblica né feed: l'unico modo è leggere la pagina di ricerca con un account loggato.
Soluzione adottata: Playwright pilota il Microsoft Edge già installato in Windows (nessun browser da scaricare)
con un PROFILO PERSISTENTE dedicato. Fai l'accesso a mano una sola volta (anche con 2FA) dal pulsante
«Accedi» nelle Impostazioni; poi le scansioni riusano la sessione.

Rischi (leggi il README): violazione dei ToS di Meta, possibile blocco dell'account. Usa un account dedicato,
non il tuo personale. Frequenza minima 15 minuti. La posizione e il raggio si impostano UNA volta dentro
Marketplace (nella finestra di login), perché Facebook li legge dal profilo dell'account.
"""
import asyncio
import importlib.util
import random
import re
import time
from urllib.parse import urlencode

from .. import config, paths
from ..http import dump
from . import register
from .base import AdapterError, AuthRequiredError, BaseAdapter, BlockedError, Listing, Query

ITEM = re.compile(r"/marketplace/item/(\d+)")
_PRICE_LINE = re.compile(r"^(?:gratis|free|[€\d][\d.,\s€]*|[\d.,\s]+€)$", re.I)
_JS = "els => els.map(a => ({href: a.href, text: a.innerText, img: (a.querySelector('img') || {}).src || null}))"


def parse_price(s: str) -> float | None:
    s = s.lower().replace("€", "").strip()
    if s in ("gratis", "free"):
        return 0.0
    m = re.search(r"\d[\d.,]*", s)
    if not m:
        return None
    n = m.group(0).rstrip(".,")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", n):      # 1.250 o 1.250,50 (formato italiano)
        n = n.replace(".", "").replace(",", ".")
    else:
        n = n.replace(",", ".")
    try:
        return float(n)
    except ValueError:
        return None


def parse_card_text(text: str) -> tuple[str, float | None, str | None]:
    """Il testo di una scheda è tipo «€450 / Canon EOS 5D / Roma, RM»: prezzo, titolo, luogo."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    price, rest = None, []
    for l in lines:
        if _PRICE_LINE.match(l):
            if price is None:                 # il primo è il prezzo attuale, il secondo (barrato) è il vecchio
                price = parse_price(l)
        else:
            rest.append(l)
    return (rest[0] if rest else ""), price, (rest[1] if len(rest) > 1 else None)


def parse_cards(raw: list[dict]) -> list[Listing]:
    out, seen = [], set()
    for c in raw:
        m = ITEM.search(c.get("href", ""))
        if not m or m.group(1) in seen:
            continue
        title, price, loc = parse_card_text(c.get("text", ""))
        if not title:
            continue
        seen.add(m.group(1))
        out.append(Listing(platform="facebook", external_id=m.group(1), title=title, price=price,
                           url=f"https://www.facebook.com/marketplace/item/{m.group(1)}/",
                           image_url=c.get("img"), location=loc))
    return out


@register
class FacebookAdapter(BaseAdapter):
    name = "facebook"
    label = "Facebook Marketplace"
    default_enabled = False
    supports_login = True
    default_interval_min = 30
    min_interval_min = 15
    min_request_gap = 20.0
    notes = ("SPERIMENTALE e a rischio: viola i ToS di Meta, l'account può essere bloccato. Usa un account dedicato. "
             "Richiede Microsoft Edge e un accesso manuale (pulsante «Accedi»).")

    def __init__(self) -> None:
        super().__init__()
        self._lock = asyncio.Lock()           # un solo browser alla volta sul profilo
        self._needs_login = False
        self.login_status = ""

    @property
    def profile_dir(self):
        d = paths.data_dir() / "facebook-profile"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def marker(self):
        return self.profile_dir / ".radar-logged-in"

    def configured(self) -> bool:
        return (importlib.util.find_spec("playwright") is not None and self.marker.exists()
                and not self._needs_login)

    async def _context(self, pw, headless: bool):
        try:
            return await pw.chromium.launch_persistent_context(
                str(self.profile_dir), channel="msedge", headless=headless, locale="it-IT",
                timezone_id="Europe/Rome", viewport={"width": 1280, "height": 900},
                args=["--disable-blink-features=AutomationControlled", "--no-first-run", "--no-default-browser-check"],
                ignore_default_args=["--enable-automation"])
        except Exception as e:  # noqa: BLE001
            if "msedge" in str(e).lower() or "executable" in str(e).lower():
                raise AdapterError("Microsoft Edge non trovato o non avviabile: " + str(e)[:150])
            raise AdapterError("avvio del browser fallito: " + str(e)[:200])

    # ---------------------------------------------------------------- accesso manuale
    async def login(self) -> None:
        if self.login_status.startswith("in corso"):
            return
        self.login_status = "in corso: completa l'accesso nella finestra di Edge appena aperta (max 10 minuti)"
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            self.login_status = "errore: componente Playwright non incluso in questa versione"
            return
        try:
            async with self._lock, async_playwright() as pw:
                ctx = await self._context(pw, headless=False)
                try:
                    page = ctx.pages[0] if ctx.pages else await ctx.new_page()
                    await page.goto("https://www.facebook.com/marketplace/", wait_until="domcontentloaded")
                    deadline = time.monotonic() + 600
                    while time.monotonic() < deadline:
                        cookies = await ctx.cookies("https://www.facebook.com")
                        if any(c["name"] == "c_user" for c in cookies):
                            await asyncio.sleep(5)              # lascia scrivere i cookie sul profilo
                            self.marker.write_text("ok", encoding="utf-8")
                            self._needs_login = False
                            self.login_status = "ok: accesso effettuato. Imposta posizione e raggio in Marketplace se non l'hai fatto, poi chiudi la finestra."
                            return
                        await asyncio.sleep(2)
                    self.login_status = "errore: tempo scaduto senza accesso"
                finally:
                    await ctx.close()
        except Exception as e:  # noqa: BLE001
            self.login_status = f"errore: {str(e)[:200]} (hai chiuso la finestra prima di accedere?)"

    async def logout(self) -> None:
        import shutil
        async with self._lock:
            shutil.rmtree(self.profile_dir, ignore_errors=True)
        self._needs_login = False
        self.login_status = "sessione eliminata"

    # ---------------------------------------------------------------- scansione
    async def search(self, q: Query) -> list[Listing]:
        from playwright.async_api import TimeoutError as PWTimeout
        from playwright.async_api import async_playwright
        params = {"query": q.keywords, "sortBy": "creation_time_descend", "exact": "false"}
        if q.min_price is not None:
            params["minPrice"] = f"{int(q.min_price)}"
        if q.max_price is not None:
            params["maxPrice"] = f"{int(q.max_price)}"
        url = "https://www.facebook.com/marketplace/search?" + urlencode(params)
        async with self._lock:
            await self.limiter.wait()
            async with async_playwright() as pw:
                ctx = await self._context(pw, headless=not config.flag("facebook_show_browser"))
                try:
                    page = ctx.pages[0] if ctx.pages else await ctx.new_page()
                    await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                    await page.wait_for_timeout(random.randint(2500, 4500))
                    cur = page.url
                    if "/login" in cur or await page.locator('input[name="pass"]').count():
                        self._needs_login = True
                        self.marker.unlink(missing_ok=True)
                        raise AuthRequiredError("sessione Facebook scaduta: rifai l'accesso dalle Impostazioni")
                    if "checkpoint" in cur:
                        raise BlockedError("Facebook richiede una verifica di sicurezza (checkpoint): apri Facebook a mano con quell'account")
                    try:
                        await page.wait_for_selector('a[href*="/marketplace/item/"]', timeout=15000)
                    except PWTimeout:
                        body = await page.inner_text("body")
                        if re.search(r"nessun (risultato|annuncio)|no results|no listings", body, re.I):
                            return []
                        dump(self.name, await page.content())
                        raise AdapterError("nessuna scheda trovata: layout cambiato o pagina non caricata")
                    await page.mouse.wheel(0, 1600)
                    await page.wait_for_timeout(random.randint(1200, 2200))
                    raw = await page.eval_on_selector_all('a[href*="/marketplace/item/"]', _JS)
                finally:
                    await ctx.close()
        return parse_cards(raw)[: q.limit]
