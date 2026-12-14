"""1.3: API-Schlüssel (Claude-Zugang) und Entwürfe – Freischaltung, Reichweite, Sende-Recht, Widerruf, Sicherung."""
import gzip
import os

import pytest
from fastapi.testclient import TestClient

from app import dsm_auth, helpdesk, portal
from app.db import connect
from app.main import app

from .fresh import fresh_db

PW = os.environ["ZM_ADMIN_PASSWORD"]


@pytest.fixture()
def mails(monkeypatch):
    sent = []

    def fake(conn, to, subject, body, attachments=None, headers=None):
        sent.append({"to": to, "subject": subject, "body": body})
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
        c.patch("/api/v1/settings", json={"modules": {"helpdesk": True}, "smtp_host": "mail.example.de", "smtp_from": "it@example.de"})
        p = c.post("/api/v1/projects", json={"kind": "project", "name": "IT-Support Praxis"}).json()["id"]
        token = next(f["token"] for f in c.put(f"/api/v1/helpdesk/forms/{p}", json={}).json()["forms"] if f["project_id"] == p)
        TestClient(app).post(f"/api/v1/public/form/{token}", json={
            "name": "Sabine Beispiel", "email": "s.beispiel@example.de", "title": "Drucker druckt nicht", "body": "Papierstau?"})
        tid = c.get("/api/v1/tickets").json()[0]["id"]
        mails.clear()
        yield {"c": c, "p": p, "tid": tid, "mails": mails}


def bearer(key):
    c = TestClient(app)
    c.headers["Authorization"] = f"Bearer {key}"
    return c


def make_key(c, can_send=False, name="Claude"):
    r = c.post("/api/v1/me/api-keys", json={"name": name, "can_send": can_send})
    assert r.status_code == 201, r.text
    return r.json()


def test_off_by_default_and_only_hash_stored(env):
    c = env["c"]
    assert c.get("/api/v1/helpdesk/settings").json()["api"] is False
    assert c.get("/api/v1/me/api-keys").json() == {"enabled": False, "keys": []}
    assert c.post("/api/v1/me/api-keys", json={"name": "Claude"}).status_code == 403
    assert c.patch("/api/v1/helpdesk/settings", json={"api": True}).json()["api"] is True
    k = make_key(c)
    assert k["key"].startswith("zm_") and len(k["key"]) > 40 and k["prefix"] == k["key"][:10] + "…"
    listed = c.get("/api/v1/me/api-keys").json()
    assert listed["enabled"] and "key" not in listed["keys"][0] and listed["keys"][0]["can_send"] is False
    with connect() as conn:
        row = conn.execute("SELECT * FROM api_keys").fetchone()
        assert k["key"] not in "".join(str(v) for v in tuple(row))
        assert conn.execute("SELECT action FROM audit_log WHERE action = 'api_key_created'").fetchone()


def test_scope_is_helpdesk_only(env):
    c = env["c"]
    c.patch("/api/v1/helpdesk/settings", json={"api": True})
    b = bearer(make_key(c)["key"])
    tid = env["tid"]
    assert b.get("/api/v1/tickets").status_code == 200
    assert b.get("/api/v1/tickets/counts").status_code == 200
    assert b.get(f"/api/v1/tickets/{tid}").json()["title"] == "Drucker druckt nicht"
    assert b.get("/api/v1/me").json()["username"] == "admin"
    assert b.get("/api/v1/snippets").status_code == 200
    assert b.get("/api/v1/helpdesk/categories").status_code == 200
    # alles andere: 403 – auch für den Chef
    for method, path in (("GET", "/api/v1/settings"), ("GET", "/api/v1/users"), ("GET", "/api/v1/backups"),
                         ("GET", "/api/v1/helpdesk/settings"), ("GET", "/api/v1/helpdesk/imap"), ("GET", "/api/v1/me/api-keys"),
                         ("POST", "/api/v1/me/api-keys"), ("GET", "/api/v1/tasks"), ("DELETE", f"/api/v1/tickets/{tid}"),
                         ("POST", "/api/v1/tickets"), ("POST", f"/api/v1/tickets/{tid}/files"),
                         ("PATCH", "/api/v1/settings"), ("POST", "/api/v1/users")):
        assert b.request(method, path, json={}).status_code == 403, (method, path)
    # falscher oder kaputter Schlüssel
    assert bearer("zm_" + "x" * 48).get("/api/v1/tickets").status_code == 401
    assert bearer("zm_kurz").get("/api/v1/tickets").status_code == 401
    # andere Authorization-Header werden nicht als Schlüssel behandelt
    other = TestClient(app)
    other.headers["Authorization"] = "Basic YWRtaW46eA=="
    assert other.get("/api/v1/tickets").status_code == 401


