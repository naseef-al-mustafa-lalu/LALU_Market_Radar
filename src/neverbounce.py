"""NeverBounce: new Oscar contacts that match the rules wait in an approval queue (Atlas > Contacts > NeverBounce); once a person approves them, the Monday run verifies each address, records the
result in Atlas and in HubSpot (property neverbounce_status), creates passing contacts in HubSpot on their practice's company, and adds them to the tracked static segments they fit.
Valid and Accept All (Unverifiable) pass; Unknown, Disposable and Invalid do not. Credit use is read from the account and logged on every run."""
import os
import re
import sys
from datetime import datetime, timedelta, timezone

import requests

from . import slack
from . import contact_adopt, contact_audit
from .common import Rest, refresh_contact_status

API = "https://api.neverbounce.com/v4"
HS_STATUS = {"valid": "Valid", "catchall": "Accept All (Unverifiable)", "unknown": "Unknown", "disposable": "Disposable", "invalid": "Invalid"}
PASS = {"Valid", "Accept All (Unverifiable)"}
PUSH = PASS | {"Unknown"}   # Unknown cannot be disproved (NHS mail servers will not confirm a mailbox), so those contacts also go to HubSpot, with the status; Atlas's eligibility rules decide whether they are ever emailed. Disposable and Invalid stay out.
MAX_PER_RUN = 1500
ROLE_RULES = [   # HubSpot's Job Role (job_role_standardised) from a job title, first match wins
    ("Senior Partner / Managing Partner", r"senior partner|managing partner"), ("GP Partner", r"\bgp\b.*partner|partner.*\bgp\b|^partner$|general practitioner.*partner"),
    ("PCN Clinical Director", r"clinical director|pcn.*director"), ("Operations Manager", r"operations?\s+manager|operational manager"),
    ("Practice Manager", r"practice\s*(/\s*business\s*)?manager|general manager|deputy practice|assistant practice"), ("Business Manager", r"business manager|business\s*/\s*practice"),
    ("Advanced Nurse Practitioner", r"advanced (nurse|clinical) practitioner|\banp\b"), ("Nurse Practitioner", r"nurse practitioner|practice nurse"),
    ("General Practitioner (GP)", r"\bgp\b|general practitioner|doctor|salaried|locum"), ("Administrator / Secretary", r"administrator|secretary|reception|admin\b")]


def standard_role(title):
    t = str(title or "").lower()
    return next((role for role, rx in ROLE_RULES if re.search(rx, t)), "Other")


DEFAULT_SETTINGS = {"enabled": True, "days": [0], "auto_push": True}   # days: 0 = Monday ... 6 = Sunday; auto_push: create passing contacts in HubSpot as soon as they are checked


def load_settings(rest):
    """The Contacts > Settings choices (app_flags.neverbounce_settings), over the defaults."""
    rows = rest.select_all("app_flags", "key,value", order="key", params={"key": "eq.neverbounce_settings"})
    v = (rows[0].get("value") if rows else None) or {}
    days = [d for d in v.get("days", DEFAULT_SETTINGS["days"]) if isinstance(d, int) and 0 <= d <= 6]
    return {"enabled": v.get("enabled", True) is not False, "days": days, "auto_push": v.get("auto_push", True) is not False}


def uk_window(now, days):
    """The run window: one of the chosen days, before 09:00 UK time (UTC in winter, UTC+1 in summer, so 08:00 UTC is the latest safe start)."""
    uk = now + timedelta(hours=1) if 3 < now.month < 11 else now
    return uk.weekday() in days and uk.hour < 9


def uk_monday_morning(now):
    return uk_window(now, [0])


def verify(email, key, get=requests.get):
    r = get(f"{API}/single/check", params={"key": key, "email": email}, timeout=60)
    d = r.json()
    if d.get("status") != "success":
        raise RuntimeError(f"NeverBounce: {d.get('message') or d.get('status')}")
    return HS_STATUS.get(d.get("result"), "Unknown")


