"""Link a merged practice's HubSpot company to the practice it merged into: the merged company shows the successor with the "Successor Practice" label
(HubSpot adds the inverse "Merged Practice" label on the successor), and a note on the merged company says so. The same link Atlas makes from a practice profile
(hubspot-push, entity_change), for a merged company that Atlas no longer holds as a practice. Only an existing label is used. Dry run unless APPLY=1; prints ids and counts only.
  MERGED_ID, SUCCESSOR_ID: HubSpot company ids."""
import os
import re
import sys
from datetime import datetime, timezone

from .hubspot_sync import Hub

LABEL = "Successor Practice"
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
    lab = pick_label(hub.call("GET", "/crm/v4/associations/companies/companies/labels").get("results"))
    if not lab:
        raise SystemExit(f'HubSpot has no company-to-company label "{LABEL}": it is created by the first merger made from Atlas')
    have = hub.call("GET", f"/crm/v4/objects/companies/{merged}/associations/companies").get("results") or []
    already = any(str(x.get("toObjectId")) == succ and any(t.get("typeId") == lab[1] for t in x.get("associationTypes") or []) for x in have)
    print(f"merged company {merged} ({a['properties'].get('partner_organisation_code')}, {a['properties'].get('operating_status')}) -> successor {succ} ({b['properties'].get('partner_organisation_code')}); label found; already linked: {already}")
    if already or not apply:
        print("nothing written" if already else "dry run: nothing written (set APPLY=1)")
        return
    hub.call("PUT", f"/crm/v4/objects/companies/{merged}/associations/companies/{succ}", json=[{"associationCategory": lab[0], "associationTypeId": lab[1]}])
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    hub.call("POST", "/crm/v3/objects/notes", json={"properties": {"hs_timestamp": datetime.now(timezone.utc).isoformat(), "hs_note_body": f"Atlas, {day}: this practice merged into {b['properties'].get('name')} ({b['properties'].get('partner_organisation_code')}); linked to it as Successor Practice."},
                                                    "associations": [{"to": {"id": merged}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": NOTE_TO_COMPANY}]}]})
    print("linked, note added")


if __name__ == "__main__":
    sys.exit(main())
