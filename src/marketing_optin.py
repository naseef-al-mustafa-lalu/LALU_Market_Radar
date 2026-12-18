"""Opt contacts that Atlas added to HubSpot (enriched by Apollo; Oscar ones only when asked for) into the Marketing Information subscription, as the team decided.
Left alone: anyone with an opt-out (unsubscribed from all email, or opted out of Marketing Information), and anyone already subscribed. HubSpot-origin contacts are not touched.
The write is HubSpot's subscribe call with a legal basis and an explanation, so each contact carries the reason. Dry run unless APPLY=1; prints counts only (no names or addresses)."""
import hashlib
import json
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .common import Rest
from .hubspot_sync import Hub, read_objects
from .subscription_status import MARKETING_INFORMATION, statuses

SOURCES = ("oscar", "apollo", "hubspot")   # every contact Atlas holds, whatever its source (team decision, December 2026): anyone not opted out or unsubscribed is opted in
LEGAL_BASIS = "LEGITIMATE_INTEREST_OTHER"
# The earlier wording ("... by team decision, Nov 2026"), kept so the contacts that carry it can be found and rewritten.
OLD_EXPLANATIONS = {
    "B2B contact at an NHS practice (from Oscar or enriched by Apollo): opted in to Marketing Information by team decision, Nov 2026. Unsubscribes are honoured.",
    "B2B contact at an NHS practice or network, added from Atlas: opted in to Marketing Information by team decision, Nov 2026. Unsubscribes are honoured.",
}
SOURCE_TEXT = {"oscar": "Source: Oscar data.", "apollo": "Source: Apollo.", "profile": "Added from Atlas.", "hubspot": "Source: existing HubSpot record."}


def explanation(source=None):
    """Why the contact can be emailed: legitimate interest, who they are, where their details came from, and that they can unsubscribe."""
    return ("Legitimate interest: B2B contact at an NHS practice or network, contacted in their professional role about services relevant to that role. "
            + SOURCE_TEXT.get(source or "", "Source: Oscar data or Apollo.") + " They can unsubscribe at any time.")


# ---------------- the status cache: which contacts the incremental run may leave unlooked ----------------
# Looking up every contact's subscription one by one (about 20,000 calls) takes about 18 minutes a day, and almost all of them are already subscribed. The cache remembers, per HubSpot contact,
# the last status this job verified: 'S' subscribed, 'O' opted out, with a short hash of the address (an address that changed is looked up again) and the time. It lives in one kv_state row
# (no schema change, and it never touches contact_hubspot, which the eligibility rules read). Safety rules, whatever the mode:
#  * the opt-out flags of every candidate are read fresh from HubSpot by id on every run (batch reads, no search lag), so a write never rests on the cache;
#  * a cached 'S' is trusted only while the address is unchanged and the check is at most CACHE_MAX_AGE_DAYS old; the Monday run (or OPTIN_FULL=1) checks everyone and measures what the cache would have missed;
#  * a cache that cannot be read means a full check; a failed lookup is never cached.
CACHE_KEY = "marketing_optin_cache"
CACHE_MAX_AGE_DAYS = 8
UK = ZoneInfo("Europe/London")


def ehash(email):
    return hashlib.sha1(str(email or "").strip().lower().encode()).hexdigest()[:10]


def load_cache(rest):
    """{hubspot id: {h, s, at}}; an unreadable cache is {} (so the run checks everyone)."""
    try:
        rows = rest.select_all("kv_state", "value", order="key", params={"key": f"eq.{CACHE_KEY}"})
        return dict(((rows[0]["value"] or {}).get("entries") or {})) if rows else {}
    except Exception as e:  # noqa: BLE001
        print("Opt-in cache not read:", type(e).__name__)
        return {}


def skippable(entry, email, now, max_age=CACHE_MAX_AGE_DAYS):
    """True when a contact may be left unlooked: cached subscribed, the same address, verified within max_age days."""
    if not entry or entry.get("s") != "S" or entry.get("h") != ehash(email):
        return False
    try:
        at = datetime.fromisoformat(str(entry.get("at")))
    except ValueError:
        return False
    return now - at <= timedelta(days=max_age)


def full_check_day(now):
    """Monday (UK) runs check everyone, as does OPTIN_FULL=1: the weekly ground truth the cache is measured against."""
    return os.environ.get("OPTIN_FULL") == "1" or now.astimezone(UK).weekday() == 0


