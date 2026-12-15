import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
from src import dashboard_controls as DC  # noqa: E402
import sync as SY  # noqa: E402


def match(props, flt):
    v, op, want = props.get(flt["propertyName"]), flt["operator"], flt.get("value")
    if op == "EQ":
        return str(v) == want
    if op == "NEQ":
        return v is not None and str(v) != want
    if op == "HAS_PROPERTY":
        return v not in (None, "")
    if op == "NOT_HAS_PROPERTY":
        return v in (None, "")
    if op == "GTE":
        return v not in (None, "") and str(v) >= want
    if op == "LT":
        return v not in (None, "") and str(v) < want
    raise AssertionError(op)


class FakeHub:
    def __init__(self, data):
        self.data, self.calls = data, 0

    def call(self, method, path, json=None, params=None):
        self.calls += 1
        if path.startswith("/crm/v3/objects/") and path.endswith("/search"):
            rows = [r for r in self.data.get(path.split("/")[4], []) if any(all(match(r, f) for f in g["filters"]) for g in json["filterGroups"])]
            return {"total": len(rows), "results": [{"properties": r} for r in rows]}
        if path == "/crm/v4/associations/leads/contacts/batch/read":
            return {"results": [{"from": {"id": i["id"]}, "to": [{"toObjectId": c} for c in self.data["lead_contacts"].get(i["id"], [])]} for i in json["inputs"]]}
        if path == "/crm/v4/associations/contacts/deals/batch/read":
            return {"results": [{"from": {"id": i["id"]}, "to": [{"toObjectId": d} for d in self.data["contact_deals"].get(i["id"], [])]} for i in json["inputs"]]}
        if path == "/crm/v3/objects/deals/batch/read":
            return {"results": [{"id": i["id"], "properties": self.data["deal_by_id"][i["id"]]} for i in json["inputs"]]}
        if path == "/crm/v3/objects/contacts/batch/read":
            by = {r["hs_object_id"]: r for r in self.data["contacts"]}
            return {"results": [{"properties": by[i["id"]]} for i in json["inputs"] if i["id"] in by]}
        if path == "/crm/v3/pipelines/leads":
            return {"results": [{"id": "lead-pipeline-id", "label": "MQL", "stages": [{"id": "new-stage-id", "label": "New", "displayOrder": -1}, {"id": "unqualified-stage-id", "label": "Disqualified", "displayOrder": 1}, {"id": "qualified-stage-id", "label": "Qualified", "displayOrder": 0}]},
                                {"id": "3996662008", "label": "Strategic", "stages": [{"id": "5772015815", "label": "Prospecting", "displayOrder": 0}]}]}
        raise AssertionError(path)


