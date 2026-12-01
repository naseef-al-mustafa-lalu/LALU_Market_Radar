#!/usr/bin/env python3
"""Copy every finished GitHub Actions run's logs into the private Supabase bucket `workflow-logs`, then delete them from GitHub (the repository is public).
Order per run: download the log zip -> upload it -> record it in public.workflow_log_archive -> only then delete GitHub's copy. Any failure before the delete leaves the GitHub copy in place, and the run is retried next time.
Env: GITHUB_TOKEN (actions: write), GITHUB_REPOSITORY, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY; optional ARCHIVE_MAX (runs per invocation, default 3000), GITHUB_RUN_ID (this run is skipped).
Counts only are printed: no log text and no run names beyond the workflow's own name."""
import os
import sys
import time
from datetime import datetime, timezone

import requests

API = "https://api.github.com"


def list_runs(gh, repo):
    page = 1
    while True:
        r = gh.get(f"{API}/repos/{repo}/actions/runs", params={"per_page": 100, "page": page}, timeout=60)
        r.raise_for_status()
        runs = r.json().get("workflow_runs", [])
        yield from runs
        if len(runs) < 100:
            return
        page += 1


def object_path(run):
    t = (run.get("run_started_at") or run.get("created_at") or "1970-01-01T00:00:00Z")[:7].replace("-", "/")
    return f"{t}/{run['id']}.zip"


def archive_run(gh, supa, base, repo, run, now):
    """Returns 'archived', 'no logs' or raises: nothing is deleted from GitHub unless the copy and its index row are stored."""
    rid = run["id"]
    r = gh.get(f"{API}/repos/{repo}/actions/runs/{rid}/logs", timeout=300)
    row = {"run_id": rid, "workflow": run.get("name"), "event": run.get("event"), "branch": run.get("head_branch"), "conclusion": run.get("conclusion"), "run_started": run.get("run_started_at") or run.get("created_at")}
    if r.status_code in (404, 410):   # GitHub no longer has them (expired or already removed)
        row.update(note="GitHub no longer had the logs", deleted_from_github_at=now.isoformat())
        _ok(supa.post(f"{base}/rest/v1/workflow_log_archive", json=row, headers={"Prefer": "resolution=merge-duplicates"}, timeout=60))
        return "no logs"
    r.raise_for_status()
    path = object_path(run)
    _ok(supa.post(f"{base}/storage/v1/object/workflow-logs/{path}", data=r.content, headers={"Content-Type": "application/zip", "x-upsert": "true"}, timeout=300))
    row.update(size_bytes=len(r.content), object_path=path)
    _ok(supa.post(f"{base}/rest/v1/workflow_log_archive", json=row, headers={"Prefer": "resolution=merge-duplicates"}, timeout=60))
    d = gh.delete(f"{API}/repos/{repo}/actions/runs/{rid}/logs", timeout=60)
    if d.status_code not in (204, 404):
        d.raise_for_status()
    _ok(supa.patch(f"{base}/rest/v1/workflow_log_archive", params={"run_id": f"eq.{rid}"}, json={"deleted_from_github_at": now.isoformat()}, timeout=60))
    return "archived"


def _ok(r):
    if r.status_code >= 300:
        raise RuntimeError(f"Supabase {r.request.method} {r.request.url.split('?')[0].rsplit('/', 1)[0][-40:]} -> {r.status_code}")


def run_all(gh, supa, base, repo, now=None, limit=3000, skip_run=None, sleep=time.sleep):
    now = now or datetime.now(timezone.utc)
    done = {}
    r = supa.get(f"{base}/rest/v1/workflow_log_archive", params={"select": "run_id,deleted_from_github_at", "limit": 100000}, timeout=120)
    r.raise_for_status()
    done = {x["run_id"]: x["deleted_from_github_at"] for x in r.json()}
    counts = {"archived": 0, "no logs": 0, "skipped": 0, "failed": 0}
    for run in list_runs(gh, repo):
        if counts["archived"] + counts["no logs"] >= limit:
            break
        if run["status"] != "completed" or str(run["id"]) == str(skip_run) or done.get(run["id"]):
            counts["skipped"] += 1
            continue
        try:
            counts[archive_run(gh, supa, base, repo, run, now)] += 1
        except Exception as e:  # noqa: BLE001  one bad run must not stop the rest; it is retried next time
            counts["failed"] += 1
            print("failed:", type(e).__name__, str(e)[:120])
            sleep(1)
    return counts


def main():
    tok, repo = os.environ["GITHUB_TOKEN"], os.environ["GITHUB_REPOSITORY"]
    base, key = os.environ["SUPABASE_URL"].rstrip("/"), os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    gh, supa = requests.Session(), requests.Session()
    gh.headers.update({"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
    supa.headers.update({"apikey": key, "Authorization": f"Bearer {key}"})
    counts = run_all(gh, supa, base, repo, limit=int(os.environ.get("ARCHIVE_MAX") or 3000), skip_run=os.environ.get("GITHUB_RUN_ID"))
    print("Workflow logs:", counts)
    sys.exit(1 if counts["failed"] else 0)


if __name__ == "__main__":
    main()
