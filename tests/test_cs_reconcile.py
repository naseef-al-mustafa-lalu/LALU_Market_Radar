"""Reconciling the stored report deals with HubSpot by creation month: made-up deals, a fake HubSpot and a fake snapshot store (no data, no network)."""
from datetime import datetime, timezone

from src.cs import pull as PL

START = datetime(2025, 1, 1, tzinfo=timezone.utc)
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
P = {"deal": {"pipeline": "pipeline", "create_date": "createdate", "modified": "hs_lastmodifieddate"}}
DEAL_PROPS = ["pipeline", "createdate"]


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def ms(y, m, d, h=12):
    return int(datetime(y, m, d, h, tzinfo=timezone.utc).timestamp() * 1000)


class FakeHub:
    """Deals live in self.deals {id: (pipeline, created ms)}; counts what is asked."""

    def __init__(self, deals):
        self.deals, self.calls, self.kinds, self.lag_at = dict(deals), 0, {"count": 0, "list": 0, "batch": 0}, None

    def _match(self, flt):
        out = dict(self.deals)
        for f in flt:
            n, op = f["propertyName"], f["operator"]
            if n == "pipeline":
                out = {i: v for i, v in out.items() if v[0] == f["value"]}
            elif n == "createdate":
                x = int(f["value"])
                out = {i: v for i, v in out.items() if (v[1] >= x if op == "GTE" else v[1] < x)}
        return out

    def call(self, method, path, **kw):
        self.calls += 1
        body = kw.get("json") or {}
        if path.endswith("/deals/search"):
            hit = sorted(self._match(body["filterGroups"][0]["filters"]).items(), key=lambda kv: kv[1][1])
            if body.get("limit") == 1 and body.get("properties") == ["hs_object_id"]:
                self.kinds["count"] += 1
                lag = 0
                if self.lag_at is not None:   # search lag: any count whose creation range contains this moment is one ahead of the truth until time passes
                    cr = [(f["operator"], int(f["value"])) for f in body["filterGroups"][0]["filters"] if f["propertyName"] == "createdate"]
                    lag = int(all((x <= self.lag_at) if op == "GTE" else (self.lag_at < x) for op, x in cr))
                return {"total": len(hit) + lag, "results": []}
            self.kinds["list"] += 1
            after = int(body.get("after") or 0)
            page = hit[after:after + 100]
            nxt = {"paging": {"next": {"after": str(after + 100)}}} if after + 100 < len(hit) else {}
            return {"total": len(hit), "results": [{"id": i, "properties": {"pipeline": v[0], "createdate": iso(v[1])}} for i, v in page], **nxt}
        if path.endswith("/deals/batch/read"):
            self.kinds["batch"] += 1
            return {"results": [{"id": x["id"], "properties": {"pipeline": self.deals[x["id"]][0], "createdate": iso(self.deals[x["id"]][1])}} for x in body["inputs"]]}
        if "associations" in path:
            return {"results": []}
        raise AssertionError(path)


class FakeRest:
    def __init__(self, stored):
        self.rows = {i: {"id": i, "props": {"pipeline": v[0], "createdate": iso(v[1])}} for i, v in stored.items()}
        self.deleted = []

    def select_all(self, table, cols, order="id", params=None, page=1000):
        return list(self.rows.values())

    def upsert(self, table, rows, on_conflict, batch=500):
        for r in rows:
            self.rows[r["id"]] = {"id": r["id"], "props": r["props"]}

    def delete_in(self, table, column, values, chunk=200, extra=None):
        for v in values:
            self.rows.pop(str(v), None)
            self.deleted.append(str(v))


def world(n_per_month=150, months=((2026, 10), (2026, 11)), pid="P1"):
    deals, k = {}, 0
    for y, m in months:
        for d in range(n_per_month):
            k += 1
            deals[str(k)] = (pid, ms(y, m, 1 + d % 27, d % 24))
    return deals