def test_write_controls_feeds_the_reader(tmp_path, monkeypatch):
    import json
    (tmp_path / "pum_models.json").write_text(json.dumps([{"model": "ReportSure PAYG (PAYG)", "m": "PAYG"}]))
    monkeypatch.setattr(SY, "ASSETS", str(tmp_path) + "/")
    t = "2026-01-01T00:00:00Z"
    contacts = [{"hs_object_id": "c1", "hs_v2_date_entered_lead": t, "hs_v2_date_entered_marketingqualifiedlead": t, "hs_v2_date_entered_salesqualifiedlead": t, "source_category": "Import", "hs_v2_date_entered_2207373534": t},
                {"hs_object_id": "c2", "hs_v2_date_entered_lead": t, "hs_v2_date_entered_salesqualifiedlead": t, "num_associated_deals": "1"}]
    deals = [{"pipeline": "default", "dealstage": "closedwon", "hs_is_closed": "true", "hs_is_closed_won": "true", "amount": "100", "contracted_patient_list_size": "10", "closedate": "2026-02-01", "createdate": "2025-11-01T00:00:00Z", "hs_acv": "5"},
             {"pipeline": "default", "dealstage": "closedlost", "hs_is_closed": "true", "hs_is_closed_won": "false", "closedate": "2026-03-01", "createdate": "2025-12-01T00:00:00Z"},
             {"pipeline": "default", "dealstage": "x", "hs_is_closed": "false", "hs_is_closed_won": "false", "amount": "50", "patient_list_size": "7", "createdate": "2026-01-01T00:00:00Z"}]
    leads = [{"hs_pipeline": "lead-pipeline-id", "original_lead_pipeline": "lead-pipeline-id", "hs_pipeline_stage": "unqualified-stage-id"}, {"hs_pipeline": "lead-pipeline-id", "original_lead_pipeline": "lead-pipeline-id", "hs_pipeline_stage": "qualified-stage-id", DC.LEAD_STAGE_QUAL: "2026-11-05T00:00:00Z", "hs_object_id": "l2"}]
    leads[0]["hs_object_id"] = "l1"
    companies = [{"current_subscription": "PAYG", "lifecyclestage": "customer", "patient_list_size": "100"}]
    hub = FakeHub({"contacts": contacts, "deals": deals, "leads": leads, "companies": companies, "lead_contacts": {"l1": ["c1"]}})
    p = {"fy_from": "2025-10-01", "fy_to": "2026-10-01", "month_start": "2026-11-01", "today": "2026-11-30"}
    labels = {"pipelines": {"default": "Sales Pipeline"}, "stages": {"closedlost": "Closed Lost"}, "owners": {}, "options": {"current_subscription": {"PAYG": "ReportSure PAYG"}, "lifecyclestage": {"customer": "Customer"}}}
    DC.write_controls(hub, p, str(tmp_path), labels)
    c = SY.controls_from_pulls(str(tmp_path) + "/")
    assert c["sql_nodeal"] == 1 and c["sqo_sql"] == 2 and c["contacts_mql_ever"] == 1
    assert c["coh_sqldq"] == 1                      # the disqualified lead's contact reached MQL and SQL and has no deal
    assert c["deals_won"] == 1 and c["won_value_all"] == 100.0 and c["won_pum_sales"] == 10
    assert c["deals_open"] == 1 and c["open_value_sales"] == 50.0 and c["open_pum_sales"] == 7
    assert c["deals_lost"] == 1 and c["fy_opps"] == 3 and c["fy_won"] == 1
    assert c["lead_disq"] == 1 and c["lead_qualified"] == 1 and c["lead_total"] == 2   # the New stage is read as lead_new (0 here), never dropped and c["lead_qual_nov"] == 1
    assert c["lead_new"] == 0
    assert c["fnl_e_src"] == 1 and c["fnl_ni_n"] == 1
    assert c["pm_payg_n"] == 1 and c["pm_payg_pum"] == 100


def test_live_controls_ask_hubspot_for_the_cohorts_and_segments():
    m = "2026-01-01T00:00:00Z"
    contacts = [{"hs_object_id": "c1", "createdate": "2026-10-05T00:00:00Z", "hs_v2_date_entered_lead": "2026-10-05T00:00:00Z", "hs_v2_date_entered_marketingqualifiedlead": m, "lifecyclestage": "salesqualifiedlead", "hs_v2_date_entered_salesqualifiedlead": m, "email": "x"},
                {"hs_object_id": "c2", "createdate": "2026-10-09T00:00:00Z", "hs_v2_date_entered_lead": "2026-10-09T00:00:00Z", "hs_v2_date_entered_marketingqualifiedlead": m, "lifecyclestage": "2207373534", "email": "y", "hs_email_optout": "true"},
                {"hs_object_id": "c3", "createdate": "2026-09-09T00:00:00Z", "hs_v2_date_entered_lead": "2026-09-09T00:00:00Z", "lifecyclestage": "lead", "email": "z"}]
    leads = [{"hs_object_id": "l1", "hs_pipeline": "lead-pipeline-id", "original_lead_pipeline": "lead-pipeline-id", "hs_pipeline_stage": "unqualified-stage-id", "hs_createdate": "2026-11-02T00:00:00Z"}, {"hs_object_id": "l2", "hs_pipeline": "3996662008", "original_lead_pipeline": "3996662008", "hs_pipeline_stage": "x", "hs_createdate": "2026-11-03T00:00:00Z"}]
    hub = FakeHub({"contacts": contacts, "leads": leads, "lead_contacts": {"l1": ["c2"]}, "contact_deals": {"c1": ["d1"]}, "deal_by_id": {"d1": {"pipeline": "default", "dealstage": "closedwon"}}})
    c = DC.live_controls(hub, {"today": "2026-11-30", "month_start": "2026-11-01"}, None,
                         {"options": {"lifecyclestage": {"lead": "New", "2207373534": "Engaged"}}})
    assert (c["leads_new_m"], c["leads_new_s"], c["leads_new_r"]) == (1, 1, 0)
    assert (c["coh_new_oct"], c["coh_mql_oct"], c["coh_new_sep"], c["coh_mql_sep"]) == (2, 2, 1, 0)
    assert (c["coh_opp_oct"], c["coh_won_oct"], c["coh_lost_oct"], c["coh_disq_oct"]) == (1, 1, 0, 1)   # c2 has the disqualified lead
    assert c["dq_seg_sql"] == 1                                                                           # c1 (SQL date, at SQL); c2 is at Engaged
    assert DC.deliverable_counts(hub, {"lead": "New", "2207373534": "Engaged"}) == {"lead": 1, "2207373534": 0}   # c2 opted out


