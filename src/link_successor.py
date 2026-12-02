"""Link a merged practice's HubSpot company to the practice it merged into: the merged company shows the successor with the "Successor Practice" label
(HubSpot adds the inverse "Merged Practice" label on the successor), and a note on the merged company says so. The same link Atlas makes from a practice profile
(hubspot-push, entity_change), for a merged company that Atlas no longer holds as a practice. Only an existing label is used. Dry run unless APPLY=1; prints ids and counts only.
  MERGED_ID, SUCCESSOR_ID: HubSpot company ids. SITE=1: the merged practice's site goes on as a branch of the successor, so the company is also a Branch (Site):
  Org Type "branch_site" and the "Parent Practice" label to the successor (HubSpot shows the inverse "Branch Site" on the successor)."""
import os
import re
import sys
from datetime import datetime, timezone

from .hubspot_sync import Hub

LABEL = "Successor Practice"
PARENT = "Parent Practice"
NOTE_TO_COMPANY = 190   # HubSpot-defined association type: note -> company


def pick_label(results, name=LABEL):
    """(category, type id) of the company-to-company label called `name`, or None."""
    for x in results or []:
        if str(x.get("label") or "").strip().lower() == name.lower():
            return str(x.get("category") or "USER_DEFINED"), int(x["typeId"])
    return None


def ident(value, what):
    if not re.fullmatch(r"\d{1,20}", str(value or "")):
        raise SystemExit(f"{what} must be a HubSpot company id (digits only)")
    return str(value)


def main():
    merged, succ = ident(os.environ.get("MERGED_ID"), "MERGED_ID"), ident(os.environ.get("SUCCESSOR_ID"), "SUCCESSOR_ID")
    apply = os.environ.get("APPLY") == "1"
    hub = Hub(os.environ["HUBSPOT_TOKEN"])
    props = "name,partner_organisation_code,operating_status"
    a, b = (hub.call("GET", f"/crm/v3/objects/companies/{i}?properties={props}") for i in (merged, succ))
    results = hub.call("GET", "/crm/v4/associations/companies/companies/labels").get("results")
    site = os.environ.get("SITE") == "1"
    labs = [(n, pick_label(results, n)) for n in ([LABEL, PARENT] if site else [LABEL])]
    missing = [n for n, v in labs if not v]
    if missing:
        raise SystemExit(f'HubSpot has no company-to-company label "{missing[0]}": it is created by the first merger made from Atlas')
    have = hub.call("GET", f"/crm/v4/objects/companies/{merged}/associations/companies").get("results") or []
    held = {t.get("typeId") for x in have if str(x.get("toObjectId")) == succ for t in x.get("associationTypes") or []}
    todo = [(n, v) for n, v in labs if v[1] not in held]
    org_now = hub.call("GET", f"/crm/v3/objects/companies/{merged}?properties=org_type")["properties"].get("org_type")
    org_todo = site and org_now != "branch_site"
    print(f"merged company {merged} ({a['properties'].get('partner_organisation_code')}, {a['properties'].get('operating_status')}) -> successor {succ} ({b['properties'].get('partner_organisation_code')}); "
          f"labels to add: {[n for n, _ in todo]}; org type change: {org_todo}")
    if not (todo or org_todo) or not apply:
        print("nothing to do" if not (todo or org_todo) else "dry run: nothing written (set APPLY=1)")
        return
    if todo:
        hub.call("PUT", f"/crm/v4/objects/companies/{merged}/associations/companies/{succ}", json=[{"associationCategory": v[0], "associationTypeId": v[1]} for _, v in todo])
    if org_todo:
        hub.call("PATCH", f"/crm/v3/objects/companies/{merged}", json={"properties": {"org_type": "branch_site"}})
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    hub.call("POST", "/crm/v3/objects/notes", json={"properties": {"hs_timestamp": datetime.now(timezone.utc).isoformat(), "hs_note_body": f"Atlas, {day}: this practice merged into {b['properties'].get('name')} ({b['properties'].get('partner_organisation_code')}); " + ("its site continues as a branch of it: Org Type set to Branch (Site) and linked as Successor Practice and Parent Practice." if site else "linked to it as Successor Practice.")},
                                                    "associations": [{"to": {"id": merged}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": NOTE_TO_COMPANY}]}]})
    print("written, note added")


if __name__ == "__main__":
    sys.exit(main())