def measure(cache, nonopt, current, opted_hids, now):
    """What the cache would have skipped, against what the full check just found. Counts only. `nonopt` is {hubspot id: email} of the candidates that are not opted out; `current` is the full
    check's {email: (status, basis)}; `opted_hids` the candidates found opted out. A miss is a contact the cache would have skipped whose real status is not 'subscribed'."""
    skip = {h for h, e in nonopt.items() if skippable(cache.get(h), e, now)}
    gone_opt = {h for h in opted_hids if h in cache and cache[h].get("s") == "S"}   # cached subscribed, opted out now: a fresh opt-out read always catches these
    stale = sorted(h for h in skip if (current.get(nonopt[h]) or ("ERROR", ""))[0] in ("NOT_SUBSCRIBED", "MISSING"))   # changed with no opt-out flag: the only case the cache can miss
    ages = [(now - datetime.fromisoformat(cache[h]["at"])).days for h in skip]
    return {"cache_entries": len(cache), "would_skip": len(skip), "would_look_up": len(nonopt) - len(skip), "opted_out_since_cached": len(gone_opt), "missed_status_changes": len(stale),
            "oldest_cached_days": max(ages) if ages else 0}


def next_cache(cache, people, opted, have, subscribed_emails, skip, at):
    """The cache after this run: opted out ('O'), verified subscribed ('S', also just subscribed here), and the entries the incremental run left unlooked, unchanged. Anyone else is dropped."""
    new = {}
    for h, e in people.items():
        if h in opted:
            new[h] = {"h": ehash(e), "s": "O", "at": at}
        elif h in skip and h in cache:
            new[h] = cache[h]
        elif h in have or e in subscribed_emails:
            new[h] = {"h": ehash(e), "s": "S", "at": at}
    return new


def search_opted_out(hub, guard=9000):
    """{hubspot id} of every contact opted out of all email or of Marketing Information, found by property value (not by last-modified, which an opt-out does not move). Fails closed: an
    error, a short read or a total near HubSpot's 10,000-result search cap raises, and the caller treats the cross-check as not done."""
    body = {"limit": 100, "properties": ["hs_email_optout"], "filterGroups": [{"filters": [{"propertyName": "hs_email_optout", "operator": "EQ", "value": "true"}]},
                                                                               {"filters": [{"propertyName": "hs_email_optout_" + MARKETING_INFORMATION, "operator": "EQ", "value": "true"}]}]}
    out, total, after = set(), None, None
    while True:
        if after:
            body["after"] = after
        d = hub.call("POST", "/crm/v3/objects/contacts/search", json=body)
        total = d.get("total") if total is None else total
        if total is None or total > guard:
            raise RuntimeError(f"opt-out search total {total!r} is missing or over the guard")
        out.update(str(r["id"]) for r in d.get("results", []))
        after = ((d.get("paging") or {}).get("next") or {}).get("after")
        if not after:
            break
    if len(out) != total:
        raise RuntimeError(f"opt-out search read {len(out)} of {total}")
    return out


def cross_check(people_hids, truth_opted, searched):
    """The search against the fresh opt-out reads, for the candidates only: contacts opted out that the search did not return, and the reverse."""
    return {"search_total_candidates_opted_out": len(searched & people_hids), "search_missed_opt_outs": len((truth_opted & people_hids) - searched), "search_extra": len((searched & people_hids) - truth_opted)}


def truthy(v):
    return str(v or "").strip().lower() == "true"


def opted_out(props):
    """An opt-out of any kind: unsubscribed from all email, or from the Marketing Information subscription."""
    return truthy(props.get("hs_email_optout")) or truthy(props.get("hs_email_optout_" + MARKETING_INFORMATION))


def plan(people, props, current):
    """Sort the candidates: {hubspot id: email} -> (to subscribe, opted out, already subscribed, unreadable). `current` is {email: (status, basis)} from HubSpot."""
    todo, out, have, bad = {}, [], [], []
    for hid, email in people.items():
        if opted_out(props.get(hid, {})):
            out.append(hid)
            continue
        st = (current.get(email) or ("MISSING", ""))[0]
        if st == "SUBSCRIBED":
            have.append(hid)
        elif st in ("NOT_SUBSCRIBED", "MISSING"):
            todo[hid] = email
        else:
            bad.append(hid)
    return todo, out, have, bad


def subscribe(hub, email, source=None):
    hub.call("POST", "/communication-preferences/v3/subscribe", json={"emailAddress": email, "subscriptionId": MARKETING_INFORMATION, "legalBasis": LEGAL_BASIS, "legalBasisExplanation": explanation(source)})


def held_explanation(hub, email):
    """The explanation HubSpot holds on this person's Marketing Information subscription, or None (not subscribed, no record, or unreadable)."""
    from urllib.parse import quote
    try:
        d = hub.call("GET", "/communication-preferences/v3/status/email/" + quote(email, safe=""))
    except RuntimeError:
        return None
    hit = next((x for x in d.get("subscriptionStatuses", []) if str(x.get("id")) == MARKETING_INFORMATION and x.get("status") == "SUBSCRIBED"), None)
    return (hit or {}).get("legalBasisExplanation")


