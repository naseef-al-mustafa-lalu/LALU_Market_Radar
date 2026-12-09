"""Apollo: look up the email address of people Oscar names (with a decision-maker role) but gives no address for. Only contacts a person approved in Atlas > Contacts > Apollo are looked up, at most
MAX_PER_RUN a run (each lookup that returns an address costs Apollo credits). A found address becomes a contact with source 'apollo' and waits in the NeverBounce approval queue; nothing reaches HubSpot
until it has been checked and approved there. Also records, for the Apollo page, how many practices lack a Practice Manager or a second Main-role contact."""
import os
import re
import sys
import time
from datetime import datetime, timezone

import requests

from . import contact_quality
from .common import Rest

API = "https://api.apollo.io/api/v1"
MAX_PER_RUN = 1000
SAVED_SEARCH_BUDGET = 150   # Apollo allows 400 saved-contact searches an hour for the whole account: a run re-checks at most this many people who are waiting for a reveal (oldest checked first), so one person's "check now" is never starved
BULK_RUN = 20   # a run bigger than this waits only briefly on each waterfall (a request still working is saved and collected free later), so hundreds of people finish inside the job time limit
WATERFALL_WAIT_BULK = 10
LOCKED = re.compile(r"not_unlocked|@domain\.com$", re.I)   # Apollo's placeholder when the address is not revealed


def main_titles(rest, titles):
    """The job titles (of those given) that are Main under the saved Contacts > Settings rules, as decided by the database (apollo_title_sections). Raises if the database function is not there yet."""
    uniq = sorted({t for t in titles if t is not None})
    if not uniq:
        return set()
    out = set()
    for i in range(0, len(uniq), 500):
        out |= {r["title"] for r in (rest.rpc("apollo_title_sections", {"p_titles": uniq[i:i + 500]}) or []) if r.get("section") == "main"}
    return out


HEADERS = lambda key: {"X-Api-Key": key, "Content-Type": "application/json", "Cache-Control": "no-cache"}   # noqa: E731
STOP = {"the", "and", "of", "surgery", "medical", "centre", "center", "practice", "group", "health", "healthcare", "gp", "partnership", "clinic", "limited", "ltd", "nhs", "primary", "care", "general"}


def _tokens(name):
    return {t for t in re.findall(r"[a-z0-9]+", str(name or "").lower()) if t not in STOP}


def _domain(url):
    return re.sub(r"^(https?://)?(www\.)?", "", str(url or "").strip().lower()).split("/")[0]


def company_matches(org, practice, website=None):
    """Is Apollo's organisation this practice? Same website domain, or the names share their distinctive words (Staverton Surgery = Staverton Medical Practice)."""
    org = org or {}
    d1, d2 = _domain(org.get("primary_domain") or org.get("website_url")), _domain(website)
    if d1 and d2 and d1 == d2:
        return True
    a, b = _tokens(org.get("name")), _tokens(practice)
    return bool(a and b and (a <= b or b <= a or len(a & b) / len(a | b) >= 0.5))


def _same_person(p, person):
    first = str(person.get("first_name") or "").strip().lower()
    last = str(person.get("last_name") or "").strip().lower()
    last_p = str(p.get("last_name") or p.get("last_name_obfuscated") or "").strip().lower().split("*")[0]   # Apollo's search may hide the end of a surname
    return bool(first and last and str(p.get("first_name") or "").strip().lower() == first and last_p and last.startswith(last_p))


def _people_search(key, post, body):
    """One free People API Search; None when Apollo rejects a filter (the caller falls back to a plainer search)."""
    r = post(f"{API}/mixed_people/api_search", headers=HEADERS(key), json=body, timeout=60)
    if r.status_code in (401, 403, 429):
        raise RuntimeError(f"Apollo {r.status_code}: {r.text[:160]}")
    if r.status_code == 422:
        return None
    r.raise_for_status()
    return (r.json() or {}).get("people") or []


def check(person, practice, website, key, post=requests.post, alt_names=()):
    """Free of credits: find the person in Apollo and compare their organisation with the practice (its Atlas name, or its HubSpot company name). Tested against the real API: a search for the name AND the job
    title (person_titles) is the one that narrows a common name to the right person; putting the practice in the keywords, or filtering by organisation name or domain, returns nothing. So: search name + title; if
    nobody of that title comes back, search the name alone. Returns {match, apollo_person_id, apollo_org} where match is matched, no_person or company_mismatch."""
    names = [n for n in (practice, *alt_names) if n]
    title = str(person.get("job_title") or "").strip()
    base = {"q_keywords": person.get("full_name"), "per_page": 25, "page": 1}
    same = []
    for body in ([{**base, "person_titles": [title]}] if title else []) + [base]:
        people = _people_search(key, post, body)
        if people is None:
            continue
        found = [p for p in people if _same_person(p, person)]
        for p in found:
            if any(company_matches(p.get("organization"), n, website) for n in names):
                return {"match": "matched", "apollo_person_id": p.get("id"), "apollo_org": (p.get("organization") or {}).get("name")}
        same += [p for p in found if p.get("id") not in {q.get("id") for q in same}]
        if found:   # people of that title exist but none at this practice: do not widen to same-name people with other jobs
            break
    if not same:
        return {"match": "no_person", "apollo_person_id": None, "apollo_org": None}
    org = same[0].get("organization") or {}   # someone of that name (and title) elsewhere: a namesake, reported with where they are
    return {"match": "company_mismatch", "apollo_person_id": same[0].get("id"), "apollo_org": org.get("name")}


