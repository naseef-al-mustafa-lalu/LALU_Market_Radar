"""Offline tests of the Sales Bible v2 attribution datasets (lead_attr, deal_attr, prosp_leads) and the monday ROI board reader (mkt_activity).
Made-up records only: no real practices, people, campaigns or figures."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
import snapshot_builders as SB  # noqa: E402

from src import monday_activity as MA  # noqa: E402

LABELS = {"options": {"lead_source_category": {"Event": "Event", "Email Marketing": "Email", "Paid Media": "Paid Media"},
                      "prospecting_campaign": {"test_campaign_a": "test_campaign_a"}, "initial_sdr": {"sdr_one": "SDR One"}},
          "pipelines": {"lead-pipeline-id": "MQL Pipeline", SB.PROSP_PIPELINE: "Prospecting Pipeline"},
          "lead_stage": {"q1": "Qualified", "a1": "Attempting", "r1": "Re-engage"}, "owners": {"7": "Owner Seven"}}


def snap():
    return {
        "contact": {"1": {"um_lt_source_category": "Direct Traffic"}},   # the contact's own touch must not decide the lead's source
        "lead": {
            "10": {"lead_source_category": "Event", "lead_source_detail_1": "Test Event Series", "lead_source_detail_2": "test-event-2099-01 ",
                   "converting_touch_category": "Event", "original_lead_pipeline": "lead-pipeline-id", "hs_pipeline": "lead-pipeline-id", "_assoc": {"contacts": ["1"]}},
            "11": {"lead_source_category": "Email Marketing", "hs_pipeline": "lead-pipeline-id"},
            "12": {"hs_pipeline": "lead-pipeline-id"},
            "13": {"hs_lead_name": " Test Practice A ", "hs_pipeline": SB.PROSP_PIPELINE, "original_lead_pipeline": SB.PROSP_PIPELINE, "hs_pipeline_stage": "a1",
                   "hs_createdate": "2099-01-05T09:00:00Z", "patient_list_size": "1234", "prospecting_campaign": "test_campaign_a", "initial_sdr": "sdr_one", "hubspot_owner_id": "7",
                   "lead_source_category": "Paid Media", "lead_source_detail_2": "test_campaign_a"},
            "14": {"hs_pipeline": SB.PROSP_PIPELINE, "hs_pipeline_stage": "q1"},
            "15": {"hs_pipeline": SB.PROSP_PIPELINE, "hs_pipeline_stage": "r1"},
        },
        "deal": {"20": {"lead_source_category": "Event", "lead_source_detail_2": "test-event-2099-01", "originating_lead_pipeline": "lead-pipeline-id"},
                 "21": {"dealtype": "existingbusiness"}},
    }


def test_lead_attr_keeps_the_leads_own_values_and_labels_them_once():
    out = SB.lead_attr(snap(), LABELS)
    assert out["leads"]["10"] == {"c": "Event", "d1": "Test Event Series", "ct": "Event", "op": "lead-pipeline-id", "d2": "test-event-2099-01", "mq": 1, "co": "l10", "cu": "lead-pipeline-id"}
    assert out["leads"]["11"] == {"c": "Email Marketing", "mq": 1, "co": "l11", "cu": "lead-pipeline-id"}   # the internal value, not the label "Email"; in the MQL pipeline now
    assert "12" not in out["leads"]   # nothing recorded: left out, never filled from the contact
    assert out["labels"]["c"]["Email Marketing"] == "Email" and out["labels"]["op"]["lead-pipeline-id"] == "MQL Pipeline"
    assert out["labels"]["group"]["Direct Traffic"] == "Marketing sourced" and out["labels"]["group"]["Meeting Link"] == "Outbound and sales-led"


def test_every_source_category_has_a_group():
    for v in ("Event", "Webinar", "Email Marketing", "Paid Media", "Direct Traffic", "Organic", "Import", "Oscar API", "Sales", "Meeting Link", "Referrals", "Other", "Workflow", "Unknown"):
        assert v in SB.SOURCE_GROUP


def test_deal_attr_copies_only_deals_with_attribution():
    out = SB.deal_attr(snap(), LABELS)["deals"]
    assert out == {"20": {"c": "Event", "op": "lead-pipeline-id", "d2": "test-event-2099-01", "st": "open", "am": 0}}


def test_prosp_leads_lists_the_prospecting_pipeline_by_campaign():
    rows = {r["id"]: r for r in SB.prosp_leads(snap(), LABELS)}
    assert set(rows) == {"13", "14", "15"}
    assert rows["13"] == {"id": "13", "name": "Test Practice A", "created": "2099-01-05", "stage": "Attempting", "since": "", "pum": 1234,
                          "camp": "test_campaign_a", "owner": "Owner Seven", "sdr": "sdr_one", "open": True, "c": "Paid Media", "d2": "test_campaign_a"}
    assert rows["14"]["camp"] == "" and rows["14"]["open"] is False and rows["15"]["open"] is False   # Qualified and Re-engage are not open


def _cv(d):
    return [{"id": k, "text": v} for k, v in d.items()]


ITEMS = [
    {"id": "1", "name": "Test Event", "group": {"id": "group_mma185mt"},
     "column_values": _cv({"date_mm8bq49e": "2099-01-10", "text_mm9gd88a": "test-event-2099-01", "numeric_mma179j6": "12", "numeric_mma1qmv": "10",
                           "numeric_mm8bkhfn": "9", "numeric_mma1evae": "45000", "numeric_mma1qjnk": "3", "numeric_mm8bwdgb": "1", "numeric_mm8bpd3r": "5000",
                           "numeric_mma1721b": "4000", "numeric_mma1yq4x": "8000", "numeric_mm8bsx0n": "", "dropdown_mm901dec": "Industry"}), "subitems": []},
    {"id": "2", "name": "Test Webinar Series", "group": {"id": "group_mma1jer3"}, "column_values": _cv({"date_mm8bq49e": "2099-01-03", "numeric_mma179j6": "7"}),
     "subitems": [{"id": "s2", "name": "2099-01-17 - Test", "column_values": _cv({"date0": "2099-01-17", "numeric_mma1rdsb": "3000", "numeric_mma1ep1": "2500"})},
                  {"id": "s1", "name": "2099-01-03 - Test", "column_values": _cv({"date0": "2099-01-03", "numeric_mma1xrf6": "4", "numeric_mma127j2": "1"})}]},
    {"id": "3", "name": "Elsewhere", "group": {"id": "topics"}, "column_values": [], "subitems": []},
]


def test_mkt_activity_is_cost_and_the_boards_counts_for_comparison_only():
    full = MA.build(ITEMS, asof="2099-01-20T00:00:00Z")
    full["items"][0]["start"] = "2099-02-03"
    out = MA.reduce(dict(full, items=[dict(full["items"][0], slug="ev-a", cost=250, status="Approved"), dict(full["items"][1], slug="web-1, WEB-2 ,web-3", cost=90, status="Done", sessions=[dict(full["items"][1]["sessions"][0], slug="web-1")])]))
    assert out["items"] == [{"id": "1", "code": "ev-a", "name": "Test Event", "date": "2099-02-03", "ref": {"leads": 10, "mqls": 9, "mql_pum": 45000, "deals": 3, "won": 1, "won_pum": 5000, "won_val": 4000, "open": 8000, "regs": 12}, "cost": 250},
                            {"id": "2#1", "code": "web-1", "name": "Test Webinar Series", "date": "2099-01-03", "cost": 90}, {"id": "2#2", "code": "WEB-2", "name": "Test Webinar Series", "date": "2099-01-03"}, {"id": "2#3", "code": "web-3", "name": "Test Webinar Series", "date": "2099-01-03"},     # several slugs are split before the Cost lookup; the Cost is counted once, on the first
                            {"id": "2:s1", "code": "web-1", "ref": {"regs": 4}}]      # a session's own slug carries the board's counts; no board name, group, series or date is kept
    assert out["asof"] == "2099-01-20T00:00:00Z"


def test_the_board_read_keeps_the_figures_as_they_are():
    out = MA.build(ITEMS, asof="2099-01-20T00:00:00Z")
    assert out["asof"] == "2099-01-20T00:00:00Z"
    assert [i["id"] for i in out["items"]] == ["1", "2"]   # the activity groups only, Events first
    ev = out["items"][0]
    assert ev["group"] == "Events" and ev["regs"] == 12 and ev["mqls"] == 9 and ev["mql_pum"] == 45000 and ev["won_pum"] == 5000 and "cost" not in ev
    web = out["items"][1]
    assert [s["date"] for s in web["sessions"]] == ["2099-01-03", "2099-01-17"]
    assert web["sessions"][1]["won_pum"] == 3000 and web["sessions"][0]["noshow"] == 1


class _Resp:
    def __init__(self, body):
        self.body = body

    def raise_for_status(self):
        pass

    def json(self):
        return self.body


class _Session:
    def __init__(self):
        self.calls = []

    def post(self, url, json, headers, timeout):
        self.calls.append(json)
        if "next_items_page" in json["query"]:
            return _Resp({"data": {"next_items_page": {"cursor": None, "items": ITEMS[1:]}}})
        return _Resp({"data": {"boards": [{"items_page": {"cursor": "c1", "items": ITEMS[:1]}}]}})


def test_fetch_reads_every_page():
    s = _Session()
    assert [i["id"] for i in MA.fetch_items("tok", s)] == ["1", "2", "3"] and len(s.calls) == 2


def test_no_token_is_a_note_not_a_failure():
    payload, why = MA.dataset(env={})
    assert payload is None and "MONDAY_API_TOKEN" in why


class _Hub:
    def __init__(self, total):
        self.total, self.bodies = total, []

    def call(self, method, path, json=None):
        self.bodies.append(json)
        return {"total": self.total}


def test_pre_publish_checks_count_only_and_monday_is_a_warning():
    from src.dashboard_build import attribution_checks
    snap = {"lead": {"1": {}, "2": {}, "3": {}}}
    out = {"lead_attr": {"leads": {"1": {"c": "Event", "d2": "ev-a", "cr": "2099-01-01"}, "2": {"c": "Sales"}, "3": {"c": "Event", "d2": "ev-a", "cr": "2099-01-02"}}},
           "deal_attr": {"deals": {}}, "act_events": {"events": []},
           "prosp_leads": [{"id": "2"}], "mkt_activity": {"items": [{"id": "1", "code": "ev-a", "ref": {"leads": 2}}, {"id": "2", "code": "ev-b", "ref": {"leads": 5}}]}}
    hub = _Hub(1)
    checks, warns = attribution_checks(hub, snap, out)
    assert [c["agree"] for c in checks] == [True, True]
    assert len(hub.bodies[0]["filterGroups"]) == 2           # in the Prospecting pipeline now, or created in it
    assert [w for w in warns if not w.startswith(("activity: the Activity performance total", "deals:"))] == []   # Atlas's figures agree with the board's (ev-b has no leads in Atlas: it is not a code Atlas knows)
    assert not any("(all time)" in w for w in warns) and any("total Leads (this month) is 0, the leads created in HubSpot are 1" in w for w in warns)   # all 3 leads are on rows (the one with no code on its category's row); the made-up dates are not this month
    out["mkt_activity"]["items"][0]["ref"]["leads"] = 9      # the board differs: a note, never a block
    checks, warns = attribution_checks(_Hub(1), snap, out)
    assert [c["agree"] for c in checks] == [True, True] and "leads 2 (monday 9)" in warns[0] and "known causes" in warns[1]
    snap["lead"]["4"] = {}                                   # a lead with no attribution at all: the check fails
    checks, _ = attribution_checks(_Hub(2), snap, out)
    assert [c["agree"] for c in checks] == [False, False]


def test_acceptance_comparisons_use_made_up_figures():
    from src.attribution_check import compare_with_board, leads_per_slug, release_failures
    act = {"items": [{"id": "1", "code": "ev-a", "cost": 3000, "ref": {"leads": 5, "mqls": 4, "deals": 2, "won": 1}}, {"id": "2", "code": "ev-b", "ref": {"leads": 3, "mqls": 1, "deals": 0, "won": 0}}]}
    board = {"items": [{"id": "1", "cost": 3000, "ref": {"leads": 5, "mqls": 4, "deals": 2, "won": 1}}, {"id": "2", "ref": {"leads": 4, "mqls": 1, "deals": 0, "won": 0}}]}
    assert compare_with_board(act, board) == [(2, "leads", 3, 4)]
    board["items"][0]["cost"] = 3500
    assert compare_with_board(act, board)[0] == (1, "cost", 3000, 3500)
    assert compare_with_board(act, {"items": []})[0][1] == "missing from the board"
    la = {"leads": {"1": {"c": "Event", "d2": "ev-a", "cr": "2099-01-01", "mq": 1, "pl": 700}, "2": {"c": "Event", "d2": "ev-a", "cr": "2099-01-02"}, "3": {"c": "Sales"}}}
    assert leads_per_slug(la) == {"ev-a": 2}
    da = {"deals": {"9": {"d2": "ev-a", "cr": "2099-01-05", "st": "won", "am": 1000, "cp": 5000}}}
    ev = {"events": [{"slug": "ev-a", "name": "x", "regs": 60}]}
    want = {"items": {"ev-a": {"leads": 2, "mqls": 1, "mql_pum": 700, "won_val": 1000, "won_pum": 5000, "regs": 60, "cost": 3000}}, "prosp": {"camp-x": 2}, "lead_sources": [{"slug": "ev-a", "c": "Event"}]}
    prosp = [{"camp": "camp-x"}, {"camp": "camp-x"}]
    assert release_failures(want, act, la, prosp, da, ev) == []
    assert [b[0] for b in release_failures({"items": {"ev-a": {"leads": 6}}, "prosp": {"camp-x": 3}}, act, la, prosp, da, ev)] == ["release item 1 leads", "release campaign 1 leads"]


def test_a_release_deal_is_checked_by_id():
    from src.attribution_check import release_failures
    da = {"deals": {"501": {"c": "Event", "d2": "ev-a"}}}
    ok = release_failures({"deals": [{"id": "501", "c": "Event", "d2": "ev-a"}]}, {"items": []}, {"leads": {}}, [], da)
    bad = release_failures({"deals": [{"id": "502", "c": "Event"}]}, {"items": []}, {"leads": {}}, [], da)
    assert ok == [] and bad == [("release deal 1 c", "Event", None)]


def test_marketing_events_registrations_less_cancellations_one_per_slug():
    from src import marketing_events as ME
    rows = [{"event_slug": "ev-a", "hs_event_name": " Event A ", "event_series": "S", "hs_start_datetime": "2099-01-07T07:00:00Z", "hs_end_datetime": "2099-01-07T15:00:00Z", "hs_registrations": "91", "hs_cancellations": "4", "hs_attendees": "70"},
            {"event_slug": "ev-b", "hs_event_name": "Event B", "hs_registrations": "60"},
            {"event_slug": "ev-c", "hs_event_name": "Event C", "hs_registrations": "2", "hs_cancellations": "5"},
            {"event_slug": "", "hs_event_name": "no slug: left out"}]
    ev = {e["slug"]: e for e in ME.build(rows, asof="2099-01-20T00:00:00Z")["events"]}
    assert ev["ev-a"] == {"slug": "ev-a", "name": "Event A", "series": "S", "start": "2099-01-07", "end": "2099-01-07", "regs": 87, "att": 70}
    assert ev["ev-b"]["regs"] == 60 and "att" not in ev["ev-b"] and ev["ev-c"]["regs"] == 0 and len(ev) == 3


class _ApiHub:
    """HubSpot's Marketing Events API as it answers: pages of events, the next page named by paging.next.after."""
    def __init__(self, fail=False):
        self.fail, self.calls = fail, []

    def call(self, method, path, params=None, json=None):
        if self.fail:
            raise RuntimeError("down")
        self.calls.append((method, path, params))
        ev = {"eventName": "A", "registrants": 3, "cancellations": 1, "attendees": 2, "startDateTime": "2099-01-07T07:00:00Z", "endDateTime": "2099-01-07T09:00:00Z", "appInfo": {"name": "Other app"},
              "customProperties": [{"name": "event_slug", "value": "ev-a"}, {"name": "event_series", "value": "S"}]}
        web = {"eventName": "Copy of Web", "registrants": 5, "cancellations": 0, "eventUrl": "https://watch.getcontrast.io/register/web-1-abcdef12", "appInfo": {"name": "Contrast webinars"}, "customProperties": []}
        if not (params or {}).get("after"):
            return {"results": [ev], "paging": {"next": {"after": "2"}}}
        return {"results": [web]}


