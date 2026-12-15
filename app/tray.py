"""Icona nella system tray (pystray): apri dashboard, pausa/riprendi, cartella dati, esci."""
import webbrowser

from . import icon, paths, windows


def run(url: str, scheduler, on_quit) -> None:
    """Bloccante: va chiamata dal thread principale. Ritorna quando l'utente sceglie «Esci»."""
    import pystray

    def state_title(p: bool) -> str:
        return "Radar Usato (in pausa)" if p else "Radar Usato"

    tray = pystray.Icon("RadarUsato", icon.draw_icon(64, scheduler.paused), state_title(scheduler.paused))

    def toggle(_icon, _item):
        scheduler.set_paused(not scheduler.paused)

    def quit_(_icon, _item):
        on_quit()
        tray.stop()

    tray.menu = pystray.Menu(
        pystray.MenuItem("Apri dashboard", lambda *_: webbrowser.open(url), default=True),
        pystray.MenuItem(lambda _i: "Riprendi il monitoraggio" if scheduler.paused else "Metti in pausa il monitoraggio", toggle),
        pystray.MenuItem("Apri cartella dati", lambda *_: windows.open_folder(paths.data_dir())),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Esci", quit_),
    )

    def on_pause(paused: bool) -> None:           # chiamata anche quando la pausa arriva dalla dashboard
        tray.icon = icon.draw_icon(64, paused)
        tray.title = state_title(paused)
        tray.update_menu()

    scheduler.listeners.append(on_pause)
    tray.run()
