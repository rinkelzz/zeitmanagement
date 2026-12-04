"""Reverse Proxy im Heimnetz und öffentliche Melder-Adresse.

- Vertrauenswürdige Reverse Proxys: Nur von diesen Adressen (und immer von der NAS selbst) werden
  X-Forwarded-For/-Proto übernommen. Gedacht für einen Proxy auf einem anderen Gerät im Heimnetz
  (z. B. Nginx Proxy Manager auf einem Proxmox-Server). Nur einzelne private Adressen, höchstens 5.
- Öffentliche Melder-Adresse (z. B. https://support.example.de): Links in Mails und Formular-Links zeigen
  dorthin. Wird die App über genau diesen Hostnamen aufgerufen, sind nur Meldeformular, Melder-Portal und
  die dafür nötigen Dateien erreichbar – Anmeldung und Verwaltung antworten mit 404.

Beide Werte stehen in der Datenbank. Die Middleware liest sie bei jeder Anfrage, deshalb werden sie
für ein paar Sekunden zwischengespeichert (nach dem Speichern sofort neu geladen).
"""
import ipaddress
import threading
import time
from typing import List, Tuple
from urllib.parse import urlsplit

LOCAL_PROXIES = ("127.0.0.1", "::1")
MAX_PROXIES = 5
CACHE_SECONDS = 10

# Was über die öffentliche Melder-Adresse erreichbar ist
PUBLIC_EXACT = ("/portal", "/api/v1/health", "/api/v1/branding", "/api/v1/branding/logo")
PUBLIC_PREFIXES = ("/melden/", "/api/v1/public/", "/portal/", "/api/v1/portal/", "/static/")

_lock = threading.Lock()
_cache: Tuple[float, Tuple[str, ...], str] = (0.0, (), "")


class NetError(ValueError):
    pass


def parse_proxies(text: str) -> List[str]:
    """„192.168.90.26, 10.0.0.2“ → Liste geprüfter Adressen. Fehler als NetError mit verständlichem Text."""
    out: List[str] = []
    for part in (text or "").replace(";", ",").replace(" ", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            ip = ipaddress.ip_address(part)
        except ValueError:
            raise NetError(f"„{part}“ ist keine IP-Adresse (Netzbereiche wie /24 gehen nicht – bitte einzelne Adressen).")
        if not ip.is_private or ip.is_loopback or ip.is_unspecified:
            raise NetError(f"{part}: nur Adressen aus dem Heimnetz (z. B. 192.168.x.x) sind erlaubt.")
        if str(ip) not in out:
            out.append(str(ip))
    if len(out) > MAX_PROXIES:
        raise NetError(f"Höchstens {MAX_PROXIES} Proxy-Adressen.")
    return out


def parse_public_url(text: str) -> str:
    """https://support.example.de → normalisiert; leer bleibt leer."""
    url = (text or "").strip().rstrip("/")
    if not url:
        return ""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.path not in ("", "/") or parts.query or parts.fragment \
            or parts.username or parts.password:
        raise NetError("Bitte nur die Adresse angeben, z. B. https://support.meinedomain.de (mit https, ohne Pfad).")
    return f"https://{parts.netloc.lower()}"


def host_of(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def _load() -> Tuple[Tuple[str, ...], str]:
    from .db import connect, get_setting
    conn = connect()
    try:
        try:
            proxies = tuple(parse_proxies(get_setting(conn, "trusted_proxies")))
        except NetError:
            proxies = ()
        return proxies, host_of(get_setting(conn, "hd_public_url"))
    finally:
        conn.close()


def _current() -> Tuple[Tuple[str, ...], str]:
    global _cache
    now = time.monotonic()
    if now - _cache[0] < CACHE_SECONDS:
        return _cache[1], _cache[2]
    with _lock:
        if now - _cache[0] >= CACHE_SECONDS:
            try:
                proxies, host = _load()
            except Exception:  # DB gerade nicht lesbar: nur die NAS selbst gilt als Proxy
                proxies, host = (), ""
            _cache = (time.monotonic(), proxies, host)
    return _cache[1], _cache[2]


def refresh() -> None:
    """Nach dem Speichern: beim nächsten Aufruf neu aus der DB lesen."""
    global _cache
    with _lock:
        _cache = (0.0, (), "")


def trusted_proxies() -> Tuple[str, ...]:
    return LOCAL_PROXIES + _current()[0]


def public_host() -> str:
    return _current()[1]


def allowed_on_public_host(path: str) -> bool:
    return path in PUBLIC_EXACT or path.startswith(PUBLIC_PREFIXES)


def request_host(headers) -> str:
    """Hostname aus dem Host-Header (ohne Port, klein)."""
    raw = ""
    for k, v in headers:
        if k == b"host":
            raw = v.decode("latin-1").strip().lower()
            break
    if raw.startswith("["):
        return raw.split("]")[0] + "]"
    return raw.rsplit(":", 1)[0] if raw.count(":") == 1 else raw
