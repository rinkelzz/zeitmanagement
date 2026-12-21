import json
from contextlib import closing

import pytest

from app import assistant_hook as hook, helpdesk
from app.db import connect, set_setting
from .test_helpdesk import hd, mails, report as submit  # noqa: F401


def report(client, token, **kwargs):
    with closing(connect()) as db:
        category = db.execute("INSERT INTO ticket_categories(name,created_at) VALUES ('Handbuch',CURRENT_TIMESTAMP)").lastrowid
        set_setting(db, "hd_channa_category_id", str(category))
    return submit(client, token, category_id=category, **kwargs)


@pytest.fixture
def case(hd, tmp_path):
    (tmp_path / "helpdesk-hook.json").write_text(json.dumps({"projects": [hd["p"]]}))
    with closing(connect()) as db:
        yield hd, db


def deliver(client, mid):
    return client.post(f"/internal/helpdesk/{mid}", headers={"X-Hook-Token": hook._token})


def test_opt_in(hd):
    assert report(hd["c"], hd["token"]).is_success
    with closing(connect()) as db:
        assert not db.execute("SELECT * FROM helpdesk_events").fetchone()


def test_explicit_and_followup(case, monkeypatch):
    data, db = case
    c = data["c"]
    assert report(c, data["token"], body="Drucker geht nicht, bitte Tim informieren").is_success
    data["mails"].clear()
    mid = db.execute("SELECT message_id FROM helpdesk_events").fetchone()[0]
    assert c.post(f"/internal/helpdesk/{mid}").status_code == 403
    def local(port, path, payload, headers, timeout):
        assert port == hook.settings.port
        reply = c.post(path, json=payload, headers=headers)
        assert reply.status_code == 200
        return reply.json()
    monkeypatch.setattr(hook, "post", local)
    assert hook.dispatch()
    assert deliver(c, mid).is_success
    assert len(data["mails"]) == 1
    msg = data["mails"][0]
    assert msg["to"] == "chef@example.de" and "Bitte persönlich übernehmen" in msg["subject"]
    assert "Drucker" not in msg["body"] and "Sabine" not in msg["body"]
    draft = db.execute("SELECT body FROM ticket_messages WHERE kind='draft'").fetchone()[0]
    assert hook.INTRO in draft and "persönlicher Unterstützung" in draft
    ticket = db.execute("SELECT * FROM tickets").fetchone()
    reply = helpdesk.requester_reply(db, ticket, "Bitte Tim Bescheid geben", "Test", "Portal", notify=False)
    assert deliver(c, reply).is_success
    assert len(data["mails"]) == 2
    assert db.execute("SELECT COUNT(*) FROM ticket_messages WHERE kind='draft'").fetchone()[0] == 1


@pytest.mark.parametrize("status,count", [("klar", 0), ("unklar", 1)])
def test_model(case, monkeypatch, status, count):
    data, db = case
    monkeypatch.setattr(hook, "config", lambda: {"projects": [data["p"]], "model": "local"})
    def model(port, path, payload, headers, timeout):
        assert port == 11434 and "s.beispiel@" not in str(payload)
        return {"message": {"content": json.dumps({"status": status, "text": "Was zeigt die Software an?"})}}
    monkeypatch.setattr(hook, "post", model)
    assert report(data["c"], data["token"]).is_success
    data["mails"].clear()
    mid = db.execute("SELECT message_id FROM helpdesk_events").fetchone()[0]
    assert deliver(data["c"], mid).is_success
    assert len(data["mails"]) == count
    assert "die Software" in db.execute("SELECT body FROM ticket_messages WHERE kind='draft'").fetchone()[0]


def test_retry_no_duplicate(case, monkeypatch):
    data, db = case
    assert report(data["c"], data["token"]).is_success
    mid = db.execute("SELECT message_id FROM helpdesk_events").fetchone()[0]
    data["mails"].clear()
    with monkeypatch.context() as m:
        m.setattr(helpdesk, "mail_ready", lambda conn: False)
        assert deliver(data["c"], mid).status_code == 503
    assert deliver(data["c"], mid).is_success
    drafts = db.execute("SELECT body FROM ticket_messages WHERE kind='draft'").fetchall()
    assert len(drafts) == 1 and hook.ASK in drafts[0][0]
    assert len(data["mails"]) == 1 and hook.UNCLEAR in data["mails"][0]["body"]