def test_marketing_events_are_read_from_the_marketing_events_api_in_pages_and_a_failure_is_only_a_note():
    from src import marketing_events as ME
    hub = _ApiHub()
    ds, why = ME.dataset(hub)
    assert why is None and [c[1] for c in hub.calls] == ["/marketing/v3/marketing-events/"] * 2 and hub.calls[1][2]["after"] == "2" and hub.calls[0][2]["limit"] == 100
    ev = {e["slug"]: e for e in ds["events"]}
    assert ev["ev-a"] == {"slug": "ev-a", "name": "A", "series": "S", "start": "2099-01-07", "end": "2099-01-07", "regs": 2, "att": 2}   # registrants less cancellations
    assert ev["web-1-abcdef12"]["series"] == "Web" and ev["web-1-abcdef12"]["regs"] == 5 and ev["web-1-abcdef12"]["web"] == 1   # the app is the source: Contrast webinars
    ds, why = ME.dataset(_ApiHub(fail=True))
    assert ds is None and "act_events not refreshed" in why


def test_lead_and_deal_figures_follow_the_mql_rule_and_carry_what_the_table_counts():
    s = snap()
    s["lead"]["30"] = {"lead_source_category": "Event", "lead_source_detail_2": "x", "hs_pipeline": "lead-pipeline-id", "original_lead_pipeline": SB.PROSP_PIPELINE, "hs_createdate": "2099-02-03T10:00:00Z", "patient_list_size": "500"}
    s["lead"]["31"] = {"lead_source_category": "Event", "lead_source_detail_2": "x", "hs_pipeline": SB.PROSP_PIPELINE, "original_lead_pipeline": SB.PROSP_PIPELINE, "hs_createdate": "2099-02-04T10:00:00Z"}
    s["lead"]["32"] = {"lead_source_category": "Event", "lead_source_detail_2": "x", "hs_pipeline": "3996662008", "original_lead_pipeline": "lead-pipeline-id", "hs_createdate": "2099-02-05T10:00:00Z", "patient_list_size": "40"}
    la = SB.lead_attr(s, LABELS)["leads"]
    assert la["30"]["mq"] == 1 and la["30"]["cr"] == "2099-02-03" and la["30"]["pl"] == 500    # started in Prospecting, in MQL now: an MQL
    assert "mq" not in la["31"] and la["32"]["mq"] == 1 and la["32"]["pl"] == 40               # started in MQL, now Strategic: an MQL
    s["deal"]["40"] = {"lead_source_detail_2": "x", "createdate": "2099-03-01T00:00:00Z", "hs_is_closed_won": "true", "hs_is_closed": "true", "amount": "1000.5", "contracted_patient_list_size": "8000"}
    s["deal"]["41"] = {"lead_source_detail_2": "x", "createdate": "2099-03-02T00:00:00Z", "hs_is_closed_won": "false", "hs_is_closed": "true", "amount": "7"}
    da = SB.deal_attr(s, LABELS)["deals"]
    assert da["40"] == {"d2": "x", "cr": "2099-03-01", "st": "won", "am": 1000.5, "cp": 8000} and da["41"]["st"] == "lost" and "cp" not in da["41"]


