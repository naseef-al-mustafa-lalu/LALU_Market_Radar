"""The opt-in job's status cache: what the incremental run may skip, what it must never skip, how a miss is measured, and the fail-closed opt-out search."""
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

import pytest

from src import marketing_optin as mo

NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)
MI = mo.MARKETING_INFORMATION


class Hub:
    """HubSpot stand-in: contact props by id, subscription status by address, an opt-out search, and the writes it receives."""
    def __init__(self, props, status, search_total=None, search_error=False):
        self.props, self.status, self.writes, self.lookups, self.search_total, self.search_error = props, status, [], [], search_total, search_error

    def call(self, method, path, **kw):
        body = kw.get("json") or {}
        if path.endswith("/contacts/search"):
            if body["filterGroups"][0]["filters"][0]["propertyName"] == "um_source_detail_1":
                return {"results": []}
            if self.search_error:
                raise RuntimeError("HubSpot 500")
            ids = sorted(i for i, p in self.props.items() if mo.opted_out(p))
            total = len(ids) if self.search_total is None else self.search_total
            start = int(body.get("after") or 0)
            page = ids[start:start + 2]
            nxt = {"paging": {"next": {"after": str(start + 2)}}} if start + 2 < len(ids) else {}
            return {"total": total, "results": [{"id": i} for i in page], **nxt}
        if path.endswith("/contacts/batch/read"):
            return {"results": [{"id": x["id"], "properties": self.props.get(x["id"], {})} for x in body["inputs"]]}
        if "/status/email/" in path:
            email = unquote(path.rsplit("/", 1)[1])
            self.lookups.append(email)
            return {"subscriptionStatuses": [{"id": MI, "status": self.status[email]}]}
        if path.endswith("/subscribe"):
            self.writes.append(body["emailAddress"])
            return {}
        raise AssertionError(path)


class Rest:
    def __init__(self, contacts, cache=None):
        self.contacts, self.kv = contacts, ({mo.CACHE_KEY: {"entries": cache, "saved_at": "x"}} if cache is not None else {})

    def select_all(self, table, cols="*", order="id", params=None, page=1000):
        if table == "contacts":
            return self.contacts
        if table == "contact_nb":
            return []
        if table == "kv_state":
            k = (params or {}).get("key", "").replace("eq.", "")
            return [{"value": self.kv[k]}] if k in self.kv else []
        return []

    def upsert(self, table, rows, on_conflict, batch=500):
        assert table == "kv_state"
        for r in rows:
            self.kv[r["key"]] = r["value"]


def contacts(*pairs):
    return [{"contact_urn": i, "email": e, "hubspot_contact_id": str(i), "source": "apollo"} for i, e in pairs]


def entry(email, status="S", days_ago=1):
    return {"h": mo.ehash(email), "s": status, "at": (NOW - timedelta(days=days_ago)).isoformat()}


def test_a_cached_subscribed_contact_is_skipped_only_with_the_same_address_and_a_recent_check():
    assert mo.skippable(entry("a@x.org"), "A@x.org", NOW)                       # same address (case ignored), checked yesterday
    assert not mo.skippable(entry("a@x.org"), "b@x.org", NOW)                   # the address changed
    assert not mo.skippable(entry("a@x.org", days_ago=9), "a@x.org", NOW)       # checked more than 8 days ago
    assert not mo.skippable(entry("a@x.org", status="O"), "a@x.org", NOW)       # only a cached subscribed contact is ever skipped
    assert not mo.skippable(None, "a@x.org", NOW) and not mo.skippable({"h": "x", "s": "S", "at": "junk"}, "a@x.org", NOW)


def test_the_search_pages_and_fails_closed():
    hub = Hub({str(i): {"hs_email_optout": "true"} for i in range(1, 6)}, {})
    assert mo.search_opted_out(hub) == {"1", "2", "3", "4", "5"}                # five found over three pages
    with pytest.raises(RuntimeError):
        mo.search_opted_out(Hub({"1": {"hs_email_optout": "true"}}, {}, search_total=9500))   # near HubSpot's search cap: not trusted
    with pytest.raises(RuntimeError):
        mo.search_opted_out(Hub({"1": {"hs_email_optout": "true"}, "2": {"hs_email_optout": "true"}}, {}, search_total=5))   # a short read
    with pytest.raises(RuntimeError):
        mo.search_opted_out(Hub({}, {}, search_error=True))


def test_a_miss_is_a_cached_subscribed_contact_whose_real_status_changed_with_no_opt_out_flag():
    cache = {"1": entry("a@x.org"), "2": entry("b@x.org"), "3": entry("c@x.org"), "4": entry("d@x.org")}
    nonopt = {"1": "a@x.org", "2": "b@x.org", "3": "c@x.org"}                   # 4 is opted out now
    current = {"a@x.org": ("SUBSCRIBED", ""), "b@x.org": ("NOT_SUBSCRIBED", ""), "c@x.org": ("MISSING", "")}
    m = mo.measure(cache, nonopt, current, {"4"}, NOW)
    assert m["would_skip"] == 3 and m["missed_status_changes"] == 2 and m["opted_out_since_cached"] == 1 and m["would_look_up"] == 0


