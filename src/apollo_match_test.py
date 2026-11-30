"""Test, for named people only, which Apollo lookup returns an email for someone who 'needs a reveal': by Apollo id alone (what Atlas does now), by LinkedIn address, and by LinkedIn address with name and practice.
Spends Apollo credits only when a lookup returns an email, and stops at the first method that works for each person. Prints no names or addresses: only which method matched and whether an email came back.
Env: APOLLO_ONLY = names separated by semicolons (at most 3 people), APOLLO_API_KEY, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY."""
import os
import sys

import requests

from .apollo import API, HEADERS, LOCKED, check, saved_contact
from .common import Rest


def match(key, body):
    r = requests.post(f"{API}/people/match", headers=HEADERS(key), json={"reveal_personal_emails": False, **body}, timeout=60)
    if r.status_code != 200:
        return {"http": r.status_code}
    p = (r.json() or {}).get("person") or {}
    email = str(p.get("email") or "").strip()
    return {"confidence": p.get("match_confidence"), "email_status": p.get("email_status"), "has_email": bool(email) and not LOCKED.search(email), "org": bool(p.get("organization"))}


def main():
    env = os.environ
    names = [x.strip().lower() for x in (env.get("APOLLO_ONLY") or "").split(";") if x.strip()][:3]
    if not names or not env.get("APOLLO_API_KEY"):
        print("APOLLO_ONLY and APOLLO_API_KEY are needed", file=sys.stderr)
        sys.exit(2)
    key = env["APOLLO_API_KEY"]
    rest = Rest(env["SUPABASE_URL"], env["SUPABASE_SERVICE_ROLE_KEY"])
    queue = [c for c in rest.select_all("apollo_queue", "*", order="contact_urn", params={"state": "eq.approved"}) if any(n in str(c.get("full_name") or "").lower() for n in names)][:3]
    practices = {r["ods_code"]: r for r in rest.select_all("gp_practices", "ods_code,practice_name,website", order="ods_code")}
    for i, c in enumerate(queue, 1):
        pr = practices.get(c["ods_code"]) or {}
        saved = saved_contact(c, pr.get("practice_name"), pr.get("website"), key)
        print(f"Person {i}: in the queue as {c.get('state')}, saved Apollo contact: {bool(saved)}, saved contact has LinkedIn: {bool(saved and saved.get('linkedin_url'))}, saved contact has email: {bool(saved and saved.get('email'))}")
        linkedin = (saved or {}).get("linkedin_url")
        tries = [("A id only (now)", {"id": c.get("apollo_person_id")})]
        found = check(c, pr.get("practice_name"), pr.get("website"), key)   # free people search: the person id Apollo's own search gives
        print(f"  people search: {found.get('match')}, id differs from the saved contact's id: {bool(found.get('apollo_person_id')) and found.get('apollo_person_id') != c.get('apollo_person_id')}")
        if found.get("apollo_person_id"):
            tries.append(("E id from the people search", {"id": found["apollo_person_id"]}))
        if linkedin:
            tries.append(("B LinkedIn only", {"linkedin_url": linkedin}))
            tries.append(("C LinkedIn + name + practice", {"linkedin_url": linkedin, "first_name": c.get("first_name"), "last_name": c.get("last_name"), "organization_name": pr.get("practice_name")}))
        tries.append(("D name + practice", {"first_name": c.get("first_name"), "last_name": c.get("last_name"), "organization_name": pr.get("practice_name")}))
        for label, body in tries:
            res = match(key, body)
            print(f"  {label}: {res}")
            if res.get("has_email") and str(res.get("confidence") or "").lower() in ("high", "medium"):
                break   # worked: no further lookups, so no more credits for this person


if __name__ == "__main__":
    main()
