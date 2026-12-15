"""Punto d'ingresso di Radar Usato per Windows: server web + icona nella tray + apertura del browser.

Uso:  RadarUsato.exe               avvio normale (apre la dashboard)
      RadarUsato.exe --minimized   come sopra ma senza aprire il browser (usato dall'avvio con Windows)
      RadarUsato.exe --selftest    verifica l'ambiente e scrive un report nella cartella dati
      RadarUsato.exe --no-tray     senza icona (utile per diagnosi)
"""
import argparse
import logging
import os
import sys
import threading
import time
import webbrowser
from logging.handlers import RotatingFileHandler


def _fix_stdio() -> None:
    """Un exe «senza console» ha stdout/stderr None: uvicorn e logging andrebbero in errore."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w"))


def _setup_logging(path) -> None:
    h = RotatingFileHandler(path, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S"))
    root = logging.getLogger()
    root.handlers[:] = [h]
    root.setLevel(os.environ.get("LOG_LEVEL", "INFO"))
    logging.getLogger("httpx").setLevel(logging.WARNING)


def selftest() -> int:
    from app import paths, sysinfo, windows
    results: list[tuple[str, bool, str]] = []

    def check(name, fn):
        try:
            results.append((name, True, str(fn() or "ok")))
        except Exception as e:  # noqa: BLE001
            results.append((name, False, f"{e.__class__.__name__}: {e}"))

    def _data():
        f = paths.data_dir() / ".selftest"
        f.write_text("x")
        f.unlink()
        return paths.data_dir()

    def _db():
        from app import db
        db.init()
        return "database aperto"

    def _port():
        port = int(os.environ.get("RADAR_PORT", "8080"))
        if sysinfo.health_ok(port):
            return f"porta {port}: Radar Usato è già in esecuzione"
        assert sysinfo.is_port_free("127.0.0.1", port), f"porta {port} occupata da un altro programma"
        return f"porta {port} libera"

    def _reg():
        assert windows.IS_WIN, "non è Windows"
        return f"avvio automatico: {'attivo' if windows.autostart_enabled() else 'disattivo'}; comando: {windows.startup_command()}"

    def _ps():
        import subprocess
        r = subprocess.run([windows._powershell(), "-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"],
                           capture_output=True, text=True, timeout=20, creationflags=windows.CREATE_NO_WINDOW)
        assert r.returncode == 0, r.stderr
        return "PowerShell " + r.stdout.strip()

    def _toast():
        windows.register_aumid()
        windows.show_toast("Radar Usato", ["Prova delle notifiche toast: se vedi questo messaggio funziona."])
        return "toast inviato (controlla il centro notifiche)"

    def _tray():
        import pystray  # noqa: F401
        from app import icon
        icon.draw_icon(64)
        return "pystray e Pillow disponibili"

    def _edge():
        assert windows.edge_installed(), "Microsoft Edge non trovato (serve solo per Facebook Marketplace)"
        import importlib.util
        assert importlib.util.find_spec("playwright"), "Playwright non incluso in questa versione (build -Lite)"
        return "Edge e Playwright presenti"

    for n, f in [("Cartella dati scrivibile", _data), ("Database SQLite", _db), ("Porta di rete", _port),
                 ("Registro di Windows", _reg), ("Windows PowerShell", _ps), ("Notifica toast", _toast),
                 ("Icona nella tray", _tray), ("Facebook (Edge + Playwright)", _edge)]:
        check(n, f)
    report = "\n".join(f"[{'OK ' if ok else 'ERR'}] {n}: {d}" for n, ok, d in results)
    out = paths.data_dir() / "selftest.txt"
    out.write_text(report + "\n", encoding="utf-8")
    windows.message_box(report + f"\n\nReport salvato in:\n{out}", "Radar Usato - autodiagnosi")
    return 0 if all(ok for n, ok, _ in results if not n.startswith("Facebook")) else 1


def main() -> int:
    _fix_stdio()
    ap = argparse.ArgumentParser(prog="RadarUsato")
    ap.add_argument("--minimized", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--no-tray", action="store_true")
    args = ap.parse_args()

    from app import paths, sysinfo, windows
    first_run = paths.ensure_default_config()            # crea cartella dati + config.env di default
    _setup_logging(paths.log_file())
    log = logging.getLogger("radar.launcher")
    if args.selftest:
        return selftest()

    from app import config, db
    db.init()
    port = int(os.environ.get("RADAR_PORT", "8080"))
    host = "0.0.0.0" if config.flag("lan_access") else "127.0.0.1"
    url = f"http://localhost:{port}"

    if sysinfo.health_ok(port):                           # doppio clic con l'app già avviata: apri solo il browser
        webbrowser.open(url)
        return 0
    if not sysinfo.is_port_free(host, port):
        windows.message_box(f"La porta {port} è occupata da un altro programma.\n"
                            f"Cambia RADAR_PORT in:\n{paths.config_file()}", error=True)
        return 1

    try:
        from app import icon
        png = paths.data_dir() / "icon.png"
        icon.draw_icon(128).save(png)
        windows.register_aumid(png)
        windows.sync_autostart()
    except Exception:  # noqa: BLE001 — non deve impedire l'avvio
        log.exception("inizializzazione integrazione Windows")

    import uvicorn
    from app.main import app
    from app.scheduler import scheduler
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_config=None, loop="asyncio"))
    thread = threading.Thread(target=server.run, name="uvicorn", daemon=True)
    thread.start()
    for _ in range(100):
        if server.started or not thread.is_alive():
            break
        time.sleep(0.2)
    if not server.started:
        windows.message_box(f"Impossibile avviare il server.\nDettagli nel log:\n{paths.log_file()}", error=True)
        return 1
    log.info("avviato su %s:%d (v%s)", host, port, __import__("app.version", fromlist=["x"]).__version__)

    if first_run or (not args.minimized and config.flag("open_browser")):
        webbrowser.open(url)

    def stop() -> None:
        server.should_exit = True

    try:
        if args.no_tray:
            thread.join()
        else:
            from app import tray
            tray.run(url, scheduler, stop)               # bloccante fino a «Esci»
    except Exception:  # noqa: BLE001
        log.exception("tray non disponibile: continuo senza icona")
        thread.join()
    stop()
    thread.join(timeout=10)
    return 0


if __name__ == "__main__":
    sys.exit(main())
