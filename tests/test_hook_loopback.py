"""Echte lokale HTTP-Zustellung mit Testdatenbank und simuliertem Mailversand."""
import json
import socket
import threading
import time

import uvicorn

from app import assistant_hook as hook
from app.main import app
from .test_helpdesk import hd, mails
from .test_assistant_hook import report  # noqa: F401


def test_loopback(hd, tmp_path, monkeypatch):
    (tmp_path / "helpdesk-hook.json").write_text(json.dumps({"projects": [hd["p"]]}))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        monkeypatch.setattr(hook.settings, "port", sock.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            assert server.started
            hook.start()
            assert report(hd["c"], hd["token"], body="Bitte Tim informieren").is_success
            for _ in range(100):
                if any("Bitte persönlich übernehmen" in m["subject"] for m in hd["mails"]):
                    break
                time.sleep(.05)
            alerts = [m for m in hd["mails"] if "Bitte persönlich übernehmen" in m["subject"]]
            assert len(alerts) == 1 and alerts[0]["to"] == "chef@example.de"
        finally:
            hook.stop()
            server.should_exit = True
            thread.join(5)