def test_key_acts_with_users_rights(env):
    c = env["c"]
    c.patch("/api/v1/helpdesk/settings", json={"api": True})
    c.post("/api/v1/users", json={"username": "mia", "display_name": "Mia", "password": "geheim123"})
    mia_id = next(u["id"] for u in c.get("/api/v1/users").json() if u["username"] == "mia")
    hotel = c.post("/api/v1/projects", json={"kind": "project", "name": "Hotel", "member_ids": [mia_id]}).json()["id"]
    t_hotel = c.post("/api/v1/tickets", json={"project_id": hotel, "title": "WLAN", "assignee_id": mia_id}).json()["id"]
    mia = login("mia", "geheim123")
    b = bearer(make_key(mia)["key"])
    assert [t["id"] for t in b.get("/api/v1/tickets").json()] == [t_hotel]
    assert b.get(f"/api/v1/tickets/{env['tid']}").status_code == 404
    # Chef sieht alle Schlüssel und kann jeden widerrufen; Mia nur ihre eigenen
    keys = c.get("/api/v1/api-keys").json()["keys"]
    assert [k["user"] for k in keys] == ["Mia"]
    assert mia.get("/api/v1/api-keys").status_code == 403
    assert c.delete(f"/api/v1/me/api-keys/{keys[0]['id']}").status_code == 404   # nicht sein eigener
    assert c.delete(f"/api/v1/api-keys/{keys[0]['id']}").json()["ok"]
    assert b.get("/api/v1/tickets").status_code == 401


def test_drafts_never_reach_the_requester(env):
    c, tid, mails = env["c"], env["tid"], env["mails"]
    c.patch("/api/v1/helpdesk/settings", json={"api": True, "portal": True})
    b = bearer(make_key(c, name="Claude")["key"])
    d = b.post(f"/api/v1/tickets/{tid}/messages", json={"kind": "draft", "body": "Bitte einmal Papier nachlegen."}).json()
    draft = d["messages"][-1]
    assert draft["kind"] == "draft" and draft["via"] == "Claude" and draft["author"]
    assert d["status"] == "new" and d["first_response_at"] is None and d["drafts"] == 1
    assert mails == []
    assert c.get("/api/v1/tickets").json()[0]["drafts"] == 1
    assert b.post(f"/api/v1/tickets/{tid}/messages", json={"kind": "draft", "body": "x", "done": True}).status_code == 400
    # nicht im Melder-Portal und nicht im Ticket-Bericht ohne Notizen
    from app.routers import portal as portal_router
    with connect() as conn:
        t = conn.execute("SELECT t.*, p.name AS project, NULL AS customer FROM tickets t JOIN projects p ON p.id = t.project_id "
                         "WHERE t.id = ?", (tid,)).fetchone()
        assert "Papier nachlegen" not in str(portal_router._detail(conn, t))
    assert c.get(f"/api/v1/tickets/{tid}/pdf", params={"notes": True}).status_code == 200   # Bericht kennt nur requester/reply/note
    # ändern (nur Entwürfe) und verwerfen
    d = b.patch(f"/api/v1/tickets/{tid}/messages/{draft['id']}", json={"body": "Bitte Papierfach prüfen."}).json()
    assert d["messages"][-1]["body"] == "Bitte Papierfach prüfen."
    first = d["messages"][0]["id"]
    assert b.patch(f"/api/v1/tickets/{tid}/messages/{first}", json={"body": "gefälscht"}).status_code == 404
    assert b.delete(f"/api/v1/tickets/{tid}/messages/{first}").status_code == 404
    # ohne Sende-Recht: weder senden noch direkt antworten
    assert b.post(f"/api/v1/tickets/{tid}/messages/{draft['id']}/send").status_code == 403
    assert b.post(f"/api/v1/tickets/{tid}/messages", json={"kind": "reply", "body": "direkt"}).status_code == 403
    assert mails == []
    # Mensch gibt frei → Mail an den Melder, Status „in Arbeit“, Absender ist, wer sendet
    d = c.post(f"/api/v1/tickets/{tid}/messages/{draft['id']}/send", json={"done": False}).json()
    sent = next(m for m in d["messages"] if m["id"] == draft["id"])
    assert sent["kind"] == "reply" and sent["via"] == "" and d["status"] == "open" and d["first_response_at"] and d["drafts"] == 0
    assert len([m for m in mails if m["to"] == "s.beispiel@example.de" and "Papierfach" in m["body"]]) == 1
    assert c.post(f"/api/v1/tickets/{tid}/messages/{draft['id']}/send").status_code == 404   # schon gesendet
    # verwerfen
    d = b.post(f"/api/v1/tickets/{tid}/messages", json={"kind": "draft", "body": "weg damit"}).json()
    did = d["messages"][-1]["id"]
    d = c.delete(f"/api/v1/tickets/{tid}/messages/{did}").json()
    assert all(m["id"] != did for m in d["messages"])


