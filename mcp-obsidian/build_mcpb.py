#!/usr/bin/env python3
"""Baut dist/obsidian-wissen-<version>.mcpb (ZIP mit manifest.json obenauf) – ohne npm.

Die Version steht in mcp-obsidian/manifest.json (eigene Versionierung, unabhängig vom Zeitmanagement).
Aufruf: python3 mcp-obsidian/build_mcpb.py
"""
import json
import re
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FILES = ("manifest.json", "icon.png", "server/index.js", "server/pdf.js", "README.md")


def main() -> Path:
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    v = manifest["version"]
    server = (HERE / "server" / "index.js").read_text(encoding="utf-8")
    server = re.sub(r'const VERSION = "[^"]*";', f'const VERSION = "{v}";', server, count=1)
    out = ROOT / "dist" / f"obsidian-wissen-{v}.mcpb"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in FILES:
            if name == "server/index.js":
                z.writestr(name, server)
            else:
                z.write(HERE / name, name)
    print(out)
    return out


if __name__ == "__main__":
    main()
