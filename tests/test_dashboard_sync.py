"""T1 (offline): the dashboard sync's run logic with a fake Supabase and fake pull/build. No HubSpot, no network."""
from datetime import datetime, timezone

import pytest

from src import dashboard_sync as ds


class FakeRest:
    def __init__(self, mode="changes", state=None):
        self.mode, self.state = mode, state or {"dashboard": "sales_shadow", "last_cut": "2026-11-27T06:00:00+00:00"}
        self.runs, self.patches, self.rpcs, self.states = {}, [], [], []

    def rpc(self, name, args=None):
        self.rpcs.append((name, args))
        return self.mode if name == "dashboard_sync_mode" else 0

    def select_all(self, table, columns="*", order="id", params=None, page=1000):
        return [self.state] if table == "dashboard_sync_state" else []

    def insert(self, table, rows, batch=500, returning=False):
        assert table == "dashboard_sync_runs"
        rid = len(self.runs) + 1
        self.runs[rid] = {"id": rid, **rows[0]}
        return [self.runs[rid]]

    def patch(self, table, filters, values):
        if table == "dashboard_sync_runs":
            self.runs[int(filters["id"].split(".")[1])].update(values)
        else:
            self.states.append(values)
        self.patches.append((table, values))


NOW = datetime(2026, 12, 1, 6, 15, tzinfo=timezone.utc)
OK = [{"name": f"c{i}", "hubspot": i, "dashboard": i, "agree": True} for i in range(93)]


def go(rest, checks, **kw):
    posted, written = [], []
    out = ds.run(rest, lambda r, m, s, i: {"records": {"contacts": 12}, "cut": "2026-12-01T06:15:00+00:00"},
                 lambda r, m: {"datasets": {"deals_won": [1], "leads": [2]}, "checks": checks, "open": []},
                 lambda d, t: written.append((sorted(d), t)), env=kw.pop("env", {}), now=NOW, post=posted.append, **kw)
    return out, posted, written


def test_shadow_by_default_and_live_only_when_switched_on():
    assert ds.target_dashboard(False) == "sales_shadow" and ds.target_dashboard(True) == "sales"
    assert not ds.publish_enabled({}) and not ds.publish_enabled({"DASHBOARD_SYNC_PUBLISH": "0"}) and ds.publish_enabled({"DASHBOARD_SYNC_PUBLISH": "1"})
    rest = FakeRest()
    out, _, written = go(rest, OK)
    assert out["dashboard"] == "sales_shadow" and written[0][1] == "sales_shadow"
    rest = FakeRest(state={"dashboard": "sales", "last_cut": None})
    out, _, written = go(rest, OK, env={"DASHBOARD_SYNC_PUBLISH": "1"})
    assert out["dashboard"] == "sales" and written[0][1] == "sales"


def test_mode_comes_from_the_database_and_can_be_forced():
    assert ds.choose_mode(FakeRest("full"), "sales_shadow") == "full"
    assert ds.choose_mode(FakeRest("full"), "sales_shadow", "changes") == "changes"
    with pytest.raises(ValueError):
        ds.choose_mode(FakeRest(), "sales_shadow", "weekly")
    with pytest.raises(RuntimeError):
        ds.choose_mode(FakeRest("sometimes"), "sales_shadow")
    assert go(FakeRest("changes"), OK, env={"DASHBOARD_SYNC_MODE": "full"})[0]["mode"] == "full"


def test_gate_needs_every_check_and_at_least_one():
    assert ds.gate(OK) == (True, 93, 93)
    bad = OK[:-1] + [{"name": "x", "hubspot": 5, "dashboard": 6, "agree": False}]
    assert ds.gate(bad) == (False, 93, 92)
    assert ds.gate([]) == (False, 0, 0)
    assert ds.disagreements(bad) == ["x: HubSpot 5 vs dashboard 6"]


def test_92_of_93_publishes_nothing_and_keeps_the_previous_datasets():
    rest = FakeRest()
    bad = OK[:-1] + [{"name": "x", "hubspot": 5, "dashboard": 6, "agree": False}]
    out, posted, written = go(rest, bad)
    assert out["status"] == "checks_failed" and out["checks"] == [92, 93] and out["written"] == 0 and written == []
    assert rest.states == [] and "x: HubSpot 5 vs dashboard 6" in posted[0] and "92 of 93" in posted[0]
    assert rest.runs[1]["status"] == "checks_failed" and rest.runs[1]["datasets"] is None and rest.runs[1]["checks_agree"] == 92