def saved_contact(person, practice, website, key, post=requests.post, alt_names=()):
    """Free of credits: is this person already one of YOUR Apollo contacts, at this practice? Returns {email, status, person_id, org} (email is None when the contact has none yet) or None.
    A saved contact at the practice is a verified match, with or without an email; with one, nothing more is needed."""
    r = post(f"{API}/contacts/search", headers=HEADERS(key), json={"q_keywords": person.get("full_name"), "per_page": 25, "page": 1}, timeout=60)
    if r.status_code in (401, 403, 422, 429):
        raise RuntimeError(f"Apollo {r.status_code}: {r.text[:160]}")
    r.raise_for_status()
    names = [x for x in (practice, *alt_names) if x]
    best = None
    for p in (r.json() or {}).get("contacts") or []:
        org = p.get("organization_name") or (p.get("organization") or {}).get("name")
        if not _same_person(p, person) or not any(company_matches({"name": org, "primary_domain": (p.get("organization") or {}).get("primary_domain")}, n, website) for n in names):
            continue
        email = str(p.get("email") or "").strip().lower()
        hit = {"email": None if (not email or LOCKED.search(email)) else email, "status": p.get("email_status"), "person_id": p.get("person_id") or p.get("id"), "org": org, "linkedin_url": p.get("linkedin_url")}   # the contact's own id when it is not linked to a person record: the id Apollo itself shows for them
        if hit["email"]:
            return hit
        best = best or hit
    return best


def lookup(person, practice, key, post=requests.post):
    """(email, email_status, note). One people/match call for the verified person (pinned by its Apollo id); it spends credits only when an email comes back. Apollo answers 200 with the submitted details echoed back
    even when it found no one, so the answer is read from match_confidence: only high or medium counts as a match (none means Apollo could not identify the person, and no credits are charged)."""
    body = {"reveal_personal_emails": False, "id": person["apollo_person_id"]}   # always pinned to the person that was verified
    r = post(f"{API}/people/match", headers=HEADERS(key), json=body, timeout=60)
    if r.status_code in (401, 403, 422, 429):
        raise RuntimeError(f"Apollo {r.status_code}: {r.text[:160]}")
    r.raise_for_status()
    p = (r.json() or {}).get("person") or {}
    email = (p.get("email") or "").strip().lower()
    confidence = str(p.get("match_confidence") or "").lower()
    has_email = bool(email) and not LOCKED.search(email)
    seen = f"Apollo said: match_confidence {confidence or 'missing'}, email_status {p.get('email_status') or 'none'}, result {p.get('result') or 'none'}"   # kept on the row, so a failure can be read, not guessed
    if has_email and confidence in ("high", "medium"):
        return email, p.get("email_status"), None
    if has_email:   # a weak match is not trusted with a contact's name
        return None, None, f"no api match: low-confidence match, email not used ({seen})"
    if not p:
        return None, None, "no email found (Apollo returned no person)"
    return None, None, (f"person found, email not available ({seen})" if confidence in ("high", "medium") else f"no api match: Apollo could not match them to a person record ({seen})")


EMAIL_RX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _emails_in(obj):
    """Every email-looking string anywhere in a JSON answer (the shape of the polled waterfall result is not documented, so it is searched rather than assumed)."""
    if isinstance(obj, str):
        return [m.lower() for m in EMAIL_RX.findall(obj) if not LOCKED.search(m)]
    if isinstance(obj, dict):
        return [e for v in obj.values() for e in _emails_in(v)]
    if isinstance(obj, list):
        return [e for v in obj for e in _emails_in(v)]
    return []


def poll_waterfall(rid, key, get=requests.get):
    """One free poll of a waterfall request. Returns (email, finished, note): finished is True once Apollo has an answer (an email, or its own account that it found none), False while it is still working."""
    pr = get(f"{API}/webhook_result/{rid}", headers=HEADERS(key), timeout=60)
    if pr.status_code == 404:
        return None, False, "not ready yet"
    pr.raise_for_status()
    ans = pr.json() or {}
    found = _emails_in(ans)
    if found:
        return found[0], True, "email found"
    nested = ans.get("webhook_result") if isinstance(ans.get("webhook_result"), dict) else {}
    if nested or ans.get("failure_reason"):
        return None, True, (f"credits consumed {nested.get('credits_consumed')}, emails enriched {nested.get('email_records_enriched')}, emails not found {nested.get('email_records_not_found')}" if nested else f"failure: {str(ans.get('failure_reason'))[:100]}")
    return None, False, f"not ready yet (answer keys {sorted(ans)[:6]})"


