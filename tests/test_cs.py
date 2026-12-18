"""Customer Success engine and sync (v3.0.0), with made-up records only (no practice data in the repository).
The checks against the owner's real exports and the calculation workbook are tests/cs_workbook_check.py, tests/cs_sync_check.py and
tests/cs_pages_smoke.py (private files, run by the release agent)."""
import json
import pathlib
import sys
from datetime import datetime, timezone

import pandas as pd
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from cs_fakes import FakeHub, FakeRest  # noqa: E402
from src import cs_sync, dashboard_sync  # noqa: E402
from src.cs import attention, datasets, figures, load, practice  # noqa: E402
from src.cs.props import SALES, GuardedHub  # noqa: E402
from src.cs.rules import NV, check_settings  # noqa: E402

SETTINGS = {"on": {k: True for k in ("notice", "renewal", "passed", "drop", "backlog", "breach", "pilotEnd", "pilotOver", "sentiment", "leaving")} | {"health": False},
            "a": {"notice": 90, "renewal": 90, "drop": 30, "backlog": 20, "pilotEnd": 30}, "b": {"drop": 40, "backlog": 30},
            "cn": [True, True, True, True, True, True, True, False], "mins": {"SAR": 50, "PIP": 30, "Other": 10}, "workday": 7.0, "minShare": 55, "review": 6,
            "rates": {"all": 0.1, "sar": 0.04, "discounts": [[20000, 0.1], [10000, 0.05]]}, "minMonths": 2}   # made-up values: the team's real ones live in Supabase


def deal(i, created, stage, practice="A10001", amount="0", fee="Yes", rtype="SAR", company="1", tat=NV, reason=NV):
    return {"Create Date": created, "ODS code": NV, "GP Practice Code": practice or NV, "Company name": f"Test Surgery {practice} (AB1 2CD)", "Report Type": rtype,
            "Turnaround time": tat, "Deal Stage": stage, "Rejection reason": reason, "Fee Paying Deal? ": fee, "Amount": amount, "Deal ID": str(i), "Company ID": company}


def deals(rows):
    return load.finish_deals(pd.DataFrame(rows))


def test_settings_are_required():
    with pytest.raises(ValueError):
        check_settings({"on": {}})
    assert check_settings(SETTINGS) is SETTINGS


def test_lalu_hub_left_out_and_credit_notes_offset():
    d = deals([deal(1, "2026-10-02 09:00", "Completed (ReportSure - Fulfilment Pipeline)", amount="100"),
               deal(2, "2026-10-03 09:00", "Completed (Lalu Hub - Financial Services)", amount="500"),
               deal(3, "2026-10-04 09:00", "Completed  (ReportSure - Credit notes)", amount="-40"),
               deal(4, "2026-10-04 10:00", "Credit note request rejected (ReportSure - Credit notes)", amount="-70")])
    a = figures.activity(d, "2026-10", "2026-11-24", SETTINGS)
    assert a["reports"] == 1                       # B2: the Lalu Hub deal is ignored; credit notes are never reports
    assert (a["gross"], a["credit_notes"], a["net"]) == (100, -40, 60)   # B3: the credit note reduces revenue; a rejected request does not


def test_finance_stage_kept_apart_from_report_status():
    d = deals([deal(1, "2026-10-02 09:00", "Invoicing Issues (ReportSure - Finance Pipeline)", amount="50")])
    assert figures.activity(d, "2026-10", "2026-11-24", SETTINGS)["completed"] == 1   # B4: still a completed report
    assert figures.invoice_counts(d) == {"Invoice issue": 1}


def test_uk_day_for_a_late_utc_deal():
    # B7: created 23:30 UTC on 31 March, which is 00:30 on 1 April in the UK (BST)
    assert load.uk_minute("2026-03-31T23:30:00Z") == "2026-04-01 00:30"


def test_shared_deal_counts_for_both_practices_once_in_totals():
    d = deals([deal(1, "2026-10-02 09:00", "Completed (ReportSure - Fulfilment Pipeline)", practice="A10001", company="1", amount="100"),
               deal(1, "2026-10-02 09:00", "Completed (ReportSure - Fulfilment Pipeline)", practice="A10002", company="2", amount="100")])
    a = figures.activity(d, "2026-10", "2026-11-24", SETTINGS)
    assert (a["reports"], a["practices"], a["gross"]) == (1, 2, 100)


def services_frame(rows):
    base = {"Service ID": "", "Name": "", "Company": "Test", "Pipeline": "eMR+ Service (Subscription)", "Pipeline Stage": "In Contract (eMR+ Service (Subscription))", "Owner": NV,
            "CSM Sentiment": NV, "Customer Engagement": NV, "Customer Health Score": NV, "Customer Health Score Status": NV, "Group Pilot": NV, "PCN Pilot Status": NV, "Pilot End Date": NV,
            load.PILOT_ENTERED: NV, "eMR+ Freemium Usage": NV, "Commercial Model": "eMR+ Subscription", "GP Operating System": NV, "Contract Start Date": NV, "Contract Renewal Date": NV,
            "Cancellation Notice Date": NV, "Date Churned": NV, "Churn Reason": NV, "Churn Reason Other Detail": NV, "GP ODS Code": "A10001", "Company ID": "1",
            "Actual Annual Contract Value (ACV)": NV, "Actual MRR Agreed": NV, "Patient List Size": NV, "Contracted Patient List Size": NV, "DD Status": NV, "Contract Renewal": NV}
    return load.finish_services(pd.DataFrame([{**base, **r} for r in rows]))


def test_pum_switch_changes_subscription_and_self_service_only():
    s = services_frame([{"Service ID": "1", "Company ID": "1", "Commercial Model": "eMR+ Subscription", "Patient List Size": "10000", "Contracted Patient List Size": "9000"},
                        {"Service ID": "2", "Company ID": "2", "Commercial Model": "GP eMR", "Patient List Size": "5000", "Contracted Patient List Size": "4000"},
                        {"Service ID": "3", "Company ID": "3", "Commercial Model": "eMR+ Freemium", "Pipeline Stage": "Freemium utilising (eMR+ Service (Freemium & PAYG))",
                         "Patient List Size": "8000", "Contracted Patient List Size": "1"}])
    p, c = figures.pum(s), figures.pum(s, True)
    assert p["total"] == 23000 and c["total"] == 9000 + 4000 + 8000   # B5: Freemium always uses the patient list size


def test_subscription_cost_uses_the_settings():
    from src.cs.rules import sub_cost
    assert sub_cost(12000, SETTINGS) == round(12000 * 0.1 * 0.95)
    assert sub_cost(12000, SETTINGS, "SAR only") == round(12000 * 0.04 * 0.95)
    assert sub_cost(None, SETTINGS) is None


def test_profile_is_the_practice_own():
    d = deals([deal(i, f"2026-{m:02d}-1{i % 9} 10:00", "Completed (ReportSure - Fulfilment Pipeline)", amount="40", rtype="SAR" if i % 2 else "DWP- PIP") for i, m in
               [(k, 9 + k % 2) for k in range(1, 9)]] + [deal(99, "2026-10-20 10:00", "Rejected (ReportSure - Fulfilment Pipeline)", reason="Duplicate Request")])
    s = services_frame([{"Service ID": "1", "Patient List Size": "12000", "Contract Start Date": "2026-06-01", "Actual MRR Agreed": "1000", "Actual Annual Contract Value (ACV)": "12000"}])
    cur = attention.current_services(s)
    p = practice.profile(d, s, "A10001", "2026-11-24", ["2026-09", "2026-10"], SETTINGS, d["created"].max(), cur)
    assert p["code"] == "A10001" and p["name"] == "Test Surgery A10001" and p["key"] == "all"
    assert p["feeYes"] == [4, 5]      # the fee-paying reports of each month, shown beside the share on a freemium profile
    assert p["tot"] == [4, 5] and p["rej"] == [0, 1] and p["rejR"] == {"Duplicate Request": 1}
    assert p["subAll"] == round(12000 * 0.1 * 0.95) and p["cover"]["oct"] == round(160 / 1000 * 100)
    sep, octo = p["byM"]
    assert sum(sep["octTypes"].values()) == 4 and sum(octo["octTypes"].values()) == 5 and sep["rejR"] == {} and octo["rejR"] == {"Duplicate Request": 1}   # each month has its own report types and rejection reasons
    assert octo["octTypes"] == p["octTypes"] and octo["rejR"] == p["rejR"] and octo["feeSub"] == p["feeSub"]                                              # the latest month is the one the page showed before
    assert sep["octTypes"] != octo["octTypes"] or sep["octCompTypes"] != octo["octCompTypes"]


def test_guarded_hub_refuses_anything_off_the_allowlist():
    hub = FakeHub({"0-162": {}, "deals": {}}, {}, {}, "1")
    sales = GuardedHub(hub, "sales")
    with pytest.raises(PermissionError):
        sales.call("GET", "/crm/v3/objects/0-162", params={"properties": "hs_name,notes_last_contacted"})   # not on the list
    with pytest.raises(PermissionError):
        sales.call("POST", "/crm/v3/objects/contacts/batch/read", json={"inputs": [], "properties": ["email", "date_of_birth"]})   # contacts: name, email, phone only
    with pytest.raises(PermissionError):
        sales.allow_stage_props(["hs_v2_date_entered_1", "notes_last_contacted"])                          # only stage dates and times
    with pytest.raises(PermissionError):
        sales.call("POST", "/crm/v3/objects/tasks/search", json={"properties": ["hs_task_subject", "hs_attachment_ids"]})   # no attachments
    with pytest.raises(PermissionError):
        sales.call("PATCH", "/crm/v3/objects/0-162/1", json={})                                            # never writes
    with pytest.raises(PermissionError):
        sales.call("POST", "/crm/v4/associations/0-162/notes/batch/read", json={"inputs": []})             # no notes, emails or files
    ops = GuardedHub(hub, "ops", {"deal": {"stage": "dealstage"}, "company": {"name": "name"}})
    with pytest.raises(PermissionError):
        ops.call("POST", "/crm/v3/objects/deals/search", json={"properties": ["dealname"]})                  # report deal names are not read
    with pytest.raises(PermissionError):
        ops.call("POST", "/crm/v3/objects/contacts/batch/read", json={"inputs": [], "properties": ["email"]})   # no contacts from the ops portal
    sales.call("GET", "/crm/v3/objects/0-162", params={"properties": ",".join(SALES["service"].values()), "associations": "companies"})


