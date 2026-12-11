"""Dummy HubSpot records for the live check of "Atlas links a lead when it creates a deal". Everything is named "ZZ TEST deal-lead ..." so it is obvious and can be deleted afterwards:
  python -m src.deal_lead_test_data create   makes the practices below (company + contact + leads) and prints their ids (dummy data, nothing real)
  python -m src.deal_lead_test_data delete   deletes every company, contact, lead and deal whose name starts with the prefix (deals made from them included)
  A  one open Prospecting lead            B  no lead at all
  C  one open Strategic Business Development lead
  D  two open Prospecting leads (the picker must wait for a choice)    E  no lead (for the bulk 'lead created' check)"""
import os
import sys
import time

from .hubspot_sync import Hub

PREFIX = "ZZ TEST deal-lead"
PROSPECTING = "1654501563"
CASES = [("A", ["prospecting"]), ("B", []), ("C", ["sbd"]), ("D", ["prospecting", "prospecting"]), ("E", [])]


def search(hub, obj, prop, start=PREFIX):
    out, after = [], None
    while True:
        body = {"limit": 100, "properties": [prop], "filterGroups": [{"filters": [{"propertyName": prop, "operator": "CONTAINS_TOKEN", "value": "ZZ"}]}]}
        if after:
            body["after"] = after
        d = hub.call("POST", f"/crm/v3/objects/{obj}/search", json=body)
        out += [r for r in d.get("results", []) if str((r.get("properties") or {}).get(prop) or "").startswith(start)]
        after = ((d.get("paging") or {}).get("next") or {}).get("after")
        if not after:
            return out


def sbd_pipeline(hub):
    for p in hub.call("GET", "/crm/v3/pipelines/leads").get("results", []):
        if "strategic" in p["label"].lower():
            stages = sorted(p.get("stages", []), key=lambda s: s.get("displayOrder", 0))
            return str(p["id"]), str(stages[0]["id"])
    raise RuntimeError("no Strategic Business Development lead pipeline found")


def create(hub):
    stamp = time.strftime("%d%b%H%M")
    sbd = None
    for code, leads in CASES:
        name = f"{PREFIX} {code} {stamp}"
        co = hub.call("POST", "/crm/v3/objects/companies", json={"properties": {"name": name + " Surgery", "partner_organisation_code": f"ZZT{code}", "company_status": "Prospective Customer", "org_type": "practice", "operating_status": "active"}})["id"]
        ct = hub.call("POST", "/crm/v3/objects/contacts", json={"properties": {"email": f"zz.test.{code.lower()}.{stamp.lower()}@example.com", "firstname": PREFIX, "lastname": f"Contact {code}", "jobtitle": "Practice Manager"}})["id"]
        hub.call("PUT", f"/crm/v4/objects/contacts/{ct}/associations/default/companies/{co}")
        ids = []
        for i, kind in enumerate(leads, 1):
            if kind == "sbd":
                sbd = sbd or sbd_pipeline(hub)
                pipe, stage = sbd
            else:
                pipe, stage = PROSPECTING, "2248591599"
            props = {"hs_lead_name": f"{name} lead {i}", "hs_pipeline": pipe, "hs_pipeline_stage": stage, "hs_lead_type": "NEW_BUSINESS"}   # gp_ods_code is calculated by HubSpot (from the company), so it cannot be set
            if kind == "prospecting":
                props["prospecting_campaign"] = "Atlas"
            lid = hub.call("POST", "/crm/v3/objects/leads", json={"properties": props, "associations": [{"to": {"id": ct}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 578}]}]})["id"]
            hub.call("PUT", f"/crm/v4/objects/leads/{lid}/associations/default/companies/{co}")
            ids.append(lid)
        print(f"{code}: company {co} ({name} Surgery, ODS ZZT{code}), contact {ct}, leads {ids or 'none'}")


def delete(hub):
    n = 0
    for obj, prop in (("deals", "dealname"), ("leads", "hs_lead_name"), ("contacts", "firstname"), ("companies", "name")):
        for r in search(hub, obj, prop, "ZZ TEST" if obj == "contacts" else PREFIX):
            hub.call("DELETE", f"/crm/v3/objects/{obj}/{r['id']}")
            n += 1
    print(f"deleted {n} dummy records")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in ("create", "delete") or not os.environ.get("HUBSPOT_TOKEN"):
        print("usage: python -m src.deal_lead_test_data create|delete (HUBSPOT_TOKEN set)", file=sys.stderr)
        sys.exit(2)
    (create if mode == "create" else delete)(Hub(os.environ["HUBSPOT_TOKEN"]))


if __name__ == "__main__":
    main()