def submit_waterfall(person, practice, website, key, post=requests.post):
    """Ask Apollo's waterfall (extra third-party email sources, what its screen uses) for someone the plain lookup holds no email for. Sent as a fresh identity match from external identifiers (name, the practice,
    the employer's website domain, LinkedIn when known), because a saved contact's own id is an empty shell that anchors the lookup to nothing; the Apollo id is only added when it is a real person id (from the
    people search). Poll-only, no webhook. Some vendors charge per lookup even when they find nothing, so this only runs when asked for. Returns (email, request_id, note)."""
    body = {"run_waterfall_email": True, "poll_only": True, "reveal_personal_emails": False, "first_name": person.get("first_name"), "last_name": person.get("last_name")}
    if practice:
        body["organization_name"] = practice
    if _domain(website):
        body["domain"] = _domain(website)
    if person.get("linkedin_url"):
        body["linkedin_url"] = person["linkedin_url"]
    if person.get("apollo_person_id") and person.get("id_kind") == "person":
        body["id"] = person["apollo_person_id"]
    r = post(f"{API}/people/match", headers=HEADERS(key), json=body, timeout=60)
    if r.status_code in (401, 403, 422, 429):
        raise RuntimeError(f"Apollo {r.status_code}: {r.text[:160]}")
    r.raise_for_status()
    j = r.json() or {}
    found = _emails_in(j.get("person") or {})
    if found:
        return found[0], None, "waterfall: email in the first answer"
    rid = j.get("request_id_str") or j.get("request_id")
    seen = f"first answer keys {sorted(j)[:8]}, waterfall {str(j.get('waterfall'))[:100]}, match_confidence {(j.get('person') or {}).get('match_confidence')}"   # kept in the note: the reply is read, not guessed
    return None, (str(rid) if rid else None), (f"waterfall submitted ({seen})" if rid else f"waterfall: no request id ({seen})")


