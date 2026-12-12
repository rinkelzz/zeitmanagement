"""API-Schlüssel verwalten (Claude-Zugang): jeder Benutzer seine eigenen, der Chef alle."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import apikeys
from ..db import audit, get_db
from ..security import admin_user, current_user
from ..timeutil import now_utc_str

router = APIRouter(prefix="/api/v1", tags=["API-Schlüssel"])

MAX_KEYS_PER_USER = 10


class KeyIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=60, description="z. B. „Claude auf Tims PC“")
    can_send: bool = Field(False, description="darf Antworten an Melder senden (sonst nur Entwürfe und Notizen)")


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
        raise HTTPException(403, "Der Claude-Zugang ist abgeschaltet – der Chef kann ihn unter Verwaltung → Helpdesk → "
                                 "Einstellungen einschalten")
    n = conn.execute("SELECT COUNT(*) FROM api_keys WHERE user_id = ? AND revoked_at IS NULL", (user["id"],)).fetchone()[0]
    if n >= MAX_KEYS_PER_USER:
        raise HTTPException(400, f"Höchstens {MAX_KEYS_PER_USER} Schlüssel pro Benutzer – bitte einen alten widerrufen")
    made = apikeys.create(conn, user["id"], data.name.strip(), data.can_send)
    audit(conn, user["id"], "api_key_created", f"api_key:{made['id']}",
          f"{data.name.strip()} · {'darf senden' if data.can_send else 'nur Entwürfe'}")
    row = conn.execute("SELECT * FROM api_keys WHERE id = ?", (made["id"],)).fetchone()
    return {**apikeys.out(row), "key": made["key"]}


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
