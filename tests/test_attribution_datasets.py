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
    assert out["leads"]["10"] == {"c": "Event", "d1": "Test Event Series", "ct": "Event", "op": "lead-pipeline-id", "d2": "test-event-2099-01"}
    assert out["leads"]["11"] == {"c": "Email Marketing"}   # the internal value, not the label "Email"
    assert "12" not in out["leads"]   # nothing recorded: left out, never filled from the contact
    assert out["labels"]["c"]["Email Marketing"] == "Email" and out["labels"]["op"]["lead-pipeline-id"] == "MQL Pipeline"
    assert out["labels"]["group"]["Direct Traffic"] == "Marketing sourced" and out["labels"]["group"]["Meeting Link"] == "Outbound and sales-led"


def test_every_source_category_has_a_group():
    for v in ("Event", "Webinar", "Email Marketing", "Paid Media", "Direct Traffic", "Organic", "Import", "Oscar API", "Sales", "Meeting Link", "Referrals", "Other", "Workflow", "Unknown"):
        assert v in SB.SOURCE_GROUP


def test_deal_attr_copies_only_deals_with_attribution():
    out = SB.deal_attr(snap(), LABELS)["deals"]
    assert out == {"20": {"c": "Event", "op": "lead-pipeline-id", "d2": "test-event-2099-01"}}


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


def test_mkt_activity_keeps_the_board_figures_as_they_are():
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
    out = {"lead_attr": {"leads": {"1": {"c": "Event", "d2": "ev-a"}, "2": {"c": "Sales"}, "3": {"c": "Event", "d2": "ev-a"}}},
           "prosp_leads": [{"id": "2"}], "mkt_activity": {"items": [{"slug": "ev-a", "leads": 2}, {"slug": "ev-b", "leads": 5}, {"name": "no slug"}]}}
    hub = _Hub(1)
    checks, warns = attribution_checks(hub, snap, out)
    assert [c["agree"] for c in checks] == [True, True]
    assert len(hub.bodies[0]["filterGroups"]) == 2           # in the Prospecting pipeline now, or created in it
    assert len(warns) == 1 and "1 of 2" in warns[0]         # only the item whose Leads differ; monday never blocks
    snap["lead"]["4"] = {}                                   # a lead with no attribution at all: the check fails
    checks, _ = attribution_checks(_Hub(2), snap, out)
    assert [c["agree"] for c in checks] == [False, False]


def test_acceptance_comparisons_use_made_up_figures():
    from src.attribution_check import compare_with_board, leads_per_slug, release_failures
    act = {"items": [{"id": "1", "slug": "ev-a", "leads": 5, "mqls": 4, "deals": 2, "won": 1, "won_val": 1000}, {"id": "2", "slug": "ev-b", "leads": 3, "mqls": 1, "deals": 0, "won": 0}]}
    board = {"items": [{"id": "1", "leads": 5, "mqls": 4, "deals": 2, "won": 1}, {"id": "2", "leads": 4, "mqls": 1, "deals": 0, "won": 0}]}
    assert compare_with_board(act, board) == [(2, "leads", 3, 4)]
    assert compare_with_board(act, {"items": []})[0][1] == "missing from the board"
    la = {"leads": {"1": {"c": "Event", "d2": "ev-a"}, "2": {"c": "Event", "d2": "ev-a"}, "3": {"c": "Sales"}}}
    assert leads_per_slug(la) == {"ev-a": 2}
    want = {"items": {"ev-a": {"leads": 5, "won_val": 1000}}, "prosp": {"camp-x": 2}, "lead_sources": [{"slug": "ev-a", "c": "Event"}]}
    prosp = [{"camp": "camp-x"}, {"camp": "camp-x"}]
    assert release_failures(want, act, la, prosp) == []
    assert [b[0] for b in release_failures({"items": {"ev-a": {"leads": 6}}, "prosp": {"camp-x": 3}}, act, la, prosp)] == ["release item 1 leads", "release campaign 1 leads"]


def test_a_release_deal_is_checked_by_id():
    from src.attribution_check import release_failures
    da = {"deals": {"501": {"c": "Event", "d2": "ev-a"}}}
    ok = release_failures({"deals": [{"id": "501", "c": "Event", "d2": "ev-a"}]}, {"items": []}, {"leads": {}}, [], da)
    bad = release_failures({"deals": [{"id": "502", "c": "Event"}]}, {"items": []}, {"leads": {}}, [], da)
    assert ok == [] and bad == [("release deal 1 c", "Event", None)]
