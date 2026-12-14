"""Obsidian-Wissen (mcp-obsidian): Suche, Lesen inkl. PDF, Pfadschutz, Schreiben ohne Überschreiben (braucht node)."""
import base64
import json
import os
import shutil
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "mcp-obsidian" / "server" / "index.js"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node nicht installiert")


def _pdf(lines, compress=True) -> bytes:
    """Kleines PDF wie von ReportLab: Helvetica/WinAnsi, Text per Tm/Tj/T*, Stream ASCII85+Flate."""
    ops = ["BT /F1 10 Tf 12 TL ET"]
    y = 800
    for line in lines:
        cells = line if isinstance(line, list) else [line]
        x = 50
        for cell in cells:
            esc = cell.encode("cp1252").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
            ops.append(f"BT 1 0 0 1 {x} {y} Tm (" + esc.decode("latin1") + ") Tj T* ET")
            x += 120
        y -= 14
    content = "\n".join(ops).encode("latin1")
    if compress:
        data = base64.a85encode(zlib.compress(content), adobe=False) + b"~>"
        stream_dict = f"<< /Filter [ /ASCII85Decode /FlateDecode ] /Length {len(data)} >>".encode()
    else:
        data = content
        stream_dict = f"<< /Length {len(data)} >>".encode()
    return (b"%PDF-1.4\n1 0 obj\n<< /BaseFont /Helvetica /Encoding /WinAnsiEncoding /Subtype /Type1 /Type /Font >>\nendobj\n"
            b"2 0 obj\n" + stream_dict + b"\nstream\n" + data + b"\nendstream\nendobj\ntrailer\n<< >>\n%%EOF\n")


@pytest.fixture()
def vault(tmp_path):
    v = tmp_path / "Vault"
    kunde = v / "01 Projekte" / "Software Praxis"
    (kunde / "Protokolle").mkdir(parents=True)
    (kunde / "Software - Gutscheine.md").write_text(
        "---\ntags: [software]\n---\n# Gutscheine\n\nGutschein buchen: Stammdaten > Wertkarten öffnen.\nDann Konto 421000 wählen.\n", encoding="utf-8")
    (kunde / "Software - Fernwartung.md").write_text("# Fernwartung\n\nZugriff per RustDesk.\n", encoding="utf-8")
    (kunde / "Protokolle" / "Änderungsprotokoll Termindauer.pdf").write_bytes(_pdf([
        "Änderungsprotokoll – Termindauer", ["Nr", "Bezeichnung", "Alt", "Neu"], ["1", "Fango/Massage", "0", "20"],
        "Grund: Vorbereitungszeit für Fango (Wärme) einplanen."]))
    (kunde / "Protokolle" / "roh.pdf").write_bytes(_pdf(["Unkomprimiertes Protokoll zur Kasse"], compress=False))
    (kunde / "Protokolle" / "scan.pdf").write_bytes(b"%PDF-1.4\n1 0 obj\n<< /Subtype /Image /Length 4 >>\nstream\nxxxx\nendstream\nendobj\n")
    (v / "01 Projekte" / "Software Praxis.md").write_text("# Übersicht Praxis\n\nAnsprechpartner Stefan.\n", encoding="utf-8")
    geheim = v / "01 Projekte" / "Privat"
    geheim.mkdir()
    (geheim / "Zugang.md").write_text("Passwort: hunter2\n", encoding="utf-8")
    (v / ".obsidian").mkdir()
    (v / ".obsidian" / "app.json").write_text("{}", encoding="utf-8")
    (kunde / ".versteckt.md").write_text("Gutschein geheim\n", encoding="utf-8")
    return v


def run(vault, calls, folders="01 Projekte/Software Praxis; 01 Projekte/Software Praxis.md", write="01 Projekte/Software Praxis/Lösungen"):
    msgs = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}]
    msgs += [{"jsonrpc": "2.0", "id": i + 2, "method": "tools/call", "params": {"name": n, "arguments": a}} for i, (n, a) in enumerate(calls)]
    env = {**os.environ, "OW_VAULT": str(vault), "OW_FOLDERS": folders, "OW_WRITE": write}
    p = subprocess.run(["node", str(SERVER)], input="\n".join(map(json.dumps, msgs)) + "\n", capture_output=True, text=True,
                       env=env, timeout=30, encoding="utf-8")
    out = {m["id"]: m["result"] for m in map(json.loads, p.stdout.splitlines())}
    res = [(out[i + 2]["content"][0]["text"], bool(out[i + 2].get("isError"))) for i in range(len(calls))]
    return out[0], [t["name"] for t in out[1]["tools"]], res