def made_up_portals():
    """Two practices, a Lalu Hub deal, a credit note; services in the sales portal."""
    dl = {"28557963": {"label": "ReportSure - Fulfilment Pipeline", "stages": {"s1": "Completed", "s2": "In progress"}}, "17257209": {"label": "ReportSure - Credit notes", "stages": {"c1": "Completed "}},
          "P3": {"label": "Lalu Hub - Financial Services", "stages": {"h1": "Completed"}},
          "28525712": {"label": "ReportSure - Commencement Pipeline", "stages": {"n1": "New Form Submission"}}, "28551239": {"label": "ReportSure - Finance Pipeline", "stages": {"f1": "Invoiced"}},
          "92726319": {"label": "ReportSure - High Priority Pipeline", "stages": {"u1": "Urgent TPP Processing"}}, "28527533": {"label": "ReportSure - Clinical Pipeline", "stages": {"k1": "Clinician Assigned"}},
          "999": {"label": "Bupa Case Pipeline", "stages": {"b1": "Open"}}}
    pls = [{"id": k, "label": v["label"], "stages": [{"id": i, "label": label} for i, label in v["stages"].items()]} for k, v in dl.items()]
    mk = lambda i, created, stage, pl, amount, co, rt="SAR", fee="Yes": {"properties": {"createdate": created, "dealstage": stage, "pipeline": pl, "amount": amount, "report_type": rt,   # noqa: E731
                                                                                       "turnaround_time": "864000000", "rejection_reason": None, "fee_paying_deal_": fee, "hs_lastmodifieddate": created},
                                                                        "assoc": {"companies": [co]}}
    ds = {"1": mk(1, "2026-09-10T09:00:00.000Z", "s1", "28557963", "40", "c1"), "2": mk(2, "2026-10-10T09:00:00.000Z", "s1", "28557963", "50", "c1"),
          "3": mk(3, "2026-10-11T09:00:00.000Z", "s2", "28557963", "0", "c2", "DWP- PIP", "No"), "4": mk(4, "2026-10-12T09:00:00.000Z", "c1", "17257209", "-20", "c1"),
          "5": mk(5, "2026-10-12T09:00:00.000Z", "h1", "P3", "900", "c2"), "6": mk(6, "2026-11-01T09:00:00.000Z", "s2", "28557963", "0", "c2")}
    oc = {"c1": {"properties": {"name": "Test One (AB1 2CD)", "gp_practice_code": "A10001", "ods_code": None}}, "c2": {"properties": {"name": "Test Two", "gp_practice_code": "A10002", "ods_code": None}}}
    ops = FakeHub({"deals": ds, "companies": oc},
                  {"deals": [{"name": "report_type", "label": "Report Type", "options": []}, {"name": "turnaround_time", "label": "Turnaround time"}, {"name": "rejection_reason", "label": "Rejection reason", "options": []},
                             {"name": "fee_paying_deal_", "label": "Fee Paying Deal?", "options": []}],
                   "companies": [{"name": "gp_practice_code", "label": "GP Practice Code"}, {"name": "ods_code", "label": "ODS code"}]}, {"deals": pls}, "111")
    S = SALES["service"]
    sv = {"s1": {"properties": {S["name"]: "Test One service", S["company"]: "Test One", S["pipeline"]: "SP", S["stage"]: "st1", S["commercial_model"]: "eMR+ Subscription",
                                S["list_size"]: "12000", S["contract_start"]: "2026-06-01", S["mrr"]: "1000", S["acv"]: "12000"}, "assoc": {"companies": ["sc1"]}},
          "s2": {"properties": {S["name"]: "Test Two service", S["company"]: "Test Two", S["pipeline"]: "FP", S["stage"]: "st2", S["commercial_model"]: "eMR+ Freemium",
                                S["list_size"]: "8000", S["freemium_usage"]: "Significantly breaching contract"}, "assoc": {"companies": ["sc2"]}}}
    sc = {"sc1": {"properties": {"name": "Test One", "partner_organisation_code": "A10001", "current_subscription": "ReportSure – MS – All reports", "hs_lastmodifieddate": "2026-11-01T00:00:00.000Z"}},
          "sc2": {"properties": {"name": "Test Two", "partner_organisation_code": "A10002", "current_subscription": "ReportSure Freemium", "hs_lastmodifieddate": "2026-11-01T00:00:00.000Z"}}}
    sc["sc3"] = {"properties": {"name": "Test Three Surgery"}}
    tk = {"t1": {"properties": {"hs_task_subject": "Test One - eMR+ - Subscription - IN CONTRACT - Month 7 Check-in", "hs_task_body": "Check in.<br>Name: Hazel<br>Practice: Some Other Practice",
                                "hs_task_status": "NOT_STARTED", "hs_task_type": "CALL", "hs_task_priority": "HIGH", "hubspot_owner_id": "o1",
                                "hs_timestamp": "2026-07-01T08:00:00Z", "hs_createdate": "2026-06-20T10:00:00Z", "hs_object_source_detail_1": "UM | In Contract Success Flow",
                                "hs_lastmodifieddate": "2026-06-20T10:00:00Z"}, "assoc": {"contacts": ["k1"], "companies": ["sc1"]}},
          "t2": {"properties": {"hs_task_subject": "Someone else's task", "hs_task_status": "COMPLETED", "hubspot_owner_id": "o2", "hs_createdate": "2026-06-20T10:00:00Z"}}}
    kc = {"k1": {"properties": {"firstname": "Sam", "lastname": "Staff", "email": "sam@example.nhs.uk", "phone": "01234 000000"}}}
    cv = {"v1": {"properties": {"dealname": "Test Three Surgery", "pipeline": "CV", "dealstage": "33", "hubspot_owner_id": "o2", "commercial_model": "Subscription",
                                "dealtype": "Existing Business - Freemium", "amount": "617.9", "createdate": "2026-10-26T10:48:16.576Z", "closedate": "2026-11-26T15:01:03.107Z",
                                "contract_signed_date": "2026-11-26", "contracted_patient_list_size": "8350", "term_length_years": "2", "days_to_close": "31",
                                "hs_is_open_count": "0", "hs_deal_stage_probability": "1", "hs_v2_cumulative_time_in_31": "691018504", "hs_v2_date_entered_32": "2026-11-25T08:59:09.649Z",
                                "hs_v2_date_entered_33": "2026-11-26T15:01:03.107Z"}, "assoc": {"contacts": ["k1"], "companies": ["sc3"]}},
          "v2": {"properties": {"dealname": "Not a conversion", "pipeline": "default", "dealstage": "x", "createdate": "2026-10-26T10:48:16.576Z"}}}
    opt = lambda n, o: {"name": n, "label": n, "options": [{"value": k, "label": v} for k, v in o.items()]}   # noqa: E731
    sales = FakeHub({"0-162": sv, "companies": sc, "tasks": tk, "contacts": kc, "deals": cv}, {"0-162": [{"name": S["pilot_entered"], "label": 'Date entered "Within 90 day Pilot (eMR+ Service (Subscription))"'}]},
                    {"0-162": [{"id": "SP", "label": "eMR+ Service (Subscription)", "stages": [{"id": "st1", "label": "In Contract"}]},
                               {"id": "FP", "label": "eMR+ Service (Freemium & PAYG)", "stages": [{"id": "st2", "label": "Freemium utilising"}]}],
                     "deals": [{"id": "CV", "label": "Conversion (CS) Pipeline", "stages": [{"id": s, "label": label} for s, label in
                                                                                       (("31", "Awaiting Conversion Decision"), ("32", "Contract Sent"), ("33", "Closed Won"), ("34", "Closed Lost"))]}]},
                    "222", owners=[{"id": "o1", "firstName": "Casey", "lastName": "Example", "teams": [{"id": "9", "name": "Customer Success", "primary": True}]},
                            {"id": "o2", "firstName": "Robin", "lastName": "Example", "teams": [{"id": "8", "name": "UM", "primary": True}]}])
    sales.p["tasks"] = [opt("hs_task_status", {"NOT_STARTED": "Not Started", "COMPLETED": "Completed"}), opt("hs_task_type", {"CALL": "Call"}), opt("hs_task_priority", {"HIGH": "High"})]
    sales.p["deals"] = [opt("commercial_model", {"Subscription": "ReportSure - MS - All Reports"}), opt("dealtype", {"Existing Business - Freemium": "Existing Business - Freemium"})]
    return ops, sales


def run_sync(rest, ops, sales, now):
    import src.cs.pull as P

    def guard(m):
        return GuardedHub(ops, "ops", m)
    return dashboard_sync.run(rest, lambda r, mode, state, run_id: P.pull(r, mode, dict(state, dashboard="cs_shadow"), run_id, GuardedHub(ops, "ops"), GuardedHub(sales, "sales"), now=now, guard=guard),
                              lambda r, mode: cs_sync.build(r, mode, "cs_shadow", now=now), lambda ds, tgt: cs_sync.publish(ds, tgt, rest), dashboard="cs_shadow", env={}, now=now, post=lambda t: None, publish_on=True)