def run(hub_deals, stored, budget=400, waits=None):
    hub, rest = FakeHub(hub_deals), FakeRest(stored)
    copy = PL.StoredCopy({i: v[1] for i, v in stored.items() if v[0] == "P1"}.items())
    end_ms = PL._ms(NOW) + 60000
    res = PL.reconcile_pipeline(rest, PL.Budget(hub, budget), "cs_shadow", P, "P1", copy, START, end_ms, DEAL_PROPS, 7, NOW, [], sleep=lambda s: (waits.append(s) if waits is not None else None))
    return hub, rest, res


def test_a_deleted_deal_rereads_only_its_own_month():
    deals = world()
    gone = "10"
    hub_deals = {i: v for i, v in deals.items() if i != gone}
    hub, rest, res = run(hub_deals, deals)
    assert res["removed"] == 1 and res["added"] == 0 and gone in rest.deleted and res["months"] == ["2026-10"] and res["final"] == (len(hub_deals), len(hub_deals))
    assert hub.kinds["batch"] == 0 and hub.calls < 50, hub.calls   # nothing fetched in full; a few dozen light calls, not the whole pipeline


def test_a_deal_the_copy_lacks_is_added_with_its_details():
    deals = world()
    stored = {i: v for i, v in deals.items() if i != "20"}
    hub, rest, res = run(deals, stored)
    assert res["added"] == 1 and "20" in rest.rows and hub.kinds["batch"] == 1 and res["final"][0] == res["final"][1]


def test_a_deal_moved_to_another_pipeline_leaves_the_stale_copy_removed():
    deals = world()
    hub_deals = {**deals, "30": ("P2", deals["30"][1])}   # HubSpot has it in another pipeline; the stored copy still says P1
    hub, rest, res = run(hub_deals, deals)
    assert res["removed"] == 1 and "30" in rest.deleted


def test_a_big_month_is_split_by_count_not_read_whole():
    deals = world(n_per_month=1500, months=((2026, 11),))
    hub_deals = {i: v for i, v in deals.items() if i != "700"}
    hub, rest, res = run(hub_deals, deals)
    assert res["removed"] == 1 and res["final"][0] == res["final"][1]
    assert hub.kinds["list"] < 15 and hub.calls < 60, (hub.kinds, hub.calls)   # a full re-read of 1,500 deals alone is 15 list calls plus detail reads


def test_the_budget_stops_reconciling_quietly():
    deals = world(n_per_month=1500, months=((2026, 10), (2026, 11)))
    hub_deals = {i: v for i, v in deals.items() if i not in ("5", "2000")}
    hub, rest, res = run(hub_deals, deals, budget=30)
    assert res["stopped"] is True and hub.calls <= 30


def lagging(deals):
    hub = FakeHub(deals)
    hub.lag_at = ms(2026, 11, 5)
    return hub


def settle(hub, waits):
    def sleep(s):
        waits.append(s)
        hub.lag_at = None   # time passes: HubSpot's counts catch up
    return sleep


def test_when_nothing_explains_a_difference_it_waits_once_and_recounts_and_never_loops():
    deals = world()
    hub, rest, waits = lagging(deals), FakeRest(deals), []
    copy = PL.StoredCopy({i: v[1] for i, v in deals.items()}.items())
    res = PL.reconcile_pipeline(rest, PL.Budget(hub, 400), "cs_shadow", P, "P1", copy, START, PL._ms(NOW) + 60000, DEAL_PROPS, 7, NOW, [], sleep=settle(hub, waits))
    assert waits == [PL.LAG_WAIT] and res["waited"] and res["added"] == res["removed"] == 0 and res["final"][0] == res["final"][1]


