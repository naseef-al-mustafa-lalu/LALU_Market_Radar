"""Test on a handful of 'needs reveal' people: does Apollo's name + practice lookup return an address whose domain matches the practice's own website? Spends about one Apollo credit per address returned.
Prints no names or addresses, only counts and the kind of domain. Env: APOLLO_COUNT (default 10, at most 20), APOLLO_API_KEY, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY."""
import os
import sys
from collections import Counter

import requests

from .apollo import API, HEADERS, LOCKED, _domain
from .common import Rest


def main():
    env = os.environ
    n = max(1, min(int(env.get("APOLLO_COUNT") or 10), 20))
    if not env.get("APOLLO_API_KEY"):
        print("APOLLO_API_KEY is needed", file=sys.stderr)
        sys.exit(2)
    key = env["APOLLO_API_KEY"]
    rest = Rest(env["SUPABASE_URL"], env["SUPABASE_SERVICE_ROLE_KEY"])
    rows = [c for c in rest.select_all("apollo_queue", "*", order="contact_urn", params={"state": "eq.approved"}) if str(c.get("note") or "").startswith("needs reveal")][:n]
    practices = {r["ods_code"]: r for r in rest.select_all("gp_practices", "ods_code,practice_name,website,hubspot_website", order="ods_code")}
    tally = Counter()
    for c in rows:
        pr = practices.get(c["ods_code"]) or {}
        body = {"reveal_personal_emails": False, "first_name": c.get("first_name"), "last_name": c.get("last_name"), "organization_name": pr.get("practice_name")}
        r = requests.post(f"{API}/people/match", headers=HEADERS(key), json=body, timeout=60)
        if r.status_code != 200:
            tally[f"http {r.status_code}"] += 1
            continue
        p = (r.json() or {}).get("person") or {}
        email = str(p.get("email") or "").strip().lower()
        if not email or LOCKED.search(email):
            tally["no email"] += 1
            continue
        dom = email.rsplit("@", 1)[-1]
        site = _domain(pr.get("website") or pr.get("hubspot_website") or "")
        kind = "domain matches the practice website" if site and (dom == site or dom.endswith("." + site) or site.endswith("." + dom)) else ("nhs.net (shared NHS domain)" if dom == "nhs.net" else ("other .nhs.uk" if dom.endswith(".nhs.uk") else "other domain"))
        tally[f"email, confidence {p.get('match_confidence')}, status {p.get('email_status')}, {kind}"] += 1
    print(f"Tested {len(rows)} people")
    for k, v in tally.most_common():
        print(f"  {v} x {k}")


if __name__ == "__main__":
    main()