def test_sync_end_to_end_publishes_every_practice_and_ignores_lalu_hub():
    ops, sales = made_up_portals()
    rest = FakeRest({"dashboard_sync_state": [{"dashboard": "cs_shadow", "last_cut": None, "last_full_at": None}],
                     "dashboard_datasets": [{"dashboard": "cs", "name": "settings", "version": 1, "payload": SETTINGS}, {"dashboard": "cs", "name": "_dc", "version": 1, "payload": {"pages": {}, "version": 2}}]})
    now = datetime(2026, 11, 24, 8, 0, tzinfo=timezone.utc)
    out = run_sync(rest, ops, sales, now)
    assert out["status"] == "ok", out
    pub = {r["name"]: r["payload"] for r in rest.t["dashboard_datasets"] if r["dashboard"] == "cs_shadow"}
    assert {"meta", "overview", "practices", "conversion", "p_A10001", "p_A10002"} <= set(pub)
    assert pub["meta"]["month"] == "2026-10"
    mo = pub["monthly"]["by"]["2026-10"]                                       # the Period dropdown's figures for the latest month agree with the overview
    assert mo["c"]["monthReports"] == 2 and mo["c"]["net"] == 30 and mo["kpis"][0]["value"] == pub["overview"]["kpis"][0]["value"]
    ov = pub["overview"]["kpis"]                                               # Overview tiles: reports and practices side by side first, the pilot tile with its health statuses last
    assert len(ov) == 8 and ov[0]["pair"][1] == "Reports submitted" and ov[0]["pair"][3] == "Practices sending" and ov[-1]["label"] == "In the 90-day pilot"
    pil = pub["overview"]["pilots"]
    assert [g["l"] for g in ov[-1]["segList"]] == ["Healthy", "Neutral", "At-Risk"]      # the same three chips as the Customer health tile; the services with no score are counted in the line under the tile
    chips = sum(int(g["n"]) for g in ov[-1]["segList"])
    unscored = sum(1 for r in pil if r["sent"] not in ("Healthy", "Neutral", "At-Risk", "Evangelist"))
    assert chips + unscored == int(ov[-1]["value"]) and (f"{unscored} not scored" in ov[-1]["sub"] if unscored else "not scored" not in ov[-1]["sub"])   # counts unchanged: chips and "not scored" add up to the tile and the Pilots table
    assert len(mo["kpis"]) == 5 and mo["kpis"][0]["label"] == "Reports and practices"                       # the Period dropdown swaps the five Period tiles
    assert pub["monthly"]["months"][0] >= "2025-11" and len(pub["monthly"]["months"]) <= 13                 # only the 13 months of the sync window
    assert pub["monthly"]["months"][-1] == "2026-11" and pub["monthly"]["by"]["2026-11"]["meta"]["partial"]    # the month in progress is listed, to date
    assert pub["overview"]["top"] == [t for t in pub["overview"]["top"] if t["code"] != "No code"] and "topOther" in pub["overview"]
    assert pub["overview"]["counts_of"]["monthReports"] == 2                    # Lalu Hub's deal is not a report
    assert pub["overview"]["counts_of"]["net"] == 50 - 20                       # credit note offsets revenue
    assert pub["p_A10001"]["name"] == "Test One" and pub["p_A10002"]["name"] == "Test Two"
    assert pub["p_A10001"]["tot"][-1] == 1 and pub["p_A10002"]["tot"][-1] == 1
    assert pub["p_A10002"]["key"] == "free" and pub["p_A10001"]["key"] == "all"
    assert all(len(pub["p_A10001"][k]) == len(pub["p_A10001"]["tot"]) for k in ("ytdTatA", "ytdTatF", "ytdTatN")) and "sources" not in pub["p_A10001"]      # year-to-date turnaround for every month; a practice whose ops company matches has no recorded-under line
    assert "noListSize" in pub["conversion"] and isinstance(pub["conversion"]["noListSize"], int)      # the conversion dataset keeps every key (a comment once swallowed this one)
    assert all(c["agree"] for c in rest.t["dashboard_sync_runs"][-1]["checks"])
    assert not any("/contacts" in p or "/notes" in p for _, p, _ in ops.log)
    assert not any("/notes" in p or "/emails" in p for _, p, _ in sales.log)
    # Tasks: only those of the HubSpot team Customer Success, with the contact's details; Conversion pipeline: only its own deals
    tasks = pub["tasks"]["tasks"]
    assert [t["id"] for t in tasks] == ["t1"] and tasks[0]["practice"] == "Test One" and tasks[0]["email"] == "sam@example.nhs.uk" and tasks[0]["contact"] != "Hazel"   # the practice is the one its company link gives (the profile rule); the notes' "Practice:" and "Name:" lines are not read
    assert tasks[0]["due"] == "2026-07-01T09:00:00" and tasks[0]["priority"] == "High" and tasks[0]["open"] and tasks[0]["flow"] == "In-contract success flow"
    dl = pub["pipeline"]["deals"]
    assert [d["id"] for d in dl] == ["v1"] and dl[0]["stage"] == "Closed Won" and dl[0]["company"] == "Test Three Surgery" and dl[0]["contacts"] == "Sam Staff"
    assert dl[0]["model"] == "Managed service · All reports" and dl[0]["hConfirmed"] == 191.9 and dl[0]["won"] == "2026-11-26" and dl[0]["sentAt"] == "2026-11-25"
    assert pub["tasks"]["synced"].startswith("2026-11-24")
    # a practice that leaves the list loses its profile row on the next run
    del sales.o["0-162"]["s2"], ops.o["deals"]["3"], ops.o["deals"]["5"], ops.o["deals"]["6"]
    run_sync(rest, ops, sales, now)
    pub = {r["name"] for r in rest.t["dashboard_datasets"] if r["dashboard"] == "cs_shadow"}
    assert "p_A10002" not in pub and "p_A10001" in pub


def test_sync_without_settings_publishes_nothing():
    ops, sales = made_up_portals()
    rest = FakeRest({"dashboard_sync_state": [{"dashboard": "cs_shadow"}], "dashboard_datasets": []})
    out = run_sync(rest, ops, sales, datetime(2026, 11, 24, 8, 0, tzinfo=timezone.utc))
    assert out["status"] == "failed" and "settings" in out["error"]
    assert not [r for r in rest.t.get("dashboard_datasets", []) if r["dashboard"] == "cs_shadow"]


def test_no_customer_success_team_in_hubspot_stops_the_run():
    ops, sales = made_up_portals()
    for o in sales.own:
        o["teams"] = []
    rest = FakeRest({"dashboard_sync_state": [{"dashboard": "cs_shadow"}], "dashboard_datasets": [{"dashboard": "cs", "name": "settings", "version": 1, "payload": SETTINGS}]})
    out = run_sync(rest, ops, sales, datetime(2026, 11, 24, 8, 0, tzinfo=timezone.utc))
    assert out["status"] == "failed" and "Customer Success" in out["error"]
    assert not [r for r in rest.t.get("dashboard_datasets", []) if r["dashboard"] == "cs_shadow"]


def test_datasets_carry_no_contact_or_patient_fields():
    ops, sales = made_up_portals()
    rest = FakeRest({"dashboard_sync_state": [{"dashboard": "cs_shadow"}], "dashboard_datasets": [{"dashboard": "cs", "name": "settings", "version": 1, "payload": SETTINGS}]})
    run_sync(rest, ops, sales, datetime(2026, 11, 24, 8, 0, tzinfo=timezone.utc))
    blob = json.dumps([r["payload"] for r in rest.t["dashboard_datasets"] if r["name"] not in ("tasks", "pipeline")]).lower()   # those two name practice staff
    for word in ("dealname", "email", "date of birth", "nhs number", "firstname"):
        assert word not in blob


def test_bundle_binder_refuses_design_figures():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
    import cs_bind
    with pytest.raises(AssertionError):
        cs_bind.check_no_figures({"Main": {"tpl": "<b>1,234</b>", "script": ""}}, ["1,234"])
    cs_bind.check_no_figures({"Main": {"tpl": "<b>{{tx.reports}}</b>", "script": ""}}, ["1,234"])


def test_datasets_period_is_last_complete_month():
    d = deals([deal(1, "2026-11-02 09:00", "Completed (ReportSure - Fulfilment Pipeline)"), deal(2, "2026-10-02 09:00", "Completed (ReportSure - Fulfilment Pipeline)")])
    assert datasets.period(d, "2026-11-24")["month"] == "2026-10"
    d = deals([deal(1, "2026-11-30 23:00", "Completed (ReportSure - Fulfilment Pipeline)")])
    assert datasets.period(d, "2026-12-01")["month"] == "2026-11"


