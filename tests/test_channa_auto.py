import pytest
from app import assistant_hook as hook, helpdesk as hdlib
from .test_assistant_hook import case, deliver
from .test_helpdesk import hd, mails
from .test_assistant_hook import report


@pytest.fixture
def auto(case, monkeypatch):
    data, db = case
    cfg = {"projects": [data["p"]], "auto_reply": True, "n8n": {"url": "test"}}
    monkeypatch.setattr(hook, "config", lambda: cfg)
    calls = []
    def answer(target, text):
        calls.append(text)
        return {"source": "HANDBUCH-Hilfe/5231.htm", "status": "klar", "text": "Öffne den Terminplan."}
    monkeypatch.setattr(hook, "ask_n8n", answer)
    assert data["c"].patch("/api/v1/helpdesk/settings", json={"channa": True, "mail_confirm": True}).is_success
    assert report(data["c"], data["token"], title="HANDBUCH", body="Wie lege ich Dauertermine an? Name: Test", urgent=False).is_success
    assert any(hook.INVITE in mail["body"] for mail in data["mails"])
    data["mails"].clear()
    mid = db.execute("SELECT message_id FROM helpdesk_events").fetchone()[0]
    return data, db, calls, mid


def test_auto_and_handover(auto):
    data, db, calls, mid = auto
    c = data["c"]
    assert deliver(c, mid).is_success
    assert deliver(c, mid).is_success
    assert len(calls) == 1 and calls[0].startswith("kb1:")
    assert "dauertermine" not in calls[0].lower()
    sent = data["mails"]
    assert [m["to"] for m in sent] == ["chef@example.de", "s.beispiel@example.de"]
    assert all("Terminplan" in m["body"] and hook.INVITE in m["body"] for m in sent)
    ticket = db.execute("SELECT * FROM tickets").fetchone()
    for msg in ("Ich möchte gerne Tim mit einschalten", "Wie lege ich Dauertermine an?"):
        reply = hdlib.requester_reply(db, ticket, msg, "Test", "Portal", notify=False)
        assert deliver(c, reply).is_success
    assert len(calls) == 1 and len(sent) == 4
    assert "übernehmen" in sent[2]["subject"] and "persönliche Unterstützung" in sent[3]["body"]
    assert hook.INTRO not in sent[3]["body"]


def test_no_admin_no_send(auto, monkeypatch):
    data, db, calls, mid = auto
    with monkeypatch.context() as m:
        m.setattr(hdlib, "mail_ready", lambda db: False)
        assert deliver(data["c"], mid).status_code == 503
    assert not data["mails"]
    assert db.execute("SELECT count(*) FROM ticket_messages WHERE kind='draft'").fetchone()[0] == 1
    assert deliver(data["c"], mid).is_success
    assert len(calls) == 1 and len(data["mails"]) == 2


def test_switch_off(auto):
    data, db, calls, mid = auto
    data["c"].patch("/api/v1/helpdesk/settings", json={"channa": False})
    assert deliver(data["c"], mid).is_success
    assert not calls and not data["mails"]


@pytest.mark.parametrize("text", ["Bitte Tim einschalten", "Ich möchte mit einem Menschen sprechen",
                                  "Bitte an einen Mitarbeiter übergeben", "Bitte um Rückruf"])
def test_personal(text):
    from app import channa
    assert channa.decide(text, None) == (channa.TIM, True)


@pytest.mark.parametrize("question", ["Wie ändere ich die Öffnungszeiten?", "Wo finde ich die Warteliste?",
                                      "Wie drucke ich eine Quittung?", "Was ist eine Mehrfachkarte?"])
def test_manual_topics(question, monkeypatch):
    from app import channa
    answers = []
    def lookup(target, key):
        assert key.startswith("kb1:") and "@" not in key
        answers.append(key)
        return {"source": "HANDBUCH-Hilfe/test.htm", "status": "unklar", "text": "nicht belegt"}
    monkeypatch.setattr(hook, "ask_n8n", lookup)
    assert channa.decide(question, {"url":"test"}) == (channa.CHECK, True)
    assert len(answers) == 1


def test_contact_name_is_local(case, monkeypatch):
    data, db = case
    from app import channa
    assert not hook.contact(db)
    res = data["c"].patch("/api/v1/helpdesk/settings", json={"channa_contact": "Alex"})
    assert res.json()["channa_contact"] == "Alex"
    assert "Bitte Alex einschalten" in hook.invitation(db)
    assert channa.handover("Bitte Alex einschalten", hook.contact(db))
    assert not channa.handover("Wie geht das?\n" + hook.invitation(db), hook.contact(db))
    assert not channa.handover("Bitte Alex nicht einschalten", hook.contact(db))


@pytest.mark.parametrize("category", [None, "Drucker"])
def test_other_areas_are_manual(auto, category):
    from .test_helpdesk import report as submit
    data, db, calls, mid = auto
    cat = db.execute("SELECT id FROM ticket_categories WHERE name=?", (category,)).fetchone()
    assert submit(data["c"], data["token"], title="HANDBUCH", category_id=cat[0] if cat else None).is_success
    assert data["mails"] and all("Channa" not in mail["body"] for mail in data["mails"])
    assert [r[0] for r in db.execute("SELECT message_id FROM helpdesk_events")] == [mid]
    db.execute("UPDATE tickets SET category_id=?", (cat[0] if cat else None,))
    assert deliver(data["c"], mid).is_success
    assert not calls and not db.execute("SELECT 1 FROM helpdesk_events").fetchone()
    assert not db.execute("SELECT 1 FROM ticket_messages WHERE kind IN ('draft','reply')").fetchone()


def test_select_active_category(case):
    from .test_helpdesk import report as submit
    data, db = case
    c = data["c"]
    path = "/api/v1/helpdesk/settings"
    settings = c.get(path).json()
    assert settings["channa_category_id"] is None
    cid = settings["channa_categories"][0]["id"]
    assert submit(c, data["token"], category_id=cid).is_success
    assert not db.execute("SELECT 1 FROM helpdesk_events").fetchone()
    assert c.patch(path, json={"channa_category_id": cid}).json()["channa_category_id"] == cid
    assert submit(c, data["token"], category_id=cid).is_success
    mid = db.execute("SELECT message_id FROM helpdesk_events").fetchone()[0]
    db.execute("UPDATE ticket_categories SET archived=1 WHERE id=?", (cid,))
    assert c.patch(path, json={"channa_category_id": cid}).status_code == 400
    assert deliver(c, mid).is_success
    assert not db.execute("SELECT 1 FROM helpdesk_events").fetchone()
    assert c.patch(path, json={"channa_category_id": 0}).json()["channa_category_id"] is None


def test_sources_follow_category():
    from app.channa import trusted_source
    assert trusted_source("SOFTWARE-Hilfe/test.htm", "Software")
    assert trusted_source("02 Software/SOFTWARE/test.md", "Software")
    assert not trusted_source("SOFTWARE-Hilfe/test.htm", "Andere")
    assert not trusted_source("SOFTWARE-Hilfe/../test.htm", "Software")
