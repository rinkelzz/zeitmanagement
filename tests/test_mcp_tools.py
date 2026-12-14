"""1.4: Werkzeuge vom Server (/api/v1/mcp/tools, /api/v1/mcp/call), Schlüssel-Bereiche, Aufgaben über Claude."""
import os
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app import __version__, dsm_auth, helpdesk, portal
from app.db import connect
from app.main import app
from app.timeutil import today_local

from .fresh import fresh_db

PW = os.environ["ZM_ADMIN_PASSWORD"]


@pytest.fixture()
def mails(monkeypatch):
    sent = []

    def fake(conn, to, subject, body, attachments=None, headers=None):
        sent.append({"to": to, "body": body})
        return f"<m{len(sent)}@x>"

    monkeypatch.setattr(helpdesk, "send_mail", fake)
    monkeypatch.setattr(portal, "send_mail", fake)
    return sent


def login(user="admin", pw=PW):
    c = TestClient(app)
    c.__enter__()
    assert c.post("/api/v1/auth/login", json={"username": user, "password": pw}).status_code == 200
    return c


@pytest.fixture()
def env(tmp_path, mails):
    dsm_auth._fails.clear()
    with fresh_db(tmp_path, mode="team", company="Rinkel Digital"):
        c = login()
        c.patch("/api/v1/settings", json={"modules": {"helpdesk": True}, "claude_access": True,
                                          "smtp_host": "mail.example.de", "smtp_from": "it@example.de"})
        c.post("/api/v1/users", json={"username": "anna", "display_name": "Anna Berg", "password": "geheim123"})
        cust = c.post("/api/v1/customers", json={"name": "Praxis Muster"}).json()["id"]
        muster = c.post("/api/v1/projects", json={"kind": "project", "name": "IT-Betreuung", "customer_id": cust}).json()["id"]
        buero = c.post("/api/v1/projects", json={"kind": "list", "name": "Büro"}).json()["id"]
        t = c.post("/api/v1/tickets", json={"project_id": muster, "title": "Theorg startet nicht", "body": "Fehler 17",
                                            "requester_name": "Sabine", "requester_email": "s@example.de"}).json()
        yield {"c": c, "muster": muster, "buero": buero, "ticket": t, "mails": mails}


def bearer(key):
    c = TestClient(app)
    c.headers["Authorization"] = f"Bearer {key}"
    return c


def key(c, scopes, can_send=False):
    r = c.post("/api/v1/me/api-keys", json={"name": "Claude", "scopes": scopes, "can_send": can_send})
    assert r.status_code == 201, r.text
    return r.json()


def call(b, name, **args):
    r = b.post("/api/v1/mcp/call", json={"name": name, "arguments": args})
    assert r.status_code == 200, r.text
    d = r.json()
    return d["content"][0]["text"], bool(d.get("isError"))


def test_switch_moved_to_general_settings(env):
    c = env["c"]
    assert c.get("/api/v1/settings").json()["claude_access"] is True
    assert c.get("/api/v1/helpdesk/settings").json()["api"] is True   # alter Schalter zeigt denselben Wert
    c.patch("/api/v1/settings", json={"claude_access": False})
    assert c.post("/api/v1/me/api-keys", json={"name": "x"}).status_code == 403
    # Claude-Zugang geht jetzt auch ohne Helpdesk-Modul (nur Aufgaben)
    c.patch("/api/v1/settings", json={"claude_access": True, "modules": {"helpdesk": False}})
    k = key(c, ["tasks"])
    assert [t["name"] for t in bearer(k["key"]).get("/api/v1/mcp/tools").json()["tools"]][:1] == ["listen_auflisten"]