def test_old_open_reports_reach_the_open_figures_and_nothing_else():
    """A report older than the window that is still in progress counts in the open figures (and the Backlog count); a closed old one is dropped; no monthly figure changes."""
    ops, sales = made_up_portals()
    rest = FakeRest({"dashboard_sync_state": [{"dashboard": "cs_shadow", "last_cut": None, "last_full_at": None}],
                     "dashboard_datasets": [{"dashboard": "cs", "name": "settings", "version": 1, "payload": SETTINGS}, {"dashboard": "cs", "name": "_dc", "version": 1, "payload": {"pages": {}, "version": 2}}]})
    now = datetime(2026, 11, 24, 8, 0, tzinfo=timezone.utc)
    base = run_sync(rest, ops, sales, now)
    assert base["status"] == "ok", base
    before = {r["name"]: r["payload"] for r in rest.t["dashboard_datasets"] if r["dashboard"] == "cs_shadow"}
    mk = lambda created, stage: {"properties": {"createdate": created, "dealstage": stage, "pipeline": "28557963", "amount": "0", "report_type": "SAR", "turnaround_time": "864000000",   # noqa: E731
                                                "rejection_reason": None, "fee_paying_deal_": "Yes", "hs_lastmodifieddate": "2026-11-23T09:00:00.000Z"}, "assoc": {"companies": ["c1"]}}
    ops.o["deals"]["7"] = mk("2024-03-05T09:00:00.000Z", "s2")   # old and still in progress
    ops.o["deals"]["8"] = mk("2024-03-06T09:00:00.000Z", "s1")   # old and completed
    rest.t["dashboard_sync_state"][0]["last_full_at"] = None
    out = run_sync(rest, ops, sales, now.replace(hour=9))
    assert out["status"] == "ok", out
    checks = rest.t["dashboard_sync_runs"][-1]["checks"]
    assert all(c["agree"] for c in checks) and any(c["name"].startswith("Reports still in progress") and c["hubspot"] == 1 == c["dashboard"] for c in checks)
    ids = {r["id"] for r in rest.t["dashboard_sync_snapshot"] if r["dashboard"] == "cs_shadow" and r["kind"] == "report_deal"}
    assert "7" in ids and "8" not in ids
    after = {r["name"]: r["payload"] for r in rest.t["dashboard_datasets"] if r["dashboard"] == "cs_shadow"}
    assert after["overview"]["counts_of"]["monthReports"] == before["overview"]["counts_of"]["monthReports"]
    assert after["overview"]["vol"] == before["overview"]["vol"] and after["overview"]["counts_of"]["net"] == before["overview"]["counts_of"]["net"]
    assert after["p_A10001"]["openN"] == before["p_A10001"]["openN"] + 1 and after["p_A10001"]["tot"] == before["p_A10001"]["tot"]
    # it closes: the next daily run drops it
    ops.o["deals"]["7"]["properties"].update(dealstage="s1", hs_lastmodifieddate="2026-11-24T09:30:00.000Z")
    run_sync(rest, ops, sales, now.replace(hour=10))
    ids = {r["id"] for r in rest.t["dashboard_sync_snapshot"] if r["dashboard"] == "cs_shadow" and r["kind"] == "report_deal"}
    assert "7" not in ids


def test_only_the_fixed_reportsure_pipelines_are_read_and_stored():
    ops, sales = made_up_portals()
    rest = FakeRest({"dashboard_sync_state": [{"dashboard": "cs_shadow", "last_cut": None, "last_full_at": None}],
                     "dashboard_datasets": [{"dashboard": "cs", "name": "settings", "version": 1, "payload": SETTINGS}, {"dashboard": "cs", "name": "_dc", "version": 1, "payload": {"pages": {}, "version": 2}}]})
    ops.o["deals"]["70"] = {"properties": {"createdate": "2026-10-05T09:00:00.000Z", "dealstage": "b1", "pipeline": "999", "amount": "10", "hs_lastmodifieddate": "2026-10-05T09:00:00.000Z"}, "assoc": {"companies": ["c1"]}}
    now = datetime(2026, 11, 24, 8, 0, tzinfo=timezone.utc)
    assert run_sync(rest, ops, sales, now)["status"] == "ok"
    snap = lambda: {r["id"]: r["props"] for r in rest.t["dashboard_sync_snapshot"] if r["dashboard"] == "cs_shadow" and r["kind"] == "report_deal"}   # noqa: E731
    assert "70" not in snap() and "1" in snap() and "5" not in snap()          # Bupa and Lalu Hub are not read
    # a deal of another pipeline stored by an earlier version is removed by the next daily run
    rest.t["dashboard_sync_snapshot"].append({"dashboard": "cs_shadow", "kind": "report_deal", "id": "71", "props": {"createdate": "2026-10-05T09:00:00.000Z", "pipeline": "999", "dealstage": "b1"}})
    assert run_sync(rest, ops, sales, now.replace(hour=9))["status"] == "ok"
    assert "71" not in snap()


def test_a_missing_customer_success_pipeline_stops_the_run():
    ops, sales = made_up_portals()
    ops.pl["deals"] = [p for p in ops.pl["deals"] if p["id"] != "28527533"]
    rest = FakeRest({"dashboard_sync_state": [{"dashboard": "cs_shadow", "last_cut": None, "last_full_at": None}],
                     "dashboard_datasets": [{"dashboard": "cs", "name": "settings", "version": 1, "payload": SETTINGS}, {"dashboard": "cs", "name": "_dc", "version": 1, "payload": {"pages": {}, "version": 2}}]})
    out = run_sync(rest, ops, sales, datetime(2026, 11, 24, 8, 0, tzinfo=timezone.utc))
    assert out["status"] == "failed" and "28527533" in out["error"]


def test_old_process_archived_is_a_closed_stage():
    from src.cs.rules import bucket
    assert bucket("Old Process - Archived (ReportSure - Commencement Pipeline)", "ReportSure - Commencement Pipeline") == "out"
    assert bucket("New Form Submission (ReportSure - Commencement Pipeline)", "ReportSure - Commencement Pipeline") == "in_progress"


def test_month_chart_takes_any_number_of_months():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
    import cs_bind
    grid = "display: grid; grid-template-columns: repeat(10, minmax(0, 1fr)); gap: 10px"
    tpl = "<p>other: " + grid + "</p><h2>Reports submitted by month, all practices</h2><div style=\"" + grid + "\"></div><div style=\"" + grid + "\"></div>"
    out = cs_bind.fit_month_chart(tpl)
    assert out.count("repeat(10") == 1 and out.count("grid-auto-flow: column") == 2   # the two chart grids change, an earlier grid does not
    with pytest.raises(AssertionError):
        cs_bind.fit_month_chart("<h2>Reports submitted by month</h2>" + grid)


def test_overview_pills_report_columns_and_csv_are_wired():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
    import cs_bind
    pill = '<button type="button" style="height: 32px; padding: 0 12px; border-radius: 999px; border: 1px solid #E3E8EF; background: #FFFFFF; color: #3D4752; font: inherit; font-size: 13px">%s</button>\n'
    pills = "".join(pill % n for n in ("All", "Notice date soon", "Volume drop", "Backlog", "Breaching freemium", "Pilot", "CSM sentiment"))
    out = cs_bind.wire_attention_filters("<div>" + pills + '<a href="Settings.dc.html">Edit reasons</a></div>')
    assert "{{attnFilters}}" in out and "{{f.pick}}" in out and "Volume drop" not in out and "Edit reasons" in out
    with pytest.raises(AssertionError):
        cs_bind.wire_attention_filters("<div></div>")
    hdr = '<span style="text-align: right">Oct</span><span style="text-align: right">vs Sep</span>'
    assert "{{tx.curShort}}" in cs_bind.label_report_type_columns(hdr) and "Sep" not in cs_bind.label_report_type_columns(hdr)
    with pytest.raises(AssertionError):
        cs_bind.label_report_type_columns("<p></p>")
    link = '<a href="https://app.hubspot.com" class="cs-dl" style="height: 44px; text-decoration: none">Download table (CSV)</a>'
    tail = "showMoreRows: function () { self.setState({ limit: st.limit + 25 }); }"
    tpl, script = cs_bind.wire_practice_csv("<div>" + link + "</div>", "x = { " + tail + " }")
    assert "app.hubspot.com" not in tpl and "{{downloadCsv}}" in tpl and "downloadCsv: function" in script and "Blob" in script
    with pytest.raises(AssertionError):
        cs_bind.wire_practice_csv("<div></div>", "")


def test_overview_names_every_month_in_the_past_renewals_note():
    main = (pathlib.Path(__file__).resolve().parent.parent / "tools" / "cs_pages" / "Main.js").read_text()
    assert "MONTH_NAMES[Number(k.slice(5, 7)) - 1]" in main and "toLocaleString('en-GB', { month: 'short' })" not in main   # en-GB says 'Sept', which printed "undefined"


def test_profile_empty_values_read_as_dashes():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
    import cs_bind
    pages = {pg: {"script": " ".join(old for old, _ in pairs)} for pg, pairs in cs_bind.PROFILE_FIXES.items()}
    cs_bind.fix_profile_figures(pages)
    assert "(oct ?" in pages["Portfolio"]["script"] and "P.notice ||" in pages["Account"]["script"] and "cv.nonfee === null" in pages["Finance"]["script"]
    with pytest.raises(AssertionError):
        cs_bind.fix_profile_figures({"Portfolio": {"script": ""}, "Account": {"script": ""}, "Finance": {"script": ""}})


def test_notice_date_after_renewal_date_is_a_data_quality_issue():
    import pandas as pd
    from src.cs import attention
    live = pd.DataFrame({"Service ID": ["1", "2", "3"], "Company": ["A", "B", ""], "Name": ["a", "b", "c"],
                         "Cancellation Notice Date _d": pd.to_datetime(["2027-08-07", "2026-10-01", None]),
                         "Contract Renewal Date _d": pd.to_datetime(["2026-12-16", "2026-12-16", "2026-12-16"])})
    rows = attention.notice_after_renewal(live)
    assert len(rows) == 1 and rows[0][0] == "1" and "7 Aug 2027" in rows[0][2] and "16 Dec 2026" in rows[0][2]   # only the service whose notice date is after its renewal date


