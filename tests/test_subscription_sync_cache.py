"""The main sync's subscription lookup: the cache leaves out only addresses it can vouch for, everyone is looked up on a full run, and every full run measures what the cache would have missed."""
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

from src import subscription_sync as ss

NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)   # a Friday
MONDAY = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)
MI = "621322507"


class Hub:
    def __init__(self, status):
        self.status, self.lookups = status, []

    def call(self, method, path, **kw):
        email = unquote(path.rsplit("/", 1)[1])
        self.lookups.append(email)
        return {"subscriptionStatuses": [{"id": MI, "status": self.status[email]}]}


class Rest:
    def __init__(self, people, stored, cache=None):
        """people: {urn: email}; stored: {urn: status Atlas holds}; cache: {address: days since verified}."""
        self.people, self.stored = people, stored
        self.kv = {ss.CACHE_KEY: {"entries": {ss.ehash(e): (NOW - timedelta(days=d)).isoformat() for e, d in cache.items()}}} if cache is not None else {}
        self.applied = []

    def select_all(self, table, cols="*", order="id", params=None, page=1000):
        if table == "contact_status":
            return [{"contact_urn": u, "status": "eligible", "reasons": [], "excluded": None} for u in self.people]
        if table == "contacts":
            return [{"contact_urn": u, "email": e} for u, e in self.people.items()]
        if table == "contact_hubspot":
            return [{"contact_urn": u, "hs_mkt_subscription": self.stored.get(u)} for u in self.people]
        if table == "kv_state":
            k = (params or {}).get("key", "").replace("eq.", "")
            return [{"value": self.kv[k]}] if k in self.kv else []
        return []

    def rpc(self, name, args):
        self.applied += args["items"]
        return len(args["items"])

    def upsert(self, table, rows, on_conflict, batch=500):
        for r in rows:
            self.kv[r["key"]] = r["value"]


def run(monkeypatch, hub, rest, incremental=False, now=NOW):
    monkeypatch.setenv("SUBSCRIPTION_INCREMENTAL", "1" if incremental else "0")
    monkeypatch.delenv("SUBSCRIPTION_FULL", raising=False)
    return ss.sync_subscription(rest, hub, now.isoformat())


def test_by_default_everyone_is_looked_up_and_the_cache_is_measured_and_saved(monkeypatch):
    hub = Hub({"a@x.org": "SUBSCRIBED", "b@x.org": "NOT_SUBSCRIBED", "c@x.org": "SUBSCRIBED"})
    rest = Rest({1: "a@x.org", 2: "b@x.org", 3: "c@x.org"}, {1: "SUBSCRIBED", 2: "SUBSCRIBED", 3: None}, cache={"a@x.org": 1, "b@x.org": 1})
    out = run(monkeypatch, hub, rest)
    assert sorted(hub.lookups) == ["a@x.org", "b@x.org", "c@x.org"]      # unchanged behaviour: all three
    c = out["subscription_cache"]
    assert c["mode"] == "full" and c["would_skip"] == 2 and c["missed_status_changes"] == 1      # b was cached subscribed and Atlas held SUBSCRIBED, but it really is not
    assert set(rest.kv[ss.CACHE_KEY]["entries"]) == {ss.ehash("a@x.org"), ss.ehash("c@x.org")}   # only verified subscribed addresses are remembered
    assert {i["contact_urn"]: i["status"] for i in rest.applied} == {1: "SUBSCRIBED", 2: "NOT_SUBSCRIBED", 3: "SUBSCRIBED"}


def test_the_incremental_run_skips_only_what_the_cache_and_atlas_both_vouch_for(monkeypatch):
    hub = Hub({"stale@x.org": "SUBSCRIBED", "new@x.org": "SUBSCRIBED", "held@x.org": "SUBSCRIBED", "moved@x.org": "SUBSCRIBED"})
    rest = Rest({1: "ok@x.org", 2: "stale@x.org", 3: "new@x.org", 4: "held@x.org", 5: "moved@x.org"},
                {1: "SUBSCRIBED", 2: "SUBSCRIBED", 3: None, 4: "NOT_SUBSCRIBED", 5: "SUBSCRIBED"},
                cache={"ok@x.org": 2, "stale@x.org": 9, "held@x.org": 1, "before@x.org": 1})      # moved@x.org changed address (its old address is cached, the new one is not)
    out = run(monkeypatch, hub, rest, incremental=True)
    assert sorted(hub.lookups) == ["held@x.org", "moved@x.org", "new@x.org", "stale@x.org"]   # ok@x.org alone is skipped: Atlas must hold SUBSCRIBED, the check must be recent, the address the same
    assert out["subscription_cache"]["mode"] == "incremental" and out["subscription_cache"]["skipped_lookups"] == 1
    entries = rest.kv[ss.CACHE_KEY]["entries"]
    assert entries[ss.ehash("ok@x.org")] == (NOW - timedelta(days=2)).isoformat()             # a skipped address keeps its own verification time
    assert ss.ehash("before@x.org") not in entries and ss.ehash("new@x.org") in entries


def test_monday_and_an_empty_cache_look_everyone_up_even_when_incremental_is_on(monkeypatch):
    status = {"a@x.org": "SUBSCRIBED", "b@x.org": "SUBSCRIBED"}
    people, stored = {1: "a@x.org", 2: "b@x.org"}, {1: "SUBSCRIBED", 2: "SUBSCRIBED"}
    hub = Hub(status)
    run(monkeypatch, hub, Rest(people, stored, cache={"a@x.org": 1, "b@x.org": 1}), incremental=True, now=MONDAY)
    assert sorted(hub.lookups) == ["a@x.org", "b@x.org"]
    hub = Hub(status)
    run(monkeypatch, hub, Rest(people, stored), incremental=True)                  # no cache row
    assert sorted(hub.lookups) == ["a@x.org", "b@x.org"]


def test_a_failed_lookup_is_never_cached_or_recorded(monkeypatch):
    class Failing(Hub):
        def call(self, method, path, **kw):
            raise RuntimeError("HubSpot 500")
    rest = Rest({1: "a@x.org"}, {1: "SUBSCRIBED"}, cache={"a@x.org": 1})
    out = run(monkeypatch, Failing({}), rest)
    assert rest.applied == [] and out["subscription_unreadable"] == 1 and rest.kv[ss.CACHE_KEY]["entries"] == {}