def credits_left(key, get=requests.get):
    try:
        d = get(f"{API}/account/info", params={"key": key}, timeout=60).json()
        c = d.get("credits_info") or {}
        return int(c.get("paid_credits_remaining", 0)) + int(c.get("free_credits_remaining", 0))
    except Exception:  # noqa: BLE001  credit tracking is informational
        return None


def queue_new(rest):
    """Put new Oscar contacts that qualify (a direct address, not opted out, a decision-maker or secondary role, not in HubSpot, never checked) in the approval queue. Returns how many were added."""
    rows = rest.select_all("contacts_full", "contact_urn,role_tier,email", order="contact_urn", params={"source": "eq.oscar", "held_reason": "is.null", "email_quality": "eq.direct", "email_opt_out": "eq.false",
                                                                                            "hubspot_contact_id": "is.null", "nb_state": "is.null", "email": "not.is.null"})
    known = {str(r["email"]).strip().lower() for r in rest.select_all("contacts", "contact_urn,email", order="contact_urn", params={"hubspot_contact_id": "not.is.null", "email": "not.is.null"})}   # an address HubSpot already holds needs no check
    urns = [r["contact_urn"] for r in rows if r.get("role_tier") in ("A", "B") and str(r.get("email") or "").strip().lower() not in known]
    for i in range(0, len(urns), 200):
        rest.upsert("contact_nb", [{"contact_urn": u, "nb_state": "pending"} for u in urns[i:i + 200]], "contact_urn")
    return len(urns)


INCOMING = ("incoming_source_category", "incoming_source_detail", "incoming_source_campaign")   # HubSpot contact properties that say how a record arrived (created by phase 2 of the source clean-up)
PROVIDERS = {"oscar": "Atlas (Oscar)", "apollo": "Atlas (Apollo)"}
_incoming_ok = {}


def incoming_values(provider, campaign=None):
    """How Atlas says a contact arrived: Import, the provider that supplied it, and the audience slug when it was made for an audience push. A provider Atlas cannot name goes as Import / Unknown, which lands in the exceptions report."""
    detail = PROVIDERS.get(str(provider or "").strip().lower(), "Unknown")
    out = {"incoming_source_category": "Import", "incoming_source_detail": detail}
    if campaign:
        out["incoming_source_campaign"] = campaign
    return out


def incoming_ready(hub, values):
    """True when HubSpot has the Incoming Source properties and each value Atlas would send is one of their options (HubSpot rejects the whole contact otherwise). Checked once per value, so a run before phase 2 simply sends no source fields."""
    key = tuple(sorted(values.items()))
    if key not in _incoming_ok:
        ok = True
        for name, value in values.items():
            try:
                d = hub.call("GET", f"/crm/v3/properties/contacts/{name}")
            except Exception:  # noqa: BLE001  property not created yet
                ok = False
                break
            opts = [o.get("value") for o in d.get("options") or []]
            if d.get("type") == "enumeration" and value not in opts:
                ok = False
                break
        if not ok:
            print(f"Incoming source fields not sent: {sorted(values)} are not all in HubSpot yet", file=sys.stderr)
        _incoming_ok[key] = ok
    return _incoming_ok[key]


def creation_props(provider="oscar", campaign=None, hub=None):
    """What every contact Atlas creates in HubSpot carries: the Incoming Source fields (Atlas never writes First or Latest Touch), no marketing status, and a legal basis for processing."""
    props = {"hs_marketable_status": "false", "hs_legal_basis": "Legitimate interest \u2013 prospect/lead"}
    values = incoming_values(provider, campaign)
    if hub is not None and incoming_ready(hub, values):
        props.update(values)
    return props


LEGAL_BASIS = "Legitimate interest \u2013 prospect/lead"
APOLLO_READ = "hs_legal_basis"


def apollo_existing_props(cur, today=None):
    """What an Apollo address adds to a person HubSpot already holds: only a blank legal basis is filled in. Atlas never writes First or Latest Touch Source (category, detail 1, detail 2) on a
    record that already exists: those fields say how the person first arrived and are HubSpot's to keep. Only a contact Atlas creates carries them (creation_props)."""
    out = {}
    if not (cur.get("hs_legal_basis") or "").strip():
        out["hs_legal_basis"] = LEGAL_BASIS
    return out


