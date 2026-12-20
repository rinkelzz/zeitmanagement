from fastapi.testclient import TestClient

from app.main import app
from .test_portal import env, sent, portal_client  # noqa: F401

BASE = "/api/v1/helpdesk/websites"
PORTAL = "/api/v1/portal/"
USER = "user@praxis-muster.de"
BOSS = "chef@praxis-muster.de"
SITE = dict(repo="example/demo", preview="preview.example.org", domain="www.example.org",
            contacts=[USER, BOSS], approvers=[BOSS])


def test_website(env):
    c = env["c"]
    c.patch("/api/v1/helpdesk/settings", json={"portal": True})
    path = BASE + "/" + str(env["p"])
    assert c.put(path, json=SITE).status_code == 200
    guest = TestClient(app)
    env["sent"].clear()
    guest.post(PORTAL + "login", json={"email": "other@praxis-muster.de"})
    assert not env["sent"]
    assert guest.post("/api/v1/public/form/" + env["token"], json=dict(
        name="Tester", email=USER, title="Text", body="Text")).status_code == 403
    u, b = portal_client(env, USER), portal_client(env, BOSS)
    assert u.get(BASE).status_code in (401, 403)
    r = u.post(PORTAL + "tickets", json=dict(project_id=env["p"], website_area="change", title="Startseite", body="Text ändern"))
    assert r.status_code == 201, r.text
    tid = str(r.json()["id"])
    jobs = BASE + "/jobs/" + tid
    ok = PORTAL + "websites/" + tid + "/approve"
    v = dict(revision=0, sha="a"*40)
    assert c.post(jobs + "/preview", json=dict(v, pr=1, changes="Text geändert")).status_code == 200
    v["revision"] = 1
    assert b.get(PORTAL + "websites").json()[0]["url"].endswith("/pr-1/" + v["sha"] + "/")
    assert u.post(ok, json=v).status_code == 403
    assert c.post(jobs + "/release", json=v).status_code == 409
    assert b.post(ok, json=v).status_code == 200
    assert u.post(PORTAL + "tickets/" + tid + "/messages", json={"body": "Bitte korrigieren"}).status_code == 201
    assert c.post(jobs + "/release", json=v).status_code == 409
    v2 = dict(revision=2, sha="b"*40)
    assert c.post(jobs + "/preview", json=dict(v2, pr=1, changes="Korrektur")).status_code == 200
    v2["revision"] = 3
    assert b.post(ok, json=v).status_code == 409
    assert b.post(ok, json=v2).status_code == 200
    assert c.post(jobs + "/release", json=v2).status_code == 200
    assert c.put(path, json=dict(SITE, contacts=[USER], approvers=[USER])).status_code == 200
    assert c.get(BASE).json()["jobs"][0]["state"] == "revision"


def test_web_pilot(env):
    c = env["c"]
    c.patch("/api/v1/helpdesk/settings", json={"portal": True})
    path = BASE + "/" + str(env["p"])
    assert c.put(path, json=SITE).status_code == 200
    user = portal_client(env, USER)
    u = "/api/v1/website-worker/" + str(env["p"])
    key = c.post(path + "/pair?enable=true").json()["key"]
    headers = {"X-Website-Key": key}
    assert key not in c.get(BASE).text
    assert user.get(u).status_code == 403
    for body in ("Kontakt und weitere Angaben", "Öffnungszeit bis 18 Uhr"):
        ticket = user.post(PORTAL + "tickets", json=dict(title="Test", body=body, website_area="change")).json()
    tid = ticket["id"]
    q = user.get(u, headers=headers).json()
    assert q == {"repo": SITE["repo"], "jobs": [dict(ticket_id=tid, hour=18, revision=0, pr=None)]}
    payload = dict(hour=18, pr=2, revision=0, run=12, artifact=15, digest="f"*64, sha="a"*40)
    endpoint = u + "/" + str(tid)
    assert user.post(endpoint, headers=headers, json=dict(payload, hour=16)).status_code == 409
    assert user.post(endpoint, headers=headers, json=payload).status_code == 200
    assert user.post(endpoint, headers=headers, json=payload).status_code == 409
    assert user.get(PORTAL + "websites").json()[0]["url"].endswith("/actions/runs/12/artifacts/15")
    assert c.post(path + "/pair?enable=false").status_code == 200
    assert user.get(u, headers=headers).status_code == 403


