"""The sync line's rules (js/dashboards.js, between the sync-state markers) run in node: failed, overdue (no ok run since the latest scheduled slot plus 2 hours), running, ok."""
import json
import pathlib
import shutil
import subprocess

import pytest

SRC = (pathlib.Path(__file__).resolve().parent.parent / "js" / "dashboards.js").read_text()
BLOCK = SRC[SRC.index("/* sync-state:start"):SRC.index("/* sync-state:end */")]
SC = {"enabled": True, "days": [1, 2, 3, 4, 5], "hours": [8, 13, 17]}


def run(cases):
    js = BLOCK + "\nconst cases = " + json.dumps(cases) + ";\nconsole.log(JSON.stringify(cases.map(c => { const r = syncState(c.run, c.sc, new Date(c.now)); return [r.kind, r.text || null]; })));"
    return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_sync_line_follows_the_schedule_not_a_fixed_number_of_hours():
    ok = lambda started: {"status": "ok", "started_at": started, "finished_at": started}   # noqa: E731
    cases = [
        {"run": ok("2026-12-17T13:02:00Z"), "sc": SC, "now": "2026-12-17T14:30:00Z"},                 # ok after the 13:00 slot
        {"run": ok("2026-12-17T08:05:00Z"), "sc": SC, "now": "2026-12-17T14:59:00Z"},                 # 13:00 slot not yet 2 hours old
        {"run": ok("2026-12-17T08:05:00Z"), "sc": SC, "now": "2026-12-17T15:00:00Z"},                 # slot plus 2 hours, no ok run since: overdue
        {"run": ok("2026-12-11T17:05:00Z"), "sc": SC, "now": "2026-12-12T12:00:00Z"},                 # Saturday: the Friday run was ok, nothing turns amber
        {"run": ok("2026-12-11T17:05:00Z"), "sc": SC, "now": "2026-12-14T09:55:00Z"},                 # Monday before 10:00
        {"run": ok("2026-12-11T17:05:00Z"), "sc": SC, "now": "2026-12-14T10:00:00Z"},                 # a missed Monday 08:00 run is amber by 10:00
        {"run": ok("2026-12-11T17:05:00Z"), "sc": dict(SC, enabled=False), "now": "2026-12-14T12:00:00Z"},   # paused on purpose: neutral
        {"run": {"status": "failed", "started_at": "2026-12-17T13:00:00Z", "finished_at": "2026-12-17T13:02:00Z", "error": "boom"}, "sc": SC, "now": "2026-12-17T14:00:00Z"},
        {"run": {"status": "checks_failed", "started_at": "2026-12-17T08:00:00Z", "finished_at": "2026-12-17T08:09:00Z", "checks_agree": 19, "checks_total": 20, "report": "x"}, "sc": SC, "now": "2026-12-17T09:00:00Z"},
        {"run": {"status": "running", "started_at": "2026-12-17T08:00:00Z"}, "sc": SC, "now": "2026-12-17T20:00:00Z"},   # in progress stays neutral
        {"run": None, "sc": SC, "now": "2026-12-17T20:00:00Z"},
    ]
    assert run(cases) == [["ok", None], ["ok", None], ["overdue", "Sync overdue"], ["ok", None], ["ok", None], ["overdue", "Sync overdue"], ["ok", None],
                          ["failed", "Last sync failed 17 Dec, 13:02"], ["failed", "Last sync failed 17 Dec, 08:09"], ["running", None], ["none", None]]
