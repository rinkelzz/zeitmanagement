"""Einstellungen, Port, Testmail und Änderungsprotokoll."""
import csv
import io
import re
import sqlite3
from datetime import date, timedelta
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import modules as mods
from .. import netcfg, portcfg
from ..config import MODES, THEMES, settings as app_settings
from ..csvsafe import row as safe_row
from ..db import audit, get_db, get_setting, set_setting
from ..dsm import write_ui_config
from ..mailer import MailError, send_mail, smtp_config, valid_email
from ..security import admin_user, current_user
from ..timeutil import day_start_utc, local_iso, parse_utc, to_local, to_utc_str

router = APIRouter(prefix="/api/v1", tags=["Einstellungen"])


class SettingsIn(BaseModel):
    mode: Optional[str] = Field(None, description="single (eine Person) oder team")
    theme_default: Optional[str] = Field(None, description="Standard-Design für alle (classic, dsm, dark, warm)")
    public_url: Optional[str] = Field(None, max_length=200, description="z. B. https://zeit.meinedomain.de – leer = automatisch")
    dsm_login: Optional[bool] = None
    dsm_auto_create: Optional[bool] = None
    dsm_admins: Optional[bool] = None
    dsm_url: Optional[str] = Field(None, max_length=200)
    smtp_host: Optional[str] = Field(None, max_length=200)
    smtp_port: Optional[int] = Field(None, ge=1, le=65535)
    smtp_security: Optional[str] = Field(None, description="starttls, ssl oder none")
    smtp_user: Optional[str] = Field(None, max_length=200)
    smtp_password: Optional[str] = Field(None, max_length=200, description="leer lassen = unverändert")
    smtp_from: Optional[str] = Field(None, max_length=200)
    smtp_from_name: Optional[str] = Field(None, max_length=100)
    reminders_enabled: Optional[bool] = Field(None, description="Tägliche Erinnerungs-Mail an alle mit E-Mail-Adresse")
    reminder_hour: Optional[int] = Field(None, ge=0, le=23, description="ab dieser Stunde wird verschickt")
    modules: Optional[Dict[str, bool]] = Field(None, description="Module an/aus: tasks, times, calendar, roster, helpdesk")
    claude_access: Optional[bool] = Field(None, description="Claude-Zugang: Benutzer dürfen API-Schlüssel anlegen")


ADMIN_ONLY = ("smtp_", "dsm_url", "public_url_env", "trusted_proxies")


def settings_out(conn) -> dict:
    return {
        "mode": get_setting(conn, "mode"),
        "modes": MODES,
        "company_name": get_setting(conn, "company_name"),
        "theme_default": get_setting(conn, "theme_default") or "classic",
        "themes": THEMES,
        "public_url": get_setting(conn, "public_url"),
        "public_url_env": app_settings.public_url,
        "port": app_settings.port,
        "lan_access": portcfg.lan_access(),
        "trusted_proxies": get_setting(conn, "trusted_proxies"),
        "dsm_login": get_setting(conn, "dsm_login") == "1",
        "dsm_auto_create": get_setting(conn, "dsm_auto_create") == "1",
        "dsm_admins": get_setting(conn, "dsm_admins") == "1",
        "dsm_url": get_setting(conn, "dsm_url"),
        "smtp_host": get_setting(conn, "smtp_host"),
        "smtp_port": int(get_setting(conn, "smtp_port") or 587),
        "smtp_security": get_setting(conn, "smtp_security") or "starttls",
        "smtp_user": get_setting(conn, "smtp_user"),
        "smtp_password_set": bool(get_setting(conn, "smtp_password")),
        "smtp_from": get_setting(conn, "smtp_from"),
        "smtp_from_name": get_setting(conn, "smtp_from_name"),
        "reminders_enabled": get_setting(conn, "reminders_enabled") == "1",
        "reminder_hour": int(get_setting(conn, "reminder_hour") or 7),
        "modules": mods.all_states(conn),
        "module_names": mods.MODULES,
        "claude_access": get_setting(conn, "hd_api") == "1",
    }


