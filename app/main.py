"""Einstiegspunkt des Zeitmanagements."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from . import csrf
from .config import settings
from .db import connect, init_db
from .dsm import write_ui_config
from .dsm_auth import proxy_info, publish_proxy_files
from . import scheduler
from . import assistant_hook
from . import modules
from fastapi import Depends
from .routers import (apikeys, auth, backup, branding, events, portal, projects, public_form, reports, roster, settings as settings_router,
                      tasks, tickets, times, updates, users, websites)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    conn = connect()
    try:
        write_ui_config(conn)
        publish_proxy_files()
    finally:
        conn.close()
    if settings.scheduler:
        scheduler.start()
        assistant_hook.start()
    if settings.update_check:
        from . import updates
        updates.check_in_background()  # gleich beim Start, damit die Paketquelle sofort etwas liefert
    yield
    scheduler.stop()
    assistant_hook.stop()


app = FastAPI(
    title="Zeitmanagement",
    version=__version__,
    description="Aufgaben, Projektzeiten, Kalender, Dienstplan und Helpdesk für die Synology NAS.",
    root_path=settings.root_path,
    lifespan=lifespan,
)

app.include_router(assistant_hook.router)

# Echte Absenderadresse hinter dem Reverse Proxy (X-Forwarded-For/-Proto) – aber nur, wenn die Anfrage
# von der NAS selbst kommt (DSM-Reverse-Proxy, 127.0.0.1) oder von einem in der Verwaltung eingetragenen
# Reverse Proxy im Heimnetz (z. B. Nginx Proxy Manager). Direkt aus dem Netz mitgeschickte Header werden
# ignoriert; bei einer Kette zählt die letzte Adresse, die nicht von einem Proxy stammt.
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware  # noqa: E402

from . import netcfg  # noqa: E402

TRUSTED_PROXIES = list(netcfg.LOCAL_PROXIES)  # immer vertraut; weitere kommen aus den Einstellungen


class _ProxyHeaders:
    """ProxyHeadersMiddleware mit Liste aus den Einstellungen (ändert sich ohne Neustart)."""

    def __init__(self, app_):
        self.app = app_
        self._key = None
        self._mw = None

    async def __call__(self, scope, receive, send):
        key = netcfg.trusted_proxies()
        if key != self._key:
            self._mw = ProxyHeadersMiddleware(self.app, trusted_hosts=list(key))
            self._key = key
        await self._mw(scope, receive, send)


class _PublicHostGuard:
    """Über die öffentliche Melder-Adresse nur Formular und Portal – Anmeldung/Verwaltung gibt es dort nicht."""

    def __init__(self, app_):
        self.app = app_

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            host = netcfg.public_host()
            if host and netcfg.request_host(scope.get("headers") or []) == host:
                path = scope.get("path") or "/"
                root = settings.root_path
                if root and path.startswith(root):
                    path = path[len(root):] or "/"
                if not netcfg.allowed_on_public_host(path):
                    if path.startswith("/api/"):
                        resp = JSONResponse({"detail": "Nicht gefunden"}, status_code=404)
                    else:
                        resp = HTMLResponse("<!doctype html><meta charset=utf-8><title>Nicht gefunden</title>"
                                            "<p style='font:16px system-ui;margin:3em;text-align:center'>Hier gibt es nichts.</p>",
                                            status_code=404)
                    resp.headers["X-Frame-Options"] = "DENY"
                    resp.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
                    await resp(scope, receive, send)
                    return
        await self.app(scope, receive, send)


app.add_middleware(_PublicHostGuard)
app.add_middleware(_ProxyHeaders)


class _RememberPeer:
    """Merkt sich die echte TCP-Gegenstelle, bevor X-Forwarded-For sie umschreibt
    (für die Prüfung, ob eine Anfrage wirklich von ui/app.cgi auf der NAS kommt)."""

    def __init__(self, app_):
        self.app = app_

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            client = scope.get("client")
            scope["zm_peer"] = client[0] if client else ""
        await self.app(scope, receive, send)


app.add_middleware(_RememberPeer)  # zuletzt hinzugefügt = läuft zuerst

for r in (apikeys.router, auth.router, backup.router, branding.router, projects.router, settings_router.router, updates.router, users.router,
          tickets.router, public_form.router, portal.router, websites.router):
    app.include_router(r)
# Abschaltbare Module: die API antwortet mit 403, solange das Modul aus ist
for r, key in ((tasks.router, "tasks"), (events.router, "calendar"), (events.feed_router, "calendar"), (roster.router, "roster"),
               (times.router, "times"), (reports.router, "times")):
    app.include_router(r, dependencies=[Depends(modules.require(key))])


@app.middleware("http")
async def csrf_guard(request: Request, call_next):
    reason = csrf.blocked(request.method, request.url.path, request.headers)
    if reason:
        return JSONResponse({"detail": reason}, status_code=403)
    return await call_next(request)

@app.middleware("http")
async def frame_guard(request: Request, call_next):
    """Schutz vor Clickjacking: nur die App selbst darf sich in einen Rahmen laden. Das DSM-Fenster läuft über
    app.cgi (gleicher Ursprung wie DSM) und ist davon nicht betroffen."""
    response = await call_next(request)
    csp = response.headers.get("content-security-policy")
    if csp is not None and "frame-ancestors" in csp:
        return response  # Seite regelt das selbst (z. B. einbettbares Meldeformular)
    response.headers["Content-Security-Policy"] = (csp + "; " if csp else "") + "frame-ancestors 'self'"
    if "x-frame-options" not in response.headers:
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
    return response


@app.middleware("http")
async def no_cache_for_api(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def index(request: Request):
    # Versionsnummer an CSS/JS hängen, damit nach einem Update nichts Altes aus dem Cache kommt.
    # Im DSM-Fenster laufen alle Adressen über app.cgi?p=… (gleicher Ursprung wie DSM).
    proxied = proxy_info(request)
    base = (proxied["base"] + "?p=/") if proxied else ""
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8").replace("{{v}}", __version__)
    html = html.replace('"static/', '"' + base + "static/")
    html = html.replace("<head>", "<head>\n<script>window.ZM_PROXY=" + ("\"" + proxied["base"] + "\"" if proxied else "null") + ";</script>", 1)
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/api/v1/health", tags=["System"])
def health():
    """Ohne Login – für DSM-Statusprüfung und Reverse-Proxy-Checks."""
    return {"status": "ok", "version": __version__}


def run() -> None:
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        proxy_headers=False,  # übernimmt die Middleware oben (NAS selbst + eingetragene Proxys)
    )


if __name__ == "__main__":
    run()
