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
    assert SB.reason_label("Some Reason") == "Some Reason" and SB.reason_label("NEW_THING", {"NEW_THING": "New Thing"}) == "New Thing"   # a new option shows HubSpot's own label


def test_deal_org_is_group_when_any_company_is_a_group_and_closed_deals_are_left_out():
    assert SB.deal_org(snap()) == [{"id": "20", "t": "Practice"}, {"id": "21", "t": "Group"}]


def test_svc_churn_takes_services_with_a_deal_keeps_old_names_and_derives_new_ones():
    out = SB.svc_churn(snap())
    assert out == [{"id": "30", "name": "Alpha Surgery", "created": "2026-05-01", "churned": "2026-10-31", "deal": "20", "company": "100"}]
    assert SB.svc_churn(snap(), None, [{"id": "30", "name": "Alpha (curated)"}])[0]["name"] == "Alpha (curated)"
    assert SB.service_name("Example Lane Medical Centre - Dr Sample-\neMR-\nGP eMR - Subscripton", "x") == "Example Lane Medical Centre - Dr Sample"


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


def test_dq_segment_lists_overdue_and_waiting_contacts_and_leaves_out_open_leads_deals_and_services():
    from datetime import date
    d = lambda iso: MS(iso + "T12:00:00")  # noqa: E731
    sql = lambda iso: {"lifecyclestage": "salesqualifiedlead", "hs_v2_date_entered_salesqualifiedlead": d(iso), "firstname": "A", "lastname": iso[-2:], "company": "Co"}  # noqa: E731
    sn = {
        "contact": {
            "1": {**sql("2026-05-01"), "_assoc": {"leads": ["10"]}},   # disqualified 1 Sep: overdue by the disqualification date
            "2": {**sql("2026-10-20"), "_assoc": {"deals": ["20"]}},   # no lead, SQL inside the 56 days: waiting
            "3": {**sql("2026-03-03"), "_assoc": {"leads": ["11"]}},   # an open lead: left out
            "4": {**sql("2026-03-04"), "_assoc": {"deals": ["21"]}},   # an open deal: left out
            "5": {**sql("2026-03-05")},                                # a direct Service: left out
            "6": {**sql("2026-03-06"), "lifecyclestage": "customer"},  # not New, MQL, SQL or Prospecting: ignored
            "7": {**sql("2026-02-02")},                                # no lead, SQL long ago: overdue by the SQL date
        },
        "lead": {"10": {"hs_pipeline_stage": "S_D", "hs_v2_date_entered_unqualified_stage_id_1675714327": d("2026-09-01"), "hs_lead_disqualification_reason": "NO_INTEREST"}, "11": {"hs_pipeline_stage": "S_C"}},
        "deal": {"20": {"hs_is_closed": "true"}, "21": {"hs_is_closed": "false"}},
        "service": {"30": {"_assoc": {"contacts": ["5"]}}},
        "company": {},
    }
    out = SB.dq_segment(sn, {"lead_stage": {"S_D": "Disqualified", "S_C": "Connected"}, "lead_reason": {"NO_INTEREST": "No Interest"}}, date(2026, 11, 23))
    assert out["asof"] == "2026-11-23" and out["wait"] == 56 and "28 Sep" in out["rule"]
    assert out["left"] == {"open_lead": 1, "open_deal": 1, "service": 1}
    assert out["n"] == {"overdue_dq": 1, "overdue_sql": 1, "waiting": 1, "left": 3, "sql_total": 6}
    by = {m["id"]: m for m in out["members"]}
    assert by["1"]["st"] == "overdue" and by["1"]["path"] == "dq" and by["1"]["reason"] == "No Interest" and by["1"]["dq"] == "2026-09-01"
    assert by["2"]["st"] == "waiting" and by["2"]["path"] == "sql" and by["2"]["deal"] == "closed" and by["7"]["st"] == "overdue" and by["7"]["days"] == (date(2026, 11, 23) - date(2026, 2, 2)).days