def rewrite_old(hub, targets, apply=False):
    """Contacts Atlas opted in with the earlier wording get the new one. Only a subscription whose explanation is exactly one of the old texts is touched, so anything set by someone else stays.
    targets: {email: source}. Returns counts."""
    def one(item):
        email, src = item
        if held_explanation(hub, email) not in OLD_EXPLANATIONS:
            return "other"
        if not apply:
            return "would_rewrite"
        try:
            subscribe(hub, email, src)
            return "rewritten"
        except RuntimeError as e:
            return "failed: " + str(e).replace(email, "<email>")[:220]
    out = Counter()
    with ThreadPoolExecutor(8) as ex:
        for r in ex.map(one, sorted(targets.items())):
            out[r] += 1
    return dict(out)


def activity_created(rest):
    """{hubspot id: email} for contacts people created from a practice or network profile in Atlas (the activity log records each as not existing before), whatever their source."""
    out = {}
    try:
        for r in rest.select_all("hubspot_activity", "kind,detail", order="id", params={"kind": "eq.add_contacts"}):
            d = r.get("detail") or {}
            for c in (d.get("contacts") or d.get("done") or []):   # the network wizard logs "contacts", the practice profile logs "done"
                if c.get("id") and c.get("email") and c.get("existed") is False:
                    out[str(c["id"])] = str(c["email"]).strip().lower()
    except Exception:  # noqa: BLE001  the sweep still covers the Oscar and Apollo contacts
        pass
    return out


def hubspot_apollo(hub):
    """{hubspot id: email} for every HubSpot contact whose first-touch source is Apollo (or "Atlas (Apollo)", what Atlas writes now). Atlas files some of them as HubSpot-origin contacts (it imported them from HubSpot), so its own source field would miss them."""
    out, after = {}, None
    while True:
        body = {"limit": 100, "properties": ["email"], "filterGroups": [{"filters": [{"propertyName": "um_source_detail_1", "operator": "IN", "values": ["Apollo", "Atlas (Apollo)"]}]}]}
        if after:
            body["after"] = after
        d = hub.call("POST", "/crm/v3/objects/contacts/search", json=body)
        for r in d.get("results", []):
            e = str((r.get("properties") or {}).get("email") or "").strip().lower()
            if e:
                out[str(r["id"])] = e
        after = ((d.get("paging") or {}).get("next") or {}).get("after")
        if not after:
            return out


def remainder_report(hub, others):
    """What HubSpot holds for the Oscar contacts that were not created by Atlas (left untouched): opted out, subscribed, not subscribed, or no status at all (MISSING)."""
    props = read_objects(hub, "contacts", list(others), ["hs_email_optout", "hs_email_optout_" + MARKETING_INFORMATION])
    cur, _ = statuses(hub, {e for h, e in others.items() if not opted_out(props.get(h, {}))})
    out = Counter()
    for h, e in others.items():
        out["OPTED_OUT"] += 1 if opted_out(props.get(h, {})) else 0
        if not opted_out(props.get(h, {})):
            out[(cur.get(e) or ("ERROR", ""))[0]] += 1
    return dict(out)


