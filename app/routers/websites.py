"""Website requests. A release approval never triggers a deployment by itself."""
import hashlib
import secrets
import re
import sqlite3
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import helpdesk as hd, modules
from ..db import audit, get_db
from ..mailer import valid_email
from ..security import admin_user
from .portal import actor, _session_only

router = APIRouter(prefix="/api/v1", dependencies=[Depends(modules.require("helpdesk"))])
HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")


def boss(request: Request, admin=Depends(admin_user)):
    if getattr(request.state, "api_key", None):
        raise HTTPException(403, "Bitte als Administrator anmelden")
    return admin


class Site(BaseModel):
    repo: str = Field(max_length=140)
    preview: str = Field(max_length=253)
    domain: str = Field(max_length=253)
    contacts: List[str]
    approvers: List[str]


@router.get("/helpdesk/websites")
def sites(admin=Depends(boss), conn=Depends(get_db)):
    result = []
    for row in conn.execute("SELECT project_id,repo,preview,domain FROM websites"):
        contacts = list(conn.execute("SELECT * FROM website_contacts WHERE project_id=?", (row["project_id"],)))
        result.append(dict(row, contacts=[c["email"] for c in contacts],
                           approvers=[c["email"] for c in contacts if c["approve"]]))
    return {"sites": result, "jobs": [dict(j) for j in conn.execute("SELECT * FROM website_jobs ORDER BY ticket_id DESC")]}


@router.put("/helpdesk/websites/{pid}")
def configure(pid: int, data: Site, admin=Depends(boss), conn=Depends(get_db)):
    contacts = {s.strip().lower() for s in data.contacts}
    approvers = {s.strip().lower() for s in data.approvers}
    if (len(contacts) > 25 or not approvers <= contacts or bool(contacts) != bool(approvers)
            or any(not valid_email(s) or "*" in s or len(s) > 254 for s in contacts)):
        raise HTTPException(422, "Exakte Adressen und mindestens eine davon für Freigaben auswählen")
    if (not re.fullmatch(r"[a-zA-Z0-9][-a-zA-Z0-9]{0,38}/[a-zA-Z0-9_][-a-zA-Z0-9._]{0,99}", data.repo)
            or not HOST.fullmatch(data.preview) or not HOST.fullmatch(data.domain) or data.preview == data.domain):
        raise HTTPException(422, "GitHub als Besitzer/Repository und zwei verschiedene Domainnamen ohne https:// angeben")
    conn.execute("BEGIN IMMEDIATE")
    if not conn.execute("SELECT 1 FROM projects WHERE id=? AND kind='project' AND archived=0", (pid,)).fetchone():
        raise HTTPException(404, "Projekt nicht verfügbar")
    from ..assistant_hook import config
    if pid in config()["projects"]:
        raise HTTPException(409, "Für den Webseitenservice bitte ein eigenes Projekt ohne Channa-Antwortdienst wählen")
    old = conn.execute("SELECT * FROM websites WHERE project_id=?", (pid,)).fetchone()
    if old and any(old[k] != getattr(data, k) for k in ("repo", "domain", "preview")) and conn.execute(
            "SELECT 1 FROM website_jobs WHERE project_id=?", (pid,)).fetchone():
        raise HTTPException(409, "Zuordnung ist durch Aufträge gebunden")
    try:
        conn.execute("INSERT INTO websites(project_id,repo,preview,domain) VALUES (?,?,?,?) ON CONFLICT(project_id) DO UPDATE SET "
                     "repo=excluded.repo, preview=excluded.preview, domain=excluded.domain, worker_hash=CASE WHEN websites.repo=excluded.repo THEN websites.worker_hash END",
                     (pid, data.repo, data.preview, data.domain))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Repository bereits vergeben")
    conn.execute("DELETE FROM website_contacts WHERE project_id=?", (pid,))
    conn.executemany("INSERT INTO website_contacts VALUES (?,?,?)", [(pid, s, int(s in approvers)) for s in contacts])
    for j in conn.execute("SELECT * FROM website_jobs WHERE project_id=?", (pid,)).fetchall():
        if j["requester"] not in contacts or (j["approved_by"] and j["approved_by"] not in approvers):
            reset(conn, j["ticket_id"], "Berechtigung entzogen")
    audit(conn, admin["id"], "website_config", f"project:{pid}", data.repo)
    conn.commit()
    return {"ok": True}


