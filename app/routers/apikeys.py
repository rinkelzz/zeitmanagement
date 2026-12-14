"""API-Schlüssel verwalten (Claude-Zugang): jeder Benutzer seine eigenen, der Chef alle."""
import sqlite3
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import apikeys, mcp_tools
from ..db import audit, get_db
from ..security import admin_user, current_user
from ..timeutil import now_utc_str

router = APIRouter(prefix="/api/v1", tags=["API-Schlüssel"])

MAX_KEYS_PER_USER = 10


class KeyIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=60, description="z. B. „Claude auf Tims PC“")
    can_send: bool = Field(False, description="darf Antworten an Melder senden (sonst nur Entwürfe und Notizen)")
    scopes: List[str] = Field(default_factory=lambda: ["helpdesk"], description="Bereiche: helpdesk, tasks")


class KeyUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=60)
    can_send: Optional[bool] = None
    scopes: Optional[List[str]] = Field(None, description="Bereiche: helpdesk, tasks")


def _check_scopes(scopes: List[str]) -> List[str]:
    clean = [s for s in dict.fromkeys(scopes) if s in apikeys.SCOPES]
    if not clean or len(clean) != len(set(scopes)):
        raise HTTPException(400, "Bitte mindestens einen Bereich wählen (helpdesk, tasks)")
    return clean


def _list(conn, where: str, args) -> list:
    rows = conn.execute("SELECT k.*, u.display_name AS user_name FROM api_keys k JOIN users u ON u.id = k.user_id "
                        f"WHERE k.revoked_at IS NULL AND {where} ORDER BY k.id DESC", args).fetchall()
    return [apikeys.out(r) for r in rows]


@router.get("/me/api-keys")
def my_keys(user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    return {"enabled": apikeys.enabled(conn), "keys": _list(conn, "k.user_id = ?", (user["id"],))}


@router.post("/me/api-keys", status_code=201)
def create_key(data: KeyIn, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    if not apikeys.enabled(conn):
        raise HTTPException(403, "Der Claude-Zugang ist abgeschaltet – der Chef kann ihn unter Verwaltung → Module → "
                                 "Claude-Zugang einschalten")
    n = conn.execute("SELECT COUNT(*) FROM api_keys WHERE user_id = ? AND revoked_at IS NULL", (user["id"],)).fetchone()[0]
    if n >= MAX_KEYS_PER_USER:
        raise HTTPException(400, f"Höchstens {MAX_KEYS_PER_USER} Schlüssel pro Benutzer – bitte einen alten widerrufen")
    scopes = _check_scopes(data.scopes)
    made = apikeys.create(conn, user["id"], data.name.strip(), data.can_send, scopes)
    audit(conn, user["id"], "api_key_created", f"api_key:{made['id']}",
          f"{data.name.strip()} · {', '.join(scopes)} · {'darf senden' if data.can_send else 'nur Entwürfe'}")
    row = conn.execute("SELECT * FROM api_keys WHERE id = ?", (made["id"],)).fetchone()
    return {**apikeys.out(row), "key": made["key"]}


@router.patch("/me/api-keys/{key_id}")
def update_my_key(key_id: int, data: KeyUpdate, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    """Bereiche, Sende-Recht oder Namen eines eigenen Schlüssels ändern – der Schlüssel selbst bleibt gleich."""
    row = conn.execute("SELECT * FROM api_keys WHERE id = ? AND user_id = ? AND revoked_at IS NULL", (key_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404, "Schlüssel nicht gefunden")
    ch = data.model_dump(exclude_unset=True)
    if ch.get("name"):
        conn.execute("UPDATE api_keys SET name = ? WHERE id = ?", (data.name.strip(), key_id))
    if data.can_send is not None:
        conn.execute("UPDATE api_keys SET can_send = ? WHERE id = ?", (1 if data.can_send else 0, key_id))
    if data.scopes is not None:
        conn.execute("UPDATE api_keys SET scopes = ? WHERE id = ?", (",".join(_check_scopes(data.scopes)), key_id))
    if ch:
        audit(conn, user["id"], "api_key_changed", f"api_key:{key_id}", f"{row['name']} – {', '.join(sorted(ch))}")
    return apikeys.out(conn.execute("SELECT * FROM api_keys WHERE id = ?", (key_id,)).fetchone())


def _revoke(conn, actor, key_id: int, own_only: bool) -> dict:
    row = conn.execute("SELECT * FROM api_keys WHERE id = ? AND revoked_at IS NULL", (key_id,)).fetchone()
    if not row or (own_only and row["user_id"] != actor["id"]):
        raise HTTPException(404, "Schlüssel nicht gefunden")
    conn.execute("UPDATE api_keys SET revoked_at = ? WHERE id = ?", (now_utc_str(), key_id))
    audit(conn, actor["id"], "api_key_revoked", f"api_key:{key_id}", row["name"])
    return {"ok": True}


@router.delete("/me/api-keys/{key_id}")
def revoke_my_key(key_id: int, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    return _revoke(conn, user, key_id, own_only=True)


@router.get("/api-keys")
def all_keys(admin=Depends(admin_user), conn: sqlite3.Connection = Depends(get_db)):
    return {"enabled": apikeys.enabled(conn), "keys": _list(conn, "1 = 1", ())}


@router.delete("/api-keys/{key_id}")
def revoke_any_key(key_id: int, admin=Depends(admin_user), conn: sqlite3.Connection = Depends(get_db)):
    return _revoke(conn, admin, key_id, own_only=False)


# ---------- MCP: Werkzeuge für die Claude-Erweiterung (nur mit API-Schlüssel) ----------

def _key_only(request: Request) -> dict:
    key = getattr(request.state, "api_key", None)
    if not key:
        raise HTTPException(403, "Nur mit API-Schlüssel (Authorization: Bearer zm_…)")
    return key


@router.get("/mcp/tools")
def mcp_list(request: Request, user=Depends(current_user)):
    """Werkzeuge, die dieser Schlüssel gerade benutzen darf (nach Bereichen und eingeschalteten Modulen)."""
    key = _key_only(request)
    return mcp_tools.listing(key["active_scopes"], user)


class McpCall(BaseModel):
    name: str = Field(..., max_length=60)
    arguments: dict = Field(default_factory=dict)


@router.post("/mcp/call")
def mcp_call(data: McpCall, request: Request, background: BackgroundTasks, user=Depends(current_user),
             conn: sqlite3.Connection = Depends(get_db)):
    """Ein Werkzeug ausführen. Fehler kommen als Text mit isError zurück (wie MCP es erwartet), nicht als HTTP-Fehler."""
    _key_only(request)
    return mcp_tools.call(conn, user, request, background, data.name, data.arguments or {})
