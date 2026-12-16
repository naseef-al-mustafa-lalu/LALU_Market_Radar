"""Customer Success stage 1: two one-off READ-ONLY HubSpot reads, results kept in private kv_state rows (never in the log, the repo or a dashboard).

    python -m src.cs_probe        (GitHub: Dashboard sync with probe = 1)

1. kv_state 'cs_task_assoc': for the CS team's tasks already in the live snapshot, the companies each task is associated with (sales portal), so tasks can be matched to a
   practice by company ID. Used by the shadow build only.
2. kv_state 'cs_probe_ops_company': the ops portal's company properties whose label or name mentions merged, stage or status (names, labels and option labels only), and for an
   option labelled Merged, the companies that have it (record IDs and names).
Only GETs and searches/batch reads go through the guarded clients; nothing is written to HubSpot, and nothing is written to the live dashboard."""
import json
import os
import re
import sys

from . import cs_sync
from .common import Rest, need_env


def main():
    need_env("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "HUBSPOT_TOKEN", "OPS_HUBSPOT_TOKEN")
    from .cs.props import GuardedHub, ReadOnlyHub
    from .cs.pull import assoc, ops_props
    from .hubspot_sync import Hub
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    sales = GuardedHub(ReadOnlyHub(Hub(os.environ["HUBSPOT_TOKEN"])), "sales")
    ops = GuardedHub(ReadOnlyHub(Hub(os.environ["OPS_HUBSPOT_TOKEN"])), "ops")
    # 1. task -> company associations for the CS team's tasks in the live snapshot
    ids = {str(r["id"]) for r in rest.select_all("dashboard_sync_snapshot", "id", params={"dashboard": f"eq.{cs_sync.LIVE}", "kind": "eq.cs_task"}, page=1000)}
    links = assoc(sales, "tasks", "companies", ids)
    rest.upsert("kv_state", [{"key": "cs_task_assoc", "value": links}], "key")
    out = {"tasks": len(ids), "tasks_with_a_company": sum(1 for v in links.values() if v), "tasks_with_several_companies": sum(1 for v in links.values() if len(v) > 1)}
    # 2. the ops company property that marks a merged company
    props = ops.call("GET", "/crm/v3/properties/companies").get("results", [])
    pat = re.compile(r"merge|stage|status", re.I)
    found = []
    for p in props:
        opts = p.get("options") or []
        hit = [o for o in opts if re.search(r"merge", str(o.get("label")), re.I)]
        if hit or re.search(r"merge", f"{p.get('name')} {p.get('label')}", re.I) or (pat.search(f"{p.get('name')} {p.get('label')}") and opts):
            found.append({"name": p.get("name"), "label": p.get("label"), "type": p.get("type"), "fieldType": p.get("fieldType"), "options": [{"label": o.get("label"), "value": o.get("value")} for o in opts][:60],
                          "merged_options": [{"label": o.get("label"), "value": o.get("value")} for o in hit]})
    holders = []
    props_map = ops_props(ops)
    for f in found:
        for o in f["merged_options"]:
            body = {"filterGroups": [{"filters": [{"propertyName": f["name"], "operator": "EQ", "value": o["value"]}]}], "properties": ["name"], "limit": 100}
            res, after = [], None
            while True:
                if after:
                    body["after"] = after
                d = GuardedHub(ops.hub, "ops", props_map).call("POST", "/crm/v3/objects/companies/search", json=body)
                res += d.get("results", [])
                after = (d.get("paging") or {}).get("next", {}).get("after")
                if not after:
                    break
            holders.append({"property": f["name"], "option": o["label"], "value": o["value"], "companies": [{"id": str(r["id"]), "name": (r.get("properties") or {}).get("name")} for r in res]})
    rest.upsert("kv_state", [{"key": "cs_probe_ops_company", "value": {"properties": found, "merged": holders}}], "key")
    out.update({"candidate_properties": len(found), "merged_options_found": sum(len(f["merged_options"]) for f in found), "companies_with_a_merged_option": sum(len(h["companies"]) for h in holders)})
    print(json.dumps(out))
    sys.exit(0)


if __name__ == "__main__":
    main()
