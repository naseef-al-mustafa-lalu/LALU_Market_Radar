"""Offline tests of the snapshot -> pull file writers (made-up records)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
import leads as L  # noqa: E402
import pull_writers as W  # noqa: E402


def test_tool_props_gives_milliseconds_iso_twins_labels_and_blanks_as_the_tool_does():
    p = W.tool_props({"createdate": "2026-04-09T14:41:13.000Z", "closedate": "2026-04-09T14:41:13.250Z", "contract_start_date": "2025-06-05", "dealname": "A & B ", "dealstage": "s1", "amount": None,
                      "_assoc": {"contacts": ["1"]}}, 7, {"dealstage": {"s1": "Closed Won"}}, wanted=["amount", "dealtype"])
    assert p == {"hs_object_id": "7", "createdate": "1775745673000", "createdate_iso": "2026-04-09T14:41:13Z", "closedate": "1775745673250", "closedate_iso": "2026-04-09T14:41:13.250Z",
                 "contract_start_date": "1749081600000", "contract_start_date_iso": "2025-06-05T00:00:00Z", "dealname": "A &amp; B", "dealstage": "s1", "dealstage_formatted": "Closed Won", "amount": "", "dealtype": ""}


def test_the_written_file_is_read_back_by_the_build_loader_in_id_order(tmp_path):
    path = tmp_path / "deals.json"
    n = W.write_rows(str(path), "0-3", {"20": {"amount": "5"}, "3": {"amount": "7"}, "9": {"amount": "1"}}, keep=lambda p: p["amount"] != "1", wanted=["amount"])
    rows = L.load(str(path))
    assert n == 2 and [r["hs_object_id"] for r in rows] == ["3", "20"] and rows[0]["amount"] == "7"
    assert json.loads(json.load(open(path))[0]["text"])["results"][0]["content"]


def test_strat_rows_layout_and_labels():
    leads = {"11": {"hs_pipeline": "3996662008", "hs_lead_name": "SSP Health ", "hs_createdate": "2026-08-03T10:00:00Z", "hs_lead_label": "HOT", "hubspot_owner_id": "7",
                    "hs_pipeline_stage": "5", "hs_primary_contact_id": "c1", "hs_lead_outreach_activity_count": "2"},
             "12": {"hs_pipeline": "lead-pipeline-id", "hs_lead_name": "Not strategic"}}
    out = W.strat_rows(leads, {"c1": {"firstname": "Andy ", "lastname": "S", "company": "SSP"}}, {"5": "Discovery"}, {"7": "Richard"}, {"HOT": "Hot"}).splitlines()
    assert out[0].startswith("Lead Name [hs_lead_name]\tRecord ID")
    f = out[1].split("\t")
    assert f[:4] == ["SSP Health ", "11", "2026-08-03", "Hot (HOT)"] and f[6] == "Richard (7)" and f[7] == "Andy " and f[8] == "Discovery (5)"
    assert out[-1] == "Showing 1 of 1 total results." and len(out) == 4


def test_entity_files(tmp_path):
    import aggregate_pulls as A
    m = "2026-01-01T00:00:00Z"
    contacts = {"1": {"createdate": "2026-10-03T10:00:00Z", "hs_v2_date_entered_marketingqualifiedlead": m, "hs_v2_date_entered_lead": m, "_assoc": {"deals": ["d1"]}},
                "2": {"createdate": "2026-09-05T10:00:00Z", "hs_v2_date_entered_marketingqualifiedlead": m, "_assoc": {"deals": ["d2", "d3"]}},
                "3": {"createdate": "2026-09-06T10:00:00Z", "_assoc": {"deals": ["d1"]}}}   # never reached MQL: not in the cohort
    leads = {"9": {"hs_pipeline": "lead-pipeline-id", "hs_pipeline_stage": "dq", "_assoc": {"contacts": ["2"]}}}
    deals = {"d1": {"pipeline": "default", "dealstage": "closedwon"}, "d2": {"pipeline": "default", "dealstage": "closedlost"}, "d3": {"pipeline": "renew", "dealstage": "closedwon"}}
    companies = {"c1": {"current_subscription": "PAYG", "lifecyclestage": "customer", "patient_list_size": "100"}, "c2": {"current_subscription": "PAYG", "lifecyclestage": "opportunity", "patient_list_size": "5"},
                 "c3": {"current_subscription": "PAYG", "patient_list_size": "1"}}
    w = A.entity_files(contacts, leads, companies, deals, {"month_from": "2026-09-01"}, str(tmp_path), {"lead-pipeline-id": "MQL Pipeline"}, {"PAYG": "ReportSure PAYG"}, {"dq": "Disqualified"})
    assert w["dc_linked"] == 2 and w["dc_won"] == 1 and w["dc_lost"] == 1 and w["dc_dq"] == 1 and w["s_pum_models"] == 1
    assert (tmp_path / "leads_count.tsv").read_text().splitlines()[1] == "MQL Pipeline (lead-pipeline-id)\t1"
    assert (tmp_path / "s_pum_models.tsv").read_text().splitlines()[1] == "ReportSure PAYG (PAYG)\t2\t101"


def test_stage_totals_use_hubspots_own_counts_and_labels(tmp_path):
    import aggregate_pulls as A
    from datetime import datetime, timezone
    C = {"1": {"lifecyclestage": "lead", "hs_v2_date_entered_current_stage": "1700000000000", "hs_v2_date_entered_lead": "1700000000000"}}
    labels = {"src": lambda c: "x", "has": lambda c: "y", "stl": {"lead": "Brand New (lead)"}}
    p = {"today": "2026-11-30", "window": "2026-11-06", "day_from": "2026-11-26", "month_from": "2026-09-01", "eng_from": "2026-02-01"}
    A.write_all(C, p, datetime(2026, 11, 30, tzinfo=timezone.utc), labels, str(tmp_path), {"lead": 7})
    line = (tmp_path / "c_stage_totals.tsv").read_text().splitlines()[1].split("\t")
    assert line[0] == "Brand New (lead)" and line[1] == "7"   # HubSpot's count, not the one worked out from the snapshot


def test_non_import_funnel_is_read_from_april_2025_every_run(tmp_path):
    """The check against HubSpot counts non-import contacts from April 2025: the series behind it must cover those older months too, or a later change in them breaks the check for good."""
    import aggregate_pulls as A
    from datetime import datetime, timezone
    ms = lambda y, m, d: str(int(datetime(y, m, d, tzinfo=timezone.utc).timestamp() * 1000))  # noqa: E731
    C = {"1": {"lifecyclestage": "lead", "source_category": "Sales", "job_role_standardised": "GP", "hs_v2_date_entered_lead": ms(2025, 6, 10)},
         "2": {"lifecyclestage": "lead", "source_category": "Import", "job_role_standardised": "GP", "hs_v2_date_entered_lead": ms(2025, 6, 11)},
         "3": {"lifecyclestage": "lead", "source_category": "Sales", "job_role_standardised": "GP", "hs_v2_date_entered_lead": ms(2026, 10, 5)},
         "4": {"lifecyclestage": "lead", "source_category": "Sales", "job_role_standardised": "GP", "hs_v2_date_entered_lead": ms(2025, 3, 20)}}   # before April 2025: outside both
    labels = {"src": lambda c: "x", "has": lambda c: "y", "stl": {}}
    p = {"today": "2026-11-30", "window": "2026-11-06", "day_from": "2026-11-26", "month_from": "2026-09-01", "eng_from": "2026-02-01"}
    A.write_all(C, p, datetime(2026, 11, 30, tzinfo=timezone.utc), labels, str(tmp_path), {"lead": 4})
    total = lambda name: sum(int(line.split("\t")[-1]) for line in (tmp_path / name).read_text().splitlines()[1:] if line.count("\t") >= 2 and line.split("\t")[-1].isdigit())  # noqa: E731
    assert total("f_nr_w.tsv") == 2   # June 2025 and October 2026, not the import, not March 2025
    assert total("f_nr.tsv") == 1     # only the recent window