def test_a_good_run_publishes_moves_the_cut_and_records_the_report():
    rest = FakeRest("changes")
    out, posted, written = go(rest, OK)
    assert out["status"] == "ok" and out["written"] == 2 and written == [(["deals_won", "leads"], "sales_shadow")]
    assert rest.states[0]["last_cut"] == "2026-12-01T06:15:00+00:00"
    run = rest.runs[1]
    assert run["status"] == "ok" and run["checks_total"] == 93 and run["report"] == posted[0] and datetime.fromisoformat(run["finished_at"]) >= NOW and run["records"] == {"contacts": 12}   # finished at or after the start
    assert ("dashboard_sync_prune", {"p_dashboard": "sales_shadow", "p_run": 1}) not in rest.rpcs   # only a full run prunes


def test_a_full_run_prunes_records_hubspot_no_longer_has():
    rest = FakeRest("full")
    go(rest, OK)
    assert ("dashboard_sync_prune", {"p_dashboard": "sales_shadow", "p_run": 1}) in rest.rpcs


def test_an_error_publishes_nothing_alerts_and_marks_the_run_failed(monkeypatch):
    alerts = []
    monkeypatch.setattr(ds.slack, "alert", lambda t, b: alerts.append((t, b)))
    rest = FakeRest()
    written = []

    def boom(r, m, s, i):
        raise RuntimeError("HubSpot 401: bad token")
    out = ds.run(rest, boom, lambda r, m: {}, lambda d, t: written.append(d), env={}, now=NOW, post=lambda t: None)
    assert out["status"] == "failed" and written == [] and rest.states == []
    assert rest.runs[1]["status"] == "failed" and "401" in rest.runs[1]["error"] and alerts and "run #1" in alerts[0][0]


def test_the_report_has_checks_changes_and_open_items():
    t = ds.report_text("sales_shadow", "changes", "ok", 93, 93, {"deals": 4, "contacts": 120}, 12, ["2 leads have no contact"], 7)
    assert "run #7" in t and "Checks: 93 of 93 agree" in t and "contacts 120, deals 4" in t and "Datasets written: 12" in t and "- 2 leads have no contact" in t


def test_the_current_run_is_added_before_publishing_and_only_when_the_gate_passes():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
    import snapshot_builders as SB

    def build(rest, mode, ok=True):
        return {"datasets": {"deals_won": {"x": 1}, "sync_runs": [{"id": "2026-11-18-build", "at": "2026-11-18 10:38"}]}, "checks": [{"agree": ok}] * 2, "open": []}
    seen = {}
    rest = FakeRest()
    out = ds.run(rest, lambda r, m, s, i: {"records": {"contact": 5, "api_calls": 9}, "cut": "c"}, build, lambda d, t: seen.update(d=d), env={"DASHBOARD_SYNC_PUBLISH": "0"}, now=datetime(2026, 12, 1, 6, 15, tzinfo=timezone.utc), add_run=SB.add_current_run)
    rows = seen["d"]["sync_runs"]
    assert out["status"] == "ok" and [r["id"] for r in rows] == ["2026-11-18-build", "2026-12-01"]
    assert rows[-1]["at"] == "2026-12-01 06:15" and rows[-1]["pass"] == 2 and rows[-1]["total"] == 2 and rows[-1]["calls"] == 9 and "Checks: 2 of 2 agree" in rows[-1]["note"]
    # a failing gate publishes nothing and adds nothing
    seen.clear()
    out = ds.run(FakeRest(), lambda r, m, s, i: {"records": {}, "cut": "c"}, lambda r, m: build(r, m, False), lambda d, t: seen.update(d=d), env={}, now=datetime(2026, 12, 1, 6, 15, tzinfo=timezone.utc), add_run=SB.add_current_run)
    assert out["status"] == "checks_failed" and not seen


def test_a_failed_build_is_kept_in_the_shadow_for_inspection_only_when_asked():
    def build(rest, mode):
        return {"datasets": {"a": 1}, "checks": [{"agree": True}, {"agree": False, "name": "x", "hubspot": 1, "dashboard": 2}], "open": []}
    seen = {}
    pull = lambda r, m, s, i: {"records": {}, "cut": "c"}  # noqa: E731
    rest = FakeRest()
    out = ds.run(rest, pull, build, lambda d, t: seen.update(d=d), env={"DASHBOARD_SYNC_KEEP_FAILED": "1"})
    assert out["status"] == "checks_failed" and seen["d"] == {"a": 1} and not rest.states   # written to the shadow, the cut did not move
    seen.clear()
    ds.run(FakeRest(), pull, build, lambda d, t: seen.update(d=d), env={})
    assert not seen
    ds.run(FakeRest(), pull, build, lambda d, t: seen.update(d=d), env={"DASHBOARD_SYNC_KEEP_FAILED": "1", "DASHBOARD_SYNC_PUBLISH": "1"})
    assert not seen   # never for the live dashboard


