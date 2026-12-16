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
