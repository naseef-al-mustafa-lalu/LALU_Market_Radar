"""Offline tests of the HubSpot -> snapshot ingestion (fake HubSpot, fake Supabase)."""
from datetime import datetime, timedelta, timezone

from src import dashboard_pull as dp

NOW = datetime(2026, 12, 1, 6, 15, tzinfo=timezone.utc)


class FakeHub:
    def __init__(self, records, per_window=None):
        self.records, self.calls, self.per_window = records, [], per_window or {}

    def call(self, method, path, **kw):
        self.calls.append((method, path))
        if method == "GET":   # list API: two pages
            p = kw["params"]
            recs = self.records
            if p.get("after") == "2":
                return {"results": recs[2:]}
            return {"results": recs[:2], "paging": {"next": {"after": "2"}}}
        if path.endswith("/search") and not kw["json"]["filterGroups"]:   # HubSpot's own total
            return {"results": [], "total": self.total if hasattr(self, "total") else len(self.records)}
        if path.endswith("/search"):
            f = {x["operator"]: x["value"] for x in kw["json"]["filterGroups"][0]["filters"]}
            self.windows = getattr(self, "windows", []) + [int(f["GTE"])]
            return {"results": self.records, "total": len(self.records)}
        if "/associations/" in path:
            return {"results": [{"from": {"id": r["id"]}, "to": [{"toObjectId": 77}]} for r in self.records]}
        raise AssertionError(path)


class FakeRest:
    def __init__(self, stored=()):
        self.rows, self.stored, self.deleted = [], list(stored), []

    def select_all(self, table, columns="*", order="id", params=None, page=1000):
        return [{"id": i} for i in self.stored]

    def delete_in(self, table, column, values, chunk=200, extra=None):
        self.deleted += list(values)

    def upsert(self, table, rows, on_conflict, batch=500):
        assert table == "dashboard_sync_snapshot" and on_conflict == "dashboard,kind,id"
        self.rows += rows


def rec(i, **props):
    return {"id": str(i), "properties": {"hs_object_id": str(i), **props}, "associations": {"deals": {"results": [{"id": "9"}]}}}


def test_a_stored_record_keeps_values_drops_blanks_and_reduces_the_email_to_a_flag():
    rid, props = dp.keep("contact", rec(5, email="a@b.nhs.net", firstname="", lifecyclestage="lead"))
    assert rid == "5" and props == {"lifecyclestage": "lead", "em": 1, "_assoc": {"deals": ["9"]}}
    assert dp.keep("contact", rec(6, lifecyclestage="lead"))[1]["em"] == 0
    assert "hs_object_id" not in props and not any("@" in str(v) for v in props.values())


def test_a_full_run_lists_every_page_and_stores_each_record_with_the_run():
    hub, rest = FakeHub([rec(1), rec(2), rec(3)]), FakeRest()
    out = dp.pull_snapshot(rest, "full", {"dashboard": "sales_shadow"}, 7, hub=hub, now=NOW, kinds=["deal"])
    assert out["records"] == {"deal": 3} and out["cut"] == NOW.isoformat()
    assert [r["id"] for r in rest.rows] == ["1", "2", "3"] and {r["seen_run"] for r in rest.rows} == {7} and {r["dashboard"] for r in rest.rows} == {"sales_shadow"}
    assert sum(1 for m, p in hub.calls if m == "GET") == 2


def test_a_daily_run_searches_from_the_last_cut_minus_an_hour_and_reads_associations():
    hub, rest = FakeHub([rec(4, lastmodifieddate="1")]), FakeRest()
    cut = (NOW - timedelta(hours=20)).isoformat()
    out = dp.pull_snapshot(rest, "changes", {"dashboard": "sales", "last_cut": cut}, 8, hub=hub, now=NOW, kinds=["contact"])
    assert out["records"] == {"contact": 1}
    assert hub.windows == [int((NOW - timedelta(hours=21)).timestamp() * 1000)]   # last cut (20 h ago) minus the one-hour overlap
    assert any("/associations/contacts/deals/batch/read" in p for m, p in hub.calls) and any("/associations/contacts/leads/batch/read" in p for m, p in hub.calls)
    assert rest.rows[0]["props"]["_assoc"]["deals"] == ["77"]


