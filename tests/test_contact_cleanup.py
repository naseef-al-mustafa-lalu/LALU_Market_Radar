from src import contact_cleanup as cc


class FakeResp:
    def __init__(self, code, body=None):
        self.status_code, self._b, self.text, self.ok = code, body or {}, "x", code < 400

    def json(self):
        return self._b


class FakeHub:
    def __init__(self, existing):
        self.existing, self.calls = set(existing), []

    def lookup(self, oid, kind="contacts"):
        return (True, oid) if oid in self.existing else (False, None)

    def call(self, method, path, **kw):
        self.calls.append((method, path))
        body = kw.get("json")
        return FakeResp(200, {"id": body.get("primaryObjectId", "")} if isinstance(body, dict) else {})


def row(action, **kw):
    return {"action": action, "other_id": "", "company_id": "", **kw}


def test_dry_run_changes_nothing():
    hub = FakeHub({"2"})
    res, _, keep = cc.apply_one(hub, row("merge", other_id="2"), "1", False)
    assert res == "dry run - would merge" and keep == "1" and hub.calls == []


def test_merge_live_posts_and_keeps_id():
    hub = FakeHub({"2"})
    res, detail, keep = cc.apply_one(hub, row("merge", other_id="2"), "1", True)
    assert res == "ok" and keep == "1" and hub.calls == [("POST", "/crm/v3/objects/contacts/merge")]


def test_merge_skipped_when_other_gone():
    res, _, _ = cc.apply_one(FakeHub(set()), row("merge", other_id="2"), "1", True)
    assert res.startswith("skipped")


def test_company_and_title_actions():
    hub = FakeHub({"9"})
    assert cc.apply_one(hub, row("set_primary_company", company_id="9"), "1", True)[0] == "ok"
    assert cc.apply_one(hub, row("remove_company", company_id="9"), "1", True)[0] == "ok"
    assert cc.apply_one(hub, row("clear_jobtitle"), "1", True)[0] == "ok"
    assert [c[0] for c in hub.calls] == ["PUT", "DELETE", "PATCH"]