def test_the_named_unverified_event_checks_do_not_block_but_everything_else_does():
    ev = [{"name": "Contacts whose first or latest touch was an Event (by category or form wording), all events", "agree": False}, {"name": "Deals linked to an event (touch on the deal)", "agree": False}]
    ok_checks = [{"name": "a", "agree": True}] * 91 + ev
    assert ds.gate(ok_checks) == (True, 93, 91)
    assert ds.gate(ok_checks[:-3] + [{"name": "Closed-won deals", "agree": False}] + ev)[0] is False
    assert ds.gate([])[0] is False
    assert ds.disagreements(ev, tag=True)[0].startswith("Not verified (no independent HubSpot figure), did not block: Contacts whose")


def test_a_slack_failure_never_changes_how_the_run_is_recorded():
    def build(rest, mode):
        return {"datasets": {"a": 1}, "checks": [{"agree": True}], "open": []}

    def bad_post(text):
        raise RuntimeError("Slack rejected the message: invalid_auth")
    seen = {}
    rest = FakeRest()
    out = ds.run(rest, lambda r, m, s, i: {"records": {}, "cut": "c"}, build, lambda d, t: seen.update(d=d), env={"DASHBOARD_SYNC_PUBLISH": "0"}, post=bad_post)
    assert out["status"] == "ok" and seen["d"] == {"a": 1} and rest.runs[1]["status"] == "ok"


def test_months_and_the_financial_year_follow_the_date():
    import sys
    from datetime import date
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
    import pipeline as PL
    import sync as SY
    assert PL.relabel("Contacts that entered New in Nov 2026 so far", "coh_new_nov", date(2026, 12, 1)) == "Contacts that entered New in Dec 2026 so far"
    assert PL.relabel("…of the Oct cohort, reached MQL", "coh_mql_oct", date(2026, 12, 1)) == "…of the Nov cohort, reached MQL"
    assert PL.relabel("Sep 2026 cohort, MQL linked to a Sales deal", "coh_opp_sep", date(2027, 1, 15)) == "Nov 2026 cohort, MQL linked to a Sales deal"
    assert PL.relabel("MQL pipeline leads created in Nov 2026", "leads_new_m", date(2027, 1, 3)) == "MQL pipeline leads created in Jan 2027"
    assert PL.relabel("Closed-won deals (from 1 Jan 2025)", "deals_won", date(2026, 12, 1)) == "Closed-won deals (from 1 Jan 2025)"   # a fixed definition is left alone
    assert SY.last_fy(date(2026, 12, 1)) == {"fy_from": "2025-10-01", "fy_to": "2026-10-01"}
    assert SY.last_fy(date(2026, 9, 30)) == {"fy_from": "2024-10-01", "fy_to": "2025-10-01"}
    assert SY.last_fy(date(2027, 10, 1)) == {"fy_from": "2026-10-01", "fy_to": "2027-10-01"}


def test_a_new_month_gets_its_rows_before_anything_has_happened_in_it(tmp_path):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
    import sync as SY
    assert SY.months_between("2026-10", "2027-01") == ["2026-10", "2026-11", "2026-12", "2027-01"]
    for n in ("dc_linked", "dc_won", "dc_lost", "dc_dq"):
        (tmp_path / (n + ".tsv")).write_text("Create Date [createdate]\t(Count) Contacts [count]\n2026-11-01\t3\n")
    base = {"deal_cohort": {"months": [["2026-09", 1, 1, 1, 1], ["2026-10", 2, 2, 2, 2], ["2026-11", 9, 9, 9, 9]]}}
    out = SY.build_deal_cohort(base, {"_dir": str(tmp_path), "month_from": "2026-10-01", "today": "2026-12-01"})["deal_cohort"]
    assert [r[0] for r in out["months"]] == ["2026-09", "2026-10", "2026-11", "2026-12"]
    assert out["months"][0] == ["2026-09", 1, 1, 1, 1] and out["months"][1] == ["2026-10", 0, 0, 0, 0] and out["months"][2] == ["2026-11", 3, 3, 3, 3] and out["months"][3] == ["2026-12", 0, 0, 0, 0]