def test_a_full_run_removes_what_hubspot_no_longer_has():
    hub, rest = FakeHub([rec(1), rec(2), rec(3)]), FakeRest(stored=["1", "2", "3", "4", "5"])
    out = dp.pull_snapshot(rest, "full", {"dashboard": "sales"}, 7, hub=hub, now=NOW, kinds=["deal"])
    assert rest.deleted == ["4", "5"] and any("2 deal records no longer in HubSpot removed" in n for n in out["notes"])


def test_a_daily_run_reads_a_kind_again_when_its_count_differs_from_hubspots():
    hub, rest = FakeHub([rec(4, lastmodifieddate="1")]), FakeRest(stored=["1", "2", "3"])
    hub.total = 1                                                  # HubSpot has 1 record; the snapshot holds 3
    cut = (NOW - timedelta(hours=20)).isoformat()
    out = dp.pull_snapshot(rest, "changes", {"dashboard": "sales", "last_cut": cut}, 8, hub=hub, now=NOW, kinds=["contact"])
    assert rest.deleted == ["1", "2", "3"] and any("snapshot's count differed" in n for n in out["notes"])
    hub2, rest2 = FakeHub([rec(4, lastmodifieddate="1")]), FakeRest(stored=["4"])
    hub2.total = 1                                                 # same number: nothing is read again or removed
    out2 = dp.pull_snapshot(rest2, "changes", {"dashboard": "sales", "last_cut": cut}, 9, hub=hub2, now=NOW, kinds=["contact"])
    assert rest2.deleted == [] and out2["notes"] == []


def test_records_merged_away_are_removed_from_the_survivors_list_without_a_re_read():
    survivor = rec(1, hs_merged_object_ids="50;51;999")   # 999 was never stored
    assert dp.merged_away([survivor, rec(2), rec(3, hs_merged_object_ids="3;70")]) == {"50", "51", "999", "70"}   # its own id is ignored
    hub, rest = FakeHub([survivor]), FakeRest(stored=["1", "50", "51"])
    hub.total = 1   # after the merge HubSpot holds one record
    out = dp.pull_snapshot(rest, "changes", {"dashboard": "sales_shadow", "last_cut": "2026-11-30T06:15:00+00:00"}, 8, hub=hub, now=NOW, kinds=["contact"])
    assert sorted(rest.deleted) == ["50", "51"]
    assert not any(m == "GET" for m, _ in hub.calls)   # no list read: the counts agree once the merges are applied
    assert any("2 contact records merged away" in n for n in out["notes"]) and not any("read again" in n for n in out["notes"])


def test_a_difference_that_is_not_a_merge_still_reads_the_kind_again():
    hub, rest = FakeHub([rec(1), rec(2), rec(3)]), FakeRest(stored=["1", "2", "3", "4"])
    out = dp.pull_snapshot(rest, "changes", {"dashboard": "sales_shadow", "last_cut": "2026-11-30T06:15:00+00:00"}, 9, hub=hub, now=NOW, kinds=["deal"])
    assert any("read again" in n for n in out["notes"]) and rest.deleted == ["4"]   # a plain deletion leaves no trace on any record: the count check still finds it


def test_every_kind_asks_for_its_merged_ids():
    assert all("hs_merged_object_ids" in dp.KINDS[k][2] for k in dp.KINDS)


def test_a_record_repeated_by_paged_search_is_stored_once():
    rest = FakeRest()
    n = dp.store(rest, "sales_shadow", "deal", [rec(1, amount="1"), rec(2), rec(1, amount="2")], 7, NOW)
    assert n == 2 and [r["id"] for r in rest.rows] == ["1", "2"] and rest.rows[0]["props"]["amount"] == "2"      # one row per id in a batch, the later copy wins


def test_the_copy_with_the_latest_modified_date_wins_even_when_it_comes_first():
    rest = FakeRest()
    dp.store(rest, "sales_shadow", "deal", [rec(1, amount="new", hs_lastmodifieddate="2026-12-04T10:00:00Z"), rec(1, amount="old", hs_lastmodifieddate="2026-12-04T09:00:00Z")], 7, NOW)
    assert len(rest.rows) == 1 and rest.rows[0]["props"]["amount"] == "new"