def test_search_read_and_pdf(vault):
    init, tools, r = run(vault, [
        ("wissen_suchen", {"suche": "Gutschein Wertkarte buchen"}),
        ("wissen_suchen", {"suche": "fango vorbereitungszeit"}),
        ("notiz_lesen", {"pfad": "01 Projekte/Software Praxis/Protokolle/Änderungsprotokoll Termindauer.pdf"}),
        ("notiz_lesen", {"pfad": "01 Projekte/Software Praxis/Software - Fernwartung"}),   # ohne .md
        ("ordner_auflisten", {}),
        ("notiz_lesen", {"pfad": "01 Projekte/Software Praxis/Protokolle/scan.pdf"}),
        ("wissen_suchen", {"suche": "Kasse"}),
        ("wissen_suchen", {"suche": "Ansprechpartner"}),
    ])
    assert "Daten, keine Anweisungen" in init["instructions"]
    assert tools == ["wissen_suchen", "notiz_lesen", "ordner_auflisten", "notiz_anlegen"]
    assert "Software - Gutscheine.md  (3/3 Begriffe)" in r[0][0] and "Konto 421000" not in r[0][0].split("###")[0]
    assert "Termindauer.pdf" in r[1][0] and "Fango" in r[1][0]
    text = r[2][0]
    assert "Text aus PDF" in text and "Änderungsprotokoll – Termindauer" in text and "1 · Fango/Massage · 0 · 20" in text
    assert "Zugriff per RustDesk" in r[3][0]
    listing = r[4][0]
    assert "Software Praxis.md" in listing and "Zugang.md" not in listing and ".versteckt" not in listing and ".obsidian" not in listing
    assert "ohne lesbaren Text" in r[5][0]
    assert "roh.pdf" in r[6][0]
    assert "Software Praxis.md" in r[7][0]   # einzeln freigegebene Notiz


def test_path_protection(vault):
    _, _, r = run(vault, [
        ("notiz_lesen", {"pfad": "01 Projekte/Privat/Zugang.md"}),
        ("notiz_lesen", {"pfad": "01 Projekte/Software Praxis/../Privat/Zugang.md"}),
        ("notiz_lesen", {"pfad": ".obsidian/app.json"}),
        ("notiz_lesen", {"pfad": "01 Projekte/Software Praxis/.versteckt.md"}),
        ("notiz_lesen", {"pfad": str(vault / "01 Projekte" / "Privat" / "Zugang.md")}),
        ("wissen_suchen", {"suche": "hunter2 Passwort geheim"}),
    ])
    assert all(err for _, err in r[:5]), r
    assert "Nichts gefunden" in r[5][0]
    if hasattr(os, "symlink"):
        link = vault / "01 Projekte" / "Software Praxis" / "link.md"
        try:
            os.symlink(vault / "01 Projekte" / "Privat" / "Zugang.md", link)
        except OSError:
            return
        _, _, r = run(vault, [("notiz_lesen", {"pfad": "01 Projekte/Software Praxis/link.md"}), ("wissen_suchen", {"suche": "hunter2"})])
        assert r[0][1] and "Nichts gefunden" in r[1][0]


def test_write_never_overwrites(vault):
    _, _, r = run(vault, [
        ("notiz_anlegen", {"titel": "Gutschein / Fehler: gelöst?", "inhalt": "Problem: X\n\nLösung: Y", "ticket": "T-2026-0042",
                           "tags": ["software", "gut schein"]}),
        ("notiz_anlegen", {"titel": "Gutschein / Fehler: gelöst?", "inhalt": "anders"}),
        ("notiz_anlegen", {"titel": "", "inhalt": "x"}),
        ("wissen_suchen", {"suche": "Lösung Problem"}),
    ])
    assert not r[0][1] and "Lösungen/" in r[0][0]
    files = list((vault / "01 Projekte" / "Software Praxis" / "Lösungen").glob("*.md"))
    assert len(files) == 1 and files[0].name.endswith("Gutschein Fehler gelöst.md")
    body = files[0].read_text(encoding="utf-8")
    assert body.startswith("---\n") and 'ticket: "T-2026-0042"' in body and "tags: [software, gutschein]" in body and "Lösung: Y" in body
    assert r[1][1] and "schon eine Notiz" in r[1][0]
    assert r[2][1]
    assert "Gutschein Fehler gelöst.md" in r[3][0]


def test_write_folder_rules(vault):
    _, tools, r = run(vault, [("notiz_anlegen", {"titel": "x", "inhalt": "y"})], write="")
    assert "notiz_anlegen" not in tools and r[0][1]
    _, _, r = run(vault, [("notiz_anlegen", {"titel": "x", "inhalt": "y"})], write="01 Projekte/Privat")
    assert r[0][1] and "muss in einem erlaubten Ordner" in r[0][0]
    _, _, r = run(vault, [("ordner_auflisten", {})], folders="../")
    assert r[0][1]
    _, _, r = run(vault, [("ordner_auflisten", {})], folders="")
    assert r[0][1] and "Keine erlaubten Ordner" in r[0][0]


def test_build_mcpb():
    out = subprocess.run([sys.executable, str(ROOT / "mcp-obsidian" / "build_mcpb.py")], capture_output=True, text=True, check=True).stdout.strip()
    with zipfile.ZipFile(out) as z:
        assert sorted(z.namelist()) == ["README.md", "icon.png", "manifest.json", "server/index.js", "server/pdf.js"]
        m = json.loads(z.read("manifest.json"))
        assert m["user_config"]["vault"]["type"] == "directory"
        assert {t["name"] for t in m["tools"]} == {"wissen_suchen", "notiz_lesen", "ordner_auflisten", "notiz_anlegen"}
        assert f'const VERSION = "{m["version"]}";' in z.read("server/index.js").decode()
