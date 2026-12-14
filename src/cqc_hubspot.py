"""CQC IDs in HubSpot: every CQC provider that runs two or more active English practices is a company in HubSpot carrying its CQC Provider ID (company property cqc_id), its practices are linked to it with the
account's existing "Operating Provider" label (HubSpot adds "Operated Practice" on the provider), and every English practice company carries its own CQC Location ID (cqc_location_id).
A HubSpot sync property on practice companies ("CQC Provider ID", pulled from the associated Operating Provider) then hands the provider's ID down to its members.

Providers that run one practice are not imported. No provider is created twice: an existing company is found by its CQC ID, by the link Atlas already holds, or by an exact name among Group / Federation companies;
more than one candidate is reported and left alone. Without APPLY=1 nothing is written. The detail (names, ODS codes, ids) is kept in Atlas (kv_state 'cqc_hubspot_plan'), the log carries counts only."""
import json
import os
import re
import sys
from datetime import datetime, timezone

from .common import Rest
from .hubspot_sync import Hub, add_notes, chunks, note_text

PROVIDER_PROP, LOCATION_PROP, PROVIDER_LABEL = "cqc_id", "cqc_location_id", "CQC ID"
OPERATING = "operating provider"
MAX_NEW_PROVIDERS = 300   # a guard: far more than the ~160 expected means something is wrong
CQC_ID = re.compile(r"^1-\d{3,12}$")
PLAN_KEY = "cqc_hubspot_plan"


def norm(name):
    s = re.sub(r"[^a-z0-9 ]", " ", str(name or "").lower().replace("&", " and "))
    return " ".join(w for w in s.split() if w not in ("the", "limited", "ltd", "llp", "plc"))


def eligible(p):
    return (p.get("status") == "Active" and not p.get("merged_into") and p.get("org_kind") == "gp" and p.get("country") == "England" and CQC_ID.match(str(p.get("cqc_provider_id") or "")))


def providers_from_atlas(practices):
    """{provider id: {name, practices: [practice rows]}} for providers with two or more eligible practices."""
    by = {}
    for p in practices:
        if eligible(p):
            by.setdefault(p["cqc_provider_id"], {"name": p.get("cqc_provider_name") or "", "practices": []})["practices"].append(p)
    return {k: v for k, v in by.items() if len(v["practices"]) >= 2}


def property_exists(hub, name):
    try:
        hub.call("GET", f"/crm/v3/properties/companies/{name}")
        return True
    except RuntimeError as e:
        if " 404" in str(e):
            return False
        raise


def find_company(hub, pid, name, known, has_prop=True):
    """(company id, how) for a provider already in HubSpot, ('', 'ambiguous') for more than one candidate, (None, 'none') for none."""
    hit = known.get(pid)
    if hit:
        return hit, "atlas link"
    found = [] if not has_prop else hub.call("POST", "/crm/v3/objects/companies/search", json={"limit": 5, "properties": ["name", "org_type", PROVIDER_PROP], "filterGroups": [{"filters": [{"propertyName": PROVIDER_PROP, "operator": "EQ", "value": pid}]}]}).get("results", [])
    if found:
        return str(found[0]["id"]), "cqc id"
    res = hub.call("POST", "/crm/v3/objects/companies/search", json={"limit": 20, "properties": ["name", "org_type", PROVIDER_PROP], "query": name}).get("results", [])
    cands = [c for c in res if norm(c["properties"].get("name")) == norm(name) and str(c["properties"].get("org_type") or "").lower() in ("group", "federation") and not c["properties"].get(PROVIDER_PROP)]
    if len(cands) == 1:
        return str(cands[0]["id"]), "name"
    return ("", "ambiguous") if cands else (None, "none")


def similar(a, b):
    """Loose name match: the same words, or one name's words all inside the other (any company type)."""
    x, y = set(norm(a).split()), set(norm(b).split())
    if not x or not y:
        return False
    return x == y or (min(len(x), len(y)) >= 2 and (x <= y or y <= x)) or len(x & y) / len(x | y) >= 0.7


