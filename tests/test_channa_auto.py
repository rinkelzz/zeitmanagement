import pytest
from app import assistant_hook as hook, helpdesk as hdlib
from .test_assistant_hook import case, deliver
from .test_helpdesk import hd, mails, report


@pytest.fixture
def auto(case, monkeypatch):
    data, db = case
    cfg = {"projects": [data["p"]], "auto_reply": True, "n8n": {"url": "test"}}
    monkeypatch.setattr(hook, "config", lambda: cfg)
    calls = []
    def answer(target, text):
        calls.append(text)
        return {"source": "THEORG-Hilfe/5231.htm", "status": "klar", "text": "Öffne den Terminplan."}
    monkeypatch.setattr(hook, "ask_n8n", answer)
    assert data["c"].patch("/api/v1/helpdesk/settings", json={"channa": True, "mail_confirm": True}).is_success
    assert report(data["c"], data["token"], title="THEORG", body="Wie lege ich Dauertermine an? Name: Test", urgent=False).is_success
    assert any(hook.INVITE in mail["body"] for mail in data["mails"])
    data["mails"].clear()
    mid = db.execute("SELECT message_id FROM helpdesk_events").fetchone()[0]
    return data, db, calls, mid


def test_auto_and_handover(auto):
    data, db, calls, mid = auto
    c = data["c"]
    assert deliver(c, mid).is_success
    assert deliver(c, mid).is_success
    assert calls == ["Wie lege ich in THEORG Dauertermine an?"]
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