def test_activity_figures_and_the_run_note_comparison_with_the_board():
    from src import activity as ACT
    la = {"leads": {"1": {"d2": "x", "cr": "2099-01-01", "mq": 1, "pl": 100}, "2": {"d2": "x", "cr": "2099-01-02"}, "3": {"d2": "no-item", "cr": "2099-01-02"}}}
    da = {"deals": {"9": {"d2": "x", "cr": "2099-01-05", "st": "open", "am": 50}}}
    fig = ACT.figures(la, da, {"events": [{"slug": "x", "regs": 7}, {"slug": "y", "regs": 0}]})
    assert fig["x"] == {"leads": 2, "mqls": 1, "mql_pum": 100, "deals": 1, "won": 0, "won_pum": 0, "won_val": 0, "open": 50, "regs": 7} and "y" in fig
    assert ACT.figures(la, da, None, lo="2099-01-02")["x"]["leads"] == 1
    board = {"items": [{"id": "1", "code": "x", "ref": {"leads": 1, "mqls": 1, "deals": 1}}]}
    w = ACT.warnings(la, da, None, board)
    assert w[0] == "activity x: Atlas leads 2 (monday 1)" and "known causes" in w[1] and "1 codes on leads or deals have no monday item (no cost): no-item" in w[2]


def test_codes_are_exact_keys_matched_to_the_board_after_trimming_ignoring_case_and_no_code_rows_count():
    from src import activity as ACT
    la = {"leads": {"1": {"c": "Email Marketing", "d2": "ICP | Nov26-Jan27 | C04 | Compliance", "cr": "2099-01-01"}, "2": {"c": "Email Marketing", "d2": "icp | nov26-jan27 | c04 | compliance", "cr": "2099-01-02"},
                    "3": {"c": "Email Marketing", "cr": "2099-01-03"}, "4": {"c": "Import", "cr": "2099-01-04", "mq": 1, "pl": 10}}}
    da = {"deals": {"9": {"c": "Import", "cr": "2099-01-05", "st": "won", "am": 5, "cp": 50}}}
    fig = ACT.figures(la, da, None)
    assert set(fig) == {"ICP | Nov26-Jan27 | C04 | Compliance", "icp | nov26-jan27 | c04 | compliance", "~Email Marketing", "~Import"}   # never lowercased or slugified: two codes, one row each
    assert fig["~Import"]["leads"] == 1 and fig["~Import"]["deals"] == 1 and fig["~Import"]["won_pum"] == 50 and fig["~Email Marketing"]["leads"] == 1
    board = {"items": [{"id": "1", "code": "  icp | NOV26-jan27 | c04 | compliance ", "ref": {"leads": 2}}]}
    assert ACT.warnings(la, da, None, board) == []                  # both exact codes match the board's slug (trimmed, any case) and add up to its 2 leads; the no-code rows are not codes
    assert ACT.total_warnings(la, da, None, 4, 4, "2099-01") == []
    assert ACT.total_warnings(la, da, None, 5, 3, "2099-01") == ["activity: the Activity performance total Leads (all time) is 4, the leads created in HubSpot are 5", "activity: the Activity performance total Leads (this month) is 4, the leads created in HubSpot are 3"]


