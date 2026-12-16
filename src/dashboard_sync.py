"""Automatic Sales dashboard sync: the run around the pull and the build.

A run is: choose the mode (daily 'changes' or a 'full' rebuild, decided by the database function dashboard_sync_mode), record a run row, pull from HubSpot
into the snapshot, build every dataset and the 93 reconciliation checks, and publish ONLY when every check agrees. Anything else keeps the previous
datasets: status 'checks_failed' (the differences are posted) or 'failed' (an error: nothing published, Slack alert).
The pull and the build are passed in, so this part is tested without HubSpot; they live in tools/dashboard_sync (the chat toolkit) and
src/dashboard_pull.py. Shadow mode: datasets go to dashboard 'sales_shadow' until DASHBOARD_SYNC_PUBLISH=1.
Logs carry counts only, never names or email addresses (datasets may hold contact names; nothing personal goes to a log or to Slack)."""
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

from . import slack
from .common import Rest, need_env

LIVE, SHADOW = "sales", "sales_shadow"
MODES = ("changes", "full")


def target_dashboard(publish_enabled):
    """Where the datasets are written: the live dashboard only when publishing is switched on, otherwise the shadow copy."""
    return LIVE if publish_enabled else SHADOW


def publish_enabled(env=None):
    return str((env if env is not None else os.environ).get("DASHBOARD_SYNC_PUBLISH") or "0").strip() == "1"


SETTLE_RETRIES = 2


def _add_counts(a, b):
    """Record counts of two reads added together (api_calls included)."""
    out = dict(a or {})
    for k, v in (b or {}).items():
        out[k] = out.get(k, 0) + v if isinstance(v, int) and isinstance(out.get(k, 0), int) else v
    return out


def choose_mode(rest, dashboard, override=None):
    """The mode override (tests, a forced full run) or the database's own decision (Monday UK, overdue, or no snapshot yet = full)."""
    if override:
        if override not in MODES:
            raise ValueError(f"unknown mode {override!r}")
        return override
    mode = rest.rpc("dashboard_sync_mode", {"p_dashboard": dashboard})
    if mode not in MODES:
        raise RuntimeError(f"dashboard_sync_mode returned {mode!r}")
    return mode


# Checks with no independent HubSpot figure to compare against: they are listed in every report as not verified and do not block a publish. None now: every check has a HubSpot count and must agree.
# (The two event checks used to be here, compared with a typed-in number; they now read HubSpot every run.) Matched on the check's label.
UNVERIFIED = ()


def is_unverified(check):
    return any(str(check.get("name") or "").startswith(p) for p in UNVERIFIED)


def gate(checks):
    """(ok, total, agree). Every check must agree except the named unverified ones (they may differ, and are reported); a run with no checks never publishes."""
    total = len(checks)
    agree = sum(1 for c in checks if c.get("agree"))
    blocking = [c for c in checks if not c.get("agree") and not is_unverified(c)]
    return total > 0 and not blocking, total, agree


def disagreements(checks, limit=25, tag=False):
    """The differing checks as short lines: name, HubSpot value, dashboard value (numbers only). tag=True marks them as the unverified ones that did not block the publish."""
    pre = "Not verified (no independent HubSpot figure), did not block: " if tag else ""
    return [f"{pre}{c.get('name')}: HubSpot {c.get('hubspot')} vs dashboard {c.get('dashboard')}" for c in checks if not c.get("agree")][:limit]


def start_run(rest, dashboard, mode, cut_from=None):
    row = {"dashboard": dashboard, "mode": mode, "status": "running", "cut_from": cut_from}
    return rest.insert("dashboard_sync_runs", [row], returning=True)[0]["id"]


def finish_run(rest, run_id, status, now, **fields):
    rest.patch("dashboard_sync_runs", {"id": f"eq.{run_id}"}, {"status": status, "finished_at": now.isoformat(), **fields})


def duration(sec):
    return "%dm %02ds" % divmod(int(sec), 60)