def test_the_wait_happens_once_per_run_across_pipelines():
    deals = world()
    waited, slept = [], []
    out = []
    for _ in range(2):
        hub = lagging(deals)
        copy = PL.StoredCopy({i: v[1] for i, v in deals.items()}.items())
        out.append(PL.reconcile_pipeline(FakeRest(deals), PL.Budget(hub, 400), "cs_shadow", P, "P1", copy, START, PL._ms(NOW) + 60000, DEAL_PROPS, 7, NOW, waited, sleep=settle(hub, slept)))
    assert len(waited) == 1 and slept == [PL.LAG_WAIT] and out[0]["waited"] and not out[1]["waited"] and out[1]["final"][0] != out[1]["final"][1]   # the second one stays honest: it still differs


def test_month_edges_cover_the_window_to_the_minute_after_now():
    edges = PL.month_edges(START, PL._ms(NOW) + 60000)
    assert edges[0][0] == PL._ms(START) and edges[-1][1] == PL._ms(NOW) + 60000 and len(edges) == 24
    assert all(a[1] == b[0] for a, b in zip(edges, edges[1:]))   # no gap, no overlap


def test_merged_away_ids_are_read_from_the_surviving_deal():
    recs = [{"id": "1", "properties": {"hs_merged_object_ids": "50;51;1;x"}}, {"id": "2", "properties": {}}, {"id": "3", "properties": {"hs_merged_object_ids": "70"}}]
    assert PL.merged_away(recs) == {"50", "51", "70"}   # its own id and non-numbers are ignored


def test_a_merged_away_deal_is_dropped_before_any_count_comparison():
    deals = world()
    rest = FakeRest(deals)
    per = {"P1": {i: v[1] for i, v in deals.items()}}
    gone = PL.drop_merged(rest, "cs_shadow", [{"id": "1", "properties": {"hs_merged_object_ids": "10;11;99999"}}], "hs_merged_object_ids", per)
    assert gone == ["10", "11"] and rest.deleted == ["10", "11"] and "10" not in per["P1"] and len(per["P1"]) == len(deals) - 2   # 99999 was never stored
    assert PL.drop_merged(rest, "cs_shadow", [], "hs_merged_object_ids", per) == []


def test_the_window_is_the_last_thirteen_months_from_the_first_of_the_month():
    assert PL.window_start(datetime(2026, 12, 3, tzinfo=timezone.utc)) == datetime(2025, 12, 1, tzinfo=timezone.utc)
    assert PL.window_start(datetime(2026, 1, 15, tzinfo=timezone.utc)) == datetime(2025, 1, 1, tzinfo=timezone.utc)
    assert PL.window_start(datetime(2026, 6, 30, tzinfo=timezone.utc)) == datetime(2025, 6, 1, tzinfo=timezone.utc)


def test_only_in_progress_stages_of_the_kept_pipelines_are_open():
    d_pl = {"P1": "Support", "P2": "Lalu Hub Ops"}
    d_st = {"s1": "Awaiting Customer (Support)", "s2": "Completed (Support)", "s3": "Awaiting Customer (Lalu Hub Ops)", "s4": "Cancelled (Support)"}
    ids = PL.open_stage_ids(d_st, d_pl, ["P1"])
    assert "s1" in ids and "s2" not in ids and "s3" not in ids and "s4" not in ids


def test_open_deals_older_than_the_window_are_read_in_groups_of_a_hundred():
    seen = []

    class H:
        def call(self, method, path, **kw):
            f = kw["json"]["filterGroups"][0]["filters"]
            seen.append(f)
            return {"total": 0, "results": []}
    PP = {"deal": {"pipeline": "pipeline", "stage": "dealstage", "create_date": "createdate"}}
    PL.read_open_old(H(), PP, ["P1"], [f"s{i}" for i in range(230)], ["pipeline"], ms(2025, 12, 1))
    stage_sets = [next(x["values"] for x in f if x["propertyName"] == "dealstage") for f in seen]
    assert [len(v) for v in stage_sets] == [100, 100, 30]
    assert all(any(x["propertyName"] == "createdate" and x["operator"] == "LT" and x["value"] == str(ms(2025, 12, 1)) for x in f) for f in seen)


