"""scripts/release/publish_cs_bundle.py: dry run writes nothing; publish backs up first, protects the backup, writes version + 1 and verifies; bad bundles are refused."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from scripts.release import publish_cs_bundle as pub  # noqa: E402

GOOD = {"nav": [], "pages": {"Main": {"tpl": "<b>{{x}}</b>", "script": ""}}, "data": "datasets"}
OLD = {"nav": [], "pages": {"Main": {"tpl": "old", "script": ""}}, "data": "datasets"}


class Rest:
    def __init__(self):
        self.ds = {("cs", "_dc"): {"name": "_dc", "version": 7, "payload": OLD}}
        self.kv = {}
        self.calls = []

    def select_all(self, table, columns="*", order="id", params=None, page=1000):
        if table == "dashboard_datasets":
            r = self.ds.get(((params or {}).get("dashboard", "eq.cs").removeprefix("eq."), "_dc"))
            return [dict(r)] if r else []
        return [{"key": k, "value": v} for k, v in self.kv.items() if k == (params or {}).get("key", "").removeprefix("eq.")]

    def upsert(self, table, rows, on_conflict, batch=500):
        self.calls.append(("upsert", table))
        for r in rows:
            if table == "kv_state":
                self.kv[r["key"]] = r["value"]
            else:
                self.ds[(r["dashboard"], r["name"])] = {"name": r["name"], "version": r["version"], "payload": r["payload"]}

    def rpc(self, name, args=None):
        self.calls.append(("rpc", name, args["p_key"]))
        return True


def test_a_dry_run_writes_nothing():
    r = Rest()
    ok, lines = pub.run(r, GOOD, False)
    assert ok and r.calls == [] and r.ds[("cs", "_dc")]["version"] == 7 and any("DRY RUN" in x for x in lines)


def test_publish_backs_up_and_protects_first_then_writes_the_next_version_and_verifies():
    r = Rest()
    ok, lines = pub.run(r, GOOD, True)
    assert ok and r.ds[("cs", "_dc")]["version"] == 8 and r.ds[("cs", "_dc")]["payload"] == GOOD
    key = next(iter(r.kv))
    assert key.startswith("cs_backup_") and key.endswith("_dc") and r.kv[key] == {"version": 7, "payload": OLD}
    assert [c[:2] for c in r.calls] == [("upsert", "kv_state"), ("rpc", "protect_kv"), ("upsert", "dashboard_datasets")]      # the backup is made and protected before the live row is touched
    assert any("matches the committed bundle" in x for x in lines)


def test_bad_bundles_are_refused_before_anything_is_written():
    for bad in ({"pages": {}}, {"pages": {"A": {"tpl": "x"}}, "data": "other"}, {"pages": {"A": {"tpl": "write to a.b@example.com"}}, "data": "datasets"}, ["pages"]):
        r = Rest()
        ok, lines = pub.run(r, bad, True)
        assert not ok and r.calls == [] and "STOPPED" in lines[0]


def test_the_committed_bundle_passes_its_own_checks_and_holds_no_data():
    b = json.loads(pub.BUNDLE.read_text())
    assert pub.check_bundle(b) is None and b["data"] == "datasets"


def test_the_preview_copy_is_published_without_a_backup_and_may_start_empty():
    r = Rest()
    r.ds = {}
    ok, lines = pub.run(r, GOOD, True, dashboard="cs_shadow")
    assert ok and r.ds[("cs_shadow", "_dc")]["version"] == 1 and r.ds[("cs_shadow", "_dc")]["payload"] == GOOD and r.kv == {} and all(c[0] != "rpc" for c in r.calls)
    r = Rest()
    ok, _ = pub.run(r, GOOD, True)
    assert ok and ("cs", "_dc") in r.ds        # the live default still backs up first