def test_lead_attr_labels_carry_the_recent_campaign_options():
    labels = dict(LABELS, options=dict(LABELS["options"], recent_campaign={"ICP | Nov26-Jan27 | C04 | Compliance": "ICP Nov26 C04 Compliance"}))
    assert SB.lead_attr(snap(), labels)["labels"]["rc"] == {"ICP | Nov26-Jan27 | C04 | Compliance": "ICP Nov26 C04 Compliance"}


def test_webinar_sessions_take_their_code_from_the_url_and_their_series_from_the_name():
    from src import marketing_events as ME
    W = "Contrast webinars"
    u = "https://watch.getcontrast.io/register/"
    rows = [{"hs_object_source_detail_1": W, "hs_event_url": u + "test-a-live-overview-1a104459", "hs_event_name": "Test A Live Overview", "hs_registrations": "5", "hs_cancellations": "1", "hs_attendees": "2",
             "hs_start_datetime": "2099-03-02T12:45:00Z", "hs_end_datetime": "2099-03-02T13:00:00Z"},
            {"hs_object_source_detail_1": W, "hs_event_url": u + "test-a-live-overview", "hs_event_name": "Copy of Test A Live Overview", "hs_registrations": "2", "hs_start_datetime": "2099-01-05T10:00:00Z", "hs_end_datetime": "2099-01-05T11:00:00Z"},
            {"hs_object_source_detail_1": W, "hs_event_url": u + "test-a-live-overview", "hs_event_name": "Test A Live Overview", "hs_registrations": "3", "hs_attendees": "1", "hs_start_datetime": "2099-02-05T10:00:00Z", "hs_end_datetime": "2099-02-05T11:00:00Z"},
            {"hs_object_source_detail_1": "Other source", "hs_event_url": u + "not-a-webinar", "hs_event_name": "x"}, {"hs_object_source_detail_1": W, "hs_event_url": "", "hs_event_name": "no url"}]
    ev = {e["slug"]: e for e in ME.build(rows, asof="2099-01-20T00:00:00Z")["events"]}
    assert set(ev) == {"test-a-live-overview-1a104459", "test-a-live-overview"}
    assert ev["test-a-live-overview-1a104459"] == {"slug": "test-a-live-overview-1a104459", "name": "Test A Live Overview", "series": "Test A Live Overview", "start": "2099-03-02", "end": "2099-03-02", "regs": 4, "att": 2, "web": 1}
    shared = ev["test-a-live-overview"]   # two events share one URL: added together; the series name has no leading "Copy of"
    assert (shared["regs"], shared["att"], shared["start"], shared["end"], shared["series"], shared["web"]) == (5, 1, "2099-01-05", "2099-02-05", "Test A Live Overview", 1)
    assert ME.url_slug("https://x.io/register/a-b-12345678/?utm=1") == "a-b-12345678" and ME.series_name("  copy of Name ") == "Name"