def near_matches(hub, name):
    """Companies in HubSpot, of any type, whose name is close to this provider's name."""
    words = norm(name).split()
    seen = {}
    for q in {name, " ".join(words[:3])}:
        for c in hub.call("POST", "/crm/v3/objects/companies/search", json={"limit": 30, "properties": ["name", "org_type", PROVIDER_PROP], "query": q}).get("results", []):
            nm = c["properties"].get("name") or ""
            if similar(nm, name):
                seen[str(c["id"])] = {"id": str(c["id"]), "name": nm, "org_type": c["properties"].get("org_type") or ""}
    return list(seen.values())


def operating_label(hub):
    for x in hub.call("GET", "/crm/v4/associations/companies/companies/labels").get("results", []):
        if str(x.get("label") or "").strip().lower() == OPERATING:
            return {"associationCategory": x.get("category") or "USER_DEFINED", "associationTypeId": int(x["typeId"])}
    return None


def current_links(hub, company_ids):
    """{company id: {other company id: set of association type ids}} for companies, read in batches."""
    out = {}
    for ch in chunks(list(company_ids), 100):
        for r in hub.call("POST", "/crm/v4/associations/companies/companies/batch/read", json={"inputs": [{"id": str(i)} for i in ch]}).get("results", []):
            out[str(r["from"]["id"])] = {str(t["toObjectId"]): {int(a["typeId"]) for a in t.get("associationTypes", [])} for t in r.get("to", [])}
    return out


def read_props(hub, ids, props):
    out = {}
    for ch in chunks(list(ids), 100):
        for r in hub.call("POST", "/crm/v3/objects/companies/batch/read", json={"properties": props, "inputs": [{"id": str(i)} for i in ch]}).get("results", []):
            out[str(r["id"])] = r.get("properties") or {}
    return out


