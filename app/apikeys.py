"""API-Schlüssel – Zugang für Programme wie Claude (MCP-Erweiterung) ohne Passwort.

- Ein Schlüssel gehört einem Benutzer und handelt mit genau dessen Rechten (Chef sieht alles, Mitarbeiter ihre Projekte).
- Er gilt nur für den Helpdesk: Tickets lesen, Entwürfe/Notizen schreiben, Status setzen, Kategorien und Textbausteine
  lesen. Verwaltung, Benutzer, Sicherungen, Einstellungen usw. antworten mit 403.
- Antworten an Melder senden darf er nur mit „can_send“. Sonst bleibt es bei Entwürfen, die ein Mensch freigibt.
- Gespeichert wird nur der SHA-256-Hash; der Schlüssel selbst wird beim Anlegen genau einmal angezeigt.
- Der Chef schaltet die Funktion unter Verwaltung → Helpdesk → Einstellungen ein (Standard: aus).
"""
import hashlib
import re
import secrets
import sqlite3
from typing import Optional

from fastapi import HTTPException, Request, status

from .config import settings
from .db import audit, get_setting
from .timeutil import now_utc_str

PREFIX = "zm_"
KEY_RE = re.compile(r"^zm_[A-Za-z0-9_-]{40,60}$")

# Was ein Schlüssel darf: (Methode, Pfad ohne root_path)
_ALLOWED = (
    ("GET", re.compile(r"^/api/v1/(me|projects|snippets|helpdesk/categories)$")),
    ("GET", re.compile(r"^/api/v1/tickets(/counts|/\d+(/files/\d+)?)?$")),
    ("POST", re.compile(r"^/api/v1/tickets/\d+/messages(/\d+/send)?$")),
    ("PATCH", re.compile(r"^/api/v1/tickets/\d+(/messages/\d+)?$")),
    ("DELETE", re.compile(r"^/api/v1/tickets/\d+/messages/\d+$")),
)


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def enabled(conn: sqlite3.Connection) -> bool:
    return get_setting(conn, "hd_api") == "1" and get_setting(conn, "module_helpdesk") == "1"


def bearer(request: Request) -> Optional[str]:
    """Schlüssel aus „Authorization: Bearer zm_…“ – andere Authorization-Header gehen uns nichts an."""
    value = request.headers.get("authorization") or ""
    if value[:7].lower() != "bearer ":
        return None
    token = value[7:].strip()
    return token if token.startswith(PREFIX) else None


def _path(request: Request) -> str:
    path = request.scope.get("path") or "/"
    root = settings.root_path
    if root and path.startswith(root):
        path = path[len(root):] or "/"
    return path


def allowed(method: str, path: str) -> bool:
    return any(m == method.upper() and rx.match(path) for m, rx in _ALLOWED)


def create(conn: sqlite3.Connection, user_id: int, name: str, can_send: bool) -> dict:
    key = PREFIX + secrets.token_urlsafe(36)
    cur = conn.execute("INSERT INTO api_keys(user_id, name, key_hash, prefix, can_send, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                       (user_id, name, _sha256(key), key[:10], 1 if can_send else 0, now_utc_str()))
    return {"id": cur.lastrowid, "key": key}


def user_from_key(conn: sqlite3.Connection, request: Request, token: str) -> sqlite3.Row:
    """Prüft Schlüssel, Freischaltung und erlaubten Pfad. Liefert den Benutzer; merkt sich den Schlüssel in request.state."""
    if not KEY_RE.match(token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "API-Schlüssel ungültig")
    row = conn.execute("SELECT k.id AS key_id, k.name AS key_name, k.can_send, k.revoked_at, u.* FROM api_keys k "
                       "JOIN users u ON u.id = k.user_id WHERE k.key_hash = ?", (_sha256(token),)).fetchone()
    if not row or row["revoked_at"] or not row["active"]:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "API-Schlüssel ungültig oder widerrufen")
    if not enabled(conn):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Der Claude-Zugang ist abgeschaltet (Verwaltung → Helpdesk → Einstellungen)")
    method, path = request.method, _path(request)
    if not allowed(method, path):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Mit einem API-Schlüssel ist nur der Helpdesk erreichbar")
    conn.execute("UPDATE api_keys SET last_used_at = ? WHERE id = ?", (now_utc_str(), row["key_id"]))
    if method != "GET":
        audit(conn, row["id"], "api_key_request", f"api_key:{row['key_id']}", f"{row['key_name']} · {method} {path}")
    request.state.api_key = {"id": row["key_id"], "name": row["key_name"], "can_send": bool(row["can_send"])}
    return conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()


def require_send(request: Request) -> None:
    """403, wenn die Anfrage über einen Schlüssel ohne Sende-Recht kommt."""
    key = getattr(request.state, "api_key", None)
    if key and not key["can_send"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Dieser API-Schlüssel darf keine Antworten senden – nur Entwürfe anlegen")


def out(r: sqlite3.Row) -> dict:
    from .timeutil import local_iso
    keys = r.keys()
    return {"id": r["id"], "name": r["name"], "prefix": r["prefix"] + "…", "can_send": bool(r["can_send"]),
            "created_at": local_iso(r["created_at"]), "last_used_at": local_iso(r["last_used_at"]),
            "revoked": bool(r["revoked_at"]),
            "user": r["user_name"] if "user_name" in keys else None}