def test_attendance_is_left_out_until_hubspot_has_some_but_a_webinar_always_has_a_number():
    from src import marketing_events as ME
    rows = [{"event_slug": "ev-up", "hs_event_name": "Upcoming", "hs_registrations": "4", "hs_attendees": "0"}, {"event_slug": "ev-none", "hs_event_name": "None recorded", "hs_registrations": "4"},
            {"event_slug": "ev-done", "hs_event_name": "Done", "hs_registrations": "4", "hs_attendees": "3"},
            {"hs_object_source_detail_1": "Contrast webinars", "hs_event_url": "https://watch.getcontrast.io/register/w-1", "hs_event_name": "W", "hs_registrations": "2", "hs_attendees": "0"}]
    ev = {e["slug"]: e for e in ME.build(rows)["events"]}
    assert "att" not in ev["ev-up"] and "att" not in ev["ev-none"] and ev["ev-done"]["att"] == 3   # a dash on the page
    assert ev["w-1"]["att"] == 0                                                                       # a webinar shows a number


def test_deal_lead_credits_each_deal_once_to_its_earliest_primary_lead_and_flags_two():
    s = snap()
    s["lead"]["40"] = {"hs_createdate": "2099-02-01T00:00:00Z", "hs_pipeline": "lead-pipeline-id", "_assoc": {"companies": ["900"]}}
    s["lead"]["41"] = {"hs_createdate": "2099-01-01T00:00:00Z", "hs_pipeline": "lead-pipeline-id"}
    s["deal"] = {"50": {"createdate": "2099-03-01T00:00:00Z", "hs_is_closed_won": "true", "hs_is_closed": "true", "amount": "100", "contracted_patient_list_size": "5000", "pipeline": "default", "closedate": "2099-04-01T00:00:00Z",
                        "_assoc": {"companies": ["900", "901"], "leads": ["40"], "lead_primary": ["40"]}},
                 "51": {"createdate": "2099-03-02T00:00:00Z", "hs_is_closed": "false", "amount": "7", "patient_list_size": "300", "_assoc": {"leads": ["40", "41"], "lead_primary": ["40", "41"]}},   # two primary leads
                 "52": {"createdate": "2099-03-03T00:00:00Z", "hs_is_closed_won": "true", "hs_is_closed": "true", "amount": "9", "_assoc": {"leads": ["41"]}},                                              # linked, not as primary
                 "53": {"createdate": "2099-03-04T00:00:00Z", "amount": "1", "_assoc": {"lead_primary": ["999"]}}}                                                                                       # primary lead not in the snapshot
    d = SB.deal_lead(s)["deals"]
    assert d["50"] == {"cr": "2099-03-01", "st": "won", "am": 100, "pp": "default", "co": "900", "cp": 5000, "cd": "2099-04-01", "pl": "40"}
    assert d["51"]["pl"] == "41" and d["51"]["mp"] == 1 and d["51"]["co"] == "d51" and d["51"]["cp"] == 300 and d["51"]["st"] == "open"      # the earliest-created primary lead is credited and the deal flagged
    assert "pl" not in d["52"] and "pl" not in d["53"] and d["52"]["st"] == "won" and len(d) == 4                                              # unattributed: no primary lead; each deal once


