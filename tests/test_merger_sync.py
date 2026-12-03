"""Mergers decided in Atlas are made in HubSpot by the sync (made-up practices and a fake HubSpot; no names, no network)."""
from src import hubspot_sync as H

PRACTICES = {
    "A1": {"ods_code": "A1", "practice_name": "Elmwood Surgery", "merged_into": "B2", "total_patients": 0, "postcode": "AB1 2CD", "merged_at": "2026-11-02T10:00:00+00:00"},
    "B2": {"ods_code": "B2", "practice_name": "New Medical Centre", "merged_into": None, "total_patients": 9000, "postcode": "EF3 4GH"},
}


def rows(**over):
    base = {"ods_code": "A1", "hubspot_company_id": "101", "hubspot_operating_status": "active", "hubspot_org_type": "practice", "hubspot_list_size": 5000, "hubspot_company_status": "Prospective Customer"}
    return [{**base, **over}, {"ods_code": "B2", "hubspot_company_id": "202", "hubspot_operating_status": "active", "hubspot_org_type": "practice"}]


def test_an_accepted_merger_not_yet_in_hubspot_is_planned():
    (it,) = H.plan_mergers(PRACTICES, rows(), [])
    assert (it["ods"], it["id"], it["parent_id"], it["org_type"], it["zero"], it["date"]) == ("A1", "101", "202", "practice", True, "2026-11-02")


def test_already_merged_and_linked_drops_off():
    assert H.plan_mergers(PRACTICES, rows(hubspot_operating_status="merged", hubspot_successor_company_id="202"), []) == []


def test_a_customer_is_left_for_a_person():
    assert H.plan_mergers(PRACTICES, rows(hubspot_company_status="Current Customer"), []) == []
    assert H.plan_mergers(PRACTICES, rows(hubspot_customer=True), []) == []


def test_a_successor_without_a_hubspot_company_is_skipped():
    r = rows()
    r[1]["hubspot_company_id"] = None
    assert H.plan_mergers(PRACTICES, r, []) == []


def test_a_continuing_site_makes_the_company_a_branch_site():
    branches = [{"resolution": "branch", "match_status": "auto", "status": "Active", "practice_code": "B2", "postcode": "AB1 2CD", "branch_name": "Elmwood Surgery Branch"}]
    (it,) = H.plan_mergers(PRACTICES, rows(), branches)
    assert it["org_type"] == "branch_site"


class FakeHub:
    def __init__(self, labels=None, fail_on=None):
        self.calls, self.labels, self.fail_on = [], labels if labels is not None else ["Successor Practice", "Parent Practice"], fail_on

    def call(self, method, path, **kw):
        self.calls.append((method, path, kw.get("json")))
        if method == "GET" and path.endswith("/labels"):
            return {"results": [{"label": n, "category": "USER_DEFINED", "typeId": 10 + i} for i, n in enumerate(self.labels)]}
        if self.fail_on and self.fail_on in path:
            raise RuntimeError("HubSpot 500")
        return {}


class FakeRest:
    def __init__(self):
        self.rows = []

    def upsert(self, table, rows, on_conflict, batch=500):
        self.rows += rows


def test_the_writes_follow_the_buttons_order_with_the_status_last():
    items = H.plan_mergers(PRACTICES, rows(), [])
    hub, rest = FakeHub(), FakeRest()
    done, errors = H.push_mergers(rest, hub, items)
    writes = [(m, p.split("/")[-1] if m == "PUT" else "props", j) for m, p, j in hub.calls if m in ("PATCH", "PUT")]
    assert errors == [] and len(done) == 1
    assert [w[0] for w in writes] == ["PATCH", "PUT", "PATCH"]
    assert writes[0][2]["properties"]["lifecyclestage"] == "6366279924" and writes[0][2]["properties"]["patient_list_size"] == "0" and "operating_status" not in writes[0][2]["properties"]
    assert writes[1][2] == [{"associationCategory": "USER_DEFINED", "associationTypeId": 10}]
    assert writes[2][2] == {"properties": {"operating_status": "merged"}}
    assert rest.rows[0]["hubspot_operating_status"] == "merged" and rest.rows[0]["hubspot_successor_company_id"] == "202"


def test_a_missing_label_stops_everything_before_any_write():
    hub = FakeHub(labels=["Federation"])
    done, errors = H.push_mergers(FakeRest(), hub, H.plan_mergers(PRACTICES, rows(), []))
    assert done == [] and "Successor Practice" in errors[0]
    assert [c for c in hub.calls if c[0] in ("PATCH", "PUT", "POST")] == []


def test_one_company_failing_does_not_stop_the_next():
    practices = {**PRACTICES, "C3": {"ods_code": "C3", "practice_name": "Third Surgery", "merged_into": "B2", "total_patients": 0, "postcode": "ZZ9 9ZZ"}}
    r = rows() + [{"ods_code": "C3", "hubspot_company_id": "303", "hubspot_operating_status": "active", "hubspot_org_type": "practice", "hubspot_list_size": 0}]
    items = H.plan_mergers(practices, r, [])
    hub = FakeHub(fail_on="/companies/101")
    done, errors = H.push_mergers(FakeRest(), hub, items)
    assert [d["ods"] for d in done] == ["C3"] and len(errors) == 1 and errors[0].startswith("A1")
    assert not any(c[0] == "PATCH" and c[2] == {"properties": {"operating_status": "merged"}} and "/101" in c[1] for c in hub.calls)   # the failed company never got its status