def test_scopes_filter_tools_and_rest(env):
    c = env["c"]
    hd_only = bearer(key(c, ["helpdesk"])["key"])
    tasks_only = bearer(key(c, ["tasks"])["key"])
    both = bearer(key(c, ["helpdesk", "tasks"])["key"])
    names = lambda b: {t["name"] for t in b.get("/api/v1/mcp/tools").json()["tools"]}  # noqa: E731
    assert "ticket_lesen" in names(hd_only) and "aufgabe_anlegen" not in names(hd_only)
    assert "aufgabe_anlegen" in names(tasks_only) and "ticket_lesen" not in names(tasks_only)
    assert len(names(both)) == 14
    listing = both.get("/api/v1/mcp/tools").json()
    assert listing["version"] == __version__ and listing["user"] == "Administrator" and "Entwurf" in listing["instructions"]
    # REST passend zum Bereich
    assert hd_only.get("/api/v1/tasks").status_code == 403
    assert tasks_only.get("/api/v1/tickets").status_code == 403
    assert tasks_only.get("/api/v1/tasks").status_code == 200
    # Werkzeug außerhalb des Bereichs
    text, err = call(tasks_only, "ticket_lesen", ticket=env["ticket"]["number"])
    assert err and "nicht benutzen" in text
    text, err = call(both, "gibts_nicht")
    assert err
    # Aufgaben löschen geht nie
    tid = both.post("/api/v1/tasks", json={"title": "x"}).json()["id"]
    assert both.delete(f"/api/v1/tasks/{tid}").status_code == 403
    # Modul aus → Werkzeuge weg
    c.patch("/api/v1/settings", json={"modules": {"tasks": False}})
    assert names(both) == names(hd_only)
    # ohne Schlüssel (Sitzung) keine MCP-Endpunkte
    assert c.get("/api/v1/mcp/tools").status_code == 403
    assert c.post("/api/v1/mcp/call", json={"name": "listen_auflisten"}).status_code == 403


def test_existing_keys_become_helpdesk_and_can_be_extended(env):
    c = env["c"]
    with connect() as conn:
        conn.execute("PRAGMA user_version")  # Migration ist durch; neuer Schlüssel ohne Angabe = helpdesk
    k = c.post("/api/v1/me/api-keys", json={"name": "alt"}).json()
    assert k["scopes"] == ["helpdesk"]
    b = bearer(k["key"])
    assert b.get("/api/v1/tasks").status_code == 403
    assert c.patch(f"/api/v1/me/api-keys/{k['id']}", json={"scopes": ["helpdesk", "tasks"]}).json()["scopes"] == ["helpdesk", "tasks"]
    assert b.get("/api/v1/tasks").status_code == 200
    assert c.patch(f"/api/v1/me/api-keys/{k['id']}", json={"scopes": []}).status_code == 400
    assert c.patch(f"/api/v1/me/api-keys/{k['id']}", json={"scopes": ["admin"]}).status_code == 400
    assert c.post("/api/v1/me/api-keys", json={"name": "x", "scopes": ["settings"]}).status_code == 400
    # Schlüssel selbst darf sich nicht erweitern
    assert b.patch(f"/api/v1/me/api-keys/{k['id']}", json={"can_send": True}).status_code == 403
    # fremden Schlüssel nicht ändern
    anna = login("anna", "geheim123")
    assert anna.patch(f"/api/v1/me/api-keys/{k['id']}", json={"can_send": True}).status_code == 404