def test_website_areas(env):
    c = env["c"]
    c.patch("/api/v1/helpdesk/settings", json={"portal": True})
    pid = env["p"]
    assert c.put(BASE + "/" + str(pid), json=SITE).status_code == 200
    user = portal_client(env, USER)
    project = user.get(PORTAL + "me").json()["projects"][0]
    assert project["website"] and project["category_required"]
    assert [(a["id"], a["name"]) for a in project["categories"]] == [
        ("change", "Webseitenänderung"), ("it", "Allgemeine IT-Fragen")]
    data = dict(project_id=pid, title="Test", body="Öffnungszeit bis 18 Uhr")
    for fields in ({}, {"website_area": "other"}, {"category_id": 1, "website_area": "change"}):
        assert user.post(PORTAL + "tickets", json=dict(data, **fields)).status_code == 400
    result = user.post(PORTAL + "tickets", json=dict(data, website_area="it"))
    assert result.status_code == 201, result.text
    assert c.get(BASE).json()["jobs"] == []
    result = user.post(PORTAL + "tickets", json=dict(data, website_area="change"))
    assert result.status_code == 201, result.text
    assert [j["ticket_id"] for j in c.get(BASE).json()["jobs"]] == [result.json()["id"]]


def test_preview_service(env):
    c = env["c"]
    c.patch("/api/v1/helpdesk/settings", json={"portal": True})
    path = BASE + "/" + str(env["p"])
    assert c.put(path, json=SITE).status_code == 200
    user = portal_client(env, USER)
    old = "/api/v1/website-worker/" + str(env["p"])
    url = old + "/requests"
    def key(extra):
        return {"X-Website-Key": c.post(path + "/pair?enable=true" + extra).json()["key"]}
    pilot = key("")
    assert user.get(url, headers=pilot).status_code == 403
    h = key("&preview_service=true")
    assert user.get(old, headers=h).status_code == 403
    for area, body in [("it", "Nur IT"), ("change", "Passwort vertraulich"), ("change", "Preis für " + USER)]:
        r = user.post(PORTAL + "tickets", json=dict(title="Test", body=body, website_area=area))
        assert r.status_code == 201
    tid = r.json()["id"]
    response = user.get(url, headers=h)
    jobs = response.json()["jobs"]
    assert len(jobs) == 2 and jobs[0]["request"] is None
    assert USER not in response.text and "vertraulich" not in response.text
    assert "[E-Mail]" in jobs[1]["request"]
    item = url + "/" + str(tid)
    payload = dict(pr=4, run=11, sha="a"*40, revision=0, operation="navigation")
    assert user.post(item, headers=h, json=dict(payload, operation="unknown")).status_code == 422
    assert user.post(item, headers=pilot, json=payload).status_code == 403
    assert user.post(item, headers=h, json=payload).status_code == 200
    assert user.post(item, headers=h, json=payload).status_code == 409
    assert user.get(PORTAL + "websites").json()[0]["url"] == "https://preview.example.org/vorschau/pr-4/"
    review = url + "/" + str(jobs[0]["ticket_id"]) + "/review?revision=0"
    assert user.post(review, headers=h).status_code == 200
    assert user.post(review, headers=h).status_code == 409
    assert user.get(url, headers=h).json()["jobs"] == []
    assert c.post(path + "/pair?enable=false").status_code == 200
    assert user.get(url, headers=h).status_code == 403
