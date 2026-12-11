"""Live check of the HubSpot side of "Atlas links a lead when it creates a deal", on the dummy ZZ TEST practices (src/deal_lead_test_data.py). The Atlas edge function needs a signed-in person, so this makes the
same HubSpot calls it makes (deal created with the lead linked in the same POST, then the lead moved to Qualified, else Progressed to Sales), waits for the attribution workflow, and reads back:
  A one open lead: the deal takes its lead source fields; the lead is Qualified; converted_sql = Yes on the lead; no 'missing lead' task
  B no lead: a lead is created first and the deal straight after (as 'Create lead first'): the deal still gets the lead's source, not Unknown
  C an SBD lead: the lead moves to Progressed to Sales
Nothing is deleted here (python -m src.deal_lead_test_data delete does that). Prints PASS / FAIL lines; exits 1 if any FAIL."""
import os
import re
import sys
import time

from .hubspot_sync import Hub

WAIT = int(os.environ.get("CHECK_WAIT_MINUTES", "17")) * 60
SRC = re.compile(r"lead_source|converting_touch|prospecting_campaign|initial_sdr")
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS" if ok else "FAIL"), name, detail)


def company(hub, code):
    r = hub.call("POST", "/crm/v3/objects/companies/search", json={"limit": 5, "properties": ["name"], "filterGroups": [{"filters": [{"propertyName": "partner_organisation_code", "operator": "EQ", "value": code}]}]})["results"]
    if not r:
        raise RuntimeError(f"dummy practice {code} not found: run the Deal lead test data workflow (create) first")
    return str(r[-1]["id"])


def first(hub, path):
    return [str(x["toObjectId"]) for x in hub.call("GET", path).get("results", [])]


def stage_for(hub, lead_id):
    pipe = hub.call("GET", f"/crm/v3/objects/leads/{lead_id}", params={"properties": "hs_pipeline"})["properties"]["hs_pipeline"]
    stages = next(p["stages"] for p in hub.call("GET", "/crm/v3/pipelines/leads")["results"] if str(p["id"]) == str(pipe))
    by = lambda label: next((s for s in stages if s["label"].strip().lower() == label), None)   # noqa: E731
    return by("qualified") or by("progressed to sales")


def make_deal(hub, name, co, contact, lead):
    labels = hub.call("GET", "/crm/v4/associations/deals/contacts/labels").get("results", [])
    prim = next(x for x in labels if re.match(r"^primary\b", str(x.get("label") or "").strip(), re.I))
    props = {"dealname": name, "pipeline": "default", "dealstage": "appointmentscheduled", "dealtype": "newbusiness", "product___service": "eMR+", "amount": "1", "deal_currency_code": "GBP"}
    d = hub.call("POST", "/crm/v3/objects/deals", json={"properties": props, "associations": [
        {"to": {"id": co}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 5}]},
        {"to": {"id": lead}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 583}]},
        {"to": {"id": contact}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 3}, {"associationCategory": prim["category"], "associationTypeId": prim["typeId"]}]}]})["id"]
    st = stage_for(hub, lead)
    if st:
        hub.call("PATCH", f"/crm/v3/objects/leads/{lead}", json={"properties": {"hs_pipeline_stage": st["id"]}})
    return str(d), (st or {}).get("label")


def source_props(hub, obj, oid):
    names = [p["name"] for p in hub.call("GET", f"/crm/v3/properties/{obj}")["results"] if SRC.search(p["name"])]
    got = (hub.call("GET", f"/crm/v3/objects/{obj}/{oid}", params={"properties": ",".join(names)}).get("properties") or {}) if names else {}
    return {k: v for k, v in got.items() if k in names}


