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


def test_a_closed_or_merged_code_goes_to_its_successor_and_chains_and_loops_end():
    succ = {"A10001": "A10002", "A10002": "A10003", "L1": "L2", "L2": "L1", "C1": "B83033001"}
    assert codes.resolve("A10001", succ) == "A10003" and codes.resolve("A10003", succ) == "A10003"
    assert codes.resolve("L1", succ) in ("L1", "L2")             # a loop stops where it is, never forever
    assert codes.resolve("C1", succ) == "B83033"                 # a successor given as a branch code rolls up too
    assert codes.resolve("B83033001", {"B83033": "B83040"}) == "B83040"   # a branch of a merged practice follows the practice


def test_a_deal_follows_the_gp_practice_code_then_the_ods_code_and_disagreement_is_a_conflict():
    assert codes.deal_practice("A10001", "", None) == ("A10001", False)
    assert codes.deal_practice("", "A10001", None) == ("A10001", False)                    # only an ODS code: attributed
    assert codes.deal_practice("A10001", "A10001001", None) == ("A10001", False)           # the same practice after the roll-up
    assert codes.deal_practice("A10001", "B20002", None) == ("A10001", True)               # different practices: GP Practice Code wins, a conflict
    assert codes.deal_practice("A10001", "A10009", {"A10009": "A10001"}) == ("A10001", False)   # agree after the successor step
    assert codes.deal_practice("", "", None) == ("", False)


def _deal(i, gp, ods, company="c1"):
    return {"Create Date": "2026-11-05 10:00", "ODS code": ods or NV, "GP Practice Code": gp or NV, "Company name": "Test Surgery", "Report Type": "SAR", "Turnaround time": NV, "Deal Stage": "Completed (ReportSure - Fulfilment Pipeline)",
            "Rejection reason": NV, "Fee Paying Deal? ": "Yes", "Amount": "0", "Deal ID": str(i), "Company ID": company}


def test_deals_get_their_practice_from_the_company_codes():
    d = load.finish_deals(pd.DataFrame([_deal(1, "B83033001", ""), _deal(2, "", "Y00445"), _deal(3, "C1", ""), _deal(4, "A10001", "B20002"), _deal(5, "M8L6R", "")]), {"C1": "A10002"})
    assert list(d["practice"]) == ["B83033", "Y00445", "A10002", "A10001", "M8L6R"] and list(d["practice_conflict"]) == [False, False, False, True, False]


def _service(code, cid="c1"):
    base = {"Service ID": "s1", "Name": "", "Company": "Test", "Pipeline": "eMR+ Service (Subscription)", "Pipeline Stage": "In Contract (eMR+ Service (Subscription))", "Owner": NV, "CSM Sentiment": NV, "Customer Engagement": NV,
            "Customer Health Score": NV, "Customer Health Score Status": NV, "Group Pilot": NV, "PCN Pilot Status": NV, "Pilot End Date": NV, load.PILOT_ENTERED: NV, "eMR+ Freemium Usage": NV, "Commercial Model": "eMR+ Subscription",
            "GP Operating System": NV, "Contract Start Date": NV, "Contract Renewal Date": NV, "Cancellation Notice Date": NV, "Date Churned": NV, "Churn Reason": NV, "Churn Reason Other Detail": NV, "Contract Renewal": NV,
            "Company ID": cid, "Actual Annual Contract Value (ACV)": NV, "Actual MRR Agreed": NV, "Patient List Size": NV, "Contracted Patient List Size": NV, "DD Status": NV}
    return {**base, "GP ODS Code": code}


def test_a_branch_code_joins_its_parents_profile_and_subscription():
    s = load.finish_services(pd.DataFrame([_service("B83033"), _service("B83033002", "c2"), _service("D1"), _service("Y00445", "c4"), _service("")]), {"D1": "B83033"})
    assert list(s["GP ODS Code"]) == ["B83033", "B83033", "B83033", "Y00445", NV] and list(s["GP ODS Code (as recorded)"])[1] == "B83033002"
    d = load.finish_deals(pd.DataFrame([_deal(1, "B83033001", "")]))
    assert d["practice"].iloc[0] in set(s["GP ODS Code"])       # the report deal's practice is the subscription's practice: one profile


def test_data_quality_lists_a_practice_code_conflict_as_a_company_issue():
    d = load.finish_deals(pd.DataFrame([_deal(1, "A10001", "B20002", "c9"), _deal(2, "A10001", "B20002", "c9"), _deal(3, "A10001", "", "c8")]))
    d["bucket"] = "completed"
    s = pd.DataFrame({"Service ID": ["1"], "Company ID": ["c1"], "Company": ["Alpha"], "Name": ["a"], "Pipeline": ["Subscription"], "stage": ["In Contract"], "live": [True], "Commercial Model": ["eMR+ Subscription"], "GP ODS Code": ["A10001"],
                      "acv": [5.0], "Actual MRR Agreed": ["10"], "cpls": [None], "Contract Start Date _d": pd.to_datetime([None]), "Cancellation Notice Date _d": pd.to_datetime([None]), "Contract Renewal Date _d": pd.to_datetime([None]),
                      "Pilot End Date _d": pd.to_datetime([None])})
    out = attention.data_quality(d, s, pd.DataFrame(columns=["Company ID", "Commercial Model", "Name"]), "2026-12-10", 2026)
    rows = out["Practice code conflict"]
    assert len(rows) == 1 and rows[0][0] == "c9" and rows[0][3] == 2 and rows[0][4] == "Company"        # one company, two report deals, an ops-portal Company record


