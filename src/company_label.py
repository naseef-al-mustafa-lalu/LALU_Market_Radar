"""Add a labelled company-to-company association in HubSpot from each of several companies to one company, with a note on each: for example the practices a provider group
operates, each pointing at the group's company with the "Operating Provider" label (the label Atlas's network pages use; HubSpot shows the inverse on the group's company).
Only an existing label is used; an association that already carries the label is left alone. Dry run unless APPLY=1; prints ids and counts only.
  FROM_IDS: comma-separated HubSpot company ids. TO_ID: the company they point at. LABEL: default "Operating Provider".
  SET_NAME, SET_ORG_TYPE (both optional): the name and Org Type to set on the TO company first (a group company made by hand), with a note; nothing else can be set."""
import os
import re
import sys
from datetime import datetime, timezone

from .hubspot_sync import Hub

NOTE_TO_COMPANY = 190   # HubSpot-defined association type: note -> company


def pick_label(results, name):
    """(category, type id) of the company-to-company label called `name`, or None."""
    for x in results or []:
        if str(x.get("label") or "").strip().lower() == name.strip().lower():
            return str(x.get("category") or "USER_DEFINED"), int(x["typeId"])
    return None


def ids_from(text, what):
    out = [i.strip() for i in str(text or "").split(",") if i.strip()]
    if not out or any(not re.fullmatch(r"\d{1,20}", i) for i in out):
        raise SystemExit(f"{what} must be HubSpot company ids (digits only, comma-separated)")
    return out


SETTABLE = {"SET_NAME": "name", "SET_ORG_TYPE": "org_type"}


def changes_for(env, current):
    """{property: new value} for the settable properties given in `env` that differ from `current`; blank values are ignored."""
    out = {}
    for var, prop in SETTABLE.items():
        v = str(env.get(var) or "").strip()
        if v and v != str(current.get(prop) or ""):
            out[prop] = v
    return out


def main():
    froms, (to,) = ids_from(os.environ.get("FROM_IDS"), "FROM_IDS"), ids_from(os.environ.get("TO_ID"), "TO_ID")
    label = (os.environ.get("LABEL") or "Operating Provider").strip()
    apply = os.environ.get("APPLY") == "1"
    if to in froms:
        raise SystemExit("a company cannot be linked to itself")
    hub = Hub(os.environ["HUBSPOT_TOKEN"])
    lab = pick_label(hub.call("GET", "/crm/v4/associations/companies/companies/labels").get("results"), label)
    if not lab:
        raise SystemExit(f'HubSpot has no company-to-company label "{label}"')
    target = hub.call("GET", f"/crm/v3/objects/companies/{to}?properties=name,partner_organisation_code,org_type")["properties"]
    setting = changes_for(os.environ, target)
    if setting:
        print(f"{to}: to set {sorted(setting)} (now: {{{', '.join(f'{k}={target.get(k)!r}' for k in setting)}}})")
    todo = []
    for f in froms:
        co = hub.call("GET", f"/crm/v3/objects/companies/{f}?properties=name,partner_organisation_code")["properties"]
        have = hub.call("GET", f"/crm/v4/objects/companies/{f}/associations/companies").get("results") or []
        held = {t.get("typeId") for x in have if str(x.get("toObjectId")) == to for t in x.get("associationTypes") or []}
        print(f"{f} ({co.get('partner_organisation_code')}) -> {to} ({target.get('partner_organisation_code')}): label '{label}' already there: {lab[1] in held}")
        if lab[1] not in held:
            todo.append((f, co))
    print(f"{len(todo)} of {len(froms)} to link")
    if not apply or not (todo or setting):
        print("dry run: nothing written (set APPLY=1)" if (todo or setting) else "nothing to do")
        return
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if setting:
        hub.call("PATCH", f"/crm/v3/objects/companies/{to}", json={"properties": setting})
        target = {**target, **setting}
        hub.call("POST", "/crm/v3/objects/notes", json={"properties": {"hs_timestamp": datetime.now(timezone.utc).isoformat(), "hs_note_body": f"Atlas, {day}: set " + ", ".join(f"{k} to {v}" for k, v in setting.items()) + " to match the group in Atlas."},
                                                        "associations": [{"to": {"id": to}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": NOTE_TO_COMPANY}]}]})
    for f, co in todo:
        hub.call("PUT", f"/crm/v4/objects/companies/{f}/associations/companies/{to}", json=[{"associationCategory": lab[0], "associationTypeId": lab[1]}])
        hub.call("POST", "/crm/v3/objects/notes", json={"properties": {"hs_timestamp": datetime.now(timezone.utc).isoformat(), "hs_note_body": f"Atlas, {day}: linked to {target.get('name')} ({target.get('partner_organisation_code')}) as {label}."},
                                                        "associations": [{"to": {"id": f}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": NOTE_TO_COMPANY}]}]})
    print(f"{len(todo)} linked, notes added" + (f"; {len(setting)} property(ies) set on {to}" if setting else ""))


if __name__ == "__main__":
    sys.exit(main())
