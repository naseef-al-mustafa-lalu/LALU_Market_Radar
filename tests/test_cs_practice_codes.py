"""CS feedback stage 1: which practice a report deal or a service belongs to (made-up codes and names; no real data)."""
import pathlib
import sys

import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from src.cs import attention, codes, load  # noqa: E402
from src.cs.rules import NV  # noqa: E402


def test_a_branch_code_rolls_up_and_other_codes_are_used_as_they_are():
    assert codes.resolve("B83033001") == "B83033" and codes.resolve(" b83033001 ") == "B83033"
    assert codes.resolve("Y00445") == "Y00445" and codes.resolve("M8L6R") == "M8L6R" and codes.resolve("B83033") == "B83033"
    assert codes.resolve("") == "" and codes.resolve(NV) == "" and codes.resolve(None) == ""


def test_a_deal_follows_the_gp_practice_code_then_the_ods_code_with_no_successor_step():
    assert codes.deal_practice("A10001", "") == "A10001" and codes.deal_practice("", "A10001") == "A10001"
    assert codes.deal_practice("A10001", "A10001001") == "A10001" and codes.deal_practice("A10001", "B20002") == "A10001"   # GP Practice Code wins
    assert codes.deal_practice("", "") == ""
    assert not hasattr(codes, "successor_map") and codes.resolve("A10001") == "A10001"    # a closed or merged code is NOT moved to another practice


def _deal(i, gp, ods, company="c1"):
    return {"Create Date": "2026-11-05 10:00", "ODS code": ods or NV, "GP Practice Code": gp or NV, "Company name": "Test Surgery", "Report Type": "SAR", "Turnaround time": NV, "Deal Stage": "Completed (ReportSure - Fulfilment Pipeline)",
            "Rejection reason": NV, "Fee Paying Deal? ": "Yes", "Amount": "0", "Deal ID": str(i), "Company ID": company}


def test_deals_get_their_practice_from_the_company_codes():
    d = load.finish_deals(pd.DataFrame([_deal(1, "B83033001", ""), _deal(2, "", "Y00445"), _deal(3, "C1", ""), _deal(4, "A10001", "B20002"), _deal(5, "M8L6R", "")]))
    assert list(d["practice"]) == ["B83033", "Y00445", "C1", "A10001", "M8L6R"]


def _service(code, cid="c1"):
    base = {"Service ID": "s1", "Name": "", "Company": "Test", "Pipeline": "eMR+ Service (Subscription)", "Pipeline Stage": "In Contract (eMR+ Service (Subscription))", "Owner": NV, "CSM Sentiment": NV, "Customer Engagement": NV,
            "Customer Health Score": NV, "Customer Health Score Status": NV, "Group Pilot": NV, "PCN Pilot Status": NV, "Pilot End Date": NV, load.PILOT_ENTERED: NV, "eMR+ Freemium Usage": NV, "Commercial Model": "eMR+ Subscription",
            "GP Operating System": NV, "Contract Start Date": NV, "Contract Renewal Date": NV, "Cancellation Notice Date": NV, "Date Churned": NV, "Churn Reason": NV, "Churn Reason Other Detail": NV, "Contract Renewal": NV,
            "Company ID": cid, "Actual Annual Contract Value (ACV)": NV, "Actual MRR Agreed": NV, "Patient List Size": NV, "Contracted Patient List Size": NV, "DD Status": NV}
    return {**base, "GP ODS Code": code}


def test_a_branch_code_joins_its_parents_profile_and_subscription():
    s = load.finish_services(pd.DataFrame([_service("B83033"), _service("B83033002", "c2"), _service("D1"), _service("Y00445", "c4"), _service("")]))
    assert list(s["GP ODS Code"]) == ["B83033", "B83033", "D1", "Y00445", NV] and list(s["GP ODS Code (as recorded)"])[1] == "B83033002"
    d = load.finish_deals(pd.DataFrame([_deal(1, "B83033001", "")]))
    assert d["practice"].iloc[0] in set(s["GP ODS Code"])       # the report deal's practice is the subscription's practice: one profile


def test_practice_like_compares_the_resolved_ops_code_with_the_resolved_service_codes():
    s = pd.DataFrame({"GP ODS Code": ["B83033"], "Company": ["Alpha Surgery"]})
    d = pd.DataFrame({"ODS code": ["B83033002", "", "Z9"], "practice": ["B83033", "", ""], "Company name": ["Branch", "Insurer", "Other"]})
    assert list(attention.practice_like(d, s)) == [True, False, False]     # the branch's ODS code never equals the service code; its resolved practice does


