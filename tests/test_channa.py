import json
import http.client
import threading
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app import assistant_hook as hook
from integrations.channa import bridge
from .test_assistant_hook import case, deliver
from .test_helpdesk import hd, mails
from .test_assistant_hook import report


@pytest.mark.parametrize("status,expected", [("klar",0),("unklar",1),("tim",1),("Fehler",1)])
def test_draft(case, monkeypatch, status, expected):
    data, db = case
    cfg = {"projects":[data["p"]], "n8n":{"url":"https://example.invalid/webhook/channa-entwurf","key":"x"*40}}
    monkeypatch.setattr(hook,"config",lambda:cfg)
    def fake_run(args, **kw):
        assert "root" not in kw["input"].decode()
        assert "THEORG" in kw["input"].decode()
        assert "--ephemeral" in args
        Path(kw["cwd"],"answer.json").write_text(json.dumps({"status":status,"text":"Welche Ansicht ist geöffnet?"}))
    monkeypatch.setattr(bridge.subprocess,"run",fake_run)
    conn = MagicMock()
    monkeypatch.setattr(hook.http.client,"HTTPSConnection",lambda *a,**kw:conn)
    def send(method,path,body,headers):
        assert method=="POST" and path=="/webhook/channa-entwurf"
        assert json.loads(body)=={"text":"THEORG\nDruck geht nicht"}
        res=conn.getresponse.return_value
        if status=="Fehler":
            res.status=503
        else:
            res.status=200
            res.read.return_value=json.dumps(bridge.draft(json.loads(body)["text"])).encode()
    conn.request.side_effect=send
    assert report(data["c"],data["token"],title="THEORG",body="Druck geht nicht").is_success
    data["mails"].clear()
    mid=db.execute("SELECT message_id FROM helpdesk_events").fetchone()[0]
    assert deliver(data["c"],mid).is_success
    conn.request.assert_called_once()
    assert len(data["mails"])==expected
    draft=db.execute("SELECT body FROM ticket_messages WHERE kind='draft'").fetchone()[0]
    assert hook.INTRO in draft
    assert {"klar":"Welche Ansicht","unklar":"Welche Ansicht","tim":"Unterstützung","Fehler":hook.ASK}[status] in draft

def test_block_unencrypted():
    with pytest.raises(ValueError):
        hook.ask_n8n({"url":"http://example.invalid/webhook/example","key":"a"*32},"Test")


@pytest.mark.parametrize("key,payload,expected", [
    ("wrong", {"text": "Test"}, 403),
    ("z"*40, {}, 503),
    ("z"*40, {"text": "Drucker offline"}, 200),
])
def test_bridge_http(monkeypatch, key, payload, expected):
    answer = {"status": "unklar", "text": "Welche Meldung erscheint?"}
    generate = MagicMock(return_value=answer)
    monkeypatch.setattr(bridge, "draft", generate)
    with HTTPServer(("127.0.0.1", 0), bridge.Handler) as server:
        server.key = b"z"*40
        server.timeout = 3
        worker = threading.Thread(target=server.handle_request)
        worker.start()
        client = http.client.HTTPConnection(*server.server_address, timeout=4)
        try:
            client.request("POST", "/draft", json.dumps(payload),
                           {"X-Bridge-Key": key, "Content-Type": "application/json"})
            response = client.getresponse()
            assert response.status == expected
            if expected == 200:
                assert json.loads(response.read()) == answer
                generate.assert_called_once_with(payload["text"])
            else:
                generate.assert_not_called()
        finally:
            client.close()
            worker.join(4)


def test_n8n_workflow():
    workflow = json.loads(Path(bridge.__file__).with_name("workflow.json").read_text(encoding="utf-8"))
    ticket, channa = [node["parameters"] for node in workflow["nodes"]]
    assert ticket["authentication"] == "headerAuth"
    assert ticket["responseMode"] == "lastNode"
    assert ticket["responseData"] == "firstEntryJson"
    assert channa["genericAuthType"] == "httpHeaderAuth"
    assert "$json.body.text" in channa["jsonBody"]
    assert workflow["connections"]["Ticket"]["main"][0][0]["node"] == "Channa"
    for mode in ("Success", "Error"):
        assert workflow["settings"][f"saveData{mode}Execution"] == "none"
