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
    assert practice.sources_of(d, "C30003", "Gamma Practice") == []      # a different company name alone gives no line: only a branch code does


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


def test_a_deal_linked_to_practices_in_different_areas_is_flagged_once_per_company_pair():
    from src.cs import attention, datasets

    def link(deal, cid, code, name):
        return _deal(deal, code, cid, name)

    rows = [link(1, "c1", "A10001", "Alpha"), link(1, "c2", "B20002", "Beta"),            # different ICBs: flagged
            link(2, "c1", "A10001", "Alpha"), link(2, "c2", "B20002", "Beta"),            # the same pair again: one row, 2 deals
            link(3, "c1", "A10001", "Alpha"), link(3, "c5", "A10009", "Alpha Two"),       # the same ICB: left out
            link(4, "c1", "A10001", "Alpha"), link(4, "c3", "W95025", "Welsh"),           # Wales is its own area: flagged
            link(5, "c1", "A10001", "Alpha"), link(5, "c4", "P22", "Not NHS")]            # a non-NHS code: left out
    d = load.finish_deals(pd.DataFrame(rows))
    d["bucket"] = "completed"
    s = pd.DataFrame({"Service ID": ["1"], "Company ID": ["c1"], "Company": ["Alpha"], "Name": ["a"], "Pipeline": ["Subscription"], "stage": ["In Contract"], "live": [True], "Commercial Model": ["eMR+ Subscription"], "GP ODS Code": ["A10001"],
                      "acv": [5.0], "Actual MRR Agreed": ["10"], "cpls": [None], "Contract Start Date _d": pd.to_datetime([None]), "Cancellation Notice Date _d": pd.to_datetime([None]), "Contract Renewal Date _d": pd.to_datetime([None]),
                      "Pilot End Date _d": pd.to_datetime([None])})
    co = pd.DataFrame({"Company ID": ["c1"], "Commercial Model": ["eMR+ Subscription"], "Name": ["Alpha"], "GP ODS Code": ["A10001"]})
    areas = {"A10001": "ICB One", "A10009": "ICB One", "B20002": "ICB Two", "W95025": "Wales health board"}
    rows_out = attention.data_quality(d, s, co, "2026-12-10", 2026, frozenset(), areas)["Report deal linked to practices in different areas"]
    got = sorted((r[1], r[3]) for r in rows_out)
    assert got == [("Alpha [A10001] + Beta [B20002]", 2), ("Alpha [A10001] + Welsh [W95025]", 1)]
    assert rows_out[0][4] == "Deal" and datasets.dq_link({"ops": "6373960"}, "Deal", "1", "x") == "https://app.hubspot.com/contacts/6373960/record/0-3/1"
    assert "Report deal linked to practices in different areas" not in attention.data_quality(d, s, co, "2026-12-10", 2026)      # no area data: no issue, no error


def test_top_practices_break_ties_by_practice_name_whatever_the_data_order():
    from src.cs import datasets
    from src.cs.rules import REP
    rows = [_deal(1, "B20002", "c1", "Beta Surgery"), _deal(2, "A10001", "c2", "Alpha Surgery"), _deal(3, "C30003", "c3", "Gamma Surgery"), _deal(4, "C30003", "c3", "Gamma Surgery")]
    for order in (rows, rows[::-1]):
        d = load.finish_deals(pd.DataFrame(order))
        rep = d[d["bucket"].isin(REP)]
        top = datasets.top_practices(d, None, rep, "2026-11", "2026-10", SETTINGS)
        assert [r["code"] for r in top] == ["C30003", "A10001", "B20002"]      # two reports first, then the one-report tie by name


def test_the_conversion_pipeline_read_keeps_the_hubspot_display_order():
    from src.cs import pull

    class Hub:
        def call(self, method, path, **kw):
            st = lambda i, label, order: {"id": i, "label": label, "displayOrder": order}   # noqa: E731
            return {"results": [{"id": "9", "label": "Conversion (CS) Pipeline", "stages": [st("30", "Closed Won", 3), st("10", "Connected", 0), st("40", "Closed Lost", 4), st("20", "Awaiting Conversion Decision", 1), st("25", "Contract Sent", 2)]}]}

    _, stages, ids, order = pull.conv_pipeline(Hub())
    assert order == ["Connected", "Awaiting Conversion Decision", "Contract Sent", "Closed Won", "Closed Lost"] and len(stages) == 5 and ids["Closed Won"] == "30"