def test_data_quality_link_for_a_practice_code_conflict_is_the_ops_portal_company():
    from src.cs import datasets
    assert datasets.dq_link({"sales": "111", "ops": "6373960"}, "Company", "c9", "Practice code conflict") == "https://app.hubspot.com/contacts/6373960/record/0-2/c9"
    assert datasets.dq_link({"sales": "111", "ops": "6373960"}, "Service", "s1", "No company linked") == "https://app.hubspot.com/contacts/111/record/0-162/s1"
    assert datasets.dq_link({"sales": "111", "ops": "6373960"}, "Company", "c1", "Freemium inactive") == "https://app.hubspot.com/contacts/111/record/0-2/c1"



def test_one_name_per_code_commercial_then_nhs_trimmed_and_collapsed():
    from src.cs import names
    co = pd.DataFrame({"Company ID": ["2", "1", "3"], "Name": ["  Alpha   Surgery ", "Dup Name", NV], "GP ODS Code": ["A10001", "A10001", "C3"]})
    m, st = names.build_names(co, {"A10001": {"practice_name": "Nhs Alpha"}, "B20002": {"practice_name": " Nhs  Beta "}, "C3": {"practice_name": "Nhs Gamma"}}, {"A10001", "B20002", "C3", "Z9"})
    assert m == {"A10001": "Dup Name", "B20002": "Nhs Beta", "C3": "Nhs Gamma"}      # lowest company id wins when two companies share a code; NV is no name
    assert st["codes_with_several_companies"] == 1 and st["no_name"] == 1
    names.set_names(m)
    assert names.name_of("A10001", "Other") == "Dup Name" and names.name_of("Z9", "  Own   name ") == "Own name" and names.name_of("", "x") == "x"
    names.set_names({})


def test_data_quality_lists_reporting_practices_without_a_commercial_company():
    d = load.finish_deals(pd.DataFrame([_deal(1, "A10001", "", "c9"), _deal(2, "A10001", "", "c9"), _deal(3, "B20002", "", "c8")]))
    d["bucket"] = "completed"
    s = pd.DataFrame({"Service ID": ["1"], "Company ID": ["c1"], "Company": ["Alpha"], "Name": ["a"], "Pipeline": ["Subscription"], "stage": ["In Contract"], "live": [True], "Commercial Model": ["eMR+ Subscription"], "GP ODS Code": ["B20002"],
                      "acv": [5.0], "Actual MRR Agreed": ["10"], "cpls": [None], "Contract Start Date _d": pd.to_datetime([None]), "Cancellation Notice Date _d": pd.to_datetime([None]), "Contract Renewal Date _d": pd.to_datetime([None]),
                      "Pilot End Date _d": pd.to_datetime([None])})
    co = pd.DataFrame({"Company ID": ["c1"], "Commercial Model": ["eMR+ Subscription"], "Name": ["Alpha"], "GP ODS Code": ["B20002"]})
    rows = attention.data_quality(d, s, co, "2026-12-10", 2026)["Reporting practice not in Commercial"]
    assert len(rows) == 1 and rows[0][0] == "c9" and rows[0][3] == 2 and rows[0][4] == "Company"      # the ops company that reports under A10001, which has no Commercial company


def test_data_quality_link_for_a_company_issue_is_the_ops_portal_company():
    from src.cs import datasets
    assert datasets.dq_link({"sales": "111", "ops": "6373960"}, "Company", "c9", "Reporting practice not in Commercial") == "https://app.hubspot.com/contacts/6373960/record/0-2/c9"
    assert datasets.dq_link({"sales": "111", "ops": "6373960"}, "Service", "s1", "No company linked") == "https://app.hubspot.com/contacts/111/record/0-162/s1"
    assert datasets.dq_link({"sales": "111", "ops": "6373960"}, "Company", "c1", "Freemium inactive") == "https://app.hubspot.com/contacts/111/record/0-2/c1"


