"""API-Schlüssel – Zugang für Programme wie Claude (MCP-Erweiterung) ohne Passwort.

- Ein Schlüssel gehört einem Benutzer und handelt mit genau dessen Rechten (Chef sieht alles, Mitarbeiter ihre Projekte).
- Er gilt nur für seine Bereiche (ab 1.4): „helpdesk“ (Tickets lesen, Entwürfe/Notizen, Status, Kategorien,
  Textbausteine) und/oder „tasks“ (Aufgaben lesen, anlegen, ändern, erledigen – nicht löschen). Verwaltung, Benutzer,
  Sicherungen, Einstellungen usw. antworten immer mit 403. Ein Bereich gilt nur, solange sein Modul eingeschaltet ist.
- Antworten an Melder senden darf er nur mit „can_send“. Sonst bleibt es bei Entwürfen, die ein Mensch freigibt.
- Gespeichert wird nur der SHA-256-Hash; der Schlüssel selbst wird beim Anlegen genau einmal angezeigt.
- Der Chef schaltet die Funktion unter Verwaltung → Module → Claude-Zugang ein (Standard: aus).
- Die MCP-Erweiterung holt ihre Werkzeuge über /api/v1/mcp/tools und ruft sie über /api/v1/mcp/call auf (siehe mcp_tools.py).
"""
import hashlib
import re
import secrets
import sqlite3
from typing import List, Optional, Sequence

from fastapi import HTTPException, Request, status

from .config import settings
from .db import audit, get_setting
from .timeutil import now_utc_str

PREFIX = "zm_"
KEY_RE = re.compile(r"^zm_[A-Za-z0-9_-]{40,60}$")

SCOPES = {"helpdesk": "Helpdesk", "tasks": "Aufgaben"}
SCOPE_MODULE = {"helpdesk": "helpdesk", "tasks": "tasks"}

# Was ein Schlüssel darf: Bereich → (Methode, Pfad ohne root_path); None = jeder Schlüssel
_ALLOWED = (
    (None, "GET", re.compile(r"^/api/v1/(me|projects|mcp/tools)$")),
    (None, "POST", re.compile(r"^/api/v1/mcp/call$")),
    ("helpdesk", "GET", re.compile(r"^/api/v1/(snippets|helpdesk/categories)$")),
    ("helpdesk", "GET", re.compile(r"^/api/v1/tickets(/counts|/\d+(/files/\d+)?)?$")),
    ("helpdesk", "POST", re.compile(r"^/api/v1/tickets/\d+/messages(/\d+/send)?$")),
    ("helpdesk", "PATCH", re.compile(r"^/api/v1/tickets/\d+(/messages/\d+)?$")),
    ("helpdesk", "DELETE", re.compile(r"^/api/v1/tickets/\d+/messages/\d+$")),
    ("tasks", "GET", re.compile(r"^/api/v1/tasks(/counts|/parse)?$")),
    ("tasks", "POST", re.compile(r"^/api/v1/tasks$")),
    ("tasks", "PATCH", re.compile(r"^/api/v1/tasks/\d+$")),
)


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def enabled(conn: sqlite3.Connection) -> bool:
    return get_setting(conn, "hd_api") == "1"


def parse_scopes(value: str) -> List[str]:
    return [x for x in (value or "").split(",") if x in SCOPES]


def active_scopes(conn: sqlite3.Connection, scopes: List[str]) -> List[str]:
    """Bereiche des Schlüssels, deren Modul gerade eingeschaltet ist."""
    return [s for s in scopes if get_setting(conn, "module_" + SCOPE_MODULE[s]) == "1"]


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


def allowed(method: str, path: str, scopes: Sequence[str] = ("helpdesk",)) -> bool:
    return any(m == method.upper() and rx.match(path) and (scope is None or scope in scopes) for scope, m, rx in _ALLOWED)


def create(conn: sqlite3.Connection, user_id: int, name: str, can_send: bool, scopes: Sequence[str] = ("helpdesk",)) -> dict:
    key = PREFIX + secrets.token_urlsafe(36)
    cur = conn.execute("INSERT INTO api_keys(user_id, name, key_hash, prefix, can_send, created_at, scopes) VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (user_id, name, _sha256(key), key[:10], 1 if can_send else 0, now_utc_str(), ",".join(scopes)))
    return {"id": cur.lastrowid, "key": key}


def user_from_key(conn: sqlite3.Connection, request: Request, token: str) -> sqlite3.Row:
    """Prüft Schlüssel, Freischaltung und erlaubten Pfad. Liefert den Benutzer; merkt sich den Schlüssel in request.state."""
    if not KEY_RE.match(token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "API-Schlüssel ungültig")
    row = conn.execute("SELECT k.id AS key_id, k.name AS key_name, k.can_send, k.revoked_at, k.scopes AS key_scopes, u.* FROM api_keys k "
                       "JOIN users u ON u.id = k.user_id WHERE k.key_hash = ?", (_sha256(token),)).fetchone()
    if not row or row["revoked_at"] or not row["active"]:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "API-Schlüssel ungültig oder widerrufen")
    if not enabled(conn):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Der Claude-Zugang ist abgeschaltet (Verwaltung → Module → Claude-Zugang)")
    scopes = parse_scopes(row["key_scopes"])
    active = active_scopes(conn, scopes)
    method, path = request.method, _path(request)
    if not allowed(method, path, active):
        names = ", ".join(SCOPES[s] for s in active) or "nichts (Modul abgeschaltet?)"
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Dieser API-Schlüssel gilt nur für: {names}")
    conn.execute("UPDATE api_keys SET last_used_at = ? WHERE id = ?", (now_utc_str(), row["key_id"]))
    if method != "GET" and path != "/api/v1/mcp/call":  # MCP-Aufrufe protokolliert mcp_tools mit Werkzeugname
        audit(conn, row["id"], "api_key_request", f"api_key:{row['key_id']}", f"{row['key_name']} · {method} {path}")
    request.state.api_key = {"id": row["key_id"], "name": row["key_name"], "can_send": bool(row["can_send"]),
                             "scopes": scopes, "active_scopes": active}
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
            "scopes": parse_scopes(r["scopes"]) if "scopes" in keys else ["helpdesk"],
            "user": r["user_name"] if "user_name" in keys else None}