def waterfall_email(person, practice, website, key, post=requests.post, get=requests.get, wait=40, step=10, sleep=time.sleep):
    """Submit the waterfall and poll briefly. Returns (email, pending_request_id, note): when Apollo is still working after the short wait, the request id comes back so it can be kept and polled by later runs,
    instead of the job waiting for however long Apollo takes."""
    email, rid, note = submit_waterfall(person, practice, website, key, post)
    if email or not rid:
        return email, None, note
    for _ in range(max(1, wait // step)):
        sleep(step)
        email, finished, pnote = poll_waterfall(rid, key, get)
        if email:
            return email, None, "waterfall: email found"
        if finished:
            return None, None, f"waterfall: finished, no email ({pnote})"
    return None, rid, "waterfall: still working"


def collect_waterfall(rest, key, get=requests.get, now=None):
    """Poll every saved waterfall request (free). An email is put on its row, so the normal run finishes the contact; a request that finished with nothing, or that Apollo never answered in 24 hours, is closed with a note."""
    now = now or datetime.now(timezone.utc)
    out = {"ready": 0, "empty": 0, "waiting": 0, "expired": 0}
    for r in rest.select_all("apollo_queue", "contact_urn,match,waterfall_request_id,waterfall_requested_at", order="contact_urn", params={"waterfall_request_id": "not.is.null"}):
        pq = {"contact_urn": f"eq.{r['contact_urn']}"}
        try:
            email, finished, note = poll_waterfall(r["waterfall_request_id"], key, get)
        except Exception as e:  # noqa: BLE001  tried again on the next run
            out["waiting"] += 1
            print(f"Waterfall poll failed for {r['contact_urn']}: {str(e)[:100]}", file=sys.stderr)
            continue
        if email:
            rest.patch("apollo_queue", pq, {"apollo_email": email, "waterfall_request_id": None, "note": "waterfall email ready"})
            out["ready"] += 1
        elif finished:   # nothing found: a person not in the people search is closed as not found; a saved contact waits for a reveal in Apollo (the next run pulls it free) and is never resubmitted
            rest.patch("apollo_queue", pq, {"waterfall_request_id": None, **({"state": "not_found", "checked_at": now.isoformat(), "note": f"Apollo's waterfall found no email ({note})"} if r.get("match") != "matched" else {"note": f"{NEEDS_REVEAL} [waterfall finished with no email ({note})]"})})
            out["empty"] += 1
        elif r.get("waterfall_requested_at") and (now - datetime.fromisoformat(str(r["waterfall_requested_at"]).replace("Z", "+00:00"))).total_seconds() > 86400:
            rest.patch("apollo_queue", pq, {"waterfall_request_id": None, "note": "waterfall: Apollo gave no answer in 24 hours"})
            out["expired"] += 1
        else:
            out["waiting"] += 1
    return out


def _name_key(ods, name):
    return (ods, " ".join(str(name or "").lower().split()))


def prune_known(rest):
    """Anyone waiting for Apollo (waiting, approved or in review) whom Atlas already holds at that practice with an email is taken out of the queue: there is nothing to look up and credits would be wasted."""
    known = {_name_key(r["ods_code"], r.get("full_name")) for r in rest.select_all("contacts", "contact_urn,ods_code,full_name,email", order="contact_urn", params={"email": "not.is.null"}) if r.get("full_name")}
    n = 0
    for c in rest.select_all("apollo_queue", "contact_urn,ods_code,full_name", order="contact_urn", params={"state": "in.(pending,approved,review)"}):
        if _name_key(c["ods_code"], c.get("full_name")) in known:
            rest.patch("apollo_queue", {"contact_urn": f"eq.{c['contact_urn']}"}, {"state": "not_found", "note": "Atlas already holds this person at this practice with an email"})
            n += 1
    return n


def drop_duplicates(rest):
    """The same person at the same practice must be in the queue once (queued from HubSpot and again from Oscar, for example). The row furthest along wins, then the HubSpot one (it carries the HubSpot id the email is added to), then the oldest;
    waiting duplicates are deleted. Rows that are further along are never deleted. Returns how many were removed."""
    rank = {"approved": 0, "accepted": 0, "found": 1, "review": 1, "not_found": 2, "pending": 3}
    groups = {}
    for r in rest.select_all("apollo_queue", "contact_urn,ods_code,full_name,state,source,first_seen", order="contact_urn"):
        groups.setdefault(_name_key(r["ods_code"], r.get("full_name")), []).append(r)
    drop = []
    for rows in groups.values():
        if len(rows) > 1:
            rows.sort(key=lambda r: (rank.get(r["state"], 3), 0 if r.get("source") == "hubspot" else 1, str(r.get("first_seen") or "")))
            drop += [r["contact_urn"] for r in rows[1:] if r["state"] == "pending"]
    if drop:
        rest.delete_in("apollo_queue", "contact_urn", drop)
    return len(drop)


def hubspot_same_name(hub, c, company_id, email):
    """A contact on the practice's HubSpot company with this name and a different address, as {id, email}; None when there is none (or no company)."""
    if not hub or not company_id:
        return None
    ids = [str(x["toObjectId"]) for x in hub.call("GET", f"/crm/v4/objects/companies/{company_id}/associations/contacts", params={"limit": 100}).get("results", [])]
    if not ids:
        return None
    first, last = str(c.get("first_name") or "").strip().lower(), str(c.get("last_name") or "").strip().lower()
    for r in hub.call("POST", "/crm/v3/objects/contacts/batch/read", json={"properties": ["firstname", "lastname", "email"], "inputs": [{"id": i} for i in ids[:100]]}).get("results", []):
        p = r.get("properties") or {}
        theirs = str(p.get("email") or "").strip().lower()
        if first and last and theirs and theirs != email and str(p.get("firstname") or "").strip().lower() == first and str(p.get("lastname") or "").strip().lower() == last:
            return {"id": str(r["id"]), "email": theirs}
    return None


def same_name_other_address(rest, hub, c, company_id, email):
    """Does Atlas (first) or HubSpot already hold this person at this practice under a different address? Returns {email, where, urn, hubspot_id} or None."""
    key = _name_key(c["ods_code"], c.get("full_name"))
    for r in rest.select_all("contacts", "contact_urn,ods_code,full_name,email,hubspot_contact_id", order="contact_urn", params={"ods_code": f"eq.{c['ods_code']}", "email": "not.is.null"}):
        if _name_key(r["ods_code"], r.get("full_name")) == key and str(r["email"]).strip().lower() != email:
            return {"email": str(r["email"]).strip().lower(), "where": "Atlas", "urn": r["contact_urn"], "hubspot_id": r.get("hubspot_contact_id")}
    h = hubspot_same_name(hub, c, company_id, email)
    return {"email": h["email"], "where": "HubSpot", "urn": None, "hubspot_id": h["id"]} if h else None


def ensure_status(rest):
    """Contacts this job adds need a row in contact_status, or the NeverBounce tab (which joins on it) never shows them. Any Apollo contact without one triggers a refresh. Returns how many were missing."""
    mine = [r["contact_urn"] for r in rest.select_all("contacts", "contact_urn", order="contact_urn", params={"source": "eq.apollo"}) if r.get("contact_urn") is not None]
    have = set()
    for i in range(0, len(mine), 200):
        have |= {r["contact_urn"] for r in rest.select_all("contact_status", "contact_urn", order="contact_urn", params={"contact_urn": f"in.({','.join(str(u) for u in mine[i:i + 200])})"})}
    missing = [u for u in mine if u not in have]
    if missing:
        rest.rpc("refresh_contact_status")
    return len(missing)


def add_contact(rest, c, email):
    """A contact with the email Apollo found (source 'apollo'), waiting in the NeverBounce approval queue. NeverBounce state lives in its own table (contact_nb), so it is written there."""
    quality, _ = contact_quality.email_quality(email, c.get("first_name"), c.get("last_name"))
    made = rest.insert("contacts", [{"ods_code": c["ods_code"], "full_name": c.get("full_name"), "first_name": c.get("first_name"), "last_name": c.get("last_name"), "job_title": c.get("job_title"), "email": email,
                                     "email_quality": quality if quality in ("direct", "likely_direct", "check", "shared") else None, "role_tier": c.get("role_tier"), "source": "apollo"}], returning=True)
    rest.upsert("contact_nb", [{"contact_urn": made[0]["contact_urn"], "nb_state": "pending"}], "contact_urn")
    return made[0]["contact_urn"]


def apply_accepted(rest, now):
    """People whose Apollo address was chosen in review: the Atlas contact that already holds them is changed to the Apollo address (and waits for NeverBounce, then HubSpot updates the same record); with no Atlas contact, one is added."""
    n = 0
    for c in rest.select_all("apollo_queue", "*", order="contact_urn", params={"state": "eq.accepted"}):
        email = str(c.get("apollo_email") or "").strip().lower()
        if not email:
            continue
        if c.get("existing_urn"):
            quality, _ = contact_quality.email_quality(email, c.get("first_name"), c.get("last_name"))
            rest.patch("contacts", {"contact_urn": f"eq.{c['existing_urn']}"}, {"email": email, "email_quality": quality if quality in ("direct", "likely_direct", "check", "shared") else None, "source": "apollo"})
            rest.upsert("contact_nb", [{"contact_urn": c["existing_urn"], "nb_state": "pending", "nb_result": None}], "contact_urn")
        else:
            add_contact(rest, c, email)
        rest.patch("apollo_queue", {"contact_urn": f"eq.{c['contact_urn']}"}, {"state": "found", "checked_at": now})
        n += 1
    return n


def update_apollo_contact(contact_id, email, key, req=requests.request):
    """Put the email found onto the saved contact in your Apollo account, so the record you open in Apollo shows it (a saved contact that arrived from the HubSpot sync has none). PATCH first; PUT if Apollo
    does not accept that verb for this endpoint."""
    r = None
    for method in ("PATCH", "PUT"):
        r = req(method, f"{API}/contacts/{contact_id}", headers=HEADERS(key), json={"email": email}, timeout=60)
        if r.status_code not in (404, 405):
            break
    if not r.ok:
        raise RuntimeError(f"Apollo {r.status_code}: {r.text[:140]}")
    return True


def writeback_found(rest, key, req=requests.request):
    """Emails found for people who are saved contacts in Apollo (they came from the HubSpot sync) are written back to the Apollo contact once. Each row records the outcome, so nothing is retried forever. Returns (done, failed)."""
    done = failed = 0
    for r in rest.select_all("apollo_queue", "contact_urn,apollo_person_id,apollo_email,note", order="contact_urn", params={"state": "eq.found", "free": "eq.false", "source": "eq.hubspot", "apollo_email": "not.is.null"}):
        if str(r.get("note") or "").startswith(("written back to Apollo", "Apollo write-back failed")) or not r.get("apollo_person_id"):
            continue
        pq = {"contact_urn": f"eq.{r['contact_urn']}"}
        try:
            update_apollo_contact(r["apollo_person_id"], r["apollo_email"], key, req)
            rest.patch("apollo_queue", pq, {"note": "written back to Apollo contact"})
            done += 1
        except Exception as e:  # noqa: BLE001  a refused write must not stop the run or repeat every hour
            rest.patch("apollo_queue", pq, {"note": f"Apollo write-back failed: {str(e)[:120]}"})
            failed += 1
    return done, failed


# Who counts as the practice's contact for the Practice Manager test: the Practice Manager in any of its forms (Practice Manager, Practice/Business Manager, Practice Business Manager, Practice & Business
# Manager), the Business Manager, the General Manager, the Senior or Managing Partner, the Chief Operating Officer, Head or Director of Operations, the Operations Manager, the Practice Director, the Executive Manager, the Chief Executive or Managing Director, the Administration Manager and the Hub, Site, Centre, Surgery, Branch, Group or Area Manager or Lead. Operations and Office Managers do not count (champions to bring in alongside, not the contact).
# The same pattern is in the database function apollo_buyer_title (migration 152), which the queue's "No PM contact" filter uses.
BUYER_TITLE = re.compile("|".join([
    r"practice\s*(/|&|and)?\s*(business\s*)?manager",                                  # Practice Manager, Practice/Business Manager, Practice Business Manager, Assistant Practice Manager
    r"\b(business|general)\s+manager\b",
    r"\b(senior|managing|management)\s+(business\s+)?partner\b",                      # Senior, Managing, Management or Managing Business Partner
    r"\bcoo\b|\bchief\s+operating\s+officer\b|\bdirector\s+of\s+operations\b|\bhead\s+of\s+operations\b",
    r"\boperations?\s+manager\b|\boperational\s+manager\b|\boperations?\s+partner\b",   # an Operations Manager is the buyer where there is nobody senior to them
    r"\bpractice\s*/?\s*operations?\b[^,;]*manager\b",                                # Practice Operations and Strategic Manager
    r"\bpractice\s+director\b|\bexecutive\s+manager\b",
    r"\bchief\s+executive\b|\bceo\b|\bmanaging\s+director\b",                           # the top decision-maker of a group or an owner-run practice
    r"\badministrat\w*\s+manager\b",
    r"\b(hub|site|centre|center|surgery|branch|group|area)\s+(manager|lead)\b"]), re.I)   # whoever runs a site or hub of a multi-site provider


def coverage(rest):
    """England's active practices with a buyer (see BUYER_TITLE) and at least one other Main-role contact, counted from the stored contacts that have an address. Merged and closed practices, Wales,
    Scotland and the Y-code organisations that are not GP practices are left out, as in the review lists."""
    practices = {r["ods_code"] for r in rest.select_all("gp_practices", "ods_code,country,status,merged_into", order="ods_code")
                 if r.get("country") == "England" and r.get("status") == "Active" and not r.get("merged_into") and not str(r["ods_code"]).startswith("Y")}
    pm, other = {}, {}
    for r in rest.select_all("contacts_full", "ods_code,job_title,email,role_tier", order="contact_urn", params={"email": "not.is.null", "role_tier": "in.(A,B)"}):
        o = r["ods_code"]
        if BUYER_TITLE.search(r.get("job_title") or ""):
            pm[o] = pm.get(o, 0) + 1
        else:
            other[o] = other.get(o, 0) + 1
    no_pm = [o for o in practices if not pm.get(o)]
    no_other = [o for o in practices if pm.get(o, 0) + other.get(o, 0) < 2]
    return {"practices": len(practices), "no_practice_manager": len(no_pm), "fewer_than_two": len(no_other), "covered": len(practices) - len(set(no_pm) | set(no_other))}


NEEDS_REVEAL = "needs reveal in Apollo: Apollo's API could not give an email for them (it cannot match them to a person record, or holds no email). Reveal it in Apollo and it is pulled in free within the hour."


def reopen_unrevealed(rest):
    """People parked as 'not found' only because the API lookup returned no email (the email can be revealed in Apollo itself) go back to waiting for a reveal, so an email revealed in Apollo is pulled in free."""
    n = 0
    for c in rest.select_all("apollo_queue", "contact_urn", order="contact_urn", params={"state": "eq.not_found", "note": "eq.person found, email not available"}):
        rest.patch("apollo_queue", {"contact_urn": f"eq.{c['contact_urn']}"}, {"state": "approved", "note": NEEDS_REVEAL, "checked_at": None})
        n += 1
    return n


def run(rest, key, cap=MAX_PER_RUN, post=requests.post, now=None, mode="enrich", hub=None, only=None, waterfall=False, get=requests.get):
    """mode 'check': only verify approved contacts at Apollo (no credits). 'enrich': verify, then look up the email of each verified one. Both are capped at `cap` contacts a run."""
    now = (now or datetime.now(timezone.utc)).isoformat()
    applied = apply_accepted(rest, now)
    try:   # waterfall requests saved by earlier runs: free to poll, and an email that has arrived is put on its row for this run to finish
        collected = collect_waterfall(rest, key, get)
    except Exception as e:  # noqa: BLE001
        collected = {"error": str(e)[:100]}
    reopened = reopen_unrevealed(rest)
    approved = rest.select_all("apollo_queue", "*", order="contact_urn", params={"state": "eq.approved"})
    main = main_titles(rest, [c.get("job_title") or "" for c in approved])
    for c in [c for c in approved if (c.get("job_title") or "") not in main]:   # the Settings rules changed since it was approved: only Main roles are looked up
        rest.patch("apollo_queue", {"contact_urn": f"eq.{c['contact_urn']}"}, {"state": "pending", "approved_by": None, "approved_at": None, "note": "no longer a Main role, taken back to waiting"})
    approved = [c for c in approved if (c.get("job_title") or "") in main]
    if only:   # a test on named people (separated by semicolons): nobody else is looked up or paid for
        wanted = [x.strip().lower() for x in only.split(";") if x.strip()]
        approved = [c for c in approved if any(w in str(c.get("full_name") or "").lower() for w in wanted)]
    approved.sort(key=lambda c: c.get("match") != "matched")   # already-verified ones first: they are the ones that can be enriched
    approved = approved[:max(0, min(cap, MAX_PER_RUN))]
    approved.sort(key=lambda c: (str(c.get("note") or "").startswith("needs reveal in Apollo"), str(c.get("checked_at") or "")))   # new approvals first, then the people waiting for a reveal, the longest unchecked first
    searches, rate_limited = 0, False
    practices = {r["ods_code"]: r for r in rest.select_all("gp_practices", "ods_code,practice_name,website,hubspot_website,hubspot_company_id", order="ods_code")}
    for r in practices.values():   # Atlas's own website first, else the one on the practice's HubSpot company: the employer domain is what Apollo (and its waterfall vendors) match on
        r["website"] = r.get("website") or r.get("hubspot_website")
    try:   # the practice's HubSpot company name is a second name to compare with Apollo's organisation
        hs_names = {r["ods_code"]: r.get("company_name") for r in rest.select_all("hubspot_links", "ods_code,company_name", order="ods_code")}
    except Exception:  # noqa: BLE001
        hs_names = {}
    pause = 0.3 if post is requests.post else 0   # Apollo rate-limits: a short pause between contacts
    out = {"checked": 0, "matched": 0, "no_match": 0, "looked_up": 0, "found": 0, "not_found": 0, "errors": 0, "waiting": 0, "applied_from_review": applied, "reopened_for_reveal": reopened, "waterfall_collected": collected}
    for c in approved:
        pr = practices.get(c["ods_code"]) or {}
        alt = [hs_names.get(c["ods_code"])]
        pq = {"contact_urn": f"eq.{c['contact_urn']}"}
        time.sleep(pause)
        free, reused, no_person_route = False, False, False
        try:
            if c.get("apollo_email") and not str(c.get("note") or "").startswith("needs reveal in Apollo"):   # found on an earlier run but the contact could not be saved: reuse the email, never look it up (or pay) twice. A person waiting for a reveal is not reused: the address held for them was not confirmed (a namesake's, or a vendor's guess), so the saved-contact pull below looks for the email you reveal
                saved, reused = {"email": c["apollo_email"], "status": c.get("apollo_email_status")}, True
            else:
                waiting_reveal = str(c.get("note") or "").startswith("needs reveal in Apollo")
                if waiting_reveal and (rate_limited or (not only and searches >= SAVED_SEARCH_BUDGET)):   # nothing new to learn without a search: left for the next run, which starts with whoever has waited longest
                    out["reveal_deferred"] = out.get("reveal_deferred", 0) + 1
                    continue
                try:   # step 0, free: already one of your Apollo contacts, at this practice?
                    searches += 1
                    saved = saved_contact(c, pr.get("practice_name"), pr.get("website"), key, post, alt)
                except Exception as e:  # noqa: BLE001  the saved-contacts search is a bonus: if it is refused, the normal check and enrich still work
                    saved = None
                    out["saved_search_error"] = str(e)[:160]
                    if "429" in str(e):   # Apollo's hourly limit: stop searching for the rest of this run instead of failing every person
                        rate_limited = True
                        out["rate_limited"] = True
            if saved and saved.get("email"):   # enriched before: the email is just pulled, no credits
                email, status, note = saved["email"], saved.get("status"), None
                free = bool(c.get("free")) if reused else True
                if not reused:
                    out["from_apollo_contacts"] = out.get("from_apollo_contacts", 0) + 1
                    rest.patch("apollo_queue", pq, {"match": "matched", "matched_at": now})
            elif saved:   # a saved Apollo contact at this practice but with no email yet: a verified match, enriched below by its own Apollo id
                res = {"match": "matched", "apollo_person_id": saved.get("person_id"), "apollo_org": saved.get("org")}
                rest.patch("apollo_queue", pq, {**res, "matched_at": now})
                c.update(res)
                c["id_kind"] = "person"   # from the people search
                c["id_kind"], c["linkedin_url"] = "contact", saved.get("linkedin_url")   # a saved contact's own id, not a person id
                out["from_saved_contact_match"] = out.get("from_saved_contact_match", 0) + 1
            elif c.get("match") != "matched":   # step 1, free: is the person at Apollo, at this practice?
                res = check(c, pr.get("practice_name"), pr.get("website"), key, post, alt)
                out["checked"] += 1
                rest.patch("apollo_queue", pq, {**res, "matched_at": now})
                c.update(res)
                if res["match"] != "matched":
                    out["no_match"] += 1
                    why = (f"Apollo has a same-name person at {res.get('apollo_org') or 'another organisation'}, with nothing to show it is the same person" if res["match"] == "company_mismatch" else "Apollo's people search has no one of that name")
                    if mode == "enrich" and waterfall:   # the waterfall asks by name, practice and domain and does not need the people search to find them: try it
                        no_person_route = True
                    elif mode == "check":   # left waiting for the waterfall, not closed: the people search missing someone does not mean Apollo holds no email
                        rest.patch("apollo_queue", pq, {"note": f"search found no one at this practice ({why}); the waterfall asks by name, practice and domain instead"})
                        continue
                    else:
                        rest.patch("apollo_queue", pq, {"state": "not_found", "checked_at": now, "note": why})
                        continue
            if not free:
                if not no_person_route:
                    out["matched"] += 1
                if mode == "check":
                    continue
                if c.get("waterfall_request_id"):   # submitted already: polled by collect_waterfall on every run, never submitted twice
                    out["waterfall_waiting"] = out.get("waterfall_waiting", 0) + 1
                    continue
                if str(c.get("note") or "").startswith("needs reveal in Apollo"):   # already tried through the API: it is waiting for a reveal in Apollo, which the saved-contact pull above picks up
                    out["needs_reveal"] = out.get("needs_reveal", 0) + 1
                    continue
                if no_person_route:   # not in the people search: no id to pin a plain lookup to, so straight to the waterfall
                    email, status, note = None, None, "no api match: not in Apollo's people search"
                elif not c.get("apollo_person_id"):   # no Apollo id to pin the lookup to: enriching from name and company text could land on a namesake and spend credits on the wrong person
                    out["needs_apollo_id"] = out.get("needs_apollo_id", 0) + 1
                    rest.patch("apollo_queue", pq, {"note": "matched at the practice, but Apollo gave no person id: not enriched, so credits cannot go to a namesake. Reveal the email in Apollo (it is then pulled free)."})
                    continue
                if not no_person_route:
                    email, status, note = lookup(c, pr.get("practice_name"), key, post)   # step 2, uses credits when an email comes back
                if not email and waterfall and str(note or "").startswith(("person found", "no api match")):   # opt-in: what Apollo's screen does when the plain lookup has nothing
                    wf_email, wf_pending, wf_note = waterfall_email(c, pr.get("practice_name"), pr.get("website"), key, post, get, wait=WATERFALL_WAIT_BULK if len(approved) > BULK_RUN else 40, sleep=time.sleep if post is requests.post else (lambda s: None))
                    out["waterfall_tried"] = out.get("waterfall_tried", 0) + 1
                    if wf_email:
                        email, status, note = wf_email, None, None
                        out["waterfall_found"] = out.get("waterfall_found", 0) + 1
                    elif wf_pending:   # still working: the request id is kept and every later run polls it, so no run waits on Apollo
                        rest.patch("apollo_queue", pq, {"waterfall_request_id": wf_pending, "waterfall_requested_at": now, "note": "waterfall pending: Apollo is still working on it; checked again on every run"})
                        out["waterfall_pending"] = out.get("waterfall_pending", 0) + 1
                        continue
                    elif no_person_route:   # not in the people search and the waterfall finished with nothing: genuinely not found
                        out["not_found"] += 1
                        rest.patch("apollo_queue", pq, {"state": "not_found", "checked_at": now, "note": f"Apollo's waterfall found no email ({wf_note})"})
                        continue
                    else:   # the waterfall ran to the end and found nothing: that is Apollo's final answer, so the person is closed as not found (only people who were never put through it wait for a manual reveal)
                        out["not_found"] += 1
                        rest.patch("apollo_queue", pq, {"state": "not_found", "checked_at": now, "note": f"Apollo's waterfall found no email ({wf_note})"})
                        continue
        except Exception as e:  # noqa: BLE001  the contact stays approved and is tried again next run; stop on repeated failures (a bad key, no credits)
            out["errors"] += 1
            out["last_error"] = str(e)[:200]
            if out["errors"] >= 3:
                break
            continue
        out["looked_up"] += 0 if (free or reused) else 1
        if not email and str(note or "").startswith(("person found", "no api match")):   # the person exists but the API revealed no email: wait for a reveal in Apollo, do not give up on them
            out["needs_reveal"] = out.get("needs_reveal", 0) + 1
            rest.patch("apollo_queue", pq, {"note": f"{NEEDS_REVEAL} [{note}]", "checked_at": now})
            continue
        if not reused and email:   # kept straight away: if saving the contact fails below, the email is not lost and not paid for again
            rest.patch("apollo_queue", pq, {"apollo_email": email, "apollo_email_status": status, "free": free})
        if not email:
            out["not_found"] += 1
            rest.patch("apollo_queue", pq, {"state": "not_found", "note": note, "checked_at": now})
            continue
        try:   # the same person already held here under a different address: nothing is created or changed, a person decides in review (the credits for the address are spent either way)
            other = same_name_other_address(rest, hub, c, pr.get("hubspot_company_id"), email)
        except Exception as e:  # noqa: BLE001  a HubSpot hiccup must not turn into a duplicate: the contact stays approved for the next run
            out["errors"] += 1
            out["last_error"] = str(e)[:200]
            continue
        if other:
            if not reused:
                out["found_free" if free else "found"] = out.get("found_free" if free else "found", 0) + 1
            out["review_email"] = out.get("review_email", 0) + 1
            patch = {"state": "review", "review_reason": "different_email", "apollo_email": email, "apollo_email_status": status, "existing_email": other["email"], "existing_where": other["where"], "existing_urn": other["urn"], "free": free,
                     "checked_at": now, "note": f"Apollo found {email}; {other['where']} already has {other['email']}"}
            try:
                rest.patch("apollo_queue", pq, {**patch, **({"hubspot_contact_id": other["hubspot_id"]} if other.get("hubspot_id") and not c.get("hubspot_contact_id") else {})})
            except Exception:  # noqa: BLE001  the HubSpot id is already on another queue row
                rest.patch("apollo_queue", pq, patch)
            continue
        dup = rest.select_all("contacts", "contact_urn", order="contact_urn", params={"ods_code": f"eq.{c['ods_code']}", "email": f"eq.{email}"})
        if not dup:
            add_contact(rest, c, email)
        if not reused:
            out["found_free" if free else "found"] = out.get("found_free" if free else "found", 0) + 1
        rest.patch("apollo_queue", pq, {"state": "found", "apollo_email": email, "apollo_email_status": status, "free": free, "checked_at": now,
                                        "note": ("already a contact" if dup else None) or ("already in your Apollo contacts: no credits used" if free else None)})
    try:   # contacts added now or earlier must have a status row to appear in the NeverBounce tab
        out["status_rows_added"] = ensure_status(rest)
    except Exception as e:  # noqa: BLE001  not worth failing the run: it is retried on the next one
        out["status_error"] = str(e)[:120]
    if mode == "enrich":   # the emails just found (and any from earlier runs) are written back onto the saved contacts in Apollo
        out["written_back"], out["write_back_failed"] = writeback_found(rest, key)
    out["addresses_found"] = out["found"]   # paid finds only; credits are worked out on the Apollo page from the credits-per-email setting
    out["waiting"] = len(rest.select_all("apollo_queue", "contact_urn", order="contact_urn", params={"state": "eq.approved"}))
    return out


def main():
    env = os.environ
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY"):
        if not env.get(k):
            print(f"{k} is not set", file=sys.stderr)
            sys.exit(2)
    rest = Rest(env["SUPABASE_URL"], env["SUPABASE_SERVICE_ROLE_KEY"])
    try:
        print("Taken out of the queue (already held with an email):", prune_known(rest), "| duplicates removed:", drop_duplicates(rest))
    except Exception as e:  # noqa: BLE001
        print("Queue tidy skipped:", e)
    cov = coverage(rest)
    print("Coverage:", cov)
    summary = {"at": datetime.now(timezone.utc).isoformat(), "coverage": cov}
    mode = env.get("APOLLO_MODE") if env.get("APOLLO_MODE") in ("enrich", "check", "none") else "check"   # credits are only spent when enrich is asked for by name
    if env.get("APOLLO_API_KEY") and mode != "none":
        from .hubspot_sync import Hub
        out = run(rest, env["APOLLO_API_KEY"], int(env.get("APOLLO_CAP") or MAX_PER_RUN), mode=mode, hub=Hub(env["HUBSPOT_TOKEN"]) if env.get("HUBSPOT_TOKEN") else None, only=env.get("APOLLO_ONLY") or None, waterfall=env.get("APOLLO_WATERFALL") == "1")
        print("Apollo:", out)
        summary["run"] = out
    else:
        print("Apollo key not set or mode none: coverage only")
    rest.upsert("app_flags", [{"key": "apollo_status", "value": summary, "updated_at": summary["at"]}], "key")


if __name__ == "__main__":
    main()