def test_the_stage_comparison_counts_added_removed_renamed_and_trimmed():
    from src import cs_shadow_from_snapshot as sh
    live = {"practices": [{"c": "A1", "n": "Old Name"}, {"c": "A2", "n": "Same"}, {"c": "A3", "n": "Gone"}], "p_a1": {}, "p_A2": {}, "p_ B3": {}, "overview": {"dq": [{"i": "X", "a": "acct"}], "n": 5}}
    new = {"practices": [{"c": "A1", "n": "New Name"}, {"c": "A2", "n": "Same"}, {"c": "A4", "n": "Added"}], "p_A1": {}, "p_A2": {}, "p_B3": {}, "overview": {"dq": [{"i": "X", "a": "acct"}, {"i": "Reporting practice not in Commercial", "a": "acct2", "n": 7, "d": "d"}], "n": 7}}
    out, summary = sh.compare(live, new, [{"service": "1"}])
    assert summary["practices_added"] == 1 and summary["practices_removed"] == 1 and summary["practices_renamed"] == 1 and summary["services_moved"] == 1
    assert summary["dq_added"] == 1 and summary["not_in_commercial_issues"] == 1 and summary["not_in_commercial_report_deals"] == 7 and summary["figures_changed"]["overview"] == 2
    assert out["profile_keys"]["changed_only_by_trimming_or_case"] == ["p_ B3", "p_a1"] and summary["profile_keys_trim_only"] == 2
    assert all("name" not in summary and "company" not in str(summary) for _ in [0])


def test_a_practice_amount_is_net_of_credit_notes_and_rounds_once(monkeypatch):
    from src.cs import datasets, figures
    c = pd.DataFrame({"Deal ID": ["1", "2", "2", "3"], "practice": ["A1", "A1", "A1", "A2"], "month": ["2026-10", "2026-10", "2026-10", "2026-11"], "amount": [-100.0, -50.5, -50.5, 20.0]})
    monkeypatch.setattr(figures, "credit_notes", lambda d, settings: c)
    assert datasets.credit_by_practice(None, {}) == {("A1", "2026-10"): -150.5}      # a deal counted once; only negative Amounts offset revenue


def test_a_live_service_on_a_merged_closed_company_is_a_data_quality_row_but_a_ceased_one_is_not():
    d = load.finish_deals(pd.DataFrame([_deal(1, "A10001", "", "c9")]))
    d["bucket"] = "completed"
    cols = {"Company": ["Alpha", "Beta"], "Name": ["a", "b"], "Pipeline": ["Subscription", "Subscription"], "Commercial Model": ["eMR+ Subscription"] * 2, "GP ODS Code": ["A10001", "B20002"], "acv": [5.0, 5.0], "Actual MRR Agreed": ["10", "10"], "cpls": [None, None],
            "Contract Start Date _d": pd.to_datetime([None, None]), "Cancellation Notice Date _d": pd.to_datetime([None, None]), "Contract Renewal Date _d": pd.to_datetime([None, None]), "Pilot End Date _d": pd.to_datetime([None, None])}
    s = pd.DataFrame({"Service ID": ["1", "2"], "Company ID": ["c1", "c2"], "Company IDs": [["c1", "cM"], ["c2", "cM"]], "stage": ["In Contract", "Ceased Contract"], "live": [True, False], **cols})
    co = pd.DataFrame({"Company ID": ["c1"], "Commercial Model": ["eMR+ Subscription"], "Name": ["Alpha"], "GP ODS Code": ["A10001"]})
    rows = attention.data_quality(d, s, co, "2026-12-10", 2026, {"cM"})["Live service on a Merged/Closed company"]
    assert [r[0] for r in rows] == ["1"] and rows[0][4] == "Service"      # the live one only; Ceased Contract on a Merged/Closed company is expected


def test_merged_closed_companies_are_added_to_the_companies_table_and_label_their_practice():
    from src import cs_sync
    from src.cs.props import MERGED_CLOSED
    co = pd.DataFrame({"Company ID": ["c1"], "Commercial Model": ["x"], "Name": ["Alpha"], "GP ODS Code": ["A10001"], "Patient List Size": [NV], "Lifecycle": [NV]})
    out = cs_sync.with_merged_closed(co, [{"id": "c1", "name": "Alpha", "code": "a10001"}, {"id": "c2", "name": "Beta", "code": "B20002"}])
    assert list(out["Lifecycle"]) == [MERGED_CLOSED, MERGED_CLOSED] and list(out["GP ODS Code"]) == ["A10001", "B20002"]
    assert cs_sync.with_merged_closed(co, None) is co
