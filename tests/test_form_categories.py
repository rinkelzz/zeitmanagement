"""1.5: Kategorien pro Formular – eigene Auswahl, Pflichtfeld, Weiterleitung ins Ziel-Projekt (Formular und Portal)."""
import os
import re

import pytest
from fastapi.testclient import TestClient

from app import dsm_auth, helpdesk, portal
from app.db import connect
from app.main import app

from .fresh import fresh_db

PW = os.environ["ZM_ADMIN_PASSWORD"]


@pytest.fixture()
def sent(monkeypatch):
    out = []

    def fake(conn, to, subject, body, attachments=None, headers=None):
        out.append({"to": to, "subject": subject, "body": body})
        return f"<m{len(out)}@x>"

    monkeypatch.setattr(helpdesk, "send_mail", fake)
    monkeypatch.setattr(portal, "send_mail", fake)
    return out


@pytest.fixture()
def env(tmp_path, sent):
    dsm_auth._fails.clear()
    with fresh_db(tmp_path, mode="team", company="Rinkel Digital"):
        c = TestClient(app)
        c.__enter__()
        c.post("/api/v1/auth/login", json={"username": "admin", "password": PW})
        c.patch("/api/v1/settings", json={"modules": {"helpdesk": True}, "smtp_host": "mail.example.de", "smtp_from": "it@rinkel.online"})
        c.post("/api/v1/users", json={"username": "tim", "display_name": "Tim", "password": "geheim123"})
        tim = next(u["id"] for u in c.get("/api/v1/users").json() if u["username"] == "tim")
        cust = c.post("/api/v1/customers", json={"name": "Praxis Muster"}).json()["id"]
        mk = lambda name: c.post("/api/v1/projects", json={"kind": "project", "name": name, "customer_id": cust,  # noqa: E731
                                                            "member_ids": [tim]}).json()["id"]
        muster, it, theorg, web = mk("Muster"), mk("Muster IT"), mk("Muster Theorg"), mk("Muster Webseite")
        lapa = c.post("/api/v1/projects", json={"kind": "project", "name": "Lapalutschi"}).json()["id"]
        cat = lambda name: c.post("/api/v1/helpdesk/categories", json={"name": name}).json()["id"]  # noqa: E731
        cats = {n: cat(n) for n in ("IT", "Theorg", "Webseite", "Blog-Fehler")}
        forms = c.put(f"/api/v1/helpdesk/forms/{muster}", json={"assignee_id": tim, "routes": [
            {"category_id": cats["IT"], "project_id": it}, {"category_id": cats["Theorg"], "project_id": theorg},
            {"category_id": cats["Webseite"], "project_id": web}]}).json()["forms"]
        token = next(f["token"] for f in forms if f["project_id"] == muster)
        lapa_token = next(f["token"] for f in c.put(f"/api/v1/helpdesk/forms/{lapa}", json={}).json()["forms"] if f["project_id"] == lapa)
        yield {"c": c, "muster": muster, "it": it, "theorg": theorg, "web": web, "lapa": lapa, "cats": cats, "tim": tim,
               "token": token, "lapa_token": lapa_token, "sent": sent}


def send(token, category_id=None, email="s.beispiel@praxis-muster.de", title="Drucker druckt nicht"):
    body = {"name": "Sabine", "email": email, "title": title, "body": "Bitte helfen"}
    if category_id is not None:
        body["category_id"] = category_id
    return TestClient(app).post(f"/api/v1/public/form/{token}", json=body)


def ticket(number):
    y, n = re.match(r"T-(\d+)-(\d+)", number).groups()
    with connect() as conn:
        return dict(conn.execute("SELECT * FROM tickets WHERE year = ? AND seq = ?", (int(y), int(n))).fetchone())


def test_form_shows_only_its_categories_and_requires_one(env):
    info = TestClient(app).get(f"/api/v1/public/form/{env['token']}").json()
    assert [x["name"] for x in info["categories"]] == ["IT", "Theorg", "Webseite"]
    assert info["category_required"] is True
    assert "project_id" not in str(info["categories"])   # keine internen Projekte nach außen
    assert "project" not in info and "customer" not in info and "Muster" not in str(info)
    assert send(env["token"]).status_code == 400
    r = send(env["token"], env["cats"]["Blog-Fehler"])   # gibt es, gehört aber nicht zu diesem Formular
    assert r.status_code == 400 and "aus der Liste" in r.json()["detail"]
    # anderes Formular ohne eigene Auswahl: wie bisher alle Kategorien, freiwillig
    lapa = TestClient(app).get(f"/api/v1/public/form/{env['lapa_token']}").json()
    assert lapa["category_required"] is False and {"IT", "Blog-Fehler"} <= {x["name"] for x in lapa["categories"]}
    assert send(env["lapa_token"]).status_code == 201