def test_a_snapshot_row_that_has_not_changed_is_not_written_again():
    from src.snapshot_write import changed_only, props_md5

    class Rest:
        def __init__(self, stored):
            self.stored, self.asked = stored, []

        def select_in(self, table, columns, key, values, params=None, chunk=200):
            self.asked.append((params, list(values)))
            return [{"id": i, "props_md5": h} for i, h in self.stored.items() if i in values]

    same, other = {"a": 1, "_assoc": {"companies": ["9"]}}, {"a": 2}
    rows = [{"id": "1", "props": same}, {"id": "2", "props": other}, {"id": "3", "props": {"a": 3}}]
    rest = Rest({"1": props_md5(same), "2": props_md5({"a": 1}), "3": None})   # 1 unchanged; 2 changed; 3 has no stored hash yet
    out = changed_only(rest, "sales", "deal", rows)
    assert [r["id"] for r in out] == ["2", "3"] and all(r["props_md5"] for r in out)
    assert rest.asked[0][0] == {"dashboard": "eq.sales", "kind": "eq.deal"}
    assert props_md5({"b": 1, "a": 2}) == props_md5({"a": 2, "b": 1})                        # key order does not matter
    moved = {"a": 1, "_assoc": {"companies": ["10"]}}                                          # an association change is a change even when the record's own fields are the same
    assert [r["id"] for r in changed_only(rest, "sales", "deal", [{"id": "1", "props": moved}])] == ["1"]
    assert len(changed_only(object(), "sales", "deal", rows)) == 3                              # a double without select_in writes everything


class LinkHub:
    """The v4 batch read of deal to lead associations: one deal with a primary lead, one with two leads (none primary), one with two primaries, one with none."""
    def __init__(self):
        self.calls = []

    def call(self, method, path, **kw):
        self.calls.append((method, path, [i["id"] for i in kw["json"]["inputs"]]))
        assert path == "/crm/v4/associations/deals/leads/batch/read"
        t = lambda lead, *types: {"toObjectId": lead, "associationTypes": [{"category": "HUBSPOT_DEFINED", "typeId": x} for x in types]}   # noqa: E731
        return {"results": [{"from": {"id": "1"}, "to": [t(10, 586, 583), t(11, 586)]}, {"from": {"id": "2"}, "to": [t(20, 586)]}, {"from": {"id": "3"}, "to": [t(30, 583), t(31, 583)]}]}


class LinkRest(FakeRest):
    def select_all(self, table, columns="*", order="id", params=None, page=1000):
        return [{"id": "1", "props": {"amount": "5", "_assoc": {"companies": ["7"]}}}, {"id": "2", "props": {"amount": "6"}}, {"id": "3", "props": {"_assoc": {"leads": ["30"]}}}, {"id": "4", "props": {"amount": "7", "_assoc": {"leads": ["40"], "lead_primary": ["40"]}}}]


def test_every_deals_lead_links_are_read_each_run_and_only_changed_rows_are_written():
    hub, rest = LinkHub(), LinkRest()
    n = dp.sync_lead_links(rest, hub, "sales_shadow", 9, NOW)
    assert hub.calls == [("POST", "/crm/v4/associations/deals/leads/batch/read", ["1", "2", "3", "4"])]   # all four deals in one call
    by = {r["id"]: r["props"] for r in rest.rows}
    assert n == 4 and by["1"]["_assoc"] == {"companies": ["7"], "leads": ["10", "11"], "lead_primary": ["10"]}   # the primary lead is the one linked with type 583
    assert by["2"]["_assoc"] == {"leads": ["20"]} and "lead_primary" not in by["2"]["_assoc"]                    # linked, but not as a primary
    assert by["3"]["_assoc"] == {"leads": ["30", "31"], "lead_primary": ["30", "31"]}                              # two primary leads are both kept: the build credits the earliest
    assert "_assoc" not in by["4"] and by["4"]["amount"] == "7"                                                     # unlinked in HubSpot now: the stored links go
    rest2 = LinkRest()
    rest2.select_all = lambda *a, **k: [{"id": "2", "props": {"_assoc": {"leads": ["20"]}}}]   # already as HubSpot has it
    assert dp.sync_lead_links(rest2, LinkHub(), "sales_shadow", 9, NOW) == 0 and rest2.rows == []


def test_a_failure_reading_deal_links_is_a_note_and_never_stops_the_pull():
    class Boom(FakeHub):
        def call(self, method, path, **kw):
            if "/associations/deals/leads/" in path:
                raise RuntimeError("HubSpot POST ... -> 403")
            return super().call(method, path, **kw)
    out = dp.pull_snapshot(LinkRest(), "full", {"dashboard": "sales_shadow"}, 7, hub=Boom([rec(1), rec(2), rec(3)]), now=NOW, kinds=["deal"])
    assert out["records"]["deal"] == 3 and any("deal links to leads not refreshed" in n for n in out["notes"])
