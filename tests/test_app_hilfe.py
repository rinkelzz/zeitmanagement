"""Hilfe-Seite in anderen Apps: Reverse Proxy im Heimnetz, öffentliche Melder-Adresse, einbettbares Formular, Systeminfo."""
import pytest
from fastapi.testclient import TestClient

from app import dsm_auth, netcfg, portal
from app.db import connect
from app.main import app

from .test_helpdesk import hd, login, mails, report  # noqa: F401  (Fixtures)

NPM = ("192.168.90.26", 40000)      # Nginx Proxy Manager auf einem anderen Gerät im Heimnetz
SUPPORT = "support.example.de"


@pytest.fixture(autouse=True)
def fresh_netcfg():
    netcfg.refresh()
    dsm_auth._fails.clear()
    yield
    netcfg.refresh()
    dsm_auth._fails.clear()


# --- Reverse Proxy im Heimnetz -------------------------------------------------------

def test_parse_proxies():
    assert netcfg.parse_proxies("192.168.90.26") == ["192.168.90.26"]
    assert netcfg.parse_proxies(" 192.168.90.26 ; 10.0.0.2, 192.168.90.26 ") == ["192.168.90.26", "10.0.0.2"]
    assert netcfg.parse_proxies("") == []
    for bad in ("8.8.8.8", "192.168.0.0/24", "proxy.lan", "127.0.0.1", "0.0.0.0"):
        with pytest.raises(netcfg.NetError):
            netcfg.parse_proxies(bad)
    with pytest.raises(netcfg.NetError):
        netcfg.parse_proxies(",".join(f"10.0.0.{i}" for i in range(1, 7)))


def test_trusted_proxy_setting(hd):  # noqa: F811
    c = hd["c"]
    assert c.post("/api/v1/settings/proxy", json={"proxies": "8.8.8.8"}).status_code == 400
    # Ohne Eintrag: über NPM sieht die App nur NPM selbst (Heimnetz) – Paketquelle wäre fürs Internet offen
    with TestClient(app, client=NPM) as n:
        assert n.get("/spk", headers={"X-Forwarded-For": "93.184.216.34"}).status_code == 200
    r = c.post("/api/v1/settings/proxy", json={"proxies": "192.168.90.26"}).json()
    assert r["trusted_proxies"] == "192.168.90.26"
    assert c.get("/api/v1/settings").json()["trusted_proxies"] == "192.168.90.26"
    with TestClient(app, client=NPM) as n:
        # jetzt zählt die echte Adresse aus dem Internet …
        assert n.get("/spk", headers={"X-Forwarded-For": "93.184.216.34"}).status_code == 403
        # … und ein vorgetäuschter Heimnetz-Eintrag vorne in der Kette hilft nicht
        assert n.get("/spk", headers={"X-Forwarded-For": "192.168.1.5, 93.184.216.34"}).status_code == 403
        assert n.get("/spk", headers={"X-Forwarded-For": "192.168.1.5"}).status_code == 200
    # andere Geräte im Heimnetz dürfen den Header nicht setzen
    with TestClient(app, client=("192.168.90.99", 40000)) as other:
        assert other.get("/spk", headers={"X-Forwarded-For": "93.184.216.34"}).status_code == 200
    # Meldegrenze pro Absender: verschiedene echte Adressen hinter NPM zählen einzeln
    with TestClient(app, client=NPM) as n:
        codes = [n.post(f"/api/v1/public/form/{hd['token']}", headers={"X-Forwarded-For": f"203.0.113.{i}"},
                        json={"name": "A", "email": "a@example.de", "title": "T", "body": "B"}).status_code for i in range(7)]
        assert codes == [201] * 7
    audit = connect().execute("SELECT details FROM audit_log WHERE action = 'proxy_changed'").fetchall()
    assert audit and audit[-1][0] == "192.168.90.26"


def test_proxy_setting_admin_only(hd, tmp_path):  # noqa: F811
    c = hd["c"]
    c.post("/api/v1/users", json={"username": "mia", "display_name": "Mia", "password": "mia-passwort-1"})
    m = login("mia", "mia-passwort-1")
    assert m.post("/api/v1/settings/proxy", json={"proxies": "192.168.90.26"}).status_code == 403
    assert "trusted_proxies" not in m.get("/api/v1/settings").json()


# --- Öffentliche Melder-Adresse -----------------------------------------------------------

def test_public_url_validation(hd):  # noqa: F811
    c = hd["c"]
    for bad in ("http://support.example.de", "https://support.example.de/hilfe", "support.example.de", "https://a:b@x.de"):
        assert c.patch("/api/v1/helpdesk/settings", json={"public_url": bad}).status_code == 400, bad
    s = c.patch("/api/v1/helpdesk/settings", json={"public_url": "https://Support.Example.de/"}).json()
    assert s["public_url"] == "https://support.example.de"
    assert s["portal_url"] in (None, "https://support.example.de/portal")
    # Formular-Links und Mail-Links zeigen auf die Melder-Adresse
    f = next(f for f in c.get("/api/v1/helpdesk/forms").json()["forms"] if f["project_id"] == hd["p"])
    assert f["url"] == f"https://support.example.de/melden/{hd['token']}"
    assert portal.base_url(connect()) == "https://support.example.de"
    # leeren = wieder die normale Adresse
    c.patch("/api/v1/helpdesk/settings", json={"public_url": ""})
    assert portal.base_url(connect()) == "https://zeit.example.de"


