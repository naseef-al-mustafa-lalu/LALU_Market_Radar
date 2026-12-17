"""Customer Success stage 1: one-off READ-ONLY HubSpot reads, results kept in private kv_state rows (never in the log, the repo or a dashboard).

    python -m src.cs_probe        (GitHub: Dashboard sync with probe = 1)

1. kv_state 'cs_task_routes': for the CS team's tasks already in the live snapshot, the practice codes each of their routes leads to (company, service, deal, contact; sales
   portal), the same read the sync now makes on every run. Used by the shadow build only.
2. kv_state 'cs_probe_company': one ops company (CS_PROBE_COMPANY, default the Kilmeny record the owner named): its codes and its report-pipeline deals (counts by stage).
Only GETs, searches and batch reads go through the guarded clients; nothing is written to HubSpot, and nothing is written to the live dashboard."""
import json
import os
import sys
from datetime import datetime, timezone

from . import cs_sync
from .common import Rest, need_env

KILMENY = "2383695745"
# the 14 tasks the shadow build left unlinked on 16 Dec (their IDs only; re-read straight from HubSpot to see whether the association read missed anything)
UNLINKED = "555953810643,338547701979,506668616932,512880890056,516398379197,537871114469,541443627226,549949100257,553248760007,556408733894,557550059736,557654947031,449655511237,462461786338"


def recheck_tasks(sales, ids):
    """Each task read on its own (GET with its associations) and through the batch association read: {task: {route: [IDs] by both methods}}."""
    from .cs.pull import assoc
    out = {}
    batch = {r: assoc(sales, "tasks", r, set(ids)) for r in ("companies", "0-162", "deals", "contacts")}
    for i in ids:
        d = sales.call("GET", f"/crm/v3/objects/tasks/{i}", params={"properties": "hs_task_subject", "associations": "companies,0-162,deals,contacts"})
        one = {k: [str(x["id"]) for x in (v.get("results") or [])] for k, v in (d.get("associations") or {}).items()}
        out[i] = {"single_read": one, "batch_read": {r: batch[r].get(i, []) for r in batch}}
    return out


def company_report(ops, props_map, cid, now):
    """One ops company: codes, and its deals in the Customer Success pipelines (all, in the 13-month window, open now)."""
    from .cs.props import CS_PIPELINES
    from .cs.pull import assoc, batch_read, open_stage_ids, pipelines, window_start
    d_pl, d_st = pipelines(ops, "deals")
    try:
        c = ops.call("GET", f"/crm/v3/objects/companies/{cid}", params={"properties": ",".join([props_map["company"][k] for k in ("name", "practice_code", "ods_code")])})
    except Exception as e:   # noqa: BLE001  a company that no longer exists answers 404
        return {"company": cid, "found": False, "error": str(e)[:200]}
    p = c.get("properties") or {}
    deals = assoc(ops, "companies", "deals", {cid}).get(cid, [])
    dprops = [props_map["deal"][k] for k in ("create_date", "stage", "pipeline")]
    rows = batch_read(ops, "deals", deals, dprops)
    start = window_start(now)
    opn = set(open_stage_ids(d_st, d_pl, sorted(CS_PIPELINES)))
    cs = [r for r in rows if str((r.get("properties") or {}).get(props_map["deal"]["pipeline"])) in CS_PIPELINES]
    stage = lambda r: d_st.get(str((r.get("properties") or {}).get(props_map["deal"]["stage"])), "?")   # noqa: E731
    created = lambda r: datetime.fromisoformat(str((r.get("properties") or {}).get(props_map["deal"]["create_date"])).replace("Z", "+00:00"))   # noqa: E731
    by_stage = {}
    for r in cs:
        by_stage[stage(r)] = by_stage.get(stage(r), 0) + 1
    cs_dates = sorted(str((r.get("properties") or {}).get(props_map["deal"]["create_date"]))[:10] for r in cs)
    return {"company": cid, "found": True, "created": str(c.get("createdAt") or "")[:10], "cs_deals_first_last": [cs_dates[0], cs_dates[-1]] if cs_dates else None, "name": p.get(props_map["company"]["name"]), "gp_practice_code": p.get(props_map["company"]["practice_code"]), "ods_code": p.get(props_map["company"]["ods_code"]),
            "associated_deals": len(deals), "cs_pipeline_deals": len(cs), "cs_in_window": sum(1 for r in cs if created(r) >= start), "cs_open": sum(1 for r in cs if str((r.get("properties") or {}).get(props_map["deal"]["stage"])) in opn),
            "window_start": start.date().isoformat(), "by_stage": by_stage}