def test_ticket_lands_in_target_project(env):
    for name, pid in (("IT", env["it"]), ("Theorg", env["theorg"]), ("Webseite", env["web"])):
        r = send(env["token"], env["cats"][name], title=f"Frage {name}")
        assert r.status_code == 201, r.text
        t = ticket(r.json()["number"])
        assert t["project_id"] == pid and t["category_id"] == env["cats"][name] and t["assignee_id"] == env["tim"]
    # Liste in der App: Projekt und Kategorie stimmen
    rows = {t["title"]: t for t in env["c"].get("/api/v1/tickets?view=all").json()}
    assert rows["Frage Webseite"]["project"] == "Muster Webseite" and rows["Frage Webseite"]["category"] == "Webseite"


def test_without_target_and_archived_target_fall_back_to_form_project(env):
    c = env["c"]
    c.put(f"/api/v1/helpdesk/forms/{env['muster']}", json={"routes": [
        {"category_id": env["cats"]["IT"]}, {"category_id": env["cats"]["Webseite"], "project_id": env["web"]}]})
    assert ticket(send(env["token"], env["cats"]["IT"]).json()["number"])["project_id"] == env["muster"]
    c.patch(f"/api/v1/projects/{env['web']}", json={"archived": True})
    assert ticket(send(env["token"], env["cats"]["Webseite"]).json()["number"])["project_id"] == env["muster"]


def test_admin_api_and_reset(env):
    c = env["c"]
    f = next(x for x in c.get("/api/v1/helpdesk/forms").json()["forms"] if x["project_id"] == env["muster"])
    assert f["routes"] == [{"category_id": env["cats"]["IT"], "project_id": env["it"]},
                           {"category_id": env["cats"]["Theorg"], "project_id": env["theorg"]},
                           {"category_id": env["cats"]["Webseite"], "project_id": env["web"]}]
    bad = c.put(f"/api/v1/helpdesk/forms/{env['muster']}", json={"routes": [{"category_id": env["cats"]["IT"]},
                                                                            {"category_id": env["cats"]["IT"]}]})
    assert bad.status_code == 400
    assert c.put(f"/api/v1/helpdesk/forms/{env['muster']}", json={"routes": [{"category_id": 9999}]}).status_code == 400
    assert c.put(f"/api/v1/helpdesk/forms/{env['muster']}", json={"routes": [{"category_id": env["cats"]["IT"], "project_id": 9999}]}).status_code == 400
    # andere Änderungen am Formular lassen die Bereiche in Ruhe
    c.put(f"/api/v1/helpdesk/forms/{env['muster']}", json={"active": True})
    assert len(next(x for x in c.get("/api/v1/helpdesk/forms").json()["forms"] if x["project_id"] == env["muster"])["routes"]) == 3
    # leere Liste = zurück zu „alle, freiwillig“
    c.put(f"/api/v1/helpdesk/forms/{env['muster']}", json={"routes": []})
    assert TestClient(app).get(f"/api/v1/public/form/{env['token']}").json()["category_required"] is False
    # Kategorie archivieren → verschwindet aus dem Formular
    c.put(f"/api/v1/helpdesk/forms/{env['muster']}", json={"routes": [{"category_id": env["cats"]["IT"], "project_id": env["it"]},
                                                                     {"category_id": env["cats"]["Theorg"], "project_id": env["theorg"]}]})
    c.patch(f"/api/v1/helpdesk/categories/{env['cats']['IT']}", json={"archived": True})
    assert [x["name"] for x in TestClient(app).get(f"/api/v1/public/form/{env['token']}").json()["categories"]] == ["Theorg"]
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'helpdesk_form' AND details LIKE '%Bereiche%'").fetchone()[0] >= 2


def test_portal_groups_projects_by_form_and_routes(env):
    c, sent = env["c"], env["sent"]
    c.patch("/api/v1/helpdesk/settings", json={"portal": True})
    send(env["token"], env["cats"]["IT"])
    send(env["token"], env["cats"]["Webseite"])
    p = TestClient(app)
    sent.clear()
    assert p.post("/api/v1/portal/login", json={"email": "s.beispiel@praxis-muster.de"}).status_code == 200
    token = re.search(r"/portal#login=([\w-]+)", sent[-1]["body"]).group(1)
    assert p.post("/api/v1/portal/verify", json={"token": token}).status_code == 200
    me = p.get("/api/v1/portal/me").json()
    assert [x["name"] for x in me["projects"]] == ["Muster"]   # IT und Webseite zusammengefasst unter dem Formular
    entry = me["projects"][0]
    assert entry["category_required"] and [x["name"] for x in entry["categories"]] == ["IT", "Theorg", "Webseite"]
    r = p.post("/api/v1/portal/tickets", json={"title": "Gutschein buchen", "body": "Wie?"})
    assert r.status_code == 400
    r = p.post("/api/v1/portal/tickets", json={"title": "Gutschein buchen", "body": "Wie?", "category_id": env["cats"]["Theorg"]})
    assert r.status_code == 201
    t = ticket(r.json()["number"])
    assert t["project_id"] == env["theorg"] and t["assignee_id"] == env["tim"]