def test_a_december_run_counts_december_as_this_month():
    hub = FakeHub({"contacts": [], "leads": [{"hs_object_id": "l1", "hs_pipeline": "lead-pipeline-id", "original_lead_pipeline": "lead-pipeline-id", "hs_pipeline_stage": "x", "hs_createdate": "2026-12-02T00:00:00Z"},
                                {"hs_object_id": "l2", "hs_pipeline": "lead-pipeline-id", "original_lead_pipeline": "lead-pipeline-id", "hs_pipeline_stage": "x", "hs_createdate": "2026-11-20T00:00:00Z"}], "lead_contacts": {}})
    c = DC.live_controls(hub, {"today": "2026-12-05", "month_start": "2026-12-01"}, None, {"options": {"lifecyclestage": {}}})
    assert c["leads_new_m"] == 1                       # December's lead only: the month follows the run date
    assert DC.shift_month(__import__("datetime").date(2026, 1, 15), -2) == "2025-11"


def test_mql_leads_made_count_those_that_started_in_mql_or_are_in_it_now():
    leads = [{"hs_object_id": "a", "hs_pipeline": "lead-pipeline-id", "original_lead_pipeline": "lead-pipeline-id", "hs_pipeline_stage": "x", "hs_createdate": "2026-12-02T00:00:00Z"},
             {"hs_object_id": "b", "hs_pipeline": "3996662008", "original_lead_pipeline": "lead-pipeline-id", "hs_pipeline_stage": "x", "hs_createdate": "2026-12-03T00:00:00Z"},      # started in MQL, now Strategic
             {"hs_object_id": "c", "hs_pipeline": "lead-pipeline-id", "original_lead_pipeline": "1654501563", "hs_pipeline_stage": "x", "hs_createdate": "2026-12-04T00:00:00Z"},     # started in Prospecting, MQL now
             {"hs_object_id": "d", "hs_pipeline": "1654501563", "original_lead_pipeline": "1654501563", "hs_pipeline_stage": "x", "hs_createdate": "2026-12-05T00:00:00Z"}]
    c = DC.live_controls(FakeHub({"contacts": [], "leads": leads, "lead_contacts": {}}), {"today": "2026-12-06", "month_start": "2026-12-01"}, None, {"options": {"lifecyclestage": {}}})
    assert (c["leads_new_m"], c["leads_new_r"], c["leads_new_s"]) == (3, 2, 0)    # MQL: a, b, c; Prospecting started: c, d; Strategic started: none


def test_event_controls_count_contacts_by_touch_category_and_deals_linked_or_own():
    contacts = [{"hs_object_id": "1", "source_category": "Event"}, {"hs_object_id": "2", "um_lt_source_category": "Event"}, {"hs_object_id": "3", "source_category": "Event", "um_lt_source_category": "Event"},   # 3 counts once
                {"hs_object_id": "4", "source_category": "Import"}]
    deals = [{"hs_object_id": "10", "pipeline": "default", "ft_source_category": "Event"},          # own Event touch
             {"hs_object_id": "11", "pipeline": "2298660077", "lt_source_category": "Event"},       # own, Conversion pipeline
             {"hs_object_id": "12", "pipeline": "other", "ft_source_category": "Event"},            # other pipeline: no
             {"hs_object_id": "13", "pipeline": "default"}, {"hs_object_id": "14", "pipeline": "other"}, {"hs_object_id": "15", "pipeline": "default"}]
    hub = FakeHub({"contacts": contacts, "deals": deals, "contact_deals": {"1": ["13", "10"], "2": ["14"], "3": ["13"], "4": ["15"]},
                   "deal_by_id": {"10": {"pipeline": "default"}, "13": {"pipeline": "default"}, "14": {"pipeline": "other"}, "15": {"pipeline": "default"}}})
    assert DC.event_controls(hub) == {"event_contacts": 3, "event_deals": 3}   # deals 10 and 11 (own) and 13 (linked to an Event contact); 15 is linked only to a non-Event contact