def test_key_with_send_right(env):
    c, tid, mails = env["c"], env["tid"], env["mails"]
    c.patch("/api/v1/helpdesk/settings", json={"api": True})
    b = bearer(make_key(c, can_send=True)["key"])
    d = b.post(f"/api/v1/tickets/{tid}/messages", json={"kind": "draft", "body": "Neustart hilft."}).json()
    d = b.post(f"/api/v1/tickets/{tid}/messages/{d['messages'][-1]['id']}/send", json={"done": True}).json()
    assert d["status"] == "done"
    assert any("Neustart hilft." in m["body"] for m in mails)
    replies = [m for m in d["messages"] if m["kind"] == "reply"]
    assert replies[-1]["via"] == "Claude"
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'api_key_request'").fetchone()[0] >= 2


def test_status_and_switches(env):
    c, tid = env["c"], env["tid"]
    c.patch("/api/v1/helpdesk/settings", json={"api": True})
    k = make_key(c)
    b = bearer(k["key"])
    assert b.patch(f"/api/v1/tickets/{tid}", json={"status": "wait"}).json()["status"] == "wait"
    # Melder-Adresse, Name, Projekt und Titel nicht über einen Schlüssel (Antworten ließen sich sonst umleiten)
    for body in ({"requester_email": "boese@example.com"}, {"requester_name": "x"}, {"project_id": env["p"]}, {"title": "x"},
                 {"status": "open", "requester_email": "boese@example.com"}):
        assert b.patch(f"/api/v1/tickets/{tid}", json=body).status_code == 403, body
    assert c.get(f"/api/v1/tickets/{tid}").json()["requester_email"] == "s.beispiel@example.de"
    # CSRF-Schutz greift bei Schlüsseln nicht (fremde Seiten können den Header nicht setzen)
    r = b.post(f"/api/v1/tickets/{tid}/messages", json={"kind": "note", "body": "x"},
               headers={"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 201
    # Chef schaltet aus → 403, wieder an → geht
    c.patch("/api/v1/helpdesk/settings", json={"api": False})
    assert b.get("/api/v1/tickets").status_code == 403
    c.patch("/api/v1/helpdesk/settings", json={"api": True})
    assert b.get("/api/v1/tickets").status_code == 200
    # Helpdesk-Modul aus → auch aus
    c.patch("/api/v1/settings", json={"modules": {"helpdesk": False}})
    assert b.get("/api/v1/tickets").status_code == 403
    c.patch("/api/v1/settings", json={"modules": {"helpdesk": True}})
    # eigener Widerruf
    assert c.delete(f"/api/v1/me/api-keys/{k['id']}").json()["ok"]
    assert b.get("/api/v1/tickets").status_code == 401
    assert c.get("/api/v1/me/api-keys").json()["keys"] == []
    # zuletzt benutzt wird gemerkt
    k2 = make_key(c)
    bearer(k2["key"]).get("/api/v1/tickets")
    assert c.get("/api/v1/me/api-keys").json()["keys"][0]["last_used_at"]


def test_keys_not_in_backup_but_kept_on_restore(env):
    c = env["c"]
    c.patch("/api/v1/helpdesk/settings", json={"api": True})
    k = make_key(c)
    name = c.post("/api/v1/backups").json()["name"]
    raw = gzip.decompress(c.get(f"/api/v1/backups/{name}/download").content)
    with connect() as conn:
        h = conn.execute("SELECT key_hash FROM api_keys").fetchone()[0]
    assert h.encode() not in raw
    assert c.post(f"/api/v1/backups/{name}/restore", json={"confirm": name}).status_code == 200
    c2 = login()
    assert c2.get("/api/v1/me/api-keys").json()["keys"][0]["id"]
    assert bearer(k["key"]).get("/api/v1/tickets").status_code == 200
