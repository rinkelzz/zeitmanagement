#!/usr/bin/env python3
"""Baut dist/zeitmanagement-<version>.mcpb (ZIP mit manifest.json obenauf) – ohne npm.

Version kommt aus app/__init__.py und wird ins Manifest und in server/index.js geschrieben.
Aufruf: python3 mcp/build_mcpb.py
"""
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MCP = ROOT / "mcp"
FILES = ("manifest.json", "icon.png", "server/index.js", "README.md")


def version() -> str:
    m = re.search(r'__version__\s*=\s*"([^"]+)"', (ROOT / "app" / "__init__.py").read_text(encoding="utf-8"))
    if not m:
        sys.exit("Version in app/__init__.py nicht gefunden")
    return m.group(1)


def main() -> Path:
    v = version()
    manifest = json.loads((MCP / "manifest.json").read_text(encoding="utf-8"))
    manifest["version"] = v
    server = (MCP / "server" / "index.js").read_text(encoding="utf-8")
    server = re.sub(r'const VERSION = "[^"]*";', f'const VERSION = "{v}";', server, count=1)
    out = ROOT / "dist" / f"zeitmanagement-{v}.mcpb"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in FILES:
            if name == "manifest.json":
                z.writestr(name, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
            elif name == "server/index.js":
                z.writestr(name, server)
            else:
                z.write(MCP / name, name)
    (out.parent / "zeitmanagement.cjs").write_bytes(server.encode("utf-8"))
    print(out)
    return out


if __name__ == "__main__":
    main()