def build_plan(hub, rest):
    practices = rest.select_all("gp_practices", "ods_code,practice_name,status,merged_into,org_kind,country,hubspot_company_id,cqc_location_id,cqc_provider_id,cqc_provider_name", order="ods_code")
    provs = providers_from_atlas(practices)
    orgs = {o["source_key"]: o["id"] for o in rest.select_all("organisations", "id,kind,source_key", order="id", params={"kind": "eq.group"})}
    linked = {r["org_id"]: str(r["company_id"]) for r in rest.select_all("hubspot_org_companies", "org_id,company_id", order="org_id")}
    known = {pid: linked[orgs["cqc:provider:" + pid]] for pid in provs if orgs.get("cqc:provider:" + pid) in linked}
    label = operating_label(hub)
    has_prop = property_exists(hub, PROVIDER_PROP)
    plan = {"property_missing": not has_prop, "label_found": bool(label), "providers": [], "ambiguous": [], "links": [], "other_operator": [], "location_writes": [], "provider_writes": []}
    company_of = {}
    for pid, pv in sorted(provs.items()):
        cid, how = find_company(hub, pid, pv["name"], known, has_prop)
        if how == "ambiguous":
            plan["ambiguous"].append({"provider": pid, "name": pv["name"]})
            continue
        company_of[pid] = cid
        plan["providers"].append({"provider": pid, "name": pv["name"], "company": cid, "found_by": how, "practices": len(pv["practices"])})
    plan["near_matches"] = []
    for pv in plan["providers"]:
        if pv["company"]:
            continue
        own = {str(p["hubspot_company_id"]) for p in provs[pv["provider"]]["practices"] if p.get("hubspot_company_id")}
        same = [c for c in near_matches(hub, pv["name"]) if norm(c["name"]) == norm(pv["name"])]   # a longer name ("Provider - Practice") is a different company
        mine = [c for c in same if c["id"] in own]
        orgs = [c for c in same if c["org_type"].lower() in ("pcn", "federation") and c["id"] not in own]
        if len(mine) == 1 and not orgs:        # the provider's own practice stands in for it: no second company
            pv["company"], pv["found_by"] = mine[0]["id"], "own practice"
        elif len(orgs) == 1 and not mine:      # a PCN or federation already holds it
            pv["company"], pv["found_by"] = orgs[0]["id"], "pcn or federation"
        elif len(same) == 1 and not mine and not orgs and not same[0]["org_type"]:   # one company of that name with no type, not one of its practices: a hand-made group record
            pv["company"], pv["found_by"] = same[0]["id"], "untyped company of the same name"
        elif same:                             # same name but not clearly the same organisation: a person decides
            plan["near_matches"].append({"provider": pv["provider"], "name": pv["name"], "candidates": same})
        company_of[pv["provider"]] = pv["company"]
    have = [c for c in company_of.values() if c]
    pprops = read_props(hub, have, [PROVIDER_PROP, "org_type"]) if have and has_prop else {}
    for pid, cid in company_of.items():
        if cid and (pprops.get(cid, {}).get(PROVIDER_PROP) or "") != pid:
            plan["provider_writes"].append({"company": cid, "provider": pid, "was": pprops.get(cid, {}).get(PROVIDER_PROP) or ""})
    members = [p for pid in company_of for p in provs[pid]["practices"] if p.get("hubspot_company_id")]
    links = current_links(hub, [p["hubspot_company_id"] for p in members]) if members else {}
    for pid, cid in company_of.items():
        for p in provs[pid]["practices"]:
            pc = str(p.get("hubspot_company_id") or "")
            if pc and pc == cid:   # the practice that stands in for its provider is not linked to itself
                continue
            if not pc:
                plan["links"].append({"ods": p["ods_code"], "provider": pid, "problem": "practice not in HubSpot"})
                continue
            mine = links.get(pc, {})
            op = [o for o, ts in mine.items() if label and label["associationTypeId"] in ts]
            if cid and cid in op:
                continue
            others = [o for o in op if o != cid]
            if others:
                plan["other_operator"].append({"ods": p["ods_code"], "provider": pid, "operating_provider_company": others[0]})
            else:
                plan["links"].append({"ods": p["ods_code"], "practice_company": pc, "provider": pid, "provider_company": cid or None})
    loc = [p for p in practices if eligible(p) and p.get("hubspot_company_id") and p.get("cqc_location_id")]
    lprops = read_props(hub, [p["hubspot_company_id"] for p in loc], [LOCATION_PROP]) if loc else {}
    for p in loc:
        was = (lprops.get(str(p["hubspot_company_id"]), {}).get(LOCATION_PROP) or "").strip()
        if was != p["cqc_location_id"]:
            plan["location_writes"].append({"ods": p["ods_code"], "company": str(p["hubspot_company_id"]), "location": p["cqc_location_id"], "was": was})
    plan["counts"] = {"providers_with_2plus_practices": len(provs), "provider_companies_found": sum(1 for c in company_of.values() if c), "provider_companies_to_create": sum(1 for pid, c in company_of.items() if not c and pid not in {m["provider"] for m in plan["near_matches"]}),
                      "ambiguous": len(plan["ambiguous"]), "held_same_name_not_clear": len(plan["near_matches"]), "provider_is_own_practice": sum(1 for x in plan["providers"] if x.get("found_by") == "own practice"), "provider_is_pcn_or_federation": sum(1 for x in plan["providers"] if x.get("found_by") == "pcn or federation"), "provider_ids_to_write": len(plan["provider_writes"]), "practice_links_to_add": sum(1 for x in plan["links"] if "problem" not in x),
                      "links_blocked_practice_not_in_hubspot": sum(1 for x in plan["links"] if "problem" in x), "practices_with_another_operating_provider": len(plan["other_operator"]),
                      "location_ids_to_write": len(plan["location_writes"]), "location_ids_blank_in_hubspot": sum(1 for x in plan["location_writes"] if not x["was"])}
    return plan, provs