MERGED_CLOSED = "6366279924"   # the sales portal company lifecyclestage option "Merged/Closed" (owner)


def merged_closed(sales, rest):
    """The sales-portal companies at lifecyclestage Merged/Closed: ID, name, practice code (private kv_state row 'cs_probe_merged_closed'); counts only in the log."""
    from .cs.props import SALES
    flt = [{"propertyName": SALES["company"]["lifecycle"], "operator": "EQ", "value": MERGED_CLOSED}]
    props = [SALES["company"][k] for k in ("name", "practice_code", "lifecycle")]
    res, after = [], None
    while True:
        body = {"filterGroups": [{"filters": flt}], "properties": props, "limit": 100}
        if after:
            body["after"] = after
        d = sales.call("POST", "/crm/v3/objects/companies/search", json=body)
        res += d.get("results", [])
        after = (d.get("paging") or {}).get("next", {}).get("after")
        if not after:
            break
    rows = [{"id": str(r["id"]), "name": (r.get("properties") or {}).get(SALES["company"]["name"]), "code": (r.get("properties") or {}).get(SALES["company"]["practice_code"])} for r in res]
    rest.upsert("kv_state", [{"key": "cs_probe_merged_closed", "value": rows}], "key")
    return {"merged_closed_companies": len(rows), "merged_closed_with_a_code": sum(1 for r in rows if r["code"])}


def find_companies(ops, props_map, token, code):
    """Ops-portal companies whose name has the word `token` or whose GP Practice Code / ODS code is `code` (read-only search): [company IDs]."""
    cp = props_map["company"]
    groups = [{"filters": [{"propertyName": cp["name"], "operator": "CONTAINS_TOKEN", "value": token}]}] + [{"filters": [{"propertyName": cp[k], "operator": "EQ", "value": code}]} for k in ("practice_code", "ods_code")]
    d = ops.call("POST", "/crm/v3/objects/companies/search", json={"filterGroups": groups, "properties": [cp["name"]], "limit": 100})
    return [str(r["id"]) for r in d.get("results", [])]


def main():
    need_env("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "HUBSPOT_TOKEN", "OPS_HUBSPOT_TOKEN")
    from .cs.props import GuardedHub, ReadOnlyHub
    from .cs.pull import ops_props, task_routes
    from .hubspot_sync import Hub
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    sales = GuardedHub(ReadOnlyHub(Hub(os.environ["HUBSPOT_TOKEN"])), "sales")
    ops_raw = ReadOnlyHub(Hub(os.environ["OPS_HUBSPOT_TOKEN"]))
    ids = {str(r["id"]) for r in rest.select_all("dashboard_sync_snapshot", "id", params={"dashboard": f"eq.{cs_sync.LIVE}", "kind": "eq.cs_task"}, page=1000)}
    calls0 = sales.calls
    routes = task_routes(sales, ids)
    calls_routes = sales.calls - calls0
    rest.upsert("kv_state", [{"key": "cs_task_routes", "value": routes}], "key")
    out = {"tasks": len(ids), **{f"via_{r}": sum(1 for v in routes.values() if v.get(r)) for r in ("company", "service", "deal", "contact")}, "with_no_route": sum(1 for v in routes.values() if not any(v.values())), "hubspot_calls_for_task_routes": calls_routes}
    out.update(merged_closed(sales, rest))
    chk = recheck_tasks(sales, [i for i in (os.environ.get("CS_PROBE_TASKS") or UNLINKED).split(",") if i])
    rest.upsert("kv_state", [{"key": "cs_probe_tasks", "value": chk}], "key")
    out["rechecked_tasks"] = len(chk)
    out["rechecked_tasks_with_any_association"] = sum(1 for v in chk.values() if any(v["single_read"].values()) or any(v["batch_read"].values()))
    props_map = ops_props(GuardedHub(ops_raw, "ops"))
    ops = GuardedHub(ops_raw, "ops", props_map)
    ids = find_companies(ops, props_map, os.environ.get("CS_PROBE_TOKEN") or "buttercross", os.environ.get("CS_PROBE_CODE") or "L85066")
    reps = [company_report(ops, props_map, i, datetime.now(timezone.utc)) for i in ids]
    rest.upsert("kv_state", [{"key": "cs_probe_company", "value": reps}], "key")
    out.update({"companies_found": len(reps), "company_deals": sum(r.get("associated_deals") or 0 for r in reps), "company_cs_deals": sum(r.get("cs_pipeline_deals") or 0 for r in reps)})
    print(json.dumps(out))
    sys.exit(0)


if __name__ == "__main__":
    main()