def test_period_dropdown_other_senders_and_month_aware_practices_are_wired():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
    import cs_bind
    sel = '<select id="ov-period" style="height: 36px"><option>{{tx.period}}</option></select>'
    out = cs_bind.bind_period_select("<label>" + sel + "</label>")
    assert "{{periodOpts}}" in out and "{{onPeriod}}" in out and 'value="{{selectedPeriod}}"' in out and "{{tx.period}}" not in out
    with pytest.raises(AssertionError):
        cs_bind.bind_period_select("<div></div>")
    card = '<section aria-label="Practices by volume"><table><tfoot><tr></tr></tfoot></table></div></section>'
    tpl = '<template data-sc="if" value="{{tReports}}">' + card.replace("</table></div>", "</table>\n</div>") + "</template>"
    out = cs_bind.add_other_senders(tpl)
    assert out.index("Practices by volume") < out.index('aria-label="Other senders"') < out.rindex("</template>") and "{{topOther}}" in out
    head = "renderVals() {\n  const self = this;\n  const st = this.state;"
    script = cs_bind.month_aware_practices("x\n" + head + "\n  y; chgL: chg === null ? 1 : 2")
    assert "window.CS.month" in script and "var PRACTICES" in script and "chgL: NOPREV ?" in script
    with pytest.raises(AssertionError):
        cs_bind.month_aware_practices("nothing")


def test_monthly_figures_cover_every_month_with_a_comparison_where_there_is_one():
    from src.cs import datasets
    rows = [deal(i, f"2026-{m:02d}-10 09:00", "Completed (ReportSure - Fulfilment Pipeline)", practice=("A10001" if i % 2 else None), company=str(1 + i % 2)) for i, m in enumerate([9, 10, 10, 11], 1)]
    rows.append(deal(9, "2024-01-10 09:00", "New Form Submission (ReportSure - Commencement Pipeline)", practice="A10001"))   # an old report still open: not a month of the window
    d = deals(rows)
    s = pd.DataFrame()
    assert datasets.top_senders(figures.reports(d), "2026-10", "2026-09")[0]["code"] == "No code"        # reports with no practice code are listed apart
    assert all(t["code"] != "No code" for t in datasets.top_practices(d, None, figures.reports(d), "2026-10", "2026-09", SETTINGS))
    assert s.empty


def _svc(model="eMR+ Subscription", stage="In Contract", start="2026-01-15", acv=15574.0):
    return pd.Series({"Service ID": "s1", "Commercial Model": model, "stage": stage, "acv": acv, "Contract Start Date _d": pd.Timestamp(start), "Contract Renewal Date _d": pd.Timestamp("2027-01-14"),
                      "Cancellation Notice Date _d": pd.NaT, "CSM Sentiment": "Healthy"})


TIERS = [{"tier": 1, "threshold": 25000, "route": "practice"}, {"tier": 2, "threshold": 15000, "route": "practice"}, {"tier": 3, "threshold": 0, "route": "practice"}]


def _gp(now=28329, contracted=25957, **kw):
    return {"ods_code": "A10001", "total_patients": now, "hubspot_customer": True, "hubspot_contracted_arr": 15574.0, "hubspot_contract_terms": {"contracted": contracted}, "hubspot_list_size": None} | kw


def test_expansion_review_follows_the_signed_size_the_waiting_months_and_the_tiers():
    from src.cs import expansion
    prm = expansion.params(SETTINGS)
    assert (prm["pct"], prm["months"]) == (5.0, 3)                                      # the defaults until the settings carry their own
    r = expansion.build({"A10001": _svc()}, {"A10001": _gp()}, TIERS, SETTINGS, "2026-12-07", {"A10001": "Test One"})
    row = r["rows"][0]
    assert row["pct"] == 9.1 and row["diff"] == 2372 and row["tb"] == "T1" and row["tn"] == "T1" and row["status"] == "due" and row["from"] == "2026-04-15"   # the pasted example: +2,372 (+9.1%)
    assert row["uplift"] and row["uplift"] > 0 and r["counts"]["due"] == 1 and r["counts"]["over"] == 1
    atlas_date = expansion.build({"A10001": _svc(start="2026-01-15")}, {"A10001": _gp(hubspot_contract_start="2026-11-01")}, TIERS, SETTINGS, "2026-12-07", {})["rows"][0]
    assert atlas_date["status"] == "waiting" and atlas_date["from"] == "2027-02-01"        # Atlas's contract start wins over the service's own date
    young = expansion.build({"A10001": _svc(start="2026-11-01")}, {"A10001": _gp()}, TIERS, SETTINGS, "2026-12-07", {})["rows"][0]
    assert young["status"] == "waiting" and young["from"] == "2027-02-01"        # raised only 3 months after the contract start
    assert expansion.build({"A10001": _svc()}, {"A10001": _gp(now=26000)}, TIERS, SETTINGS, "2026-12-07", {})["rows"] == []   # under 5%
    moved = expansion.build({"A10001": _svc()}, {"A10001": _gp(now=26500, contracted=14000)}, TIERS, SETTINGS, "2026-12-07", {})["rows"][0]
    assert moved["moved"] and (moved["tb"], moved["tn"]) == ("T3", "T1")
    custom = dict(SETTINGS, expand={"pct": 10, "months": 6})
    assert expansion.build({"A10001": _svc()}, {"A10001": _gp()}, TIERS, custom, "2026-12-07", {})["rows"] == []            # 9.1% is under a 10% setting


def test_expansion_leaves_out_pilots_freemium_and_customers_without_a_contracted_size():
    from src.cs import expansion
    for svc in (_svc(stage="Within 90 day Pilot"), _svc(model="eMR+ Freemium", stage="Freemium utilising"), _svc(stage="Churned")):
        assert expansion.build({"A10001": svc}, {"A10001": _gp()}, TIERS, SETTINGS, "2026-12-07", {})["counts"]["customers"] == 0
    r = expansion.build({"A10001": _svc()}, {"A10001": _gp(contracted=None, hubspot_list_size=20000)}, TIERS, SETTINGS, "2026-12-07", {"A10001": "Test One"})
    assert r["rows"] == [] and r["gaps"][0][1] == "Test One" and r["counts"]["gaps"] == 1                                     # the company's list size is not a contracted figure


def test_renewed_service_left_live_beside_the_current_one_is_listed_apart():
    from src.cs import attention
    live = pd.DataFrame({"Service ID": ["1", "2", "3", "4"], "Company ID": ["c1", "c1", "c2", "c2"], "Company": ["A", "A", "B", "B"], "Name": ["a old", "a now", "b one", "b two"],
                         "Commercial Model": ["", "eMR+ Subscription", "", ""], "acv": [3720.0, 3720.0, 100.0, 100.0],
                         "Contract Start Date _d": pd.to_datetime(["2025-08-12", "2026-08-12", "2025-01-01", "2025-02-01"])})
    pairs = attention.renewal_leftovers(live)
    assert [(o["Service ID"], c["Service ID"]) for o, c in pairs] == [("1", "2")]      # company B has no current service marked: left to the 'Commercial model missing' check
    live["Pipeline"] = ["Sub", "Sub", "Sub", "Sub"]
    assert [(o["Service ID"], c["Service ID"]) for o, c in attention.renewal_leftovers(live)] == [("1", "2")]   # the same pipeline: a renewal's leftover
    live["Pipeline"] = [attention.FREEMIUM_PIPE, "Sub", "Sub", "Sub"]
    assert attention.renewal_leftovers(live) == []                                                              # a freemium service beside its conversion is not a leftover
    live["Pipeline"] = ["Other", "Sub", "Sub", "Sub"]
    assert attention.renewal_leftovers(live) == []                                                              # another pipeline: not a renewal


def test_sales_pum_is_the_sales_dashboards_own_rows():
    from src.cs import figures
    models = [{"m": "All reports", "n": 94, "cn": 94, "pum": 1467281, "cpum": 1455145}, {"m": "Freemium", "n": 167, "cn": 0, "pum": 2077667, "cpum": 2077667}, {"m": "PAYG", "n": 7, "pum": 71431, "cpum": 71431},
              {"m": "GP eMR", "n": 10, "pum": 77958, "cpum": 78780}, {"m": "SAR Only", "n": 4, "pum": 36309, "cpum": 36537}]
    r = figures.sales_pum(models)
    assert r["patient"] == {"ar": 1467281, "sar": 36309, "fr": 2077667, "pg": 71431, "ss": 77958} and r["contracted"]["ar"] == 1455145
    assert r["total"]["patient"] == sum(r["patient"].values()) and r["companies"] == 282 and r["cos"]["sub"] == 98 and r["cos"]["fm"] == 272
    assert figures.sales_pum(None) is None and figures.sales_pum([]) is None


def test_atlas_pum_counts_current_customers_at_signed_and_current_size():
    from src.cs import figures
    atlas = {"A1": {"hubspot_customer": True, "hubspot_product": "all", "hubspot_signed_size": 10000, "total_patients": 10500},
             "A2": {"hubspot_customer": True, "hubspot_product": "sar", "hubspot_signed_size": 5000, "total_patients": 0},
             "A3": {"hubspot_customer": True, "hubspot_product": "freemium", "hubspot_signed_size": 7000, "total_patients": 7200},
             "A4": {"hubspot_customer": False, "hubspot_product": "all", "hubspot_signed_size": 9000, "total_patients": 9000},   # not a customer
             "A5": {"hubspot_customer": True, "hubspot_product": None, "hubspot_signed_size": 4000, "total_patients": 4000}}      # no product
    r = figures.atlas_pum(atlas)
    assert r["contracted"] == {"ar": 10000, "sar": 5000, "fr": 7000, "pg": 0, "ss": 0} and r["total"]["contracted"] == 22000
    assert r["patient"]["ar"] == 10500 and r["patient"]["sar"] == 5000 and r["total"]["patient"] == 22700   # an unknown list falls back to the signed size
    assert r["cos"]["fm"] == 3 and r["cos"]["sub"] == 2 and r["companies"] == 3
    assert figures.atlas_pum({}) is None


def test_expansion_names_the_subscription_customers_it_could_not_assess():
    from src.cs import expansion
    atlas = {"A10001": _gp(), "Z90009": {"ods_code": "Z90009", "practice_name": "No Service Surgery", "hubspot_commercial_model": "eMR Plus", "total_patients": 5000}}
    r = expansion.build({"A10001": _svc()}, atlas, TIERS, SETTINGS, "2026-12-07", {})
    assert r["counts"]["unassessed"] == 1 and r["unassessed"][0]["c"] == "Z90009" and "No Service" in r["unassessed"][0]["why"]