@router.get("/settings")
def get_settings(user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    out = settings_out(conn)
    if not user["is_admin"]:  # Mailserver-Zugang und interne Adressen gehen nur den Chef etwas an
        for k in [k for k in out if k.startswith(ADMIN_ONLY)]:
            out.pop(k)
    return out


@router.patch("/settings")
def update_settings(data: SettingsIn, admin=Depends(admin_user), conn: sqlite3.Connection = Depends(get_db)):
    changes = data.model_dump(exclude_unset=True)
    if changes.get("mode") is not None:
        if data.mode not in MODES:
            raise HTTPException(400, "Modus muss single oder team sein")
        if data.mode == "single" and get_setting(conn, "mode") != "single":
            others = conn.execute("SELECT display_name FROM users WHERE active = 1 AND id != ? ORDER BY display_name",
                                  (admin["id"],)).fetchall()
            if others:
                names = ", ".join(r[0] for r in others[:5]) + (" …" if len(others) > 5 else "")
                raise HTTPException(400, "Für „Einzelperson“ darf nur noch dein eigener Zugang aktiv sein. "
                                         f"Bitte zuerst diese Benutzer deaktivieren: {names}")
        set_setting(conn, "mode", data.mode)
    if changes.get("theme_default") is not None:
        if data.theme_default not in THEMES:
            raise HTTPException(400, "Unbekanntes Design")
        set_setting(conn, "theme_default", data.theme_default)
    for key in ("dsm_login", "dsm_auto_create", "dsm_admins"):
        if changes.get(key) is not None:
            set_setting(conn, key, "1" if changes[key] else "0")
    if changes.get("dsm_url"):
        from ..dsm_auth import local_dsm_url
        url = local_dsm_url(data.dsm_url)
        if not url:
            raise HTTPException(400, "Die DSM-Adresse muss auf die NAS selbst zeigen, z. B. http://127.0.0.1:5000 "
                                     "oder https://localhost:5001 – andere Rechner sind aus Sicherheitsgründen nicht erlaubt.")
        set_setting(conn, "dsm_url", url)
    for key in ("smtp_host", "smtp_user", "smtp_from_name"):
        if key in changes:
            set_setting(conn, key, (changes[key] or "").strip())
    if "smtp_from" in changes:
        addr = (data.smtp_from or "").strip()
        if addr and not valid_email(addr):
            raise HTTPException(400, "Absenderadresse ist ungültig")
        set_setting(conn, "smtp_from", addr)
    if changes.get("smtp_port") is not None:
        set_setting(conn, "smtp_port", str(data.smtp_port))
    if changes.get("smtp_security") is not None:
        if data.smtp_security not in ("starttls", "ssl", "none"):
            raise HTTPException(400, "Verschlüsselung muss starttls, ssl oder none sein")
        set_setting(conn, "smtp_security", data.smtp_security)
    if changes.get("reminders_enabled") is not None:
        set_setting(conn, "reminders_enabled", "1" if data.reminders_enabled else "0")
    if changes.get("reminder_hour") is not None:
        set_setting(conn, "reminder_hour", str(data.reminder_hour))
    if data.modules is not None:
        mods.set_states(conn, data.modules)
    if data.claude_access is not None:
        set_setting(conn, "hd_api", "1" if data.claude_access else "0")
    if data.smtp_password:  # leer = unverändert
        set_setting(conn, "smtp_password", data.smtp_password)
    if "public_url" in changes:
        url = (data.public_url or "").strip().rstrip("/")
        if url and not re.match(r"^https?://[^\s/]+(/[^\s]*)?$", url):
            raise HTTPException(400, "Adresse muss mit http:// oder https:// beginnen, z. B. https://zeit.meinedomain.de")
        set_setting(conn, "public_url", url)
        write_ui_config(conn)
    if changes:
        logged = {k: ("***" if k == "smtp_password" else v) for k, v in changes.items()}
        audit(conn, admin["id"], "settings_updated", "settings", str(logged))
    return settings_out(conn)


class PortIn(BaseModel):
    port: int = Field(..., ge=1, le=65535)


@router.post("/settings/port")
def change_port(data: PortIn, request: Request, admin=Depends(admin_user), conn: sqlite3.Connection = Depends(get_db)):
    """Port ändern. Die App startet sich danach selbst neu (dauert wenige Sekunden)."""
    old = app_settings.port
    if data.port == old:
        return {"ok": True, "port": old, "restart": False}
    try:
        portcfg.check_port(data.port)
    except portcfg.PortError as e:
        raise HTTPException(400, str(e))
    audit(conn, admin["id"], "port_changed", "settings", f"{old} → {data.port}")
    try:
        portcfg.apply(data.port)
    except (portcfg.PortError, OSError) as e:
        raise HTTPException(500, f"Port konnte nicht gespeichert werden: {e}")
    host = request.url.hostname or "localhost"
    return {"ok": True, "port": data.port, "restart": True,
            "direct_url": f"{request.url.scheme}://{host}:{data.port}{app_settings.root_path}/"}


class LanIn(BaseModel):
    lan: bool


@router.post("/settings/lan")
def change_lan(data: LanIn, admin=Depends(admin_user), conn: sqlite3.Connection = Depends(get_db)):
    """Direkt im Netzwerk erreichbar (http://NAS:Port) ein- oder ausschalten. Die App startet sich danach neu."""
    if data.lan == portcfg.lan_access():
        return {"ok": True, "lan": data.lan, "restart": False}
    audit(conn, admin["id"], "lan_access_changed", "settings", "Direktzugriff im Netzwerk " + ("an" if data.lan else "aus"))
    try:
        portcfg.apply_lan(data.lan)
    except OSError as e:
        raise HTTPException(500, f"Einstellung konnte nicht gespeichert werden: {e}")
    return {"ok": True, "lan": data.lan, "restart": True}


class ProxyIn(BaseModel):
    proxies: str = Field("", max_length=200, description="IP-Adressen von Reverse Proxys im Heimnetz, mit Komma getrennt – leer = nur die NAS selbst")


@router.post("/settings/proxy")
def change_proxy(data: ProxyIn, admin=Depends(admin_user), conn: sqlite3.Connection = Depends(get_db)):
    """Reverse Proxy auf einem anderen Gerät im Heimnetz (z. B. Nginx Proxy Manager): nur von diesen Adressen
    wird die echte Absenderadresse (X-Forwarded-For) übernommen. Gilt sofort, ohne Neustart."""
    try:
        proxies = netcfg.parse_proxies(data.proxies)
    except netcfg.NetError as e:
        raise HTTPException(400, str(e))
    value = ", ".join(proxies)
    if value != get_setting(conn, "trusted_proxies"):
        set_setting(conn, "trusted_proxies", value)
        audit(conn, admin["id"], "proxy_changed", "settings", value or "nur die NAS selbst")
    conn.commit()
    netcfg.refresh()
    return {"ok": True, "trusted_proxies": value}


class MailTestIn(BaseModel):
    to: str = Field(..., max_length=200)


@router.post("/settings/mail-test")
def mail_test(data: MailTestIn, admin=Depends(admin_user), conn: sqlite3.Connection = Depends(get_db)):
    try:
        send_mail(conn, data.to.strip(), "Zeitmanagement: Testmail",
                  "Hallo,\n\nder Mailversand des Zeitmanagements funktioniert.\n")
    except MailError as e:
        raise HTTPException(400, str(e))
    audit(conn, admin["id"], "mail_test", "", data.to)
    return {"ok": True, "message": f"Testmail an {data.to.strip()} verschickt"}


@router.post("/me/reminder-test")
def reminder_test(user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    """Die eigene Erinnerung sofort schicken (unabhängig von Uhrzeit und ob sie heute schon kam)."""
    from .. import reminders
    from ..timeutil import today_local
    if not user["email"]:
        raise HTTPException(400, "Bitte zuerst unter „Mein Zugang“ eine E-Mail-Adresse eintragen")
    try:
        r = reminders.send_for(conn, user, today_local().isoformat())
    except MailError as e:
        raise HTTPException(400, str(e))
    if r["status"] == "empty":
        return {"ok": True, "message": "Heute ist nichts fällig – es wurde keine Mail verschickt."}
    return {"ok": True, "message": f"Erinnerung mit {r['count']} Aufgabe{'n' if r['count'] != 1 else ''} an {user['email']} verschickt"}


# --- Änderungsprotokoll -------------------------------------------------------

AUDIT_CATEGORIES = {"aufgaben": "Aufgaben", "kalender": "Kalender", "dienstplan": "Dienstplan", "helpdesk": "Helpdesk", "zeiten": "Zeiten", "projekte": "Projekte & Kunden", "anmeldung": "Anmeldung",
                    "benutzer": "Benutzer", "einstellungen": "Einstellungen", "sicherung": "Datensicherung"}
AUDIT_ACTIONS = {
    "task_created": ("aufgaben", "Aufgabe angelegt"),
    "task_updated": ("aufgaben", "Aufgabe geändert"),
    "task_done": ("aufgaben", "Aufgabe erledigt"),
    "task_reopened": ("aufgaben", "Aufgabe wieder geöffnet"),
    "task_deleted": ("aufgaben", "Aufgabe gelöscht"),
    "shift_saved": ("dienstplan", "Schicht eingetragen"),
    "shift_deleted": ("dienstplan", "Schicht entfernt"),
    "shift_type_saved": ("dienstplan", "Schichtart gespeichert"),
    "roster_copied": ("dienstplan", "Woche kopiert"),
    "roster_published": ("dienstplan", "Woche veröffentlicht"),
    "roster_unpublished": ("dienstplan", "Veröffentlichung zurückgenommen"),
    "event_created": ("kalender", "Termin angelegt"),
    "event_updated": ("kalender", "Termin geändert"),
    "event_deleted": ("kalender", "Termin gelöscht"),
    "calendar_feed_created": ("kalender", "Kalender-Abo-Link erzeugt"),
    "calendar_feed_deleted": ("kalender", "Kalender-Abo-Link gesperrt"),
    "time_started": ("zeiten", "Stoppuhr gestartet"),
    "time_stopped": ("zeiten", "Stoppuhr gestoppt"),
    "time_added": ("zeiten", "Zeit nachgetragen"),
    "time_updated": ("zeiten", "Zeit geändert"),
    "time_deleted": ("zeiten", "Zeit gelöscht"),
    "report_export": ("zeiten", "Auswertung exportiert"),
    "time_billed": ("zeiten", "Als abgerechnet markiert"),
    "time_unbilled": ("zeiten", "Abrechnung zurückgenommen"),
    "task_recurred": ("aufgaben", "Wiederholung angelegt"),
    "project_created": ("projekte", "Projekt/Liste angelegt"),
    "project_updated": ("projekte", "Projekt/Liste geändert"),
    "project_deleted": ("projekte", "Projekt/Liste gelöscht"),
    "customer_created": ("projekte", "Kunde angelegt"),
    "customer_updated": ("projekte", "Kunde geändert"),
    "login": ("anmeldung", "Anmeldung"),
    "password_changed": ("anmeldung", "Passwort geändert"),
    "profile_updated": ("benutzer", "Eigenes Profil geändert"),
    "user_created": ("benutzer", "Benutzer angelegt"),
    "user_created_dsm": ("benutzer", "Benutzer per DSM angelegt"),
    "user_admin_dsm": ("benutzer", "Chef-Rechte per DSM"),
    "user_updated": ("benutzer", "Benutzer geändert"),
    "settings_updated": ("einstellungen", "Einstellungen geändert"),
    "ticket_created": ("helpdesk", "Ticket angelegt"),
    "ticket_updated": ("helpdesk", "Ticket geändert"),
    "ticket_status": ("helpdesk", "Ticket-Status geändert"),
    "ticket_replied": ("helpdesk", "Antwort an Melder"),
    "ticket_note": ("helpdesk", "Interne Notiz"),
    "ticket_deleted": ("helpdesk", "Ticket gelöscht"),
    "tickets_purged": ("helpdesk", "Alte Tickets gelöscht"),
    "helpdesk_form": ("helpdesk", "Meldeformular geändert"),
    "helpdesk_settings": ("helpdesk", "Helpdesk-Einstellungen geändert"),
    "helpdesk_senders": ("helpdesk", "Absender-Domains geändert"),
    "helpdesk_imap": ("helpdesk", "E-Mail-Postfach geändert"),
    "inbox_discarded": ("helpdesk", "Mail verworfen"),
    "portal_login": ("helpdesk", "Anmeldung im Melder-Portal"),
    "ticket_link_renewed": ("helpdesk", "Statuslink erneuert"),
    "helpdesk_category": ("helpdesk", "Kategorie geändert"),
    "port_changed": ("einstellungen", "Port geändert"),
    "mail_test": ("einstellungen", "Testmail"),
    "export_csv": ("einstellungen", "CSV-Export"),
    "backup_created": ("sicherung", "Sicherung erstellt"),
    "backup_restored": ("sicherung", "Sicherung wiederhergestellt"),
    "backup_deleted": ("sicherung", "Sicherungen gelöscht"),
    "backup_download": ("sicherung", "Sicherung heruntergeladen"),
}
_ISO_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?\+00:00")


def _names(conn) -> dict:
    return {r["id"]: r["display_name"] for r in conn.execute("SELECT id, display_name FROM users")}


def _text(details: str, names: dict) -> str:
    """Zeitstempel in Ortszeit, „user:5“ als Name."""
    text = _ISO_UTC.sub(lambda m: to_local(parse_utc(m.group(0))).strftime("%d.%m.%Y %H:%M"), details or "")
    text = re.sub(r"\buser:(\d+)", lambda m: names.get(int(m.group(1)), "Benutzer " + m.group(1)), text)
    if text in ("local", "dsm"):
        text = {"local": "mit Passwort", "dsm": "mit DSM-Konto"}[text]
    return text


def _query(user_id, d_from, d_to, category, q):
    sql, args = " WHERE 1 = 1", []
    if user_id:
        sql += " AND (a.actor_id = ? OR a.target = ?)"
        args += [user_id, f"user:{user_id}"]
    if d_from:
        sql += " AND a.ts >= ?"
        args.append(to_utc_str(day_start_utc(d_from)))
    if d_to:
        sql += " AND a.ts < ?"
        args.append(to_utc_str(day_start_utc(d_to + timedelta(days=1))))
    if category:
        acts = [k for k, (c, _) in AUDIT_ACTIONS.items() if c == category]
        if not acts:
            raise HTTPException(400, "Unbekannter Bereich")
        sql += f" AND a.action IN ({','.join('?' * len(acts))})"
        args += acts
    if q:
        sql += " AND (a.details LIKE ? OR a.target LIKE ? OR a.action LIKE ?)"
        args += [f"%{q.strip()}%"] * 3
    return sql, args


def _rows(conn, where, args, limit, before_id=None):
    if before_id:
        where += " AND a.id < ?"
        args = args + [before_id]
    rows = conn.execute("SELECT a.*, u.display_name AS actor FROM audit_log a LEFT JOIN users u ON u.id = a.actor_id"
                        + where + " ORDER BY a.id DESC LIMIT ?", args + [limit]).fetchall()
    names = _names(conn)
    out = []
    for r in rows:
        cat, label = AUDIT_ACTIONS.get(r["action"], ("", r["action"]))
        target = r["target"] or ""
        subject = names.get(int(target[5:])) if target.startswith("user:") and target[5:].isdigit() else ""
        out.append({"id": r["id"], "ts_local": local_iso(r["ts"]), "actor": r["actor"] or "System",
                    "subject": subject or "", "category": cat, "label": label, "action": r["action"],
                    "text": _text(r["details"], names)})
    return out


@router.get("/audit")
def audit_log(
    user_id: Optional[int] = Query(None, description="Benutzer: handelnd oder betroffen"),
    from_: Optional[date] = Query(None, alias="from"),
    to: Optional[date] = None,
    category: Optional[str] = Query(None, description=", ".join(AUDIT_CATEGORIES)),
    q: Optional[str] = Query(None, max_length=100, description="Suchtext"),
    before_id: Optional[int] = Query(None, description="zum Nachladen: nur Einträge älter als diese ID"),
    limit: int = Query(200, ge=1, le=1000),
    admin=Depends(admin_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """Protokoll aller wichtigen Aktionen – neueste zuerst. Einträge lassen sich nicht ändern oder löschen."""
    where, args = _query(user_id, from_, to, category, q)
    return {"categories": AUDIT_CATEGORIES, "entries": _rows(conn, where, args, limit, before_id)}


@router.get("/audit/export.csv")
def audit_export(
    user_id: Optional[int] = None,
    from_: Optional[date] = Query(None, alias="from"),
    to: Optional[date] = None,
    category: Optional[str] = None,
    q: Optional[str] = Query(None, max_length=100),
    admin=Depends(admin_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """Änderungsprotokoll als CSV (Semikolon, für Excel). Text wird gegen Formel-Injection entschärft."""
    where, args = _query(user_id, from_, to, category, q)
    rows = _rows(conn, where, args, 100000)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(["Zeitpunkt", "Wer", "Betrifft", "Bereich", "Aktion", "Details"])
    for r in rows:
        ts = r["ts_local"][:16].replace("T", " ") if r["ts_local"] else ""
        w.writerow(safe_row([ts, r["actor"], r["subject"], AUDIT_CATEGORIES.get(r["category"], ""), r["label"], r["text"]]))
    audit(conn, admin["id"], "export_csv", "audit", f"Änderungsprotokoll, {len(rows)} Einträge")
    return Response(content="﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="aenderungsprotokoll.csv"'})
