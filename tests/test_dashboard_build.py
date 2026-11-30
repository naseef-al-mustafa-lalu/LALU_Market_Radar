import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
from src import dashboard_build as DB  # noqa: E402


class FakeRest:
    def __init__(self, stored):
        self.stored, self.upserts = stored, []

    def select_all(self, table, columns="*", order="id", params=None, page=1000):
        d = params["dashboard"].split(".", 1)[1]
        rows = [r for (dash, n), r in self.stored.items() if dash == d and ("name" not in params or n == params["name"].split(".", 1)[1])]
        return rows

    def upsert(self, table, rows, on_conflict, batch=500):
        self.upserts += rows
        for r in rows:
            self.stored[(r["dashboard"], r["name"])] = r


def test_publish_writes_only_what_changed_and_bumps_versions():
    rest = FakeRest({("sales_shadow", "a"): {"name": "a", "version": 3, "payload": {"x": 1}}, ("sales_shadow", "_page"): {"name": "_page", "version": 1, "payload": {}}})
    n = DB.publish_datasets({"a": {"x": 1}, "b": [1]}, "sales_shadow", rest)
    assert n == 1 and [(r["name"], r["version"]) for r in rest.upserts] == [("b", 1)]
    n = DB.publish_datasets({"a": {"x": 2}, "b": [1]}, "sales_shadow", rest)
    assert n == 1 and rest.upserts[-1]["name"] == "a" and rest.upserts[-1]["version"] == 4


def test_a_new_shadow_dashboard_also_gets_the_page_code():
    rest = FakeRest({("sales", "_page"): {"name": "_page", "version": 1, "payload": {"html": "<p/>"}}})
    DB.publish_datasets({"a": 1}, "sales_shadow", rest)
    assert sorted(r["name"] for r in rest.upserts) == ["_page", "a"]


def test_contact_for_tool_turns_the_flag_into_an_email_and_enrich_reads_the_contact():
    assert DB.contact_for_tool({"em": 1, "x": "y"}) == {"x": "y", "email": "on file"} and "email" not in DB.contact_for_tool({"em": 0})
    snap = {"lead": {"7": {"hs_pipeline": "lead-pipeline-id", "hs_primary_contact_id": "c"}, "8": {"hs_pipeline": "lead-pipeline-id"}},
            "contact": {"c": {"um_lt_source_category": "Organic", "source_category": "Import", "job_role_standardised": "pm"}}}
    out = DB.lead_enrich(snap, {"lead_labels": {"8": "H"}}, {"options": {"job_role_standardised": {"pm": "Practice Manager"}}})
    assert list(out) == ["7"] and out["7"]["lc"] == "Organic" and out["7"]["jr"] == "Practice Manager" and out["7"]["cid"] == "c"


def test_write_pulls_and_overlay(tmp_path):
    import pull_writers as PW
    import snapshot_builders as SB
    snap = {"deal": {"1": {"dealname": "A", "notes_last_contacted": "2026-01-01T00:00:00Z", "pipeline": "default"}},
            "lead": {"9": {"hs_pipeline": "3996662008", "hs_lead_name": "L", "hs_pipeline_stage": "s"}},
            "contact": {"5": {"em": 1, "hs_v2_date_entered_marketingqualifiedlead": "2026-01-01T00:00:00Z", "lifecyclestage": "salesqualifiedlead", "hs_v2_date_entered_salesqualifiedlead": "2026-01-02T00:00:00Z"}}}
    labels = {"pipelines": {"default": "Sales Pipeline"}, "stages": {"s": "Prospecting"}, "owners": {}, "options": {}}
    wrote = DB.write_pulls(snap, labels, str(tmp_path), PW, SB)
    assert wrote["deals_full"] == 1 and wrote["deal_lastc"] == 1 and wrote["c_mql_p1"] == 1 and wrote["c_mql_p2"] == 0 and wrote["c_sqo"] == 1
    assert (tmp_path / "strat_pull.tsv").read_text().count("\n") >= 3 and (tmp_path / "dq_full.tsv").exists()
    pub = tmp_path / "published"
    pub.mkdir()
    (pub / "a.json").write_text(json.dumps([1]))
    (pub / "_page.json").write_text("{}")
    assert DB.overlay(str(tmp_path), {"b": 2}, ["a", "_page"]) == {"a": [1], "b": 2}


