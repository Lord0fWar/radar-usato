"""Piccole utilità di rete/sistema (portabili)."""
import socket
import urllib.request


def local_ips() -> list[str]:
    ips: list[str] = []
    try:  # trucco UDP: nessun pacchetto inviato, serve solo a scoprire l'interfaccia in uso
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ips.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if not ip.startswith(("127.", "169.254.")) and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return ips


def is_port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def health_ok(port: int) -> bool:
    """True se un'istanza di Radar Usato risponde già su quella porta."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as r:
            return r.status == 200 and b'"ok"' in r.read()
    except Exception:  # noqa: BLE001
        return False