def test_fee_offset_tiers_practices_by_the_share_of_the_subscription_their_report_fees_cover():
    from src.cs import expansion
    prm = expansion.params(SETTINGS)
    mk = lambda code, since: {"name": code, "code": code, "key": "all", "acv": 9600, "sent": "Good", "start": "1 Jan 2026", "renewal": None, "notice": None,   # noqa: E731
                              "cover": {"mrr": 800, "oct": 90, "since": since, "yearPace": 100, "sinceFees": since * 10, "sinceCost": 1000, "sinceDays": 200}}
    r = expansion.offset([mk("A", 99), mk("B", 100), mk("C", 126), mk("D", 150), mk("E", 230), {"name": "F", "code": "F", "cover": None}], prm)
    assert [x["c"] for x in r["rows"]] == ["E", "D", "C", "B"] and [x["tier"] for x in r["rows"]] == [1, 1, 2, 3]
    assert r["counts"]["over"] == 4 and (r["counts"]["t1"], r["counts"]["t2"], r["counts"]["t3"]) == (2, 1, 1)
    assert r["counts"]["uplift"] == 0 and all(x["uplift"] == 0 for x in r["rows"]) and "days" not in r["params"]      # no uplift until one is set for the group
    prm2 = expansion.params({"expand": {"up1": 10, "up2": 5}})
    atlas = {"E": {"total_patients": 8000, "hubspot_signed_size": 7500, "hubspot_contract_terms": {"net_rate": 0.0684}}, "D": {"total_patients": None, "hubspot_signed_size": 6000}, "C": {}}
    r2 = expansion.offset([mk("E", 230), mk("D", 150), mk("C", 126), mk("B", 100)], prm2, atlas)
    by = {x["c"]: x for x in r2["rows"]}
    assert (by["E"]["uplift"], by["D"]["uplift"], by["C"]["uplift"], by["B"]["uplift"]) == (960.0, 960.0, 480.0, 0.0) and r2["counts"]["uplift"] == 2400 and (by["E"]["upPct"], by["C"]["upPct"], by["B"]["upPct"]) == (10.0, 5.0, 0)      # ACV 9,600 x 10% / 10% / 5% / unset
    assert (by["E"]["pum"], by["E"]["price"], by["E"]["priceSrc"]) == (8000, 0.0684, "contract") and (by["D"]["pum"], by["D"]["price"], by["D"]["priceSrc"]) == (6000, 0.1333, "ACV")      # the contract's net rate, else ACV over patients over 12 months
    assert by["C"]["pum"] is None and by["C"]["price"] is None


def test_cover_chart_fix_scales_bars_and_columns_to_the_data():
    import sys
    sys.path.insert(0, "tools")
    import cs_bind
    tpl = ('<div style="grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; align-items: end; height: 180px"></div><div style="bottom: 150px; border-top: 2px dashed #8A949E"></div>'
           '<span style="bottom: 154px; font-size: 11px">x</span><div style="grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px"></div>')
    script = "v.coverMonths = C.months.map(function (m, i) { return { label: m[0], pct: m[1] + '%', h: Math.round(m[1] * 1.5) }; }); v.coverTalk = 'fees from ' + P.name;"
    t2, s2 = cs_bind.fix_cover_chart(tpl, script)
    assert t2.count("repeat(auto-fit, minmax(0, 1fr))") == 2 and "{{coverLine}}" in t2 and "{{coverLineLabel}}" in t2 and "repeat(4" not in t2
    assert "coverMax" in s2 and "m[1] * 1.5" not in s2 and "v.coverLine = " in s2 and s2.index("var coverMax") < s2.index("v.coverMonths")


def test_settings_page_gets_the_expansion_section_and_the_atlas_save_hook():
    import sys
    sys.path.insert(0, "tools")
    import cs_settings as cs
    tpl = ('<nav><a href="#types">Report type groups</a><a href="#stages">Report status mapping</a></nav><section id="reasons"><p>Match counts.' + cs.SAVE_BUTTON + '</p></section>'
           '<section id="stages"></section>')
    script = ("  this.state = Object.assign({ " + cs.STATE + ", S0);\n  const save = function () { x.save(Object.assign({}, {" + cs.SAVE_CALL + "; };\n"
              "  const y = z.then(function (r) { " + cs.SAVED + " });\n" + cs.RETURN + " savedText: st.saved };")
    t2, s2 = cs.apply(tpl, script)
    assert "Save settings" not in t2 and t2.index('id="expansion"') < t2.index('id="stages"') and t2.index('href="#expansion"') < t2.index('href="#stages"')   # no in-page Save; the section has its own menu entry in page order
    assert t2.count("{{setExpand") == len(cs.EXPAND_FIELDS) and "off1: 150" in s2 and "up3: 0" in s2 and "expand: st.expand" in s2
    assert "window.__csDoSave = save;" in s2 and "type: 'save-state'" in s2 and "...expandVals," in s2 and s2.index("const expandVals") < s2.index("return {")
    try:
        cs.apply(tpl.replace('<section id="stages"', "<section"), script)
    except AssertionError:
        pass
    else:
        raise AssertionError("a missing anchor must stop the build")


def test_offset_thresholds_come_from_settings_and_fall_back_when_they_do_not_make_sense():
    from src.cs import expansion
    assert (expansion.params({})["off1"], expansion.params({})["off2"]) == (150.0, 125.0)
    p = expansion.params({"expand": {"off1": 200, "off2": 120}})
    assert (p["off1"], p["off2"]) == (200.0, 120.0)
    for bad in ({"off1": 110, "off2": 120}, {"off1": 150, "off2": 90}, {"off1": 0, "off2": 0}):
        p = expansion.params({"expand": bad})
        assert (p["off1"], p["off2"]) == (150.0, 125.0), bad



def _profile_pages():
    sel = '<select id="pf-period" style="x"><option>{{tx.period}}</option></select>'
    script = ("var CSM = (window.CS && window.CS.meta) || {};\nvar MON = CSM.monthShort || [];\n"
              "renderVals() { var P = {}; var v = headVals(this);\n  var o = (P.tot || []).length - 1; x(i === (P.tot || []).length - 1 ? 1 : 2); }\n"
              "function bars() { return i === vals.length - 1 ? last : col; }\n"
              "var w = function () { var P = {}, sh = CSM.monthShort || [];\n  v.tx = { lastSync: 1 }; };")
    return {n: {"tpl": sel, "script": script} for n in ("Portfolio", "ReportMix", "Finance", "Account")}


def test_profile_period_dropdown_lists_months_and_moves_the_page_to_the_month_chosen():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
    import cs_bind
    pages = _profile_pages()
    cs_bind.month_aware_profiles(pages)
    for n, p in pages.items():
        assert 'value="{{selectedPeriod}}"' in p["tpl"] and 'list="{{periodOpts}}"' in p["tpl"], n
        assert "var o = PSEL" in p["script"] and "i === PSEL ?" in p["script"] and "pSync(P);" in p["script"], n
        assert "v.onPeriod" in p["script"] and "month: CSM.monthName" in p["script"], n
    with pytest.raises(AssertionError):
        cs_bind.month_aware_profiles({**pages, "Finance": {"tpl": "", "script": ""}})


def test_finance_headline_tiles_sit_above_the_charts():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
    import cs_bind
    tiles = '<section aria-label="Headline figures">T</section>\n'
    cover = cs_bind._FIN_COVER + '>C</section></template>\n'
    out = cs_bind.finance_tiles_first("<main>" + cover + tiles + "<section>chart</section></main>")
    assert out.index("Headline figures") < out.index("Report fees vs subscription") < out.index("chart")
    assert out.count("Headline figures") == 1


def test_customer_health_is_four_cards_of_bar_rows_and_the_glance_text_uses_the_card_width():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
    import cs_bind
    tpl = ('<template data-sc="if" value="{{tCustomers}}">\n<div style="flex: 1 1 100%; padding: 20px">\n<div style="display: flex; justify-content: space-between"><h2 style="m">Customer health</h2></div>\n<div>x</div>\n</div>'
           '\n</template>\n</section>\n\n<template data-sc="if" value="{{tSummary}}"')
    out = cs_bind.customer_health_cards(tpl)
    assert "Customer health</h2>" not in out and out.count("<template data-sc=\"for\"") == 4 and out.count("<h2") == 4
    assert all(f"list=\"{{{{{k}}}}}\"" in out for k in ("hsRows", "scoreRows", "sentiment", "engagement")) and out.count("</div>") == out.count("<div")
    pages = {"Portfolio": {"tpl": "<p style=\"a; max-width: 1040px\">" * 4 + "{{belowN}} of 10 months"}}
    cs_bind.profile_glance_full_width(pages)
    assert "max-width" not in pages["Portfolio"]["tpl"] and "of {{tx.nMonths}} months" in pages["Portfolio"]["tpl"]
    with pytest.raises(AssertionError):
        cs_bind.profile_glance_full_width({"Portfolio": {"tpl": ""}})


def test_report_fees_vs_subscription_says_why_when_there_is_nothing_to_compare():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
    import cs_bind
    tpl = "".join(o for o, _ in cs_bind.COVER_TPL_PAIRS)
    script = "".join(o for o, _ in cs_bind.COVER_JS_PAIRS)
    t, s = cs_bind.cover_empty_state(tpl, script)
    assert "{{hasCover}}" in t and "{{noCover}}" in t and "{{coverNone}}" in t
    assert "v.hasCover = !!C" in s and "net[o] / C.mrr" in s and "90-day pilot" in s and "MRR" in s
    with pytest.raises(AssertionError):
        cs_bind.cover_empty_state("", "")