def test_the_cross_check_counts_what_the_search_missed():
    assert mo.cross_check({"1", "2", "3"}, {"1", "2"}, {"1", "3", "99"}) == {"search_total_candidates_opted_out": 2, "search_missed_opt_outs": 1, "search_extra": 1}


def run(monkeypatch, hub, rest, incremental=False, monday=False):
    monkeypatch.setenv("OPTIN_INCREMENTAL", "1" if incremental else "0")
    monkeypatch.setattr(mo, "full_check_day", lambda now: monday)
    monkeypatch.setattr(mo, "datetime", type("D", (), {"now": staticmethod(lambda tz=None: NOW), "fromisoformat": staticmethod(datetime.fromisoformat)}))
    return mo.run(rest, hub, apply=True, sources=("apollo",), report=False)


def test_by_default_everyone_is_looked_up_the_cache_is_measured_and_saved(monkeypatch):
    hub = Hub({"1": {}, "2": {}, "3": {"hs_email_optout": "true"}}, {"a@x.org": "SUBSCRIBED", "b@x.org": "NOT_SUBSCRIBED"})
    rest = Rest(contacts((1, "a@x.org"), (2, "b@x.org"), (3, "c@x.org")), cache={"1": entry("a@x.org"), "2": entry("b@x.org")})
    r = run(monkeypatch, hub, rest)
    assert sorted(hub.lookups) == ["a@x.org", "b@x.org"] and hub.writes == ["b@x.org"]     # unchanged behaviour: both non-opted-out contacts looked up, the not-subscribed one subscribed
    assert r["cache"]["mode"] == "full" and r["cache"]["missed_status_changes"] == 1 and r["subscribed_now"] == 1
    saved = rest.kv[mo.CACHE_KEY]["entries"]
    assert saved["1"]["s"] == "S" and saved["2"]["s"] == "S" and saved["3"]["s"] == "O"      # verified, just subscribed, opted out


def test_the_incremental_run_looks_up_only_what_the_cache_cannot_vouch_for(monkeypatch):
    hub = Hub({str(i): {} for i in range(1, 7)} | {"7": {"hs_email_optout": "true"}},
              {"new@x.org": "NOT_SUBSCRIBED", "moved@x.org": "SUBSCRIBED", "old@x.org": "SUBSCRIBED"})
    rest = Rest(contacts((1, "ok@x.org"), (2, "ok2@x.org"), (3, "new@x.org"), (4, "moved@x.org"), (5, "old@x.org"), (7, "gone@x.org")),
                cache={"1": entry("ok@x.org"), "2": entry("ok2@x.org"), "4": entry("before@x.org"), "5": entry("old@x.org", days_ago=9), "7": entry("gone@x.org")})
    r = run(monkeypatch, hub, rest, incremental=True)
    assert sorted(hub.lookups) == ["moved@x.org", "new@x.org", "old@x.org"]      # unknown, changed address, stale entry; the two good ones skipped
    assert hub.writes == ["new@x.org"]                                            # and "gone", cached subscribed but opted out in HubSpot, is never written to
    assert r["cache"]["mode"] == "incremental" and r["cache"]["skipped_lookups"] == 2
    saved = rest.kv[mo.CACHE_KEY]["entries"]
    assert saved["7"]["s"] == "O" and saved["3"]["s"] == "S" and saved["1"]["at"] == entry("ok@x.org")["at"]    # a skipped entry keeps its own verification time


def test_monday_or_an_empty_cache_checks_everyone_even_when_incremental_is_on(monkeypatch):
    status = {"a@x.org": "SUBSCRIBED", "b@x.org": "SUBSCRIBED"}
    hub = Hub({"1": {}, "2": {}}, status)
    run(monkeypatch, hub, Rest(contacts((1, "a@x.org"), (2, "b@x.org")), cache={"1": entry("a@x.org"), "2": entry("b@x.org")}), incremental=True, monday=True)
    assert sorted(hub.lookups) == ["a@x.org", "b@x.org"]
    hub = Hub({"1": {}, "2": {}}, status)
    run(monkeypatch, hub, Rest(contacts((1, "a@x.org"), (2, "b@x.org"))), incremental=True)     # no cache row at all
    assert sorted(hub.lookups) == ["a@x.org", "b@x.org"]


def test_a_failed_search_never_stops_the_job_and_is_reported(monkeypatch):
    hub = Hub({"1": {}}, {"a@x.org": "SUBSCRIBED"}, search_error=True)
    r = run(monkeypatch, hub, Rest(contacts((1, "a@x.org"))))
    assert "search_check_error" in r and r["already_subscribed"] == 1