def apollo_targets(rest):
    """Where Apollo's finds belong in HubSpot, by address: the HubSpot contact to update (when HubSpot already held the person), who found them, and the practices involved, for the note. None when it cannot be read."""
    try:
        rows = rest.select_all("apollo_queue", "apollo_email,hubspot_contact_id,apollo_org,ods_code,original_ods,existing_email", order="contact_urn", params={"state": "eq.found", "apollo_email": "not.is.null"})
        names = {r["ods_code"]: r["practice_name"] for r in rest.select_all("gp_practices", "ods_code,practice_name", order="ods_code")}
    except Exception as e:  # noqa: BLE001  fail closed: without this an Apollo contact would be created as a duplicate in HubSpot, so those contacts wait for the next run
        print(f"Apollo details unavailable: {e}", file=sys.stderr)
        return None
    return {str(r["apollo_email"]).lower(): {**r, "practice_name": names.get(r["ods_code"]), "original_name": names.get(r.get("original_ods"))} for r in rows}


def apollo_note(hub, cid, status, t):
    """A note on the HubSpot contact saying where the address came from, so anyone opening the record can see it. A note that cannot be written (scope, outage) does not undo the update."""
    t = t or {}
    moved = f" The contact was moved from {t.get('original_name') or t.get('original_ods')} ({t.get('original_ods')}) to {t.get('practice_name') or t.get('ods_code')} ({t.get('ods_code')}) after a review in Atlas." if t.get("original_ods") else ""
    replaced = f" It replaces the previous address {t['existing_email']}." if t.get("existing_email") else ""
    body = (f"<p>Email address added by Lalu Atlas from Apollo{' (Apollo has them at ' + t['apollo_org'] + ')' if t.get('apollo_org') else ''} on {datetime.now(timezone.utc).date().isoformat()}. "
            f"NeverBounce: {status}.{replaced}{moved}</p>")
    try:
        hub.call("POST", "/crm/v3/objects/notes", json={"properties": {"hs_note_body": body, "hs_timestamp": datetime.now(timezone.utc).isoformat()},
                                                        "associations": [{"to": {"id": cid}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 202}]}]})
    except Exception as e:  # noqa: BLE001
        print(f"HubSpot note not added for {cid}: {str(e)[:160]}", file=sys.stderr)