def reset(conn, tid, reason):
    conn.execute("UPDATE website_jobs SET state='revision', revision=revision+1, approved_by=NULL WHERE ticket_id=?", (tid,))
    hd.system_message(conn, tid, reason + " – neue Vorschau erforderlich")


class Version(BaseModel):
    sha: str = Field(pattern="^[a-f0-9]{40}$")
    revision: int = Field(ge=0)


class Preview(Version):
    pr: int = Field(gt=0, le=2147483647)
    changes: str = Field(min_length=1, max_length=2000)


def job(conn, tid, data):
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute("SELECT j.*, w.preview, w.repo FROM website_jobs j JOIN websites w USING(project_id) "
                       "JOIN website_contacts c ON c.project_id=j.project_id AND c.email=j.requester "
                       "JOIN projects p ON p.id=j.project_id AND p.archived=0 "
                       "JOIN tickets t ON t.id=j.ticket_id AND t.project_id=j.project_id AND t.status!='done' "
                       "AND lower(t.requester_email)=j.requester WHERE j.ticket_id=? AND j.revision=?",
                       (tid, data.revision)).fetchone()
    if not row:
        raise HTTPException(409, "Auftrag nicht mehr aktuell oder gesperrt")
    return row


@router.post("/helpdesk/websites/jobs/{tid}/preview")
def preview(tid: int, data: Preview, admin=Depends(boss), conn=Depends(get_db)):
    j = job(conn, tid, data)
    if not data.changes.strip() or (j["pr"] and j["pr"] != data.pr):
        raise HTTPException(409, "Änderungen und zugehörigen Pull Request prüfen")
    try:
        conn.execute("UPDATE website_jobs SET state='preview',artifact=NULL,pr=?,sha=?,changes=?,approved_by=NULL,revision=revision+1 "
                     "WHERE ticket_id=?", (data.pr, data.sha, data.changes, tid))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Pull Request bereits vergeben")
    hd.system_message(conn, tid, f"Vorschau https://github.com/{j['repo']}/pull/{data.pr} · {data.sha}\n{data.changes}", admin["id"])
    conn.commit()
    return {"ok": True}


@router.get("/portal/websites")
def pending(a=Depends(actor), conn=Depends(get_db)):
    _session_only(a)
    rows = conn.execute("SELECT j.*,w.preview,c.approve FROM website_jobs j JOIN websites w USING(project_id) "
                        "JOIN website_contacts c ON c.project_id=j.project_id AND c.email=? "
                        "JOIN website_contacts owner ON owner.project_id=j.project_id AND owner.email=j.requester "
                        "JOIN projects p ON p.id=j.project_id AND p.archived=0 "
                        "JOIN tickets t ON t.id=j.ticket_id AND t.status!='done' AND t.project_id=j.project_id "
                        "WHERE j.state='preview' AND (c.approve=1 OR j.requester=c.email)", (a.email.lower(),))
    return [{"ticket_id": r["ticket_id"], "changes": r["changes"], "sha": r["sha"], "revision": r["revision"],
             "url": r["artifact"] or f"https://{r['preview']}/vorschau/pr-{r['pr']}/{r['sha']}/", "approve": bool(r["approve"])} for r in rows]


@router.post("/portal/websites/{tid}/approve")
def approve(tid: int, data: Version, a=Depends(actor), conn=Depends(get_db)):
    _session_only(a)
    j = job(conn, tid, data)
    if not conn.execute("SELECT 1 FROM website_contacts WHERE project_id=? AND email=? AND approve=1",
                        (j["project_id"], a.email.lower())).fetchone():
        raise HTTPException(403, "Keine Freigabeberechtigung")
    if j["state"] != "preview" or j["sha"] != data.sha:
        raise HTTPException(409, "Vorschau nicht mehr aktuell")
    conn.execute("UPDATE website_jobs SET state='approved',approved_by=? WHERE ticket_id=?", (a.email.lower(), tid))
    hd.system_message(conn, tid, f"Kundenfreigabe durch {a.email} für {data.sha}")
    conn.commit()
    return {"ok": True}