def test_lead_figures_carry_the_organisation_and_the_date_it_reached_sql():
    s = snap()
    s["lead"]["60"] = {"lead_source_category": "Event", "hs_createdate": "2099-01-01T00:00:00Z", "hs_pipeline": "lead-pipeline-id", "_assoc": {"companies": ["900", "901"]},
                       "hs_v2_date_entered_4992794873": "2099-02-10T10:00:00Z", "hs_v2_date_entered_2218634480": "2099-02-05T10:00:00Z"}
    r = SB.lead_attr(s, LABELS)["leads"]["60"]
    assert r["co"] == "900" and r["sq"] == "2099-02-05" and r["cu"] == "lead-pipeline-id"     # the earliest of scheduled, completed, qualified
    s["lead"]["61"] = {"lead_source_category": "Event", "hs_createdate": "2099-01-01T00:00:00Z"}
    assert "sq" not in SB.lead_attr(s, LABELS)["leads"]["61"]


def test_cohort_notes_count_unattributed_won_deals_two_primary_leads_and_cost_dated_by_monday_or_undated():
    from datetime import date
    from src import activity as ACT
    deals = {"deals": {"1": {"st": "won", "am": 1000, "cd": "2099-11-01"}, "2": {"st": "won", "am": 500, "cd": "2098-01-01"}, "3": {"st": "won", "am": 9, "pl": "10", "cd": "2099-11-02"},
                       "4": {"st": "open", "am": 1}, "5": {"st": "open", "pl": "10", "mp": 1}}}
    board = {"items": [{"code": "ev-a", "cost": 300, "date": "2099-12-30"}, {"code": "from-monday", "cost": 50, "date": "2099-11-01"}, {"code": "no-date", "cost": 70}, {"code": "ev-b", "date": "2099-10-01"}]}
    events = {"events": [{"slug": "EV-A", "start": "2099-10-05"}]}
    la = {"leads": {"1": {"d2": "ev-b", "cr": "2099-10-01"}}}
    assert ACT.fy_start(date(2099, 12, 15)) == "2099-10-01" and ACT.fy_start(date(2099, 3, 1)) == "2098-10-01"
    assert ACT.cost_dates(board, events, la) == {"ev-a": ("2099-10-05", "event"), "from-monday": ("2099-11-01", "monday"), "no-date": ("", "")}    # HubSpot event, then first HubSpot lead, then monday's date, else none
    n = ACT.cohort_notes(deals, la, events, board, date(2099, 12, 15))
    assert n[0] == "deals: 2 won deals have no primary lead (£1,500); 1 of them closed this financial year (£1,000); each of the 5 deals is counted once"
    assert n[1] == "deals: 1 deals have two primary leads (credited to the earliest-created): 5"
    assert n[2] == "cost: £50 of monday Cost on 1 codes is dated by monday's own date (no HubSpot event, no HubSpot lead): from-monday"
    assert n[3] == "cost: £70 of monday Cost on 1 codes has no date at all (no HubSpot event, no HubSpot lead, no monday date): no-date"