def test_conversion_groups_follow_the_google_sheet_where_it_lists_the_practice():
    from src.cs import figures
    sheet = {"A1": 5, "A2": 1, "A3": 6}
    assert figures.cohort_tier("A1", "Priority 4 (75–100%)", sheet) == "Priority 5 (over 100%)"      # the sheet says 5, whatever the figures work out to
    assert figures.cohort_tier("A2", "Priority 6 (Compliant)", sheet) == "Priority 1 (0–25%)"
    assert figures.cohort_tier("A9", "Priority 3 (50–75%)", sheet) == "Priority 3 (50–75%)"          # not on the sheet: its own group
    assert figures.cohort_tier("A1", "Priority 4 (75–100%)", None) == "Priority 4 (75–100%)" and figures.cohort_tier("A1", "x", {}) == "x"
    assert figures.cohort_tier("A3", "x", {"A3": 7}) == "x"      # a group outside 1 to 6 is ignored


def test_practice_tasks_follow_company_then_service_then_deal_then_contact_never_the_name():
    from src.cs import work
    base = {"practice": "Brownlow Health @ Pembroke Place", "open": True, "completed": None, "due": "2026-12-07", "step": "", "owner": "B", "status": "Not Started", "priority": "High", "flow": ""}
    tasks = [{**base, "id": "1", "title": "t1", "open": False, "completed": "2026-11-01", "routes": {"company": ["A10001"], "service": ["A10002"]}},          # the company comes first
             {**base, "id": "2", "title": "Open title", "routes": {"company": [], "service": ["A10001001"]}},                                      # no company: its service's company (a branch code rolls up)
             {**base, "id": "3", "title": "t3", "routes": {"company": ["ZZ"], "deal": ["A10002"]}},                                                 # a company that is no practice here: the deal's company
             {**base, "id": "4", "title": "t4", "routes": {"contact": ["A10002"]}},                                                                 # only the contact's primary company
             {**base, "id": "5", "title": "t5", "routes": {}}]                                                                                  # no route: the name is not used
    out = {"p_A10001": {"code": "A10001", "name": "Brownlow Health @ Pembroke Place"}, "p_A10002": {"code": "A10002", "name": "Somewhere Else"}, "other": {}}
    r = work.attach_practice_tasks(out, tasks)
    assert r["matched"] == 4 and r["total"] == 5 and r["routes"] == {"company": 1, "service": 1, "deal": 1, "contact": 1} and [t["id"] for t in r["unlinked"]] == ["5"]
    assert [t["t"] for t in out["p_A10001"]["tasks"]] == ["Open title", "t1"] and out["p_A10001"]["tasks"][0]["x"] is True
    assert [t["t"] for t in out["p_A10002"]["tasks"]] == ["t3", "t4"]
    r2 = work.attach_practice_tasks(out, tasks, portals={"sales": "111"})
    assert out["p_A10001"]["tasks"][0]["i"] == "2" and out["p_A10001"]["tasks"][0]["u"] == "https://app.hubspot.com/contacts/111/record/0-27/2"   # each task carries its HubSpot ID and the link to it
    assert work.attach_practice_tasks(out, tasks)["matched"] == r2["matched"] and out["p_A10001"]["tasks"][0]["u"] == ""


def test_unlinked_tasks_become_one_data_quality_issue_that_opens_the_task():
    from src.cs import datasets
    out = {"overview": {"dq": [{"a": "x", "i": "Other", "d": "", "n": 1, "u": "", "o": "Service", "s": 1}]}}
    datasets.add_unlinked_tasks(out, [{"id": "77", "title": "Call to follow up", "open": True}, {"id": "78", "title": "ALERT merged", "open": False}], {"sales": "111"})      # completed tasks are not listed
    r = [x for x in out["overview"]["dq"] if x["i"] == "CS task not linked to a practice"]
    assert len(r) == 1 and r[0]["u"] == "https://app.hubspot.com/contacts/111/record/0-27/77" and r[0]["o"] == "Task"


def test_data_quality_checks_skip_converted_freemium_services_and_non_practice_requesters():
    from src.cs import attention
    from src.cs.rules import FREEMIUM_PIPE
    s = pd.DataFrame({"Service ID": ["1", "2", "3"], "Company ID": ["c1", "c1", "c3"], "Company": ["Alpha Surgery", "Alpha Surgery", "Gamma Surgery"], "Name": ["a freemium", "a sub", "g"],
                      "Pipeline": [FREEMIUM_PIPE, "Subscription", "Subscription"], "stage": ["Converted to Subscription", "In Contract", "In Contract"], "live": [True, True, True],
                      "Commercial Model": ["", "eMR+ Subscription", ""], "GP ODS Code": ["A1", "A1", "G1"], "acv": [5.0, 5.0, 5.0], "Actual MRR Agreed": ["10", "10", "10"],
                      "Company ID ": ["", "", ""], "Contract Start Date _d": pd.to_datetime(["2025-01-01", "2026-01-01", "2026-01-01"]),
                      "Cancellation Notice Date _d": pd.to_datetime([None, None, None]), "Pilot End Date _d": pd.to_datetime([None, None, None])})
    d = pd.DataFrame({"Deal ID": ["d1", "d2", "d3", "d4"], "Company ID": ["x1", "x2", "x3", "x4"], "Company name": ["Alpha Surgery", "Aviva Underwriting", "Modality AWC - Long Lee Surgery", "Patient"],
                      "ODS code": ["A1", "", "", ""], "practice": ["", "", "", ""], "bucket": ["completed"] * 4, "created": pd.to_datetime(["2026-11-01"] * 4)})
    mask = attention.practice_like(d, s)
    assert list(mask) == [True, False, True, False]          # a customer (by ODS code) and a Modality site are practices; an insurer and 'Patient' are not


def test_commercial_model_missing_ignores_gp_emr_pipelines():
    from src.cs import attention
    cols = {"Service ID": ["1", "2", "3"], "Company ID": ["c1", "c2", "c3"], "Company": ["A", "B", "C"], "Name": ["a", "b", "c"], "Pipeline": ["GP eMR Conversion", "GP eMR - (Subscription)", "eMR+ Service (Subscription)"],
            "stage": ["Leaving on 31st Jan", "In Contract", "In Contract"], "live": [True, True, True], "Commercial Model": ["", "", ""], "GP ODS Code": ["", "", ""], "acv": [None] * 3, "Actual MRR Agreed": [""] * 3,
            "cpls": [None] * 3, "Contract Start Date _d": pd.to_datetime([None] * 3), "Cancellation Notice Date _d": pd.to_datetime([None] * 3), "Contract Renewal Date _d": pd.to_datetime([None] * 3), "Pilot End Date _d": pd.to_datetime([None] * 3)}
    d = pd.DataFrame({"Deal ID": [], "Company ID": [], "Company name": [], "ODS code": [], "practice": [], "bucket": [], "created": pd.to_datetime([]), "Rejection reason": [], "type_group": [], "fee": []})
    out = attention.data_quality(d, pd.DataFrame(cols), pd.DataFrame(columns=["Company ID", "Commercial Model", "Name"]), "2026-12-10", 2026)
    assert [r[0] for r in out["Commercial model missing"]] == ["3"]


def test_extra_acv_as_pum_uses_each_practices_own_rate_and_marks_the_default():
    from src.cs import expansion as ex
    assert ex.pum_equivalent(1152, 0.06) == (1600, 0.06, False)   # 1,152 / (0.06 x 12)
    assert ex.pum_equivalent(960, None) == (1000, 0.08, True)     # no rate: 8p, marked as the default
    assert ex.pum_equivalent(600, None, "sar") == (1000, 0.05, True)   # SAR only: 5p default
    assert ex.pum_equivalent(None, 0.06) == (None, 0.06, False)
    assert ex.list_rate(1200.0, 1000.0, 10000, 12000, 99999) == 0.1   # the price step per extra patient a month
    assert ex.list_rate(None, None, 10000, 10000, 7200.0) == 0.06     # ARR / signed list size / 12
    assert ex.list_rate(None, None, None, 12000, 7200.0) is None
    fb = ex.fee_block({"cover": {"since": 137, "sinceFees": 500.0, "sinceCost": 365.0}}, {"off1": 150.0, "off2": 125.0}, {"tier": 2, "upPct": 10.0, "uplift": 240.0, "pumUp": 250, "rate": 0.08, "rateDefault": True})
    assert fb["tier"] == 2 and fb["since"] == 137 and fb["off1"] == 150.0 and fb["rateDefault"] is True
    assert ex.fee_block({"cover": None}, {"off1": 150.0, "off2": 125.0}, None) is None


def test_deal_url_opens_the_deal_in_the_ops_portal():
    from src.cs import practice
    assert practice.deal_url({"ops": "123", "sales": "456"}, "789") == "https://app.hubspot.com/contacts/123/record/0-3/789"
    assert practice.deal_url({"sales": "456"}, "789") == "" and practice.deal_url({"ops": "123"}, "") == ""


def test_network_rows_join_practices_to_pcn_icb_and_federations_by_ods_code():
    from src.cs import datasets
    gp = [{"ods_code": "A1", "pcn_code": "U1", "pcn_name": "North PCN", "icb_name": "Test ICB", "gp_federation": "Fed A"},
          {"ods_code": "A2", "pcn_code": "U1", "pcn_name": "North PCN", "icb_name": "Test ICB", "gp_federation": None},
          {"ods_code": "A3", "pcn_code": None, "pcn_name": None, "icb_name": None, "gp_federation": None}]
    net = datasets.network_rows(gp, [{"federation": "Fed B", "pcn_code": "U1"}])
    assert net["A1"] == {"pc": "U1", "pn": "North PCN", "ib": "Test ICB", "fd": ["Fed A", "Fed B"]} and net["A2"]["fd"] == ["Fed B"] and "A3" not in net