@router.post("/helpdesk/websites/jobs/{tid}/release")
def release(tid: int, data: Version, admin=Depends(boss), conn=Depends(get_db)):
    j = job(conn, tid, data)
    if j["state"] != "approved" or j["sha"] != data.sha:
        raise HTTPException(409, "Aktuelle Kundenfreigabe fehlt")
    conn.execute("UPDATE website_jobs SET state='authorized' WHERE ticket_id=?", (tid,))
    hd.system_message(conn, tid, f"Adminfreigabe für {data.sha} · Veröffentlichung ausstehend", admin["id"])
    conn.commit()
    return {"ok": True}


@router.post("/helpdesk/websites/{pid}/pair")
def pair(pid: int, enable: bool, preview_service: bool = False, admin=Depends(boss), conn=Depends(get_db)):
    secret = secrets.token_hex(32) if enable else ""
    digest = hashlib.sha256(secret.encode()).hexdigest() if enable else None
    if digest and preview_service:
        digest = "preview:" + digest
    if not conn.execute("UPDATE websites SET worker_hash=? WHERE project_id=?", (digest, pid)).rowcount:
        raise HTTPException(404, "Webseitenprojekt fehlt")
    action = "website_preview_pair" if preview_service else "website_pair"
    audit(conn, admin["id"], action if enable else "website_unpair", f"project:{pid}")
    from fastapi.responses import JSONResponse
    return JSONResponse({"key": secret}, headers={"Cache-Control": "no-store"})


def worker(conn, request, pid, prefix=''):
    site = conn.execute("SELECT * FROM websites WHERE project_id=?", (pid,)).fetchone()
    key = request.headers.get("X-Website-Key", "")
    if (not site or not site["worker_hash"] or not secrets.compare_digest(
            site["worker_hash"], prefix + hashlib.sha256(key.encode()).hexdigest())):
        raise HTTPException(403, "Kein Zugriff")
    return site


@router.get("/website-worker/{pid}")
def queue(pid: int, request: Request, conn=Depends(get_db)):
    site = worker(conn, request, pid)
    jobs = []
    for row in open_requests(conn, pid):
        match = re.fullmatch(r"Öffnungszeit bis (1[0-9]|2[0-2]) Uhr", row["body"] or "", re.I)
        if match:
            jobs.append(dict(ticket_id=row["ticket_id"], revision=row["revision"], pr=row["pr"], hour=int(match[1])))
    return {"repo": site["repo"], "jobs": jobs}


def open_requests(conn, pid):
    return conn.execute(
            "SELECT j.ticket_id,j.revision,j.pr,t.title,(SELECT body FROM ticket_messages m WHERE m.ticket_id=j.ticket_id "
            "AND m.kind='requester' ORDER BY m.id DESC LIMIT 1) body FROM website_jobs j "
            "JOIN tickets t ON t.id=j.ticket_id AND t.project_id=j.project_id AND lower(t.requester_email)=j.requester "
            "JOIN website_contacts c ON c.project_id=j.project_id AND c.email=j.requester "
            "JOIN projects p ON p.id=j.project_id AND p.archived=0 "
            "WHERE j.project_id=? AND j.state IN ('requested','revision') AND t.status!='done' AND t.source='portal' ORDER BY j.ticket_id", (pid,))


def clean_request(value):
    text = " ".join((value or "").split())
    if not text or len(text) > 1600 or re.search(
            r"(?i)passwort|password|kennwort|zugangsdaten|api.?key|token|secret|bearer|patient|iban|https?://|www\.|[a-z0-9_-]{32,}", text):
        return None
    text = re.sub(r"\S+@\S+", "[E-Mail]", text)
    return re.sub(r"(?<!\d)\+?\d[ ()./\d-]{6,}\d", "[Nummer]", text)


@router.get("/website-worker/{pid}/requests")
def requests_for_preview(pid: int, request: Request, conn=Depends(get_db)):
    from fastapi.responses import JSONResponse
    site = worker(conn, request, pid, "preview:")
    jobs = []
    for row in open_requests(conn, pid):
        title, body = clean_request(row["title"]), clean_request(row["body"])
        jobs.append(dict(ticket_id=row["ticket_id"], revision=row["revision"], pr=row["pr"],
                         request=title + " – " + body if title and body else None))
    return JSONResponse({"repo": site["repo"], "preview": site["preview"], "jobs": jobs},
                        headers={"Cache-Control": "no-store"})


