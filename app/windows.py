"""Integrazione con Windows 10/11: avvio automatico, notifiche toast, finestre di dialogo.

Tutto ciò che è specifico di Windows sta qui e si importa solo quando serve (winreg, ctypes.windll),
così il resto dell'app e i test restano portabili.
"""
import base64
import os
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

IS_WIN = sys.platform == "win32"
AUMID = "RadarUsato.App"                        # identità dell'app per le notifiche toast
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "RadarUsato"
CREATE_NO_WINDOW = 0x08000000


# ------------------------------------------------------------------ avvio con Windows
def startup_command() -> str:
    """Comando registrato nella chiave Run. --minimized = non aprire il browser all'avvio."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    py = Path(sys.executable)
    pyw = py.with_name("pythonw.exe")           # senza finestra console
    launcher = Path(__file__).resolve().parent.parent / "launcher.py"
    return f'"{pyw if pyw.exists() else py}" "{launcher}" --minimized'


def autostart_enabled() -> bool:
    if not IS_WIN:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_QUERY_VALUE) as k:
            winreg.QueryValueEx(k, RUN_NAME)
            return True
    except FileNotFoundError:
        return False


def set_autostart(enabled: bool) -> None:
    """HKCU\\...\\Run: per utente, senza privilegi di amministratore."""
    if not IS_WIN:
        raise RuntimeError("L'avvio automatico è disponibile solo su Windows")
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, startup_command())
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except FileNotFoundError:
                pass


def sync_autostart() -> None:
    """Se l'avvio automatico è attivo ma il percorso dell'exe è cambiato (file spostato), lo aggiorna."""
    if not IS_WIN or not autostart_enabled():
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_QUERY_VALUE) as k:
        current = winreg.QueryValueEx(k, RUN_NAME)[0]
    if current != startup_command():
        set_autostart(True)


# ------------------------------------------------------------------ notifiche toast
def register_aumid(icon_png: Path | None = None) -> None:
    """Registra il nome «Radar Usato» (e l'icona) come mittente delle notifiche, per l'utente corrente."""
    if not IS_WIN:
        return
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{AUMID}",
                            0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, "Radar Usato")
        winreg.SetValueEx(k, "IconBackgroundColor", 0, winreg.REG_SZ, "FF2B44D6")
        if icon_png:
            winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, str(icon_png))


def toast_xml(title: str, lines: list[str], url: str | None = None, image: str | Path | None = None,
              button: str = "Apri annuncio") -> str:
    texts = "".join(f"<text>{escape(t)}</text>" for t in [title, *lines] if t)
    img = f'<image placement="appLogoOverride" src={quoteattr(Path(image).as_uri())}/>' if image else ""
    launch = f" activationType=\"protocol\" launch={quoteattr(url)}" if url else ""
    actions = (f'<actions><action content={quoteattr(button)} activationType="protocol" '
               f'arguments={quoteattr(url)}/></actions>') if url else ""
    return f'<toast{launch}><visual><binding template="ToastGeneric">{texts}{img}</binding></visual>{actions}</toast>'


def _ps_script(xml: str) -> str:
    b64 = base64.b64encode(xml.encode("utf-8")).decode()   # l'XML viaggia in base64: nessun problema di virgolette
    return (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null;"
        "$x = New-Object Windows.Data.Xml.Dom.XmlDocument;"
        f"$x.LoadXml([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64}')));"
        "$t = [Windows.UI.Notifications.ToastNotification]::new($x);"
        f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{AUMID}').Show($t)"
    )


def _powershell() -> str:
    root = os.environ.get("SystemRoot")
    if root:
        p = Path(root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        if p.exists():
            return str(p)
    return "powershell.exe"


def show_toast(title: str, lines: list[str], url: str | None = None, image: str | Path | None = None) -> None:
    """Toast nativo via Windows PowerShell 5.1 (presente in ogni Windows 10/11), senza finestra visibile."""
    if not IS_WIN:
        raise RuntimeError("Le notifiche toast sono disponibili solo su Windows")
    enc = base64.b64encode(_ps_script(toast_xml(title, lines, url, image)).encode("utf-16-le")).decode()
    r = subprocess.run([_powershell(), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                        "-EncodedCommand", enc], capture_output=True, text=True, timeout=25,
                       creationflags=CREATE_NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError(f"PowerShell: {(r.stderr or r.stdout).strip()[:300]}")


# ------------------------------------------------------------------ varie
def message_box(text: str, title: str = "Radar Usato", error: bool = False) -> None:
    if IS_WIN:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, title, 0x10 if error else 0x40)
    else:
        print(f"[{title}] {text}")


def open_folder(path: Path) -> None:
    if IS_WIN:
        os.startfile(str(path))  # noqa: S606


def edge_installed() -> bool:
    roots = [os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")]
    return any(r and (Path(r) / "Microsoft" / "Edge" / "Application" / "msedge.exe").exists() for r in roots)