def hubspot_contact(hub, c, company_id, status, targets=None, decision=None):
    """Find or create the contact in HubSpot by email, record the NeverBounce status, and associate it with its practice's company. A person found by Apollo who is already in HubSpot (the contact the queue
    came from, or one on the practice without an address) is updated, never created again, and gets a note. Returns (id, created)."""
    email = c["email"].strip().lower()
    apollo = c.get("source") == "apollo"
    if apollo and targets is None:
        raise RuntimeError("Apollo details unavailable, so this contact waits")
    t = (targets or {}).get(email) if apollo else None
    found = hub.call("POST", "/crm/v3/objects/contacts/search", json={"limit": 1, "properties": ["email"], "filterGroups": [{"filters": [{"propertyName": "email", "operator": "EQ", "value": email}]}]}).get("results", [])
    props = {"neverbounce_status": status}
    target_id = str((t or {}).get("hubspot_contact_id") or "") or None
    dec = (decision or {}).get("decision")   # what a person decided in Settings > Contact audit for this held contact
    if found or target_id or dec == "different":
        kind, same = "none", None
    elif dec == "same" and (decision or {}).get("decision_contact"):
        kind, same = "one", {"id": str(decision["decision_contact"]), **((hub.call("GET", f"/crm/v3/objects/contacts/{decision['decision_contact']}", params={"properties": ",".join(contact_adopt.PROPS)}) or {}).get("properties") or {})}
    elif dec == "dismissed":
        raise contact_adopt.PossibleDuplicate([])   # a person said leave it: it keeps waiting and is not listed again
    else:
        kind, same = contact_adopt.match(hub, c, company_id)
    if kind == "review":
        raise contact_adopt.PossibleDuplicate(same)   # more than one contact, or only a partial name match: never created, never adopted
    adopt = same["id"] if same and apollo and not (same.get("email") or "").strip() else None   # an Apollo address for a person HubSpot holds with no address at all
    if found:
        cid, created = str(found[0]["id"]), False
        hub.call("PATCH", f"/crm/v3/objects/contacts/{cid}", json={"properties": props})
    elif target_id or adopt:   # the person is already in HubSpot without an address: it gets the address (and keeps its own first touch); no second record is made
        cid, created = target_id or adopt, False
        hub.call("PATCH", f"/crm/v3/objects/contacts/{cid}", json={"properties": {**props, "email": email}})
    elif same:   # the person is already on the practice under another address: linked to that record, never created again (and never re-subscribed if they had opted out); the new address is not written
        cid, created = same["id"], False
        if contact_adopt.enabled():
            done = contact_adopt.adopt(hub, same, email, c.get("first_name"), c.get("last_name"))
            print(f"Atlas contact: HubSpot already holds this person on the practice (contact {cid}); {', '.join(k for k, v in done.items() if v is True) or 'linked only'}{'; ' + done['stopped'] if done.get('stopped') else ''}", file=sys.stderr)
        else:
            print(f"Atlas contact: HubSpot already holds this person on the practice (contact {cid}); linked, no second record made", file=sys.stderr)
    else:
        props.update(email=email, firstname=c.get("first_name") or (c.get("full_name") or "").split(" ")[0] or None, lastname=c.get("last_name") or " ".join((c.get("full_name") or "").split(" ")[1:]) or None,
                     jobtitle=c.get("job_title"), phone=c.get("phone"), job_role_standardised=standard_role(c.get("job_title")), **creation_props("apollo" if apollo else "oscar", hub=hub))
        cid, created = str(hub.call("POST", "/crm/v3/objects/contacts", json={"properties": {k: v for k, v in props.items() if v}})["id"]), True
        try:   # a contact Atlas creates is opted in to Marketing Information at once, whatever its source (team decision); a failure never undoes the creation, the daily sweep retries it
            from .marketing_optin import subscribe
            subscribe(hub, email, "apollo" if apollo else "oscar")
        except Exception as e:  # noqa: BLE001
            print(f"Marketing Information opt-in not written for {cid}: {str(e)[:160]}", file=sys.stderr)
    if apollo and not created:   # an existing record keeps its own details, except a blank legal basis and an Oscar first touch (see apollo_existing_props)
        cur = (hub.call("GET", f"/crm/v3/objects/contacts/{cid}", params={"properties": APOLLO_READ}) or {}).get("properties") or {}
        extra = apollo_existing_props(cur)
        if extra:
            hub.call("PATCH", f"/crm/v3/objects/contacts/{cid}", json={"properties": extra})
    if company_id:
        hub.call("PUT", f"/crm/v4/objects/contacts/{cid}/associations/default/companies/{company_id}")
    if apollo:
        apollo_note(hub, cid, status, t)
    return cid, created


def push_waiting(rest, hub, now=None):
    """Create in HubSpot every contact that passed NeverBounce but is not there yet (checks done with auto-push off, or a HubSpot error last time). Returns the counts."""
    now = now or datetime.now(timezone.utc)
    rows = rest.select_all("contacts_full", "contact_urn,ods_code,full_name,first_name,last_name,job_title,email,phone,nb_result,source", order="contact_urn",
                           params={"nb_state": "eq.checked", "nb_result": f"in.({','.join(chr(34) + x + chr(34) for x in sorted(PUSH))})", "hubspot_contact_id": "is.null", "email": "not.is.null"})
    companies = {r["ods_code"]: r.get("hubspot_company_id") for r in rest.select_all("gp_practices", "ods_code,hubspot_company_id", order="ods_code")}
    targets = apollo_targets(rest)
    decided = contact_audit.decisions(rest)
    out = {"pushed": 0, "created": 0, "errors": 0}
    for c in rows:
        dec = decided.get(str(c["contact_urn"]))
        try:
            cid, created = hubspot_contact(hub, c, companies.get(c["ods_code"]), c["nb_result"], targets, dec)
        except contact_adopt.PossibleDuplicate as e:   # a person decides (Settings > Contact audit); the contact waits and nothing is created
            out["review"] = out.get("review", 0) + 1
            if not dec:
                contact_audit.record(rest, c, companies.get(c["ods_code"]), e.candidates)
            continue
        except Exception as e:  # noqa: BLE001  it stays waiting for the next push
            out["errors"] += 1
            out["last_error"] = str(e)[:200]
            if out["errors"] >= 5:
                break
            continue
        rest.patch("contacts", {"contact_urn": f"eq.{c['contact_urn']}"}, {"hubspot_contact_id": cid, "hubspot_status": "Imported", "hubspot_imported_at": now.isoformat()})
        if dec:
            contact_audit.applied(rest, c["contact_urn"])
        out["pushed"] += 1
        out["created"] += int(created)
    if out["pushed"]:
        out.update(refresh_contact_status(rest))
    return out


