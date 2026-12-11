"""Read-only rehearsal on the real contacts Atlas would push next (checked by NeverBounce, not yet linked to HubSpot): for each, what the push would do with ADOPT_SECOND_EMAIL on, decided by the same code the push uses
(contact_adopt.match and contact_adopt.decide). Nothing is written to HubSpot or Atlas except one summary row. The log shows counts only; the detail (names, addresses, ids) is kept in kv_state 'adopt_dry_run' (service role only)."""
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone

from . import contact_adopt as ca
from .common import Rest
from .hubspot_sync import Hub
from .neverbounce import PUSH


def run(rest, hub, limit=2000):
    rows = rest.select_all("contacts_full", "contact_urn,ods_code,first_name,last_name,email,source,nb_result", order="contact_urn",
                           params={"nb_state": "eq.checked", "nb_result": f"in.({','.join(chr(34) + x + chr(34) for x in sorted(PUSH))})", "hubspot_contact_id": "is.null", "email": "not.is.null"})[:limit]
    companies = {r["ods_code"]: r.get("hubspot_company_id") for r in rest.select_all("gp_practices", "ods_code,hubspot_company_id", order="ods_code")}
    out, detail = Counter(), []
    for c in rows:
        email = c["email"].strip().lower()
        found = hub.call("POST", "/crm/v3/objects/contacts/search", json={"limit": 1, "properties": ["email"], "filterGroups": [{"filters": [{"propertyName": "email", "operator": "EQ", "value": email}]}]}).get("results", [])
        if found:
            out["email_already_in_hubspot"] += 1
            continue
        try:
            kind, same = ca.match(hub, c, companies.get(c["ods_code"]))
        except RuntimeError as e:
            out["match_error"] += 1
            detail.append({"urn": c["contact_urn"], "outcome": "match_error", "why": str(e)[:100]})
            continue
        if kind == "none":
            out["would_create_new_contact"] += 1
        elif kind == "review":
            out["possible_duplicate_review"] += 1
            detail.append({"urn": c["contact_urn"], "ods": c["ods_code"], "outcome": "review", "candidates": [x["id"] for x in same]})
        else:
            d = ca.decide(hub, same, email, c.get("first_name") or "", c.get("last_name") or "")
            if d["error"]:
                out["adopt_blocked_status_unreadable"] += 1
            else:
                out["adopt_existing_contact"] += 1
                for k in ("unsubscribe", "already_held", "swap"):
                    out["adopt_" + k] += int(bool(d[k]))
            detail.append({"urn": c["contact_urn"], "ods": c["ods_code"], "outcome": "adopt", "contact": same["id"], **d})
    out["rows_examined"] = len(rows)
    return dict(out), detail


def main():
    env = os.environ
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "HUBSPOT_TOKEN"):
        if not env.get(k):
            print(f"{k} is not set", file=sys.stderr)
            sys.exit(2)
    rest, hub = Rest(env["SUPABASE_URL"], env["SUPABASE_SERVICE_ROLE_KEY"]), Hub(env["HUBSPOT_TOKEN"])
    counts, detail = run(rest, hub)
    rest.upsert("kv_state", [{"key": "adopt_dry_run", "value": {"at": datetime.now(timezone.utc).isoformat(), "counts": counts, "detail": detail}}], "key")
    print(json.dumps(counts, indent=1))


if __name__ == "__main__":
    main()
