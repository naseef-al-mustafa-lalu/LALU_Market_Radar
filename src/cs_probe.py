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
    return {"company": cid, "found": True, "name": p.get(props_map["company"]["name"]), "gp_practice_code": p.get(props_map["company"]["practice_code"]), "ods_code": p.get(props_map["company"]["ods_code"]),
            "associated_deals": len(deals), "cs_pipeline_deals": len(cs), "cs_in_window": sum(1 for r in cs if created(r) >= start), "cs_open": sum(1 for r in cs if str((r.get("properties") or {}).get(props_map["deal"]["stage"])) in opn),
            "window_start": start.date().isoformat(), "by_stage": by_stage}


def main():
    need_env("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "HUBSPOT_TOKEN", "OPS_HUBSPOT_TOKEN")
    from .cs.props import GuardedHub, ReadOnlyHub
    from .cs.pull import ops_props, task_routes
    from .hubspot_sync import Hub
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    sales = GuardedHub(ReadOnlyHub(Hub(os.environ["HUBSPOT_TOKEN"])), "sales")
    ops_raw = ReadOnlyHub(Hub(os.environ["OPS_HUBSPOT_TOKEN"]))
    ids = {str(r["id"]) for r in rest.select_all("dashboard_sync_snapshot", "id", params={"dashboard": f"eq.{cs_sync.LIVE}", "kind": "eq.cs_task"}, page=1000)}
    routes = task_routes(sales, ids)
    rest.upsert("kv_state", [{"key": "cs_task_routes", "value": routes}], "key")
    out = {"tasks": len(ids), **{f"via_{r}": sum(1 for v in routes.values() if v.get(r)) for r in ("company", "service", "deal", "contact")}, "with_no_route": sum(1 for v in routes.values() if not any(v.values()))}
    props_map = ops_props(GuardedHub(ops_raw, "ops"))
    ops = GuardedHub(ops_raw, "ops", props_map)
    rep = company_report(ops, props_map, os.environ.get("CS_PROBE_COMPANY") or KILMENY, datetime.now(timezone.utc))
    rest.upsert("kv_state", [{"key": "cs_probe_company", "value": rep}], "key")
    out.update({"company_found": rep.get("found"), "company_deals": rep.get("associated_deals"), "company_cs_deals": rep.get("cs_pipeline_deals")})
    print(json.dumps(out))
    sys.exit(0)


if __name__ == "__main__":
    main()