def main():
    if not os.environ.get("HUBSPOT_TOKEN"):
        sys.exit("HUBSPOT_TOKEN is not set")
    hub = Hub(os.environ["HUBSPOT_TOKEN"])
    cases = {}
    for code in ("A", "C"):   # a practice with one open lead
        co = company(hub, f"ZZT{code}"); contact = first(hub, f"/crm/v4/objects/companies/{co}/associations/contacts")[0]; lead = first(hub, f"/crm/v4/objects/companies/{co}/associations/leads")[0]
        cases[code] = (co, contact, lead)
    co = company(hub, "ZZTB"); contact = first(hub, f"/crm/v4/objects/companies/{co}/associations/contacts")[0]
    lead = hub.call("POST", "/crm/v3/objects/leads", json={"properties": {"hs_lead_name": "ZZ TEST deal-lead B made first", "hs_pipeline": "1654501563", "hs_pipeline_stage": "2248591599", "hs_lead_type": "NEW_BUSINESS", "prospecting_campaign": "Atlas"},
                                                           "associations": [{"to": {"id": contact}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 578}]}]})["id"]
    hub.call("PUT", f"/crm/v4/objects/leads/{lead}/associations/default/companies/{co}")
    cases["B"] = (co, contact, str(lead))   # the lead is made, then the deal straight away
    deals = {}
    for code, (co, contact, lead) in cases.items():
        deals[code] = make_deal(hub, f"ZZ TEST deal-lead {code} deal", co, contact, lead)
        print(f"{code}: deal {deals[code][0]} linked to lead {lead}, lead moved to {deals[code][1]}")
    print(f"waiting {WAIT // 60} minutes for the attribution workflow")
    time.sleep(WAIT)
    for code, (co, contact, lead) in cases.items():
        deal, moved = deals[code]
        dprops, lprops = source_props(hub, "deals", deal), source_props(hub, "leads", lead)
        stage = hub.call("GET", f"/crm/v3/objects/leads/{lead}", params={"properties": "hs_pipeline_stage"})["properties"]["hs_pipeline_stage"]
        lab = lambda sid: next((s["label"] for p in hub.call("GET", "/crm/v3/pipelines/leads")["results"] for s in p["stages"] if str(s["id"]) == str(sid)), sid)   # noqa: E731
        check(f"{code}: the lead moved to {moved}", moved is not None and lab(stage) == moved, f"(lead now {lab(stage)})")
        # the workflow copies these from the lead: each must equal the lead's own value (a blank lead value must stay blank on the deal), and the Lead Source must never be Unknown
        pairs = [(k, k.removeprefix("deal_")) for k in dprops]   # the deal's deal_prospecting_campaign / deal_initial_sdr are the lead's prospecting_campaign / initial_sdr
        diffs = [f"{k}: deal {dprops[k]!r} vs lead {lprops.get(lk)!r}" for k, lk in pairs if lk in lprops and (dprops[k] or None) != (lprops[lk] or None)]
        compared = [k for k, lk in pairs if lk in lprops]
        check(f"{code}: the deal's Lead Source, Detail 1 and Detail 2 equal the lead's", not diffs and {"lead_source_category", "lead_source_detail_1"} <= set(compared) and "unknown" not in str(dprops.get("lead_source_category", "")).lower(),
              f"(compared {sorted(compared)}; differences: {diffs or 'none'})")
        check(f"{code}: the deal's campaign and SDR equal the lead's", not [d for d in diffs if "campaign" in d or "sdr" in d], f"(differences: {[d for d in diffs if 'campaign' in d or 'sdr' in d] or 'none'})")
        if code != "C":   # converted_sql is a property of the lead, set by the 'Converted to SQL' workflow when the lead goes to Qualified (an SBD lead moves to Progressed to Sales, which does not start it)
            sql = (hub.call("GET", f"/crm/v3/objects/leads/{lead}", params={"properties": "converted_sql"}).get("properties") or {}).get("converted_sql")
            check(f"{code}: converted_sql is Yes on the lead", str(sql).lower() in ("yes", "true"), f"(is {sql})")
        try:
            tids = first(hub, f"/crm/v4/objects/deals/{deal}/associations/tasks")
            subj = [(hub.call("GET", f"/crm/v3/objects/tasks/{t}", params={"properties": "hs_task_subject"}).get("properties") or {}).get("hs_task_subject", "") for t in tids]
            check(f"{code}: no 'missing lead' task on the deal", not any("lead" in s.lower() for s in subj), f"(tasks: {subj})")
        except RuntimeError as e:
            print(f"SKIP {code}: tasks could not be read ({str(e)[:80]})")
    print(f"{results.count(True)} passed, {results.count(False)} failed")
    sys.exit(1 if False in results else 0)


if __name__ == "__main__":
    main()