def test_event_deals_links_contacts_whose_touch_category_is_event_and_deals_through_them():
    d = lambda iso: MS(iso + "T12:00:00")  # noqa: E731
    sn = {
        "contact": {
            "1": {"source_category": "Event", "first_conversion_event_name": "Best Practice Show 2026 registration", "first_conversion_date": d("2026-03-01"), SB.MQL: d("2026-03-03")},
            "4": {"source_category": "Import", "first_conversion_event_name": "Best Practice Show 2026 registration"},   # names an event but its category is not Event: not counted
            "2": {"um_lt_source_category": "Event", "um_lt_source_detail_1": "Other", "createdate": d("2026-04-01")},
            "3": {"source_category": "Import"},
        },
        "deal": {
            "10": {"pipeline": "default", "createdate": d("2026-03-10"), "closedate": d("2026-04-10"), "hs_is_closed": "true", "hs_is_closed_won": "true", "amount": "1000.50", "contracted_patient_list_size": "5000", "_assoc": {"contacts": ["3", "1"]}},
            "11": {"pipeline": "other", "createdate": d("2026-03-11"), "_assoc": {"contacts": ["1"]}},
            "12": {"pipeline": "default", "createdate": d("2026-05-01"), "hs_is_closed": "false", "ft_source_category": "Event", "lt_source_detail_1": "LMC Conference 2026", "patient_list_size": "800", "amount": "200"},
        },
    }
    out = SB.event_deals(sn)
    assert out["contacts"] == {"Best Practice": 1, "Other": 1} and out["touch"] == {"1": {"Best Practice": "2026-03-01"}, "2": {"Other": "2026-04-01"}}
    assert out["deals"] == [["Best Practice", "10", "won", "2026-03-10", "2026-04-10", 1000.5, 5000, "2026-03-03", "2026-03-01"], ["LMC Conference", "12", "open", "2026-05-01", "", 200, 800, "", ""]]


def test_sync_runs_keeps_the_chat_history_and_adds_one_row_per_finished_run():
    prev = [{"id": "2026-11-27", "at": "2026-11-27 09:45", "mode": "Changes only", "calls": 41, "read": 0, "changed": "x", "pass": 93, "total": 93, "note": "chat"}]
    runs = [
        {"id": 5, "started_at": "2026-12-01T06:15:03+00:00", "mode": "changes", "status": "ok", "records": {"contact": 12, "deal": 1, "lead": 0, "api_calls": 14}, "checks_total": 93, "checks_agree": 93, "report": "all agree"},
        {"id": 6, "started_at": "2026-12-01T16:00:00+00:00", "mode": "full", "status": "checks_failed", "records": {"contact": 48025}, "checks_total": 93, "checks_agree": 92, "report": "1 differs"},
        {"id": 7, "started_at": "2026-12-02T06:15:00+00:00", "mode": "changes", "status": "failed", "records": None},
        {"id": 8, "started_at": "2026-06-30T23:30:00+00:00", "mode": "changes", "status": "ok", "records": {}, "checks_total": 93, "checks_agree": 93},
    ]
    out = SB.sync_runs({}, None, prev, runs)
    assert out[0] == prev[0] and [r["id"] for r in out[1:]] == ["2026-07-01", "2026-12-01", "2026-12-01-run2"]   # 23:30 UTC in summer is already 1 Jul in the UK; the failed run is not listed
    a = out[2]
    assert a["at"] == "2026-12-01 06:15" and a["mode"] == "Changes only" and a["calls"] == 14 and a["read"] == 13 and a["changed"] == "Changed since the last run: 12 contacts, 1 deal" and (a["pass"], a["total"]) == (93, 93)
    assert out[3]["mode"] == "Full rebuild" and out[3]["pass"] == 92 and SB.sync_runs({}, None, out, runs) == out   # running it again adds nothing


def test_sql_drop_off_cohort_adds_a_row_for_a_month_the_published_table_does_not_have_yet():
    import sync
    base = {"months": [["2026-10", 0, 0, 0], ["2026-11", 0, 0, 0]], "note": "n"}
    mql, sql = MS("2026-11-02T10:00:00"), MS("2026-11-05T10:00:00")
    rows = [{"hs_object_id": "1", "createdate": MS("2026-11-03T10:00:00"), "hs_v2_date_entered_marketingqualifiedlead": mql, "hs_v2_date_entered_salesqualifiedlead": sql, "lifecyclestage": "salesqualifiedlead"},
            {"hs_object_id": "2", "createdate": MS("2026-12-08T10:00:00"), "hs_v2_date_entered_marketingqualifiedlead": mql, "hs_v2_date_entered_salesqualifiedlead": sql, "lifecyclestage": "salesqualifiedlead"}]
    out = sync.build_sqldrop(rows, [], [], base)
    months = {m[0]: m[1:] for m in out["cohort_sqldrop"]["months"]}
    assert out["_sqldrop_population"] == 2 and list(months) == ["2026-10", "2026-11", "2026-12"] and months["2026-12"] == [0, 1, 0]   # a contact created in December counts, in a December row
    assert sum(sum(v) for v in months.values()) == 2