def test_pilot_figures_count_the_practices_reports_between_pilot_start_and_end():
    from src.cs import datasets
    from src.cs.load import PILOT_ENTERED
    rep = pd.DataFrame({"practice": ["A1", "A1", "A1", "A2"], "Deal ID": ["1", "2", "3", "4"], "created": pd.to_datetime(["2026-03-02", "2026-04-10", "2026-06-01", "2026-03-05"]), "tat_days": [4.0, 6.0, 9.0, 1.0]})
    svc = pd.Series({PILOT_ENTERED: "2026-03-01 09:00", "Pilot End Date _d": pd.Timestamp("2026-05-30"), "GP ODS Code": "A1"})
    assert datasets.pilot_figures(rep, svc, pd.Timestamp("2026-12-01")) == {"ps": "1 Mar 2026", "pr": 2, "pt": 5.0}      # the June report is after the pilot
    assert datasets.pilot_figures(rep, pd.Series({PILOT_ENTERED: "", "GP ODS Code": "A1"}), pd.Timestamp("2026-12-01")) == {"ps": "–", "pr": None, "pt": None}


def test_contact_company_names_are_compared_with_the_linked_practice():
    from src.cs import attention
    assert attention.names_differ("Cator Medical Centre", "Elm House Surgery") is True
    assert attention.names_differ("Hastings &amp; Rother Healthcare", "Hastings & Rother Healthcare") is False
    assert attention.names_differ("Brynteg Surgery", "Brynteg Medical Practice") is False                    # the same distinctive word
    assert attention.names_differ("", "Elm House Surgery") is False and attention.names_differ("Cator Medical Centre", "") is False
    assert attention.names_differ("Catherdaral medical group", "Cathedral Medical Group") is False             # a typo: within an edit distance of 2
    assert attention.names_differ("Granville Medicacal Centre", "Granville Medical Centre") is False
    assert attention.names_differ("Cator Medical Centre", "Cathedral Medical Group") is True                  # a different practice with a similar start
    assert attention.names_differ("glastonbury health centre", "Millbrook Surgery, Castle Cary") is True
    live = pd.DataFrame({"Company": ["Elm House Surgery", "Elm House Surgery", "Other Practice"],
                         "Contacts": [[{"id": "9", "name": "Hazel A", "email": "h@x.nhs", "company": "Cator Medical Centre"}, {"id": "8", "name": "Sam", "email": "s@x.nhs", "company": "Elm House"}],
                                      [{"id": "9", "name": "Hazel A", "email": "h@x.nhs", "company": "Cator Medical Centre"}], []]})
    rows = attention.contact_company_mismatches(live)
    assert rows == [("9", "Hazel A", "Company name “Cator Medical Centre” on the contact; the service is linked to Elm House Surgery", 1, "Contact", 2)]   # one row per contact, a matching name is fine
    from src.cs import datasets
    assert datasets.dq_link({"sales": "111"}, "Contact", "9", "x") == "https://app.hubspot.com/contacts/111/record/0-1/9"


def test_task_contact_is_the_linked_one_else_the_notes_one_whatever_the_practice_line_says():
    from src.cs import work
    def row(i, notes, contact="", email=""):
        return {"Record ID": i, "Task Title": "Elm House Surgery - 9 Month Account Review", "Task Notes": notes, "Task Status": "Not Started", "Assigned to": "B", "Created at": "2026-12-16 10:00", "Due date": "2026-12-20 09:00",
                "Contact name": contact, "Contact email": email, "Routes": {"company": ["A10001"]}}
    tasks = work.build_tasks([[
        row("1", "Review.<br>Name: Sam<br>Contact: sam@x.nhs<br>Practice: Elm House &amp; Partners"),
        row("2", "Review.<br>Name: Hazel<br>Contact: hazel@x.nhs<br>Practice: Cator Medical Centre"),                       # the Practice line is not reliable: the notes' contact is still shown
        row("3", "Review.<br>Name: Hazel<br>Contact: hazel@x.nhs<br>Practice: Cator Medical Centre", "Lin", "lin@x.nhs"),   # a linked contact wins
        row("4", "Review with no contact lines.")]])
    out = {"p_A10001": {"code": "A10001", "name": "Elm House Partners"}}
    work.attach_practice_tasks(out, tasks)
    by = {t["id"]: t for t in tasks}
    assert (by["1"]["contact"], by["1"]["email"], by["1"]["contactSrc"]) == ("Sam", "sam@x.nhs", "notes")
    assert (by["2"]["contact"], by["2"]["email"], by["2"]["contactSrc"]) == ("Hazel", "hazel@x.nhs", "notes") and by["2"]["practice"] == "Elm House Partners"   # the practice is always the links'
    assert (by["3"]["contact"], by["3"]["contactSrc"]) == ("Lin", "hubspot") and by["4"]["contact"] == ""


def test_contact_company_names_that_are_codes_branches_groups_or_placeholders():
    from src.cs import attention, datasets
    gp = [{"ods_code": "M82009", "practice_name": "Dawley Medical Practice", "pcn_name": "Wrekin PCN", "group_name": None, "cqc_provider_name": None, "cqc_brand_name": None, "gp_federation": None},
          {"ods_code": "E81044", "practice_name": "Leighton Road Surgery", "pcn_name": "Leighton PCN", "group_name": "Modality Partnership", "cqc_provider_name": "Modality Partnership", "cqc_brand_name": None, "gp_federation": None},
          {"ods_code": "E81099", "practice_name": "Other Modality Site", "pcn_name": "Other PCN", "group_name": "Modality Partnership", "cqc_provider_name": None, "cqc_brand_name": None, "gp_federation": None},
          {"ods_code": "G82060", "practice_name": "Northgate Medical Practice", "pcn_name": None, "group_name": None, "cqc_provider_name": None, "cqc_brand_name": None, "gp_federation": None}]
    lookup = datasets.contact_lookup(gp, [{"branch_code": "M82009001", "branch_name": "Dawley Annexe", "practice_code": "M82009"}])
    def rows(code, company, free):
        live = pd.DataFrame({"GP ODS Code": [code], "Company": [company], "Contacts": [[{"id": "1", "name": "Test Contact", "email": "t@x.nhs", "company": free}]]})
        return attention.contact_company_mismatches(live, lookup)
    assert rows("M82009", "Dawley Medical Practice", "M82009") == [] and rows("M82009", "Dawley Medical Practice", "m82009") == []   # its own code, any case
    assert rows("M82009", "Dawley Medical Practice", "M82009001") == []                                                              # a branch code of the practice
    assert "belongs to Northgate Medical Practice" in rows("M82009", "Dawley Medical Practice", "G82060")[0][2] and rows("M82009", "Dawley Medical Practice", "G82060")[0][5] == 2      # Medium                       # another practice's code
    assert "not a known practice" in rows("M82009", "Dawley Medical Practice", "Z99999")[0][2] and rows("M82009", "Dawley Medical Practice", "Z99999")[0][5] == 3      # Low
    assert rows("E81044", "Leighton Road Surgery", "Modality") == []                                                                  # the provider group
    s = rows("E81044", "Leighton Road Surgery", "Other Modality Site")                                                                # another practice of the same group: listed, Low priority
    assert len(s) == 1 and "sister practice in the same group (Modality Partnership)" in s[0][2] and s[0][5] == 3
    assert rows("M82009", "Dawley Medical Practice", "Dawley Annexe") == []                                                           # a branch site
    assert rows("M82009", "Dawley Medical Practice", "Wrekin PCN") == []                                                              # its network
    assert rows("M82009", "Dawley Medical Practice", "Catherdaral Dawly Medicl Practice") == []                                      # typos
    r = rows("M82009", "Dawley Medical Practice", "NHSmail")
    assert len(r) == 1 and "isn't a practice" in r[0][2] and "different" not in r[0][2] and r[0][5] == 3                                              # a placeholder is not a mismatch
    assert "on the contact" in rows("M82009", "Dawley Medical Practice", "Cator Medical Centre")[0][2] and rows("M82009", "Dawley Medical Practice", "Cator Medical Centre")[0][5] == 2                                # a real mismatch still shows


def test_a_contact_linked_to_several_services_is_flagged_only_when_its_company_name_fits_none():
    from src.cs import attention, datasets
    gp = [{"ods_code": "A1", "practice_name": "Alpha Surgery", "pcn_name": None, "group_name": "Modality Partnership", "cqc_provider_name": None, "cqc_brand_name": None, "gp_federation": None},
          {"ods_code": "B1", "practice_name": "Beta Surgery", "pcn_name": None, "group_name": None, "cqc_provider_name": None, "cqc_brand_name": None, "gp_federation": None}]
    lookup = datasets.contact_lookup(gp, [])
    def c(company):
        return {"id": "9", "name": "Test Contact", "email": "t@x.nhs", "company": company}
    live = pd.DataFrame({"GP ODS Code": ["B1", "A1"], "Company": ["Beta Surgery", "Alpha Surgery"], "Contacts": [[c("Modality")], [c("Modality")]]})   # linked to Beta first, then Alpha (a Modality practice)
    assert attention.contact_company_mismatches(live, lookup) == []                       # it fits one service: not flagged, whichever comes first
    assert attention.contact_company_mismatches(live.iloc[::-1].reset_index(drop=True), lookup) == []
    live2 = pd.DataFrame({"GP ODS Code": ["B1", "A1"], "Company": ["Beta Surgery", "Alpha Surgery"], "Contacts": [[c("Gamma Practice")], [c("Gamma Practice")]]})
    r = attention.contact_company_mismatches(live2, lookup)
    assert len(r) == 1 and "linked to Beta Surgery" in r[0][2]                            # fits none: one row, the first service named