class PreviewResult(Version):
    pr: int = Field(gt=0, le=2147483647)
    run: int = Field(gt=0)
    operation: str = Field(pattern="^(navigation|breakfast|hours)$")


@router.post("/website-worker/{pid}/requests/{tid}")
def save_preview(pid: int, tid: int, data: PreviewResult, request: Request, conn=Depends(get_db)):
    worker(conn, request, pid, "preview:")
    j = job(conn, tid, data)
    site = worker(conn, request, pid, "preview:")
    if (j["project_id"] != pid or j["pr"] not in (None, data.pr)
            or not any(r["ticket_id"] == tid and clean_request(r["title"]) and clean_request(r["body"])
                       for r in open_requests(conn, pid))):
        raise HTTPException(409, "Auftrag nicht mehr verfügbar")
    url = f"https://{site['preview']}/vorschau/pr-{data.pr}/"
    changes = {"navigation": "Entwurfswechsel A bis E und Rückweg zur Übersicht",
               "hours": "Frühstückszeiten geändert",
               "breakfast": "Frühstückspreis für Erwachsene geändert"}[data.operation]
    try:
        conn.execute("UPDATE website_jobs SET state='preview',pr=?,sha=?,changes=?,approved_by=NULL,revision=revision+1,"
                     "artifact=? WHERE ticket_id=?", (data.pr, data.sha, changes, url, tid))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Pull Request bereits vergeben")
    hd.system_message(conn, tid, f"{changes} · PR #{data.pr} · {data.sha} · Lauf {data.run}\n{url}")
    conn.commit()
    return {"ok": True}


class Artifact(Version):
    pr: int = Field(gt=0)
    run: int = Field(gt=0)
    artifact: int = Field(gt=0)
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    hour: int = Field(ge=10, le=22)


@router.post("/website-worker/{pid}/{tid}")
def result(pid: int, tid: int, data: Artifact, request: Request, conn=Depends(get_db)):
    worker(conn, request, pid)
    j = job(conn, tid, data)
    site = worker(conn, request, pid)
    expected = dict(ticket_id=tid, revision=data.revision, pr=j["pr"], hour=data.hour)
    if j["project_id"] != pid or j["pr"] not in (None, data.pr) or expected not in queue(pid, request, conn)["jobs"]:
        raise HTTPException(409, "Auftrag nicht mehr verfügbar")
    url = f"https://github.com/{site['repo']}/actions/runs/{data.run}/artifacts/{data.artifact}"
    changes = f"Öffnungszeit bis {data.hour} Uhr · privates GitHub-Testpaket"
    try:
        conn.execute("UPDATE website_jobs SET state='preview',pr=?,sha=?,changes=?,approved_by=NULL,revision=revision+1,"
                     "artifact=? WHERE ticket_id=?", (data.pr, data.sha, changes, url, tid))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Pull Request bereits vergeben")
    hd.system_message(conn, tid, f"{changes} · PR #{data.pr} · {data.sha}\n{url}\nSHA-256 {data.digest}")
    conn.commit()
    return {"ok": True}


@router.post("/website-worker/{pid}/requests/{tid}/review")
def request_review(pid: int, tid: int, revision: int, request: Request, conn=Depends(get_db)):
    worker(conn, request, pid, "preview:")
    conn.execute("BEGIN IMMEDIATE")
    worker(conn, request, pid, "preview:")
    if not any(r["ticket_id"] == tid and r["revision"] == revision for r in open_requests(conn, pid)):
        raise HTTPException(409, "Auftrag nicht mehr verfügbar")
    conn.execute("UPDATE website_jobs SET state='review',revision=revision+1,approved_by=NULL WHERE ticket_id=?", (tid,))
    hd.system_message(conn, tid, "Vorschaudienst: Bitte manuell prüfen. Keine Version freigegeben.")
    conn.commit()
    return {"ok": True}