def test_a_deal_deleted_in_hubspot_drops_out_of_its_shard_and_a_new_one_goes_on_the_end():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
    import sync as SY
    stored = {"a": [{"id": "1"}, {"id": "2"}], "b": [{"id": "3"}], "e": [{"id": "4"}]}
    new = {"1": {"id": "1", "v": 1}, "3": {"id": "3", "v": 3}, "4": {"id": "4", "v": 4}, "9": {"id": "9", "v": 9}}   # 2 was deleted, 9 is new
    out = SY.keep_in_shards(stored, new)
    assert [r["id"] for r in out["a"]] == ["1"] and [r["id"] for r in out["b"]] == ["3"] and [r["id"] for r in out["e"]] == ["4", "9"]


def test_a_failed_run_records_where_it_stopped_without_any_data():
    def build(rest, mode):
        raise KeyError("123")
    rest = FakeRest()
    out = ds.run(rest, lambda r, m, s, i: {"records": {}, "cut": "c"}, build, lambda d, t: None, env={"DASHBOARD_SYNC_PUBLISH": "0"}, post=lambda t: None)
    assert out["status"] == "failed" and out["error"].startswith("KeyError: '123' (at test_dashboard_sync.py:")


def test_a_failed_gate_is_settled_by_reading_what_changed_and_building_again():
    calls = {"pull": [], "build": 0}

    def pull(rest, mode, state, run_id):
        calls["pull"].append((mode, state.get("last_cut")))
        return {"records": {"contact": 5, "api_calls": 3}, "cut": "cut%d" % len(calls["pull"])}

    def build(rest, mode):
        calls["build"] += 1
        return {"datasets": {"a": 1}, "checks": [{"agree": calls["build"] >= 2, "name": "Deliverable contacts"}], "open": []}
    seen = {}
    out = ds.run(FakeRest(), pull, build, lambda d, t: seen.update(d=d), env={"DASHBOARD_SYNC_PUBLISH": "0"}, post=lambda t: None)
    assert out["status"] == "ok" and seen["d"] == {"a": 1}
    assert len(calls["pull"]) == 2 and calls["pull"][1] == ("changes", "cut1")   # the second read is a changes read that starts from the first pull's cut
    # a check that never agrees is retried twice and then still blocks the publish
    calls2 = {"build": 0}

    def build_bad(rest, mode):
        calls2["build"] += 1
        return {"datasets": {"a": 1}, "checks": [{"agree": False, "name": "Closed-won deals"}], "open": []}
    rest = FakeRest()
    seen.clear()
    out = ds.run(rest, lambda r, m, s, i: {"records": {}, "cut": "c"}, build_bad, lambda d, t: seen.update(d=d), env={"DASHBOARD_SYNC_PUBLISH": "0"}, post=lambda t: None)
    assert out["status"] == "checks_failed" and calls2["build"] == 3 and not seen and "still did not agree" in rest.runs[1]["report"]


def test_a_run_records_how_long_it_took(monkeypatch):
    import src.dashboard_sync as m
    clock = {"t": 1000.0}
    monkeypatch.setattr(m.time, "monotonic", lambda: clock["t"])

    def pull(rest, mode, state, run_id):
        clock["t"] += 240          # the pull took four minutes
        return {"records": {}, "cut": "c"}

    def build(rest, mode):
        clock["t"] += 80
        return {"datasets": {"a": 1}, "checks": [{"agree": True}], "open": []}
    rest = FakeRest()
    start = datetime(2026, 12, 1, 6, 15, tzinfo=timezone.utc)
    ds.run(rest, pull, build, lambda d, t: None, env={"DASHBOARD_SYNC_PUBLISH": "0"}, now=start, post=lambda t: None)
    r = rest.runs[1]
    assert (datetime.fromisoformat(r["finished_at"]) - start).total_seconds() == 320


def test_report_says_when_event_checks_are_not_verified():
    from src import dashboard_sync as ds
    t = ds.report_text("sales", "changes", "ok", 93, 91, {"contact": 1}, 5, [], 9, None, 2)
    assert "Checks: 91 of 93 agree (2 event checks are not verified and cannot block: see Open)" in t
    assert "not verified" not in ds.report_text("sales", "changes", "ok", 93, 93, {"contact": 1}, 5, [], 9)