def test_the_slim_read_gives_the_same_counts_and_companies_as_the_full_read():
    from tests.cs_fakes import FakeRest as TableRest
    rows = [{"dashboard": "cs", "kind": "report_deal", "id": str(i), "props": {"pipeline": "P1" if i % 2 else "P2", "createdate": iso(ms(2026, 10, 1 + i % 20)), "extra": "x" * 50,
                                                                              **({"_assoc": {"companies": [f"c{i}", "c0"]}} if i % 3 else {})}} for i in range(1, 40)]
    rest = TableRest({"dashboard_sync_snapshot": rows})
    PP = {"deal": {"pipeline": "pipeline", "create_date": "createdate"}}
    slim = PL.stored_slim(rest, "cs", PP)
    full = PL.stored(rest, "cs", "report_deal", "id,props")
    assert [r["id"] for r in slim] == [r["id"] for r in full]
    assert {r["id"]: (r["pipe"], r["created"]) for r in slim} == {r["id"]: (r["props"]["pipeline"], r["props"]["createdate"]) for r in full}
    assert {c for r in slim for c in r["companies"]} == {c for r in full for c in ((r["props"].get("_assoc") or {}).get("companies") or [])}
    assert all("extra" not in r for r in slim)


def test_a_pipeline_name_with_a_trailing_space_still_matches_its_stages():
    ids = PL.open_stage_ids({"s1": "Qualified (Client Services - Sales)"}, {"P1": "Client Services - Sales "}, ["P1"])
    assert ids == ["s1"]


def test_a_record_repeated_by_paged_search_is_stored_once():
    from tests.cs_fakes import FakeRest as TableRest
    rest = TableRest({"dashboard_sync_snapshot": []})
    rows = [("1", {"hs_lastmodifieddate": "a", "v": 1}), ("2", {"v": 2}), ("1", {"hs_lastmodifieddate": "b", "v": 3})]
    n = PL.store(rest, "cs", "report_deal", rows, 1, NOW)
    got = {r["id"]: r["props"]["v"] for r in rest.t["dashboard_sync_snapshot"]}
    assert n == 2 and got == {"1": 3, "2": 2}    # the later-modified copy wins and nothing is written twice in one batch
    rows = [("1", {"hs_lastmodifieddate": "2026-12-04T10:00:00Z", "v": "new"}), ("1", {"hs_lastmodifieddate": "2026-12-04T09:00:00Z", "v": "old"})]   # the older copy arrives last: it must not win
    PL.store(rest, "cs", "report_deal", rows, 2, NOW)
    assert {r["id"]: r["props"]["v"] for r in rest.t["dashboard_sync_snapshot"]}["1"] == "new"
    recs = PL.newest_by_id([{"id": "7", "properties": {"hs_lastmodifieddate": "2026-12-04T10:00:00Z", "v": "new"}}, {"id": "7", "properties": {"hs_lastmodifieddate": "2026-12-04T09:00:00Z", "v": "old"}}, {"id": "8", "properties": {}}])
    assert [(r["id"], r["properties"].get("v")) for r in recs] == [("7", "new"), ("8", None)]


def test_a_renamed_customer_success_pipeline_stops_the_run():
    from tests.test_cs import made_up_portals, run_sync, SETTINGS
    from tests.cs_fakes import FakeRest as TableRest
    ops, sales = made_up_portals()
    for p in ops.pl["deals"]:
        if p["id"] == "17257209":
            p["label"] = "ReportSure - Credit notes (renamed)"
    rest = TableRest({"dashboard_sync_state": [{"dashboard": "cs_shadow", "last_cut": None, "last_full_at": None}],
                      "dashboard_datasets": [{"dashboard": "cs", "name": "settings", "version": 1, "payload": SETTINGS}, {"dashboard": "cs", "name": "_dc", "version": 1, "payload": {"pages": {}, "version": 2}}]})
    out = run_sync(rest, ops, sales, NOW)
    assert out["status"] == "failed" and "17257209" in out["error"] and "renamed" in out["error"]