def test_public_host_only_form_and_portal(hd):  # noqa: F811
    hd["c"].patch("/api/v1/helpdesk/settings", json={"public_url": f"https://{SUPPORT}", "portal": True})
    with TestClient(app, base_url=f"https://{SUPPORT}") as s:
        assert s.get(f"/melden/{hd['token']}").status_code == 200
        assert s.get(f"/api/v1/public/form/{hd['token']}").status_code == 200
        assert report(s, hd["token"]).status_code == 201
        assert s.get("/portal").status_code == 200
        assert s.get("/api/v1/portal/me").status_code in (401, 403)   # Portal-API erreichbar, aber ohne Anmeldung
        assert s.get("/static/melden.js").status_code == 200
        assert s.get("/api/v1/health").status_code == 200
        assert s.get("/api/v1/branding").status_code == 200
        # Verwaltung und Anmeldung gibt es hier nicht
        r = s.get("/")
        assert r.status_code == 404 and "Hier gibt es nichts" in r.text and r.headers["x-frame-options"] == "DENY"
        assert s.get("/api/v1/me").status_code == 404
        assert s.post("/api/v1/auth/login", json={"username": "admin", "password": "x"}).status_code == 404
        assert s.get("/spk").status_code == 404
        assert s.get("/docs").status_code == 404
        assert s.get("/api/v1/tickets").status_code == 404
        # Port im Host-Header ändert nichts
        assert s.get("/", headers={"host": SUPPORT + ":443"}).status_code == 404
    # über die normale Adresse ist alles wie immer
    with TestClient(app) as n:
        assert n.get("/").status_code == 200
        assert n.get("/api/v1/me").status_code == 401


# --- Einbetten -------------------------------------------------------------------------

def test_form_embed_switch(hd):  # noqa: F811
    anon = TestClient(app)
    r = anon.get(f"/melden/{hd['token']}")
    assert r.headers["x-frame-options"] == "DENY" and "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert hd["c"].patch("/api/v1/helpdesk/settings", json={"form_embed": True}).json()["form_embed"] is True
    r = anon.get(f"/melden/{hd['token']}?embed=1&app=Zeiterfassung&v=1.4.2")
    assert r.status_code == 200
    assert r.headers["content-security-policy"] == "frame-ancestors *" and "x-frame-options" not in r.headers
    # nur das Formular – Portal, Verwaltung und unbekannte Formulare bleiben geschützt
    for path in ("/portal", "/", "/melden/gibtsnicht"):
        h = anon.get(path).headers
        assert h.get("x-frame-options") in ("SAMEORIGIN", "DENY"), path
        assert "frame-ancestors *" not in h.get("content-security-policy", ""), path


# --- Systeminfo -----------------------------------------------------------------------------

def test_report_with_system_info(hd):  # noqa: F811
    r = report(TestClient(app), hd["token"], system={"app": "Zeiterfassung", "version": "1.4.2", "dsm": "7.2.2-72806",
                                                     "design": "dark"})
    assert r.status_code == 201
    c = hd["c"]
    t = c.get("/api/v1/tickets").json()
    t = t["tickets"] if isinstance(t, dict) else t
    tid = next(x["id"] for x in t if x["number"] == r.json()["number"])
    d = c.get(f"/api/v1/tickets/{tid}").json()
    assert d["source"] == "app" and d["source_label"] == "Hilfe in der App" and d["app"] == "Zeiterfassung"
    assert d["system"] == {"version": "1.4.2", "dsm": "7.2.2-72806", "design": "dark"}
    log = connect().execute("SELECT details FROM audit_log WHERE action = 'ticket_created' ORDER BY id DESC").fetchone()[0]
    assert "App Zeiterfassung" in log


def test_system_info_is_sanitized(hd):  # noqa: F811
    r = report(TestClient(app), hd["token"], system={"app": "Zeit<script>", "version": "1.0\"; DROP", "dsm": "7.2"})
    assert r.status_code == 201
    row = connect().execute("SELECT source, app, meta FROM tickets ORDER BY id DESC").fetchone()
    assert row["source"] == "form" and row["app"] == "" and row["meta"] == '{"dsm": "7.2"}'
    # zu lang → abgelehnt wie jedes andere Feld
    assert report(TestClient(app), hd["token"], system={"app": "x" * 41}).status_code == 422
    # ohne Systeminfo: normales Formular
    report(TestClient(app), hd["token"])
    row = connect().execute("SELECT source, app, meta FROM tickets ORDER BY id DESC").fetchone()
    assert (row["source"], row["app"], row["meta"]) == ("form", "", "")
