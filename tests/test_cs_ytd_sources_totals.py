"""Customer Success: the year-to-date turnaround, the ops companies a practice's reports are recorded under, and totals that count each deal once (made-up data only)."""
import pathlib
import sys

import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from src.cs import expansion, figures, load, practice  # noqa: E402
from src.cs.rules import FREEMIUM_PIPE, NV  # noqa: E402
from test_cs import SETTINGS  # noqa: E402


def _deal(i, gp, company, name, ods=""):
    return {"Create Date": "2026-11-05 10:00", "ODS code": ods or NV, "GP Practice Code": gp or NV, "Company name": name, "Report Type": "SAR", "Turnaround time": NV, "Deal Stage": "Completed (ReportSure - Fulfilment Pipeline)",
            "Rejection reason": NV, "Fee Paying Deal? ": "Yes", "Amount": "50", "Deal ID": str(i), "Company ID": company}


def test_a_practice_gets_a_recorded_under_line_only_for_a_branch_code_or_a_different_name():
    d = load.finish_deals(pd.DataFrame([_deal(1, "A10001", "c1", "Alpha Surgery (AB1 2CD)"), _deal(2, "A10001", "c1", "Alpha Surgery (AB1 2CD)"),   # matches the practice: nothing
                                        _deal(3, "B20002001", "c2", "Beta Branch Site"), _deal(4, "B20002", "c3", "Beta Medical Centre"),           # a branch code: listed, with the practice's own company
                                        _deal(5, "C30003", "c4", "Gamma Group Practice")]))                                                         # a different name only
    assert practice.sources_of(d, "A10001", "Alpha Surgery") == []
    assert practice.sources_of(d, "B20002", "Beta Medical Centre") == [{"n": "Beta Medical Centre", "c": "B20002"}, {"n": "Beta Branch Site", "c": "B20002001"}]
    assert practice.sources_of(d, "C30003", "Gamma Practice") == [{"n": "Gamma Group Practice", "c": "C30003"}]
    assert practice.sources_of(d, "C30003", "The Gamma Group Practice") == []      # a leading "The", case and punctuation do not count as a different name


def _conv_inputs(shared):
    rows = []
    for i in range(3):   # two practices, three months each, 100 a deal (+ one deal linked to both when `shared`)
        for code in ("A10001", "A10002"):
            rows.append({"Deal ID": f"{code}-{i}", "practice": code, "month": f"2026-0{i + 1}", "bucket": "completed", "amount": 100.0, "fee": "Yes", "Deal Stage": "x"})
    if shared:
        for code in ("A10001", "A10002"):
            rows.append({"Deal ID": "SHARED", "practice": code, "month": "2026-01", "bucket": "completed", "amount": 60.0, "fee": "Yes", "Deal Stage": "x"})
    d = pd.DataFrame(rows)
    s = pd.DataFrame({"Pipeline": [FREEMIUM_PIPE] * 2, "stage": ["In discussions to convert"] * 2, "GP ODS Code": ["A10001", "A10002"], "Service ID": ["1", "2"], "Company": ["a", "b"], "eMR+ Freemium Usage": [NV, NV], "pls": [5000.0, 5000.0]})
    return d, s


def test_conversion_totals_count_a_shared_deal_once_and_each_row_keeps_it():
    st = dict(SETTINGS, minMonths=1)
    for shared in (False, True):
        d, s = _conv_inputs(shared)
        o = figures.conversion(d, s, st, ["2026-01", "2026-03"])["rows"].set_index("code")
        assert list(o["reports"]) == ([3, 3] if not shared else [4, 4])             # each practice's own row counts the shared deal
        once = float(o["net_once"].sum())
        assert once == (600.0 if not shared else 660.0)                           # the totals count it once (60), not twice (120)
        assert float(o["net"].sum()) == (600.0 if not shared else 720.0)


def test_offset_totals_take_off_a_fee_counted_for_two_practices():
    d = pd.DataFrame([{"Deal ID": "D1", "practice": "A10001", "created": pd.Timestamp("2026-03-01"), "bucket": "completed", "amount": 70.0, "Deal Stage": "x"},
                      {"Deal ID": "D1", "practice": "A10002", "created": pd.Timestamp("2026-03-01"), "bucket": "completed", "amount": 70.0, "Deal Stage": "x"},
                      {"Deal ID": "D2", "practice": "A10001", "created": pd.Timestamp("2026-03-02"), "bucket": "completed", "amount": 30.0, "Deal Stage": "x"},
                      {"Deal ID": "D3", "practice": "A10002", "created": pd.Timestamp("2025-01-02"), "bucket": "completed", "amount": 500.0, "Deal Stage": "x"}])   # before A10002's start: not counted
    rows = [{"c": "A10001", "start": "1 Jan 2026"}, {"c": "A10002", "start": "1 Jan 2026"}]
    assert expansion.offset_overage(d, SETTINGS, rows) == 70.0      # D1 counts for both practices: 70 comes off the total
    assert expansion.offset_overage(d, SETTINGS, rows[:1]) == 0.0
