"""Private static-site pilot. No shell, checkout, deploy or merge permissions required by this code."""
import base64
import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def require(condition):
    if not condition:
        raise ValueError("Prüfung fehlgeschlagen")


def api(url, headers, body=None, method=None):
    target = urlsplit(url)
    require(target.scheme == "https" and target.hostname and not target.username)
    data = json.dumps(body).encode() if body is not None else None
    req = Request(url, data=data, headers={"Content-Type": "application/json", **headers}, method=method)
    with build_opener(NoRedirect()).open(req, timeout=20) as response:
        return json.loads(response.read(2_000_000))


def edit(html, hour):
    require(type(hour) is int and 10 <= hour <= 22)
    matches = re.findall(r"9 bis (?:1[0-9]|2[0-2]) Uhr", html)
    require(len(matches) == 1)
    normalized = html.replace(matches[0], "9 bis XX Uhr")
    require(hashlib.sha256(normalized.encode()).hexdigest() ==
            "44f221974ce2c088eb58c78fbe75512c72daf51410e7be2c01ab86d3bb7c3656")
    return html.replace(matches[0], f"9 bis {hour} Uhr")


def process(gh, repo, job):
    tid, rev, hour = job["ticket_id"], job["revision"], job["hour"]
    require(type(tid) is int and tid > 0 and type(rev) is int and rev >= 0)
    branch = f"web/job-{tid}"
    owner = repo.split("/")[0]
    pulls = gh(f"/pulls?state=all&head={owner}:{branch}&base=main")
    require(len(pulls) <= 1)
    pr = pulls[0] if pulls else None
    if pr:
        require(pr["state"] == "open" and pr["head"]["repo"]["full_name"] == repo)
    require(job["pr"] is None or (pr and pr["number"] == job["pr"]))
    if not pr:
        refs = gh("/git/matching-refs/heads/" + branch)
        if not any(r["ref"] == "refs/heads/" + branch for r in refs):
            base = gh("/git/ref/heads/main")["object"]["sha"]
            gh("/git/refs", {"ref": "refs/heads/" + branch, "sha": base})
    page = gh("/contents/index.html?ref=" + branch)
    html = base64.b64decode(page["content"]).decode()
    new = edit(html, hour)
    if new != html:
        gh("/contents/index.html", {"message": "Testseite aktualisieren", "branch": branch,
                                   "content": base64.b64encode(new.encode()).decode(), "sha": page["sha"]}, "PUT")
    if not pr:
        pr = gh("/pulls", {"title": "Testseite · Öffnungszeiten", "head": branch, "base": "main"})
    number = int(pr["number"])
    current = gh(f"/pulls/{number}")
    sha = current["head"]["sha"]
    require(current["state"] == "open" and current["base"]["ref"] == "main" and
            current["head"]["ref"] == branch and current["head"]["repo"]["full_name"] == repo and
            re.fullmatch("[a-f0-9]{40}", sha))
    files = gh(f"/pulls/{number}/files")
    require(len(files) == 1 and files[0]["filename"] == "index.html" and files[0]["status"] == "modified")
    require(base64.b64decode(gh("/contents/index.html?ref=" + sha)["content"]).decode() == new)
    runs = gh("/actions/workflows/preview.yml/runs?event=pull_request&head_sha=" + sha)["workflow_runs"]
    if not runs or runs[0]["conclusion"] != "success":
        return None
    run = runs[0]
    require(run["head_sha"] == sha and run["head_branch"] == branch)
    artifacts = gh(f"/actions/runs/{run['id']}/artifacts")["artifacts"]
    matches = [a for a in artifacts if not a["expired"] and a["name"] == f"vorschau-pr-{number}-{sha}"]
    require(len(matches) == 1 and re.fullmatch("sha256:[a-f0-9]{64}", matches[0]["digest"]))
    require(gh(f"/pulls/{number}")["head"]["sha"] == sha)
    return dict(revision=rev, pr=number, sha=sha, run=run["id"], artifact=matches[0]["id"],
                hour=hour, digest=matches[0]["digest"][7:])


def main():
    directory = Path(os.environ.get("CREDENTIALS_DIRECTORY", "/etc/channa-web"))
    repo = os.environ["WEB_REPO"]
    require(re.fullmatch(r"[a-zA-Z0-9-]+/channa-web-test", repo))
    token = (directory / "github").read_text().strip()
    require(bool(token))

    def gh(path, body=None, method=None):
        return api("https://api.github.com/repos/" + repo + path, {"Authorization": "Bearer " + token}, body, method)

    info = gh("")
    require(info["private"] and info["full_name"] == repo and info["default_branch"] == "main")
    if os.environ.get("WEB_CHECK") == "1":
        print("Privates Test-Repository erreichbar")
        return
    headers = {"X-Website-Key": (directory / "website").read_text().strip()}
    url = os.environ["WEB_API"].rstrip("/") + "/api/v1/website-worker/" + str(int(os.environ["WEB_PROJECT"]))
    queue = api(url, headers)
    require(queue["repo"] == repo)
    for job in queue["jobs"]:
        artifact = process(gh, repo, job)
        if artifact:
            api(url + "/" + str(job["ticket_id"]), headers, artifact)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("Webpilot gestoppt:", type(exc).__name__, getattr(exc, "code", ""))
        raise SystemExit(1)