def test_the_sync_reads_the_successor_map_from_atlas_closures_and_mergers():
    from cs_fakes import FakeRest
    from src import cs_sync
    rest = FakeRest({"gp_practices": [{"ods_code": "A10001", "merged_into": "A10002"}, {"ods_code": "A10002", "merged_into": None}, {"ods_code": "A10003", "merged_into": "B20002"}]})
    assert cs_sync.successor_map(rest) == {"A10001": "A10002", "A10003": "B20002"}


def test_a_practice_with_a_service_is_named_after_its_service_company_under_the_proposed_rule():
    from src.cs import datasets
    names = {"B81048": "Modality Hull – New Hall Surgery"}      # the most-used ops company name after the branch roll-up
    sv = pd.Series({"Company": "Modality Partnership (Hull) (HU1 1AA)"})
    atlas = {"B81048": {"practice_name": "Modality Partnership (Hull)"}, "Z00001": {"practice_name": "Nhs Only Surgery"}}
    assert datasets.practice_label("B81048", names, sv, atlas, "ops") == "Modality Hull – New Hall Surgery"          # today
    assert datasets.practice_label("B81048", names, sv, atlas, "service") == "Modality Partnership (Hull)"           # the service's company
    assert datasets.practice_label("B81048", names, None, atlas, "service") == "Modality Partnership (Hull)"         # no service: the NHS name
    assert datasets.practice_label("Z00001", {}, None, atlas, "service") == "Nhs Only Surgery" and datasets.practice_label("Z00001", {"Z00001": "Ops Name"}, None, {}, "service") == "Ops Name"
    assert datasets.practice_label("Q1", {}, None, {}, "ops") == "Q1"


def test_practice_like_compares_the_resolved_ops_code_with_the_resolved_service_codes():
    s = pd.DataFrame({"GP ODS Code": ["B83033"], "Company": ["Alpha Surgery"]})
    d = pd.DataFrame({"ODS code": ["B83033002", "", "Z9"], "practice": ["B83033", "", ""], "Company name": ["Branch", "Insurer", "Other"]})
    assert list(attention.practice_like(d, s)) == [True, False, False]     # the branch's ODS code never equals the service code; its resolved practice does


def test_data_quality_link_for_a_practice_code_conflict_is_the_ops_portal_company():
    from src.cs import datasets
    assert datasets.dq_link({"sales": "111", "ops": "6373960"}, "Company", "c9", "Practice code conflict") == "https://app.hubspot.com/contacts/6373960/record/0-2/c9"
    assert datasets.dq_link({"sales": "111", "ops": "6373960"}, "Service", "s1", "No company linked") == "https://app.hubspot.com/contacts/111/record/0-162/s1"
    assert datasets.dq_link({"sales": "111", "ops": "6373960"}, "Company", "c1", "Freemium inactive") == "https://app.hubspot.com/contacts/111/record/0-2/c1"


def test_the_stage_comparison_counts_added_removed_renamed_moved_and_trimmed():
    from src import cs_shadow_from_snapshot as sh
    live = {"practices": [{"c": "A1", "n": "Old Name"}, {"c": "A2", "n": "Same"}, {"c": "A3", "n": "Gone"}], "p_a1": {}, "p_A2": {}, "p_ B3": {}, "overview": {"dq": [{"i": "X", "a": "acct"}], "n": 5}}
    new = {"practices": [{"c": "A1", "n": "New Name"}, {"c": "A2", "n": "Same"}, {"c": "A4", "n": "Added"}], "p_A1": {}, "p_A2": {}, "p_B3": {}, "overview": {"dq": [{"i": "X", "a": "acct"}, {"i": "Y", "a": "acct2"}], "n": 7}}
    alt = {"practices": [{"c": "A1", "n": "Service Name"}, {"c": "A2", "n": "Same"}, {"c": "A4", "n": "Added"}]}
    out, summary = sh.compare(live, new, alt, [{"service": "1"}])
    assert summary["practices_added"] == 1 and summary["practices_removed"] == 1 and summary["practices_renamed"] == 1 and summary["services_moved"] == 1
    assert summary["dq_added"] == 1 and summary["dq_removed"] == 0 and summary["names_changing_under_service_rule"] == 1 and summary["figures_changed"]["overview"] == 1
    assert out["profile_keys"]["changed_only_by_trimming_or_case"] == ["p_ B3", "p_a1"] and summary["profile_keys_trim_only"] == 2
    assert all("name" not in summary and "company" not in str(summary) for _ in [0])       # the log summary is counts only