def test_pum_models_contracted_size_is_the_one_on_the_deal():
    import sync as SY
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        pull = Path(d) / "s.tsv"
        pull.write_text("Commercial Model\tn\tpum\nGP eMR (GP eMR)\t3\t300\nPAYG (PAYG)\t2\t20\n")
        snap = {"company": {"a": {"current_subscription": "GP eMR", "lifecyclestage": "customer", "_assoc": {"deals": ["1", "2"]}}, "b": {"current_subscription": "GP eMR", "lifecyclestage": "customer", "_assoc": {"deals": ["3"]}},
                            "c": {"current_subscription": "GP eMR", "lifecyclestage": "opportunity", "_assoc": {"deals": ["3"]}}, "d": {"current_subscription": "GP eMR", "lifecyclestage": "customer"}},
                "deal": {"1": {"hs_is_closed_won": "true", "closedate": "2026-01-01", "contracted_patient_list_size": "100"}, "2": {"hs_is_closed_won": "true", "closedate": "2026-06-01", "contracted_patient_list_size": "150"},
                         "3": {"hs_is_closed_won": "true", "closedate": "2026-02-01", "contracted_patient_list_size": "70"}}}
        old = [{"m": "GP eMR", "model": "GP eMR (GP eMR)", "n": 2, "pum": 250, "cpum": 260, "cn": 2}, {"m": "PAYG", "model": "PAYG (PAYG)", "n": 2, "pum": 20, "cpum": 20, "cn": 0}]
        notes = []
        out = DB.pum_models_from_snapshot(str(pull), old, snap, SY, notes)
    assert (out[0]["cpum"], out[0]["cn"], out[0]["n"]) == (220, 2, 3) and out[1]["cpum"] == 20 and len(notes) == 1   # the latest won deal of each company: 150 + 70


def test_source_labels_come_from_hubspot_and_map_back_to_the_raw_value():
    import sync as SY
    lab = DB.aggregate_labels({"options": {"source_category": {"Direct Traffic": "Website", "Organic": "Organic", "Email Marketing": "Email"}, "hs_analytics_source": {"OFFLINE": "Offline Sources"}}})
    assert [lab["src"]({"source_category": v}) for v in ("Direct Traffic", "Organic", "Email Marketing", "")] == ["Website (Direct Traffic)", "Organic", "Email (Email Marketing)", ""]
    assert [SY.src_label(lab["src"]({"source_category": v})) for v in ("Direct Traffic", "Organic", "Email Marketing")] == ["Direct Traffic", "Organic", "Email Marketing"]
    assert lab["has"]({"hs_analytics_source": "OFFLINE"}) == "Offline Sources (OFFLINE)"


def test_nothing_is_dropped_silently(tmp_path):
    import pull_writers as PW
    import sync as SY
    snap = {"lead": {"1": {"hs_pipeline": "lead-pipeline-id"}, "2": {"hs_pipeline": "new-pipeline"}}, "deal": {"1": {"pipeline": "default"}, "2": {"pipeline": "x"}, "3": {"pipeline": "y"}}}
    notes = DB.unhandled(snap, {"dq_skipped": 3, "strat_no_contact": 1})
    assert len(notes) == 4 and notes[0].startswith("1 leads") and notes[1].startswith("2 deals")
    skipped = []
    lines = PW.dq_rows({"7": {"hs_v2_date_entered_salesqualifiedlead": "2026-01-01T00:00:00Z", "lifecyclestage": "customer"}}, {}, {}, lambda v: v, skipped=skipped)
    assert lines == [] and skipped == ["7"]
    pull = tmp_path / "s.tsv"
    pull.write_text("Commercial Model\tn\tpum\nNew Model (X)\t1\t10\n")
    import pytest
    with pytest.raises(RuntimeError, match="Commercial Models in HubSpot changed"):
        DB.pum_models_from_snapshot(str(pull), [{"m": "Old", "model": "Old (O)", "n": 1, "pum": 1, "cpum": 1, "cn": 0}], {"deal": {}, "company": {}}, SY, [])