def apply_plan(hub, plan, provs):
    done = {}
    label = operating_label(hub)
    if not label:
        raise RuntimeError('HubSpot has no company-to-company label "Operating Provider"; nothing was written')
    if plan["counts"]["provider_companies_to_create"] > MAX_NEW_PROVIDERS:
        raise RuntimeError("far more provider companies to create than expected; nothing was written")
    try:
        if plan.get("property_missing"):
            hub.call("POST", "/crm/v3/properties/companies", json={"name": PROVIDER_PROP, "label": PROVIDER_LABEL, "type": "string", "fieldType": "text", "groupName": "companyinformation"})
            done["property_created"] = True
    except Exception as e:  # noqa: BLE001
        done["label_error"] = str(e)[:200]
    notes, created = [], 0
    held = {m["provider"] for m in plan.get("near_matches", [])}
    for pv in plan["providers"]:
        if pv["company"] or pv["provider"] in held:   # a similar company exists: not created until someone decides
            continue
        made = hub.call("POST", "/crm/v3/objects/companies", json={"properties": {"name": pv["name"], "company_status": "Prospective Customer", "org_type": "Group", PROVIDER_PROP: pv["provider"]}})
        pv["company"] = str(made["id"])
        created += 1
        notes.append((pv["company"], note_text("created from CQC provider data by Atlas", [f"CQC Provider ID: {pv['provider']}", f"{pv['practices']} active practices"])))
    cid_of = {pv["provider"]: pv["company"] for pv in plan["providers"] if pv["company"]}
    for w in plan["provider_writes"]:
        hub.call("PATCH", f"/crm/v3/objects/companies/{w['company']}", json={"properties": {PROVIDER_PROP: w["provider"]}})
        notes.append((w["company"], note_text("CQC Provider ID set from CQC data by Atlas", [f"CQC Provider ID: {w['was'] or 'blank'} → {w['provider']}"])))
    linked = 0
    todo = [{"from": {"id": x["practice_company"]}, "to": {"id": cid_of[x["provider"]]}, "types": [label]} for x in plan["links"] if "problem" not in x and cid_of.get(x["provider"])]
    for ch in chunks(todo, 100):
        hub.call("POST", "/crm/v4/associations/companies/companies/batch/create", json={"inputs": ch})
        linked += len(ch)
    name_of = {pv["company"]: pv["name"] for pv in plan["providers"] if pv["company"]}
    notes += [(x["from"]["id"], note_text("linked to its CQC provider by Atlas", [f"Operating Provider: {name_of.get(x['to']['id'], '')}"])) for x in todo]
    for ch in chunks(plan["location_writes"], 100):
        hub.call("POST", "/crm/v3/objects/companies/batch/update", json={"inputs": [{"id": w["company"], "properties": {LOCATION_PROP: w["location"]}} for w in ch]})
        notes += [(w["company"], note_text("CQC Location ID set from CQC data by Atlas", [f"CQC Location ID: {w['was'] or 'blank'} → {w['location']}"])) for w in ch]
    failed = add_notes(hub, "companies", notes)
    done.update(provider_companies_created=created, held_for_similar_name=len(held), provider_ids_written=len(plan["provider_writes"]), practice_links_added=linked, location_ids_written=len(plan["location_writes"]), notes_failed=failed)
    return done


def main():
    env = os.environ
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "HUBSPOT_TOKEN"):
        if not env.get(k):
            print(f"{k} is not set", file=sys.stderr)
            sys.exit(2)
    hub, rest = Hub(env["HUBSPOT_TOKEN"]), Rest(env["SUPABASE_URL"], env["SUPABASE_SERVICE_ROLE_KEY"])
    plan, provs = build_plan(hub, rest)
    out = {"counts": plan["counts"], "operating_provider_label_found": plan["label_found"], "applied": False}
    if env.get("APPLY") == "1":
        out["applied"], out["done"] = True, apply_plan(hub, plan, provs)
    rest.upsert("kv_state", [{"key": PLAN_KEY, "value": {"at": datetime.now(timezone.utc).isoformat(), "applied": out["applied"], **plan}}], "key")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
