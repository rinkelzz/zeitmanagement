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
    r = u.post(PORTAL + "tickets", json=dict(project_id=env["p"], title="Startseite", body="Text ändern"))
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
        ticket = user.post(PORTAL + "tickets", json=dict(title="Test", body=body)).json()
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