def report_text(dashboard, mode, status, total, agree, changed, written, open_items, run_id, timings=None, unverified=0):
    """The run report (also stored in dashboard_sync_runs.report and posted to Slack): checks, what changed, what is open."""
    lines = [f"Dashboard sync ({dashboard}, {mode} run #{run_id}): {status.replace('_', ' ')}", f"Checks: {agree} of {total} agree" + (f" ({unverified} event checks are not verified and cannot block: see Open)" if unverified else "")]
    if changed is not None:
        lines.append("Changed: " + (", ".join(f"{k} {v}" for k, v in sorted(changed.items()) if k != "api_calls") or "nothing"))
    lines.append(f"Datasets written: {written}")
    if timings:
        lines.append("Time: " + ", ".join(f"{k} {duration(v)}" for k, v in timings.items()) + f", total {duration(sum(timings.values()))}")
    if open_items:
        lines.append("Open:")
        lines += [f"- {x}" for x in open_items]
    return "\n".join(lines)


def run(rest, pull, build, publish, *, dashboard=None, mode_override=None, env=None, now=None, post=None, add_run=None):
    """One sync run. pull(rest, mode, state) -> {'records': {...counts...}, 'cut': iso} (fills the snapshot); build(rest, mode) -> {'datasets': {name: payload}, 'checks': [...], 'open': [...]};
    publish(dataset_name_to_payload, target_dashboard) writes them. add_run(datasets, run) (optional) adds this run's own row to the Latest syncs dataset: it is called after the gate passes and before
    publishing, with the run as it will be recorded (start time, mode, what was pulled, checks, report). Returns the finished run's summary."""
    env = env if env is not None else os.environ
    now = now or datetime.now(timezone.utc)
    began = time.monotonic()
    ended = lambda: now + timedelta(seconds=time.monotonic() - began)   # the finish time is the clock when the run ends, never the time it started (the log showed every run as taking 0)
    # The full report goes to Slack and to dashboard_sync_runs (read in Atlas, behind sign-in). The repository is public, so its Actions log gets the title and the check count only.
    post = post or (lambda text: slack.post(text) if slack.configured() else print("\n".join(text.splitlines()[:2])))
    on = publish_enabled(env)
    target = dashboard or target_dashboard(on)
    state = (rest.select_all("dashboard_sync_state", "*", order="dashboard", params={"dashboard": f"eq.{target}"}) or [{}])[0]
    mode = choose_mode(rest, target, mode_override or env.get("DASHBOARD_SYNC_MODE") or None)
    run_id = start_run(rest, target, mode, state.get("last_cut"))
    try:
        t0 = time.monotonic()
        pulled = pull(rest, mode, state, run_id)
        t1 = time.monotonic()
        built = build(rest, mode)
        t2 = time.monotonic()
        timings = {"pull": t1 - t0, "build and gate": t2 - t1}
        ok, total, agree = gate(built["checks"])
        nu = sum(1 for c in built["checks"] if not c.get("agree") and is_unverified(c))
        # HubSpot keeps changing while a long pull and build run, so two independent counts taken minutes apart can differ by a record or two. A failed gate is therefore settled: read what changed since
        # the pull began (a small, quick read), build and check again, up to SETTLE_RETRIES times. A real error does not go away and still fails; a timing difference converges to an exact match.
        settled = 0
        while not ok and settled < SETTLE_RETRIES:
            settled += 1
            t3 = time.monotonic()
            again = pull(rest, "changes", dict(state, last_cut=pulled["cut"]), run_id)
            pulled = {"records": _add_counts(pulled.get("records"), again.get("records")), "cut": again["cut"], "notes": (pulled.get("notes") or []) + (again.get("notes") or [])}
            built = build(rest, "changes")
            timings["settling"] = timings.get("settling", 0) + time.monotonic() - t3
            ok, total, agree = gate(built["checks"])
            nu = sum(1 for c in built["checks"] if not c.get("agree") and is_unverified(c))
        if settled:
            pulled["notes"] = (pulled.get("notes") or []) + [f"The checks were settled with {settled} more read{'' if settled == 1 else 's'} of what changed in HubSpot while the run was working" + (" and then agreed" if ok else " and still did not agree")]
        written = 0
        status = "ok" if ok else "checks_failed"
        if ok and add_run:
            datasets = built["datasets"]
            planned = len(datasets) + (0 if "sync_runs" in datasets else 1)
            add_run(datasets, {"started_at": now.isoformat(), "mode": mode, "status": "ok", "records": pulled.get("records"), "checks_agree": agree, "checks_total": total,
                               "report": report_text(target, mode, "ok", total, agree, pulled.get("records"), planned, (pulled.get("notes") or []) + (built.get("open") or []), run_id, timings, nu)})
        keep = (not ok) and (not on) and env.get("DASHBOARD_SYNC_KEEP_FAILED") == "1" and target != "sales"   # investigation only: a failed build is still written to the SHADOW dashboard so it can be inspected
        if ok or keep:
            t3 = time.monotonic()
            n_written = publish(built["datasets"], target)
            timings["publish"] = time.monotonic() - t3
            written = n_written if isinstance(n_written, int) else len(built["datasets"])   # the datasets that changed and were written, not every dataset built
            if ok and mode == "full":
                rest.rpc("dashboard_sync_prune", {"p_dashboard": target, "p_run": run_id})
            if ok:   # a failed build kept for inspection never moves the cut
                rest.patch("dashboard_sync_state", {"dashboard": f"eq.{target}"}, {"last_cut": pulled.get("cut") or now.isoformat(), "updated_at": now.isoformat()})
        text = report_text(target, mode, status, total, agree, pulled.get("records"), written, (pulled.get("notes") or []) + (built.get("open") or []) + disagreements(built["checks"], tag=ok), run_id, timings, nu)
        finish_run(rest, run_id, status, ended(), records=pulled.get("records"), checks_total=total, checks_agree=agree, checks=built["checks"],
                   datasets=sorted(built["datasets"]) if ok else None, report=text)
        try:
            post(text)
        except Exception as e:  # noqa: BLE001  a Slack problem must never change what the run did or how it is recorded
            print("The report was not posted to Slack:", type(e).__name__)
        return {"run": run_id, "status": status, "mode": mode, "checks": [agree, total], "written": written, "dashboard": target}
    except (Exception, SystemExit) as e:  # noqa: BLE001  nothing is published on any error; the toolkit stops with SystemExit, which must still close the run (it was left 'running')
        import traceback
        fr = traceback.extract_tb(e.__traceback__)[-1] if e.__traceback__ else None
        msg = (f"{type(e).__name__}: {e}" + (f" (at {os.path.basename(fr.filename)}:{fr.lineno} in {fr.name})" if fr else ""))[:300]   # where it stopped: file, line, function; no data
        try:
            finish_run(rest, run_id, "failed", ended(), error=msg)
        finally:
            try:
                slack.alert(f"Dashboard sync failed ({target}, run #{run_id})", msg)
            except Exception as e2:  # noqa: BLE001
                print("The failure was not posted to Slack:", type(e2).__name__)
        return {"run": run_id, "status": "failed", "mode": mode, "error": msg, "dashboard": target}


def main():
    need_env("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "HUBSPOT_TOKEN")
    from .dashboard_build import build_datasets, publish_datasets
    from .dashboard_pull import pull_snapshot
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "dashboard_sync"))
    from snapshot_builders import add_current_run
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    out = run(rest, pull_snapshot, build_datasets, publish_datasets, add_run=add_current_run)
    print(json.dumps({k: v for k, v in out.items() if k != "error"}), "error" in out and "(see Slack)" or "")
    sys.exit(0 if out["status"] in ("ok", "checks_failed") else 1)


if __name__ == "__main__":
    main()
