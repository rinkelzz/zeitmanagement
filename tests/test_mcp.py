"""MCP-Erweiterung für Claude Desktop – Manifest, Paket und Ende-zu-Ende gegen eine laufende App (braucht node).
Ab 1.4 reicht die Erweiterung nur durch, die Werkzeuge kommen aus app/mcp_tools.py."""
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient

from app import __version__, dsm_auth
from app.main import app

from .fresh import fresh_db

ROOT = Path(__file__).resolve().parent.parent
PW = os.environ["ZM_ADMIN_PASSWORD"]


def test_manifest_matches_server_tools():
    manifest = json.loads((ROOT / "mcp" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["server"]["mcp_config"]["env"] == {"ZM_URL": "${user_config.url}", "ZM_API_KEY": "${user_config.api_key}"}
    assert manifest["user_config"]["api_key"]["sensitive"] is True
    from app.mcp_tools import BY_NAME
    for t in manifest["tools"]:
        assert t["name"] in BY_NAME or t["name"] == "verbindung_pruefen", t["name"]


def test_build_mcpb_uses_app_version():
    out = subprocess.run([sys.executable, str(ROOT / "mcp" / "build_mcpb.py")], capture_output=True, text=True, check=True).stdout.strip()
    with zipfile.ZipFile(out) as z:
        assert sorted(z.namelist()) == ["README.md", "icon.png", "manifest.json", "server/index.js"]
        assert json.loads(z.read("manifest.json"))["version"] == __version__
        assert f'const VERSION = "{__version__}";' in z.read("server/index.js").decode()


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.mark.skipif(not shutil.which("node"), reason="node nicht installiert")
def test_end_to_end(tmp_path):
    dsm_auth._fails.clear()
    with fresh_db(tmp_path, mode="team", company="Beispielbetrieb"):
        c = TestClient(app)
        c.__enter__()
        c.post("/api/v1/auth/login", json={"username": "admin", "password": PW})
        c.patch("/api/v1/settings", json={"modules": {"helpdesk": True}})
        c.patch("/api/v1/settings", json={"claude_access": True})
        p = c.post("/api/v1/projects", json={"kind": "project", "name": "IT-Support"}).json()["id"]
        t = c.post("/api/v1/tickets", json={"project_id": p, "title": "Drucker", "body": "Papierstau",
                                            "requester_name": "Sabine", "requester_email": "s@example.de"}).json()
        key = c.post("/api/v1/me/api-keys", json={"name": "Claude", "scopes": ["helpdesk", "tasks"]}).json()["key"]

        port = _free_port()
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", lifespan="off"))
        th = threading.Thread(target=server.run, daemon=True)
        th.start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        try:
            def call(i, name, args):
                return {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args}}
            msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}}},
                    {"jsonrpc": "2.0", "method": "notifications/initialized"},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                    call(3, "tickets_auflisten", {}),
                    call(4, "entwurf_schreiben", {"ticket": t["number"], "text": "Bitte Papier prüfen."}),
                    call(5, "ticket_lesen", {"ticket": t["number"]}),
                    call(6, "entwurf_senden", {"ticket": t["number"], "entwurf": 99}),
                    call(7, "status_setzen", {"ticket": t["number"], "status": "wait"}),
                    call(8, "verbindung_pruefen", {}),
                    call(9, "aufgabe_anlegen", {"titel": "Theorg-Update", "faellig": "2030-01-04"})]
            env = {**os.environ, "ZM_URL": f"http://127.0.0.1:{port}", "ZM_API_KEY": key}
            proc = subprocess.run(["node", str(ROOT / "mcp" / "server" / "index.js")], input="\n".join(json.dumps(m) for m in msgs) + "\n",
                                  capture_output=True, text=True, encoding="utf-8", env=env, timeout=30)
            out = {m["id"]: m for m in map(json.loads, proc.stdout.splitlines())}
        finally:
            server.should_exit = True
            th.join(5)
        assert out[1]["result"]["serverInfo"]["name"] == "zeitmanagement"
        assert len(out[2]["result"]["tools"]) == 15 and out[2]["result"]["tools"][-1]["name"] == "verbindung_pruefen"
        text = lambda i: out[i]["result"]["content"][0]["text"]  # noqa: E731
        assert t["number"] in text(3) and "Drucker" in text(3)
        assert "angelegt – noch nicht gesendet" in text(4) and not out[4]["result"].get("isError")
        assert "ENTWURF (nicht gesendet)" in text(5) and "Bitte Papier prüfen." in text(5) and "(über Claude)" in text(5)
        assert out[6]["result"]["isError"] and "keine Antworten senden" in text(6)   # Schlüssel ohne Sende-Recht
        assert "Wartet auf Rückmeldung" in text(7)
        assert "zm_" not in text(8) and "127.0.0.1" not in text(8) and "Administrator" not in text(8)
        assert "Bereiche: Helpdesk, Aufgaben" in text(8) and f"Zeitmanagement {__version__}" in text(8)
        assert "Aufgabe #" in text(9) and "Fr 04.01.2030" in text(9)
        d = c.get(f"/api/v1/tickets/{t['id']}").json()
        assert d["status"] == "wait" and [m["kind"] for m in d["messages"]].count("draft") == 1


@pytest.mark.skipif(not shutil.which("node"), reason="node nicht installiert")
def test_unreachable_app_still_lists_check_tool():
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "verbindung_pruefen", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "aufgabe_anlegen", "arguments": {"titel": "x"}}}]
    env = {**os.environ, "ZM_URL": f"http://127.0.0.1:{_free_port()}", "ZM_API_KEY": "zm_" + "x" * 48}
    proc = subprocess.run(["node", str(ROOT / "mcp" / "server" / "index.js")], input="\n".join(json.dumps(m) for m in msgs) + "\n",
                          capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
    out = {m["id"]: m for m in map(json.loads, proc.stdout.splitlines())}
    assert "Freigabe" in out[1]["result"]["instructions"]
    assert [t["name"] for t in out[2]["result"]["tools"]] == ["verbindung_pruefen"]
    assert "nicht erreichbar" in out[3]["result"]["content"][0]["text"]
    assert out[4]["result"]["isError"]


@pytest.mark.skipif(not shutil.which("node"), reason="node nicht installiert")
@pytest.mark.parametrize("entry", ["mcp/server/index.js", "mcp-obsidian/server/index.js"])
def test_answers_when_loaded_by_wrapper(entry):
    """Claude Desktop startet die Erweiterung über einen eigenen Lader – der Server muss trotzdem auf initialize antworten."""
    msg = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
    code = f"require({json.dumps(str(ROOT / entry))})"
    p = subprocess.run(["node", "-e", code], input=msg + "\n", capture_output=True, text=True, timeout=30,
                       env={**os.environ, "ZM_URL": "http://127.0.0.1:9", "ZM_API_KEY": "zm_" + "x" * 48})
    out = json.loads(p.stdout.splitlines()[0])
    assert out["id"] == 1 and out["result"]["serverInfo"]["version"]