def run(rest, hub, apply=False, sources=SOURCES, created_only=False, report=True, rewrite=False):
    """Oscar contacts are only the ones Atlas created in HubSpot (checked and pushed through NeverBounce, so no HubSpot record existed before); Apollo contacts are all of them."""
    rows = rest.select_all("contacts", "contact_urn,email,hubspot_contact_id,source", order="contact_urn", params={"hubspot_contact_id": "not.is.null"})
    created = {r["contact_urn"] for r in rest.select_all("contact_nb", "contact_urn,nb_state", order="contact_urn", params={"nb_state": "eq.checked"})}
    people, others, src_of = activity_created(rest) if created_only else {}, {}, {}
    two = set()
    for r in rows:
        src = r.get("source") or "oscar"
        if src not in sources or not (r.get("email") or "").strip():
            continue
        if src == "oscar" and created_only and r["contact_urn"] not in created:
            others[str(r["hubspot_contact_id"])] = r["email"].strip().lower()
            continue
        hid, em = str(r["hubspot_contact_id"]), r["email"].strip().lower()
        if people.get(hid, em) != em:
            two.add(hid)   # one person, two addresses: an unsubscribe on either must hold, so this sweep leaves the person alone
        people[hid] = em
        src_of[r["email"].strip().lower()] = src
    if "apollo" in sources:   # contacts HubSpot itself credits to Apollo, whichever source Atlas holds for them
        for hid, email in hubspot_apollo(hub).items():
            if hid not in people:
                people[hid] = email
                src_of[email] = "apollo"
    for hid in two:
        people.pop(hid, None)
    props = read_objects(hub, "contacts", list(people), ["email", "hs_email_optout", "hs_email_optout_" + MARKETING_INFORMATION])   # fresh, by id, on every run: a write never rests on the cache
    now = datetime.now(timezone.utc)
    cache = load_cache(rest)
    nonopt = {h: e for h, e in people.items() if not opted_out(props.get(h, {}))}
    full = os.environ.get("OPTIN_INCREMENTAL") != "1" or full_check_day(now) or not cache   # the incremental run is off unless switched on; Monday, an empty cache or OPTIN_FULL=1 check everyone
    skip = set() if full else {h for h, e in nonopt.items() if skippable(cache.get(h), e, now)}
    current, errs = statuses(hub, {e for h, e in nonopt.items() if h not in skip})
    plan_current = {**current, **{nonopt[h]: ("SUBSCRIBED", "cached") for h in skip}}
    todo, out, have, bad = plan(people, props, plan_current)
    result = {"oscar_not_created_by_atlas": len(others), "candidates": len(people), "left_alone_two_addresses": len(two), "left_alone_opted_out": len(out), "already_subscribed": len(have), "to_subscribe": len(todo), "unreadable": len(bad), "first_read_errors": errs, "apply": apply}
    try:   # measured on every full check: what the cache would have skipped against what was really found (counts only)
        result["cache"] = {"mode": "full" if full else "incremental", "skipped_lookups": len(skip), **(measure(cache, nonopt, current, set(out), now) if full else {})}
    except Exception as e:  # noqa: BLE001
        result["cache_error"] = type(e).__name__
    try:   # the by-value opt-out search against the fresh reads: a cross-check only, it never decides anything
        result["search_check"] = cross_check(set(people), {h for h in people if opted_out(props.get(h, {}))}, search_opted_out(hub))
    except Exception as e:  # noqa: BLE001
        result["search_check_error"] = str(e)[:120]
    if rewrite:
        result["explanation_rewrite"] = rewrite_old(hub, {e: src_of.get(e) for e in people.values()}, apply=apply)
    if others and report:
        result["remainder_oscar_status"] = remainder_report(hub, others)
    if apply:
        done, failed, first = 0, 0, []

        subscribed = set()

        def one(email):
            try:
                subscribe(hub, email, src_of.get(email))
                return email, None
            except RuntimeError as e:
                return email, str(e)[:160]
        with ThreadPoolExecutor(8) as ex:
            for email, err in ex.map(one, sorted(set(todo.values()))):
                if err:
                    failed += 1
                    if err not in first and len(first) < 3:
                        first.append(err)
                else:
                    done += 1
                    subscribed.add(email)
        result.update({"subscribed_now": done, "failed": failed, "first_write_errors": first})
        try:   # remember what was verified this run (an unreadable or failed contact is left out, so it is looked up again)
            at = now.isoformat(timespec="seconds")
            entries = next_cache(cache, people, set(out), set(have), subscribed, skip, at)
            rest.upsert("kv_state", [{"key": CACHE_KEY, "value": {"entries": entries, "saved_at": at}}], "key")
            result["cache_saved"] = len(entries)
        except Exception as e:  # noqa: BLE001
            result["cache_save_error"] = type(e).__name__
    return result


def main():
    env = os.environ
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "HUBSPOT_TOKEN"):
        if not env.get(k):
            print(f"{k} is not set", file=sys.stderr)
            sys.exit(2)
    rest = Rest(env["SUPABASE_URL"], env["SUPABASE_SERVICE_ROLE_KEY"])
    apply = env.get("APPLY", "0") == "1"
    result = run(rest, Hub(env["HUBSPOT_TOKEN"]), apply=apply, sources=tuple(x.strip() for x in env.get("OPTIN_SOURCES", ",".join(SOURCES)).split(",") if x.strip()),
                 created_only=env.get("OPTIN_SCOPE", "all") == "created", report=env.get("OPTIN_REPORT", "1") != "0", rewrite=env.get("OPTIN_REWRITE", "0") == "1")
    print("RESULT " + json.dumps(result, default=str))
    try:   # the counts (never names or addresses) go to the activity log, so the outcome can be read in Atlas without the job log
        rest.insert("hubspot_activity", [{"actor": "opt-in job", "kind": "marketing_optin", "ok": not result.get("failed"), "detail": result,
                                          "summary": ("Marketing opt-in: " if apply else "Marketing opt-in dry run: ") + f"{result.get('to_subscribe', 0):,} to subscribe, {result.get('left_alone_opted_out', 0):,} opted out left alone, {result.get('already_subscribed', 0):,} already subscribed"
                                          + (f"; subscribed {result.get('subscribed_now', 0):,}, failed {result.get('failed', 0):,}" if apply else "")}])
    except Exception as e:  # noqa: BLE001
        print("Activity log write skipped:", e)


if __name__ == "__main__":
    main()