def test_the_pum_row_filter_lists_exactly_the_practices_the_row_counts():
    from src.cs import datasets
    base = {"live": True, "live_svc": True, "stage": "Freemium utilising", "Commercial Model": "eMR+ Freemium"}
    s = pd.DataFrame([{**base, "Company ID": "1", "GP ODS Code": "A10001"}, {**base, "Company ID": "2", "GP ODS Code": "A10002", "stage": "Freemium Inactive"},        # a live service at any stage counts
                      {**base, "Company ID": "3", "GP ODS Code": "A10003", "live_svc": False},                                                                      # Live Service? = false: not counted, whatever its stage
                      {**base, "Company ID": "4", "GP ODS Code": "A10004", "Commercial Model": "eMR+ Subscription", "stage": "In Contract"},
                      {**base, "Company ID": "5", "GP ODS Code": "A10005", "Commercial Model": "eMR+ SAR Only", "stage": "In Contract"}])
    labels = datasets.pum_labels(s)
    assert sorted(labels) == ["A10001", "A10002", "A10004", "A10005"]
    for key, (models, label) in datasets.PUM_ROWS.items():
        assert sum(1 for v in labels.values() if label in v) == datasets.pum_companies(s)[key]      # a row's filter and its company count agree


def test_a_service_not_live_but_at_an_open_stage_is_flagged_and_a_live_freemium_inactive_one_is_not():
    from src.cs import attention, datasets
    cols = {"Pipeline": "Subscription", "live": True, "Commercial Model": "eMR+ Freemium", "GP ODS Code": "A10001", "acv": 5.0, "Actual MRR Agreed": "10", "cpls": None,
            "Contract Start Date _d": pd.NaT, "Cancellation Notice Date _d": pd.NaT, "Contract Renewal Date _d": pd.NaT, "Pilot End Date _d": pd.NaT}
    rows = [{**cols, "Service ID": "1", "Company ID": "c1", "Company": "Alpha", "Name": "a", "stage": "Freemium Inactive", "Live Service": "false"},    # not live, open stage: flagged
            {**cols, "Service ID": "2", "Company ID": "c2", "Company": "Beta", "Name": "b", "stage": "Freemium Inactive", "Live Service": "true"},      # live Freemium Inactive: fine
            {**cols, "Service ID": "3", "Company ID": "c3", "Company": "Gamma", "Name": "c", "stage": "Ceased Contract", "Live Service": "false"},      # closed stage: expected
            {**cols, "Service ID": "4", "Company ID": "c4", "Company": "Delta", "Name": "d", "stage": "Leaving on 31st Jan", "Live Service": "false"}]
    d = load.finish_deals(pd.DataFrame([_deal(1, "A10001", "c1", "Alpha")]))
    d["bucket"] = "completed"
    co = pd.DataFrame({"Company ID": ["c1"], "Commercial Model": ["eMR+ Freemium"], "Name": ["Alpha"], "GP ODS Code": ["A10001"]})
    dq = attention.data_quality(d, pd.DataFrame(rows), co, "2026-12-10", 2026)
    assert "Freemium inactive" not in dq
    out = dq["Service not live but stage still open"]
    assert [(r[0], r[1], r[2], r[5]) for r in out] == [("1", "Alpha", "Service not live but still at 'Freemium Inactive' – move to Ceased Contract or Churned", 2)]
    assert out[0][4] == "Service" and datasets.dq_link({"sales": "111"}, "Service", "1", "x").endswith("/record/0-162/1")


def test_subscription_by_month_is_the_monthly_fee_pro_rata_in_the_start_and_end_months():
    from src.cs.practice import subscription_by_month
    months = ["2026-01", "2026-02", "2026-03", "2026-04"]
    assert subscription_by_month(300.0, pd.Timestamp("2026-02-15"), pd.NaT, months) == [0.0, 150.0, 300.0, 300.0]          # starts on the 15th of a 28-day month: 14 of 28 days
    assert subscription_by_month(300.0, pd.Timestamp("2025-06-01"), pd.Timestamp("2026-03-10"), months)[:2] == [300.0, 300.0]  # a full month before the end
    assert subscription_by_month(300.0, pd.Timestamp("2025-06-01"), pd.Timestamp("2026-03-10"), months)[3] == 0.0            # nothing after it ends