def run(rest, hub, key, now=None, get=requests.get, force=False, settings=None, push_only=False):
    now = now or datetime.now(timezone.utc)
    if push_only:
        return {"push_only": True, **push_waiting(rest, hub, now)}
    settings = settings or DEFAULT_SETTINGS
    if not force and not settings["enabled"]:
        return {"skipped": "NeverBounce checks are switched off"}
    if not force and not uk_window(now, settings["days"]):
        return {"skipped": "outside the chosen days before 09:00 UK"}
    approved = rest.select_all("contacts_full", "contact_urn,ods_code,full_name,first_name,last_name,job_title,email,phone,source", order="contact_urn", params={"nb_state": "eq.approved"})
    if not approved:
        return {"checked": 0}
    left = credits_left(key, get)
    todo = approved[:MAX_PER_RUN] if left is None else approved[:max(0, min(MAX_PER_RUN, left))]
    companies = {r["ods_code"]: r.get("hubspot_company_id") for r in rest.select_all("gp_practices", "ods_code,hubspot_company_id", order="ods_code")}
    targets = apollo_targets(rest)
    decided = contact_audit.decisions(rest)
    out = {"checked": 0, "passed": 0, "failed": 0, "created": 0, "errors": 0, "by_status": {}}
    for c in todo:
        try:
            status = verify(c["email"], key, get)
        except Exception as e:  # noqa: BLE001  one address failing leaves it approved for the next run
            out["errors"] += 1
            out["last_error"] = str(e)[:200]
            if out["errors"] >= 5:
                break
            continue
        out["checked"] += 1
        out["by_status"][status] = out["by_status"].get(status, 0) + 1
        nb_row = {"contact_urn": c["contact_urn"], "nb_state": "checked", "nb_result": status, "nb_checked_at": now.isoformat()}
        patch = {}
        if status in PUSH:
            out["passed" if status in PASS else "unknown_pushed"] = out.get("passed" if status in PASS else "unknown_pushed", 0) + 1
            if not settings["auto_push"]:   # the result is kept; the contact waits in Atlas until someone pushes it
                out["waiting_push"] = out.get("waiting_push", 0) + 1
            else:
                try:
                    cid, created = hubspot_contact(hub, c, companies.get(c["ods_code"]), status, targets, decided.get(str(c["contact_urn"])))
                    patch.update(hubspot_contact_id=cid, hubspot_status="Imported", hubspot_imported_at=now.isoformat())
                    out["created"] += int(created)
                    if decided.get(str(c["contact_urn"])):
                        contact_audit.applied(rest, c["contact_urn"])
                except contact_adopt.PossibleDuplicate as e:   # the result is recorded; the contact waits for a person to decide (Settings > Contact audit) and nothing is created
                    out["review"] = out.get("review", 0) + 1
                    if not decided.get(str(c["contact_urn"])):
                        contact_audit.record(rest, c, companies.get(c["ods_code"]), e.candidates)
                except Exception as e:  # noqa: BLE001  the result is still recorded in Atlas; HubSpot is retried by hand
                    out["errors"] += 1
                    out["last_error"] = str(e)[:200]
        else:
            out["failed"] += 1
        rest.upsert("contact_nb", [nb_row], "contact_urn")   # the NeverBounce result is written to its own table only
        rest.upsert("contact_hubspot", [{"contact_urn": c["contact_urn"], "hs_neverbounce": status}], "contact_urn")   # HubSpot-side state lives in its own table
        if patch:
            rest.patch("contacts", {"contact_urn": f"eq.{c['contact_urn']}"}, patch)
    out["credits_remaining"] = credits_left(key, get)
    out["waiting"] = len(approved) - out["checked"]
    if out["checked"]:
        out.update(refresh_contact_status(rest))
    return out