def test_a_cost_counts_only_on_an_approved_or_done_item_and_the_rest_are_listed():
    from src import activity as ACT
    base = {"id": "1", "name": "N", "group": "Events", "start": "2099-01-01"}
    items = [dict(base, id="1", slug="a", cost=100, status="Approved"), dict(base, id="2", slug="b", cost=200, status="Done"), dict(base, id="3", slug="c", cost=300, status="Declined"),
             dict(base, id="4", slug="d", cost=400, status="Under Review"), dict(base, id="5", slug="e", cost=500), dict(base, id="6", slug="f", status="Declined"), dict(base, id="7", slug="g, h", cost=50, status="Pipeline")]
    out = MA.reduce({"items": items, "asof": "x", "board": 1})
    cost = {e["code"]: e.get("cost") for e in out["items"]}
    assert cost["a"] == 100 and cost["b"] == 200 and all(cost[c] is None for c in "cdefgh")                     # only Approved or Done is spend; the others are quotes
    assert out["excluded"] == [{"code": "c", "cost": 300, "status": "Declined"}, {"code": "d", "cost": 400, "status": "Under Review"}, {"code": "e", "cost": 500, "status": "(blank)"}, {"code": "g", "cost": 50, "status": "Pipeline"}]   # an item with no Cost is not listed
    n = ACT.cohort_notes({"deals": {}}, {"leads": {}}, {"events": []}, out, __import__("datetime").date(2099, 12, 15))
    assert any(x == "cost: £1,250 of monday Cost on 4 items is not counted because the Status is not Approved or Done: c (Declined), d (Under Review), e ((blank)), g (Pipeline)" for x in n)


def test_deal_lead_marks_new_business_deals_only_by_type_or_its_label():
    from tools.dashboard_sync import snapshot_builders as SB
    deal = lambda t=None, **k: dict({"createdate": "2026-10-01T00:00:00Z", "pipeline": "default", **({"dealtype": t} if t else {})}, **k)  # noqa: E731
    snap = {"lead": {}, "deal": {"1": deal("newbusiness"), "2": deal("New Business GP eMR"), "3": deal("Existing Business - Freemium"), "4": deal("Renewal"), "5": deal(), "6": deal("nb_internal")}}
    rows = SB.deal_lead(snap, {"options": {"dealtype": {"nb_internal": "New Business"}}})["deals"]
    assert {i: r.get("nb") for i, r in rows.items()} == {"1": 1, "2": 1, "3": None, "4": None, "5": None, "6": 1}