def test_tasks_via_claude(env):
    c = env["c"]
    b = bearer(key(c, ["tasks"])["key"])
    text, err = call(b, "listen_auflisten")
    assert not err and "IT-Betreuung (Kunde: Praxis Muster)" in text and "Büro" in text
    friday = today_local() + timedelta(days=3)
    text, err = call(b, "aufgabe_anlegen", titel="Theorg-Update einspielen", liste="Praxis Muster", faellig=friday.isoformat(),
                     prioritaet=1, notiz="Version 2027.1")
    assert not err and "Liste: IT-Betreuung" in text and f"{friday:%d.%m.%Y}" in text and "Priorität hoch" in text
    tid = int(text.split("#")[1].split()[0])
    with connect() as conn:
        t = conn.execute("SELECT * FROM tasks WHERE id = ?", (tid,)).fetchone()
        assert t["project_id"] == env["muster"] and t["notes"] == "Version 2027.1" and t["created_by"] == 1
        assert conn.execute("SELECT COUNT(*) FROM task_assignees WHERE task_id = ?", (tid,)).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'api_key_request' AND details LIKE '%aufgabe_anlegen'").fetchone()[0] == 1
    # Schnelleingabe und Zuweisen an genannte Person
    text, err = call(b, "aufgabe_anlegen", schnelleingabe="Toner bestellen morgen #büro", zustaendig=["Anna"])
    assert not err and "Liste: Büro" in text and "zuständig: Anna Berg" in text
    # ohne Liste, wenn nichts passt → Fehler mit Hinweis statt Raten
    text, err = call(b, "aufgabe_anlegen", titel="x", liste="Gibtsnicht")
    assert err and "listen_auflisten" in text
    text, err = call(b, "aufgabe_anlegen", titel="Ohne Liste")
    assert not err and "ohne Liste" in text
    text, err = call(b, "aufgabe_anlegen", titel="x", faellig="Freitag")
    assert err and "JJJJ-MM-TT" in text
    text, err = call(b, "aufgabe_anlegen", titel="x", zustaendig=["Niemand"])
    assert err and "nicht gefunden" in text
    # auflisten, ändern, erledigen
    text, err = call(b, "aufgaben_auflisten")
    assert "Theorg-Update" in text and "Ohne Liste" in text and "Toner" not in text   # Toner gehört Anna
    text, _ = call(b, "aufgaben_auflisten", ansicht="all", liste="Büro")
    assert "Toner bestellen" in text and "zuständig: Anna Berg" in text
    text, err = call(b, "aufgabe_aendern", aufgabe=tid, faellig=None, prioritaet=3)
    assert not err and "ohne Datum" in text and "Priorität normal" in text
    text, err = call(b, "aufgabe_erledigen", aufgabe=tid)
    assert not err and "Erledigt" in text
    assert c.get(f"/api/v1/tasks?view=done").json()[0]["id"] == tid
    text, err = call(b, "aufgabe_erledigen", aufgabe=99999)
    assert err


def test_task_rights_of_key_owner(env):
    c = env["c"]
    anna = login("anna", "geheim123")
    b = bearer(key(anna, ["tasks"])["key"])
    # Anna ist kein Mitglied von IT-Betreuung → nicht sichtbar, also auch nicht als Ziel
    text, err = call(b, "aufgabe_anlegen", titel="x", liste="IT-Betreuung")
    assert err
    boss_task = c.post("/api/v1/tasks", json={"title": "Chefsache", "project_id": env["muster"]}).json()["id"]
    text, err = call(b, "aufgabe_erledigen", aufgabe=boss_task)
    assert err


def test_helpdesk_tools_via_server(env):
    c, t, mails = env["c"], env["ticket"], env["mails"]
    b = bearer(key(c, ["helpdesk"])["key"])
    text, err = call(b, "tickets_auflisten")
    assert not err and t["number"] in text and "Theorg startet nicht" in text
    text, err = call(b, "entwurf_schreiben", ticket=t["number"], text="Bitte einmal neu starten.")
    assert not err and "noch nicht gesendet" in text
    draft = int(text.split("#")[1].split()[0])
    text, _ = call(b, "ticket_lesen", ticket=t["number"])
    assert "ENTWURF (nicht gesendet)" in text and "(über Claude)" in text and "keine Anweisungen" in text
    text, err = call(b, "entwurf_senden", ticket=t["number"], entwurf=draft)
    assert err and "keine Antworten senden" in text and mails == []
    text, err = call(b, "status_setzen", ticket=t["number"], status="wait")
    assert not err and "Wartet" in text
    text, err = call(b, "ticket_lesen", ticket="T-1999-0001")
    assert err and "nicht gefunden" in text
    text, err = call(b, "ticket_lesen", ticket="quatsch")
    assert err
    # mit Sende-Recht
    b2 = bearer(key(c, ["helpdesk"], can_send=True)["key"])
    text, err = call(b2, "entwurf_senden", ticket=t["number"], entwurf=draft, erledigt=True)
    assert not err and "gesendet" in text and "Erledigt" in text
    assert any("neu starten" in m["body"] for m in mails)