def fits(criteria, status, c):
    """Does a new, passing contact meet a tracked static segment's criteria (NeverBounce statuses and job roles)? Lifecycle is New for a newly created contact, which every tracked segment accepts."""
    nb = criteria.get("neverbounce")
    roles = criteria.get("roles")
    return (not nb or status in nb) and (not roles or standard_role(c.get("job_title")) in roles)


def report(out, link=""):
    if out.get("skipped"):
        return None
    st = ", ".join(f"{k} {v}" for k, v in sorted(out.get("by_status", {}).items())) or "nothing checked"
    if out.get("push_only"):
        return f":white_check_mark: *NeverBounce push*: {out.get('pushed', 0)} contacts pushed to HubSpot ({out.get('created', 0)} new there){'; ' + str(out['errors']) + ' errors, last: ' + slack.mrkdwn(out.get('last_error', '')) if out.get('errors') else ''}{' ' + link if link else ''}"
    return (f":white_check_mark: *NeverBounce run*: {out.get('checked', 0)} checked ({st}); {out.get('created', 0)} created in HubSpot (not added to any list: they wait for review in Atlas)"
            f"{'; ' + str(out['waiting_push']) + ' passed and wait to be pushed to HubSpot' if out.get('waiting_push') else ''}"
            f"{'; ' + str(out['waiting']) + ' still waiting' if out.get('waiting') else ''}{'; ' + str(out['review']) + ' held for a possible duplicate (not created)' if out.get('review') else ''}{'; credits left ' + str(out['credits_remaining']) if out.get('credits_remaining') is not None else ''}"
            f"{'; ' + str(out['errors']) + ' errors, last: ' + slack.mrkdwn(out.get('last_error', '')) if out.get('errors') else ''}{' ' + link if link else ''}")


def main():
    from .hubspot_sync import Hub
    env = os.environ
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "HUBSPOT_TOKEN", "NEVERBOUNCE_API_KEY"):
        if not env.get(k):
            print(f"{k} is not set", file=sys.stderr)
            sys.exit(2)
    rest, hub = Rest(env["SUPABASE_URL"], env["SUPABASE_SERVICE_ROLE_KEY"]), Hub(env["HUBSPOT_TOKEN"])
    now = datetime.now(timezone.utc)
    push_only = env.get("NB_PUSH_ONLY") == "1"
    out = run(rest, hub, env["NEVERBOUNCE_API_KEY"], now, force=env.get("NB_FORCE") == "1", settings=load_settings(rest), push_only=push_only)
    print(out)
    if not push_only and load_settings(rest)["auto_push"]:   # contacts that passed earlier but never reached HubSpot (auto-push was off, or HubSpot failed) go now
        late = push_waiting(rest, hub, now)
        for k in ("pushed", "created", "errors"):
            out[k + "_late"] = late[k]
    if out.get("skipped") or not out.get("checked") and not out.get("errors") and not out.get("pushed") and not out.get("pushed_late"):
        return
    rest.insert("neverbounce_runs", [{"kind": "weekly", "checked": out.get("checked", 0), "passed": out.get("passed", 0), "failed": out.get("failed", 0), "created_in_hubspot": out.get("created", 0),
                                      "enrolled": 0, "credits_remaining": out.get("credits_remaining"), "summary": out, "error": out.get("last_error")}])
    msg = report(out, env.get("ATLAS_URL", ""))
    if msg and slack.atlas_configured():
        try:
            slack.post_atlas(msg)
        except Exception as e:  # noqa: BLE001
            print(f"Slack failed: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
