"""Offline tests of the snapshot builders on a tiny made-up snapshot (no real data)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
import snapshot_builders as SB  # noqa: E402

MS = lambda iso: str(int(__import__("datetime").datetime.fromisoformat(iso + "+00:00").timestamp() * 1000))  # noqa: E731


def snap():
    return {
        "contact": {"1": {SB.MQL: MS("2026-11-02T10:00:00"), "hs_analytics_source": "DIRECT_TRAFFIC", "um_lt_source_category": "Event", "um_lt_source_detail_1": "LMC Conference"},
                    "2": {SB.MQL: MS("2026-11-20T10:00:00"), "hs_analytics_source": "DIRECT_TRAFFIC"}, "3": {"lifecyclestage": "lead"}},
        "lead": {"10": {"hs_lead_disqualification_reason": "NO_INTEREST", "hs_pipeline": SB.MQL_PIPELINE}, "11": {"hs_lead_disqualification_reason": "NO_INTEREST", "hs_pipeline": "other"}, "12": {"hs_pipeline": SB.MQL_PIPELINE}},
        "company": {"100": {"name": "Alpha Surgery", "org_type": "practice"}, "101": {"name": "Group Co", "org_type": "Group"}},
        "deal": {"20": {"_assoc": {"companies": ["100"]}}, "21": {"_assoc": {"companies": ["100", "101"]}}, "22": {"hs_is_closed": "true", "_assoc": {"companies": ["100"]}}},
        "service": {"30": {"hs_name": "Alpha Surgery - eMR+ - Subscription", "hs_createdate": "2026-05-01T09:00:00Z", "date_churned": MS("2026-10-31T00:00:00"), "_assoc": {"deals": ["20"], "companies": ["100"]}},
                    "31": {"hs_name": "No deal", "_assoc": {"companies": ["100"]}}},
    }


def test_mql_src_counts_contacts_by_mql_month_and_label():
    out = SB.mql_src(snap(), {"analytics_source": {"DIRECT_TRAFFIC": "Direct Traffic"}})
    assert out == [{"month": "2026-11", "hs_analytics_source": "Direct Traffic", "count": 2}]


def test_latest_touch_is_kept_for_mql_contacts_only():
    assert SB.mkt_mql_lt(snap()) == {"1": ["Event", "LMC Conference"], "2": ["", ""]}


def test_lead_reason_uses_the_dashboards_wording_and_only_the_mql_pipeline():
    assert SB.lead_reason(snap()) == [{"id": "10", "r": "No interest"}]
    assert SB.reason_label("Some Reason") == "Some Reason" and SB.reason_label("NEW_THING") == "New thing"


def test_deal_org_is_group_when_any_company_is_a_group_and_closed_deals_are_left_out():
    assert SB.deal_org(snap()) == [{"id": "20", "t": "Practice"}, {"id": "21", "t": "Group"}]


def test_svc_churn_takes_services_with_a_deal_keeps_old_names_and_derives_new_ones():
    out = SB.svc_churn(snap())
    assert out == [{"id": "30", "name": "Alpha Surgery", "created": "2026-05-01", "churned": "2026-10-31", "deal": "20", "company": "100"}]
    assert SB.svc_churn(snap(), None, [{"id": "30", "name": "Alpha (curated)"}])[0]["name"] == "Alpha (curated)"
    assert SB.service_name("Shay Lane Medical Centre - Dr Patel-\neMR-\nGP eMR - Subscripton", "x") == "Shay Lane Medical Centre - Dr Patel"


def test_sql_src_counts_mql_leads_by_the_month_they_reached_discovery_call_scheduled():
    sn = {"lead": {"1": {"hs_pipeline": SB.MQL_PIPELINE, SB.DISCOVERY_SCHEDULED: MS("2025-02-10T10:00:00")}, "2": {"hs_pipeline": SB.MQL_PIPELINE, SB.DISCOVERY_SCHEDULED: MS("2025-02-20T10:00:00")},
                  "3": {"hs_pipeline": "other", SB.DISCOVERY_SCHEDULED: MS("2025-02-21T10:00:00")}, "4": {"hs_pipeline": SB.MQL_PIPELINE}}}
    out = SB.sql_src(sn, today=__import__("datetime").datetime(2025, 4, 5, tzinfo=SB.UTC))
    assert out == [{"month": "2025-01", "count": 0}, {"month": "2025-02", "count": 2}, {"month": "2025-03", "count": 0}, {"month": "2025-04", "count": 0}]


def test_cohort_days_counts_stage_durations_by_the_month_the_contact_entered_new():
    from datetime import datetime, timezone
    d = lambda iso: MS(iso + "T12:00:00")  # noqa: E731
    sn = {
        "contact": {
            "1": {"hs_v2_date_entered_lead": d("2026-01-05"), SB.MQL: d("2026-01-10"), "hs_v2_date_entered_salesqualifiedlead": d("2026-01-20"), "_assoc": {"deals": ["50", "51"]}},
            "2": {"hs_v2_date_entered_lead": d("2026-01-06"), "hs_v2_date_entered_salesqualifiedlead": d("2026-01-30"), "_assoc": {"deals": ["52"]}},
            "3": {"hs_v2_date_entered_lead": d("2026-01-07")},   # never reached SQL: not counted
        },
        "deal": {
            "50": {"pipeline": "default", "createdate": d("2026-01-25"), "closedate": d("2026-02-04"), "hs_is_closed_won": "true"},
            "51": {"pipeline": "default", "createdate": d("2026-02-01")},   # not the first Sales deal
            "52": {"pipeline": "default", "createdate": d("2026-01-10")},   # created before the contact reached SQL: left out of SQL to Opportunity
        },
    }
    out = SB.cohort_days(sn, today=datetime(2026, 3, 5, tzinfo=timezone.utc))
    assert out["fields"] == SB.COHORT_FIELDS and out["rows"][0] == ["2025-04", 0, 0, 0, 0, 0, 0, 0] and out["rows"][-1][0] == "2026-02" and len(out["rows"]) == 11
    jan = next(r for r in out["rows"] if r[0] == "2026-01")
    assert jan == ["2026-01", 2, 1, 10, 1, 5, 1, 10]   # 2 reached SQL; MQL to SQL 10 days (1 contact); SQL to first deal 5 days (1 contact); deal to won 10 days (1 contact)
