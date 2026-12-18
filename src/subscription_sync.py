"""Opt-in: copy each person's Marketing Information subscription status from HubSpot onto Atlas's contact (contact_hubspot.hs_mkt_subscription), so Atlas can hold back anyone HubSpot would not send a marketing email to.
Only people who could be emailed are read: the eligible ones, usable shared inboxes, and the ones held back for this reason alone (so they come back when they opt in). A failed lookup is skipped, never recorded as a status.

The lookup is one HubSpot call per person. The incremental run leaves out the people the cache vouches for: cached subscribed, the same address, verified within CACHE_MAX_AGE_DAYS, and Atlas still holds
SUBSCRIBED for them. It is off unless SUBSCRIPTION_INCREMENTAL=1; Monday, an empty cache or SUBSCRIPTION_FULL=1 look everyone up. Opt-outs never depend on the cache: the contact-state step that runs just before
this one reads every contact's opt-out flags fresh. Every full run measures what the cache would have skipped against what it really found (counts only)."""
import hashlib
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .hubspot_sync import chunks
from .subscription_status import statuses

CACHE_KEY = "subscription_sync_cache"
CACHE_MAX_AGE_DAYS = 8
UK = ZoneInfo("Europe/London")

KNOWN = ("SUBSCRIBED", "NOT_SUBSCRIBED")


def ehash(email):
    return hashlib.sha1(str(email or "").strip().lower().encode()).hexdigest()[:10]


def load_cache(rest):
    """{address hash: verified-at iso}; an unreadable cache is {} (so everyone is looked up)."""
    try:
        rows = rest.select_all("kv_state", "value", order="key", params={"key": f"eq.{CACHE_KEY}"})
        return dict(((rows[0]["value"] or {}).get("entries") or {})) if rows else {}
    except Exception as e:  # noqa: BLE001
        print("Subscription cache not read:", type(e).__name__)
        return {}


def vouched(cache, email, urns, stored, now):
    """True when the cache lets this address go unlooked: verified subscribed within CACHE_MAX_AGE_DAYS, and Atlas still holds SUBSCRIBED for every contact on it."""
    at = cache.get(ehash(email))
    if not at or not all(stored.get(u) == "SUBSCRIBED" for u in urns):
        return False
    try:
        return now - datetime.fromisoformat(str(at)) <= timedelta(days=CACHE_MAX_AGE_DAYS)
    except ValueError:
        return False


def full_day(now):
    return os.environ.get("SUBSCRIPTION_FULL") == "1" or now.astimezone(UK).weekday() == 0


def sync_subscription(rest, hub, now):
    now_dt = datetime.fromisoformat(str(now)) if not isinstance(now, datetime) else now
    if now_dt.tzinfo is None:
        now_dt = now_dt.replace(tzinfo=timezone.utc)
    status = rest.select_all("contact_status", "contact_urn,status,reasons,excluded", order="contact_urn")
    cand = {s["contact_urn"] for s in status if s["status"] == "eligible" or (s["status"] == "suppressed" and list(s.get("reasons") or []) == ["not_subscribed"])
            or (s["status"] == "excluded" and "shared mailbox" in (s.get("excluded") or "").lower())}   # a shared inbox can be included in a segment, so its opt-in matters too
    by_email = {}
    for c in rest.select_all("contacts", "contact_urn,email", order="contact_urn", params={"hubspot_contact_id": "not.is.null"}):
        if c["contact_urn"] in cand and (c.get("email") or "").strip():
            by_email.setdefault(c["email"].strip().lower(), []).append(c["contact_urn"])
    stored = {r["contact_urn"]: r.get("hs_mkt_subscription") for r in rest.select_all("contact_hubspot", "contact_urn,hs_mkt_subscription", order="contact_urn")}
    cache = load_cache(rest)
    full = os.environ.get("SUBSCRIPTION_INCREMENTAL") != "1" or full_day(now_dt) or not cache   # off unless switched on; Monday and an empty cache look everyone up
    would_skip = {e for e, urns in by_email.items() if vouched(cache, e, urns, stored, now_dt)}
    skip = set() if full else would_skip
    got, errors = statuses(hub, set(by_email) - skip)
    items = [{"contact_urn": urn, "status": st, "at": now} for email, (st, _basis) in got.items() if st in KNOWN for urn in by_email[email]]
    changed = 0
    for ch in chunks(items, 1000):
        changed += int(rest.rpc("apply_subscription_status", {"items": ch}) or 0)
    out = {"subscription_checked": len(got), "subscription_not_subscribed": sum(1 for st, _ in got.values() if st == "NOT_SUBSCRIBED"), "subscription_unreadable": sum(1 for st, _ in got.values() if st not in KNOWN), "subscription_first_errors": errors, "subscription_changed": changed}
    try:   # what the cache would have skipped against what a full lookup really found, and the cache for next time (a failed or not-subscribed address is left out, so it is looked up again)
        at = now_dt.isoformat(timespec="seconds")
        counts = {"mode": "full" if full else "incremental", "skipped_lookups": len(skip), "cache_entries": len(cache)}
        if full:
            counts.update({"would_skip": len(would_skip), "would_look_up": len(by_email) - len(would_skip),
                           "missed_status_changes": sum(1 for e in would_skip if (got.get(e) or ("ERROR", ""))[0] in ("NOT_SUBSCRIBED", "MISSING"))})
        entries = {ehash(e): (cache[ehash(e)] if e in skip else at) for e in by_email if e in skip or (got.get(e) or ("", ""))[0] == "SUBSCRIBED"}
        rest.upsert("kv_state", [{"key": CACHE_KEY, "value": {"entries": entries, "saved_at": at}}], "key")
        out["subscription_cache"] = {**counts, "saved": len(entries)}
    except Exception as e:  # noqa: BLE001
        out["subscription_cache_error"] = type(e).__name__
    return out
