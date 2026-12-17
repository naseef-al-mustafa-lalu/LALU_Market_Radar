"""Customer Success sync: HubSpot (ops portal report deals; sales portal services, CS tasks and Conversion (CS) pipeline deals) -> snapshot ->
every CS dataset (the dashboard, plus 'tasks' and 'pipeline' for the Tasks and Conversion pipeline pages) -> checks -> publish.

    python -m src.cs_sync            (GitHub: the second job of the Dashboard sync workflow, after the Sales sync; n8n: run-job.sh dashboards)

It is the same run as the Sales dashboard sync (src/dashboard_sync.run: run record, daily changes or the Monday full rebuild, checks that must
all agree before anything is published, Slack report, failure alert), with its own pull (src/cs/pull.py), build (src/cs/datasets.py) and publish.
Shadow mode: datasets go to dashboard 'cs_shadow' until CS_SYNC_PUBLISH=1. Settings (rates, thresholds, time-saved minutes) are read from
dashboard 'cs', dataset 'settings' (Atlas › Admin › Settings › Customer Success); a run without them fails and publishes nothing.
No patient data: src/cs/props.py lists every property read, and the HubSpot client refuses anything else. Counts only in logs."""
import json
import os
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from . import dashboard_sync
from .common import Rest, need_env
from .cs.props import MERGED_CLOSED
from .cs.rules import NOTICE_STAGE, NV, PILOT

LIVE, SHADOW = "cs", "cs_shadow"
UK = ZoneInfo("Europe/London")


def publish_enabled(env=None):
    return str((env if env is not None else os.environ).get("CS_SYNC_PUBLISH") or "0").strip() == "1"


def snapshot(rest, dashboard, kind):
    return {r["id"]: r["props"] for r in rest.select_keyset("dashboard_sync_snapshot", "id,props", key="id", params={"dashboard": f"eq.{dashboard}", "kind": f"eq.{kind}"}, page=1000)}


def settings(rest):
    rows = rest.select_all("dashboard_datasets", "name,payload", order="name", params={"dashboard": f"eq.{LIVE}", "name": "eq.settings"})
    from .cs.rules import check_settings
    return check_settings(rows[0]["payload"] if rows else {})


def tables(rest, dashboard):
    """The snapshot as the engine's deals, services and companies tables (src/cs/load.py)."""
    from .cs import load
    meta = snapshot(rest, dashboard, "meta")
    lab, controls = meta.get("labels") or {}, meta.get("controls") or {}
    P = lab["props"]
    from .cs.props import SALES
    ops_map = {"deal": P["deal"], "company": P["company"]}
    d = load.deals_from_snapshot(snapshot(rest, dashboard, "report_deal"), snapshot(rest, dashboard, "ops_company"),
                                 {"stages": lab["deal_stages"], "options": lab["options"]}, ops_map)
    start = controls.get("window_start")
    if start:
        # inside the window, or still in progress whatever its age (the open figures and the Backlog flag count every open report)
        d = d[(d["created"] >= datetime.fromisoformat(start).replace(tzinfo=None)) | (d["bucket"] == "in_progress")]
    companies = snapshot(rest, dashboard, "company")
    s = load.services_from_snapshot(snapshot(rest, dashboard, "service"), companies,
                                    {"stages": lab["stages"], "pipelines": lab["pipelines"], "options": lab["options"], "owners": lab["owners"]}, SALES)
    co = load.companies_from_snapshot(companies, {"options": lab["company_options"]}, SALES)
    return d, s, co, lab, controls


def checks(d, s, co, out, lab, controls):
    """Every check must agree before anything is published: the snapshot against HubSpot's own counts, and the datasets against themselves."""
    import pandas as pd
    from .cs import figures
    c = []
    add = lambda name, hub, mine: c.append({"name": name, "hubspot": hub, "dashboard": mine, "agree": hub == mine})   # noqa: E731
    uniq = d.drop_duplicates("Deal ID")
    start = controls.get("window_start")
    older = uniq["created"] < datetime.fromisoformat(start).replace(tzinfo=None) if start else pd.Series(False, index=uniq.index)
    by_pl = uniq[~older].groupby("pipe")["Deal ID"].nunique().to_dict()   # the per-pipeline totals count the window only
    for pid, n in (controls.get("deals_by_pipeline") or {}).items():
        name = lab["deal_pipelines"].get(pid, pid).strip()   # the stage labels carry the name trimmed ("Client Services - Sales " has a trailing space in HubSpot)
        add(f"Report deals in {name} (created since {controls.get('window_start')})", n, int(by_pl.get(name, 0)))
    if "open_before_window" in controls:
        add(f"Reports still in progress, created before {start}", controls["open_before_window"], int((uniq[older]["bucket"] == "in_progress").sum()))
    add("Services", controls.get("services"), len(s))
    add("Companies with a commercial model", controls.get("companies_with_model"), int((~co["Commercial Model"].isin(["", "(No value)"])).sum()))
    O, M = out["overview"], out["meta"]
    a = figures.activity(d, M["month"], M["today"], {**out.get("_settings", {})}) if out.get("_settings") else None
    if a:
        add("Reports this period (overview = engine)", a["reports"], O["counts_of"]["monthReports"])
    mo = out.get("monthly", {}).get("by", {}).get(M["month"])
    if mo is not None:
        add("Reports in the latest month of the monthly figures = overview", O["counts_of"]["monthReports"], mo["c"]["monthReports"])
        add("Net revenue in the latest month of the monthly figures = overview", O["counts_of"]["net"], mo["c"]["net"])
    add("Reports by month = sum of report types", sum(O["vol"]), sum(sum(t[1]) for t in O["typeSeries"]))
    pu = O["pum"]
    add("PuM = sum of products (patient list size)", pu["total"]["patient"], sum(pu["patient"].values()))
    add("PuM = sum of products (contracted list size)", pu["total"]["contracted"], sum(pu["contracted"].values()))
    add("Freemium practices = sum of priority tiers", out["conversion"]["practices"], sum(r[1] for r in out["conversion"]["cohorts"] if r[0] != "Total"))
    add("Every practice in the list has a profile", len(out["practices"]), sum(1 for k in out if k.startswith("p_")))
    add("Data quality rows = sum of issues", len(O["dq"]), sum(1 for _ in O["dq"]))
    if "cs_tasks" in controls:
        add("CS team tasks", controls["cs_tasks"], len(out["tasks"]["tasks"]))
    if "conv_deals" in controls:
        add("Conversion (CS) pipeline deals", controls["conv_deals"], len(out["pipeline"]["deals"]))
    return c


def with_merged_closed(co, rows):
    """Companies at Merged/Closed given as [{id, name, code}] (the one-off read): set on the companies table, adding any the snapshot does not hold. No rows: the table as it is."""
    if not rows:
        return co
    import pandas as pd
    co = co.copy()
    have = set(co["Company ID"])
    co.loc[co["Company ID"].isin({r["id"] for r in rows}), "Lifecycle"] = MERGED_CLOSED
    add = [{"Company ID": r["id"], "Commercial Model": NV, "Name": r.get("name") or NV, "GP ODS Code": (r.get("code") or "").strip().upper() or NV, "Patient List Size": NV, "Lifecycle": MERGED_CLOSED} for r in rows if r["id"] not in have]
    return pd.concat([co, pd.DataFrame(add, columns=co.columns)], ignore_index=True) if add else co


def with_routes(tasks, routes):
    """Tasks with the routes the one-off read (src/cs_probe.py) found, for the shadow build; the sync itself stores them on every task."""
    if not routes:
        return tasks
    return {i: dict(p, _routes=routes.get(str(i)) or {}) for i, p in tasks.items()}


def build(rest, mode, dashboard, now=None, source=None, task_routes=None, merged_closed=None, conv_stage_order=None):
    from .cs import datasets
    now = now or (datetime.fromisoformat(os.environ["CS_SYNC_TODAY"]).replace(tzinfo=timezone.utc) if os.environ.get("CS_SYNC_TODAY") else datetime.now(timezone.utc))   # tests only
    st = settings(rest)
    d, s, co, lab, controls = tables(rest, source or dashboard)   # source: read another dashboard's snapshot (the shadow build from the live snapshot)
    today = now.astimezone(UK).strftime("%Y-%m-%d")
    # Expansion review reads the practice figures Atlas holds (NHS list size, signed size, contracted value) and the size tiers of the pricing settings, so both parts of Atlas agree
    atlas = {r["ods_code"]: r for r in rest.select_all("gp_practices", "ods_code,icb_name,country,practice_name,hubspot_commercial_model,hubspot_product,hubspot_signed_size,total_patients,hubspot_customer,hubspot_contracted_arr,hubspot_contract_terms,hubspot_list_size,hubspot_contract_start", order="ods_code", params={"hubspot_customer": "eq.true"})}
    areas = {r["ods_code"]: (r.get("icb_name") or r.get("country")) for r in rest.select_all("gp_practices", "ods_code,icb_name,country", order="ods_code") if r.get("icb_name") or r.get("country")}   # every NHS code's area, for the "different areas" Data quality issue
    tiers = rest.select_all("pricing_tiers", "tier,threshold,route", order="tier")
    pm = rest.select_all("dashboard_datasets", "name,payload", order="name", params={"dashboard": "eq.sales", "name": "eq.pum_models"})   # the Sales dashboard's PuM by model: the Overview's PuM chart reads the same rows
    cohorts = {r["ods_code"]: int(r["tier_no"]) for r in rest.select_all("cs_conversion_cohorts", "ods_code,tier_no", order="ods_code")}   # the Freemium conversion groups as the Google sheet sets them
    from .cs import work
    co = with_merged_closed(co, merged_closed)   # shadow only: the Merged/Closed companies from the one-off read, until the sync itself stores them
    synced = now.astimezone(UK).isoformat(timespec="seconds")
    out_tasks = work.build_tasks([work.task_rows(with_routes(snapshot(rest, source or dashboard, "cs_task"), task_routes), lab)])
    out = datasets.build(d, s, co, today, st, lab.get("portals") or {}, atlas, tiers, pm[0]["payload"] if pm else None, cohorts, areas)   # practices come from reports or services only
    out["tasks"] = {"exported": today, "synced": synced, "tasks": out_tasks}
    out["meta"]["synced"] = synced   # the shell's bar reads "Data to 9 Dec 2026 · synced 10 Dec, 17:25"
    tmatch = work.attach_practice_tasks(out, out["tasks"]["tasks"])
    from .cs import datasets as _ds
    _ds.add_unlinked_tasks(out, tmatch["unlinked"], lab.get("portals") or {})   # each practice profile carries its own tasks
    out["pipeline"] = {"exported": today, "synced": synced, "deals": work.build_pipeline(work.conv_rows(snapshot(rest, source or dashboard, "conv_deal"), lab)),
                       "stages": list(lab.get("conv_stage_order") or conv_stage_order or [])}   # the pipeline's stages in HubSpot's display order (the sync stores it; the preview may be given it from one read)
    out["_settings"] = st
    ck = checks(d, s, co, out, lab, controls)
    out.pop("_settings")
    moved = [{"service": r["Service ID"], "company": r["Company"], "recorded": r["GP ODS Code (as recorded)"], "resolved": r["GP ODS Code"]} for _, r in s.iterrows() if r["GP ODS Code (as recorded)"] != r["GP ODS Code"] and r["GP ODS Code"] != "(No value)"]
    from .cs.load import PILOT_ENTERED
    five = {"In Contract", NOTICE_STAGE, "Renewed", "Churned", PILOT}
    po = s[~s[PILOT_ENTERED].isin(["", NV]) & ~s["stage"].isin(five)] if PILOT_ENTERED in s else s.iloc[0:0]
    pilot_other = [{"service": r["Service ID"], "company": r["Company"], "stage": r["stage"]} for _, r in po.iterrows()]   # private comparison only
    return {"datasets": out, "checks": ck, "open": [], "moved_services": moved, "pilot_other": pilot_other,
            "tasks": {"matched": tmatch["matched"], "total": tmatch["total"], "routes": tmatch["routes"], "unlinked": len(tmatch["unlinked"]), "profiles_with_tasks": sum(1 for k, v in out.items() if k.startswith("p_") and v.get("tasks")),
                      "open_all": {k[2:]: [sum(1 for x in v["tasks"] if x["x"]), len(v["tasks"])] for k, v in out.items() if k in ("p_B81048", "p_B83033")}}}   # moved_services: for the private stage comparison only (never logged)


def publish(datasets, target, rest):
    """Write the datasets that changed; remove practice rows (p_*) no longer in the list. A shadow dashboard gets the live page bundle and settings."""
    stored = {r["name"]: r for r in rest.select_all("dashboard_datasets", "name,version,payload", order="name", params={"dashboard": f"eq.{target}"}, page=50)}
    todo = dict(datasets)
    if target != LIVE:
        for name in ("_dc", "settings"):
            if name not in stored:
                live = rest.select_all("dashboard_datasets", "name,payload", order="name", params={"dashboard": f"eq.{LIVE}", "name": f"eq.{name}"})
                if live:
                    todo[name] = live[0]["payload"]
    now = datetime.now(timezone.utc).isoformat()
    rows = [{"dashboard": target, "name": n, "version": (stored[n]["version"] + 1) if n in stored else 1, "payload": v, "updated_at": now}
            for n, v in sorted(todo.items()) if n not in stored or stored[n]["payload"] != v]
    if rows:
        rest.upsert("dashboard_datasets", rows, "dashboard,name", batch=20)
    stale = [n for n in stored if n.startswith("p_") and n not in datasets]
    if stale:
        rest.delete_in("dashboard_datasets", "name", [f'"{n}"' for n in stale], extra={"dashboard": f"eq.{target}"})
    return len(rows)


def main():
    need_env("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "HUBSPOT_TOKEN", "OPS_HUBSPOT_TOKEN")
    from .cs.props import GuardedHub, ReadOnlyHub
    from .cs.pull import pull
    from .hubspot_sync import Hub
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    target = LIVE if publish_enabled() else SHADOW
    ops_raw, sales = ReadOnlyHub(Hub(os.environ["OPS_HUBSPOT_TOKEN"])), GuardedHub(ReadOnlyHub(Hub(os.environ["HUBSPOT_TOKEN"])), "sales")   # reads only, whatever the code above asks
    holder = {}

    def guard(props_map):
        holder["ops"] = GuardedHub(ops_raw, "ops", props_map)
        return holder["ops"]

    env = dict(os.environ)
    if env.get("CS_SYNC_MODE"):
        env["DASHBOARD_SYNC_MODE"] = env["CS_SYNC_MODE"]
    else:
        env.pop("DASHBOARD_SYNC_MODE", None)
    out = dashboard_sync.run(rest, lambda r, mode, state, run_id: pull(r, mode, dict(state, dashboard=target), run_id, GuardedHub(ops_raw, "ops"), sales, guard=guard),
                             lambda r, mode: build(r, mode, target), lambda ds, tgt: publish(ds, tgt, rest), dashboard=target, env=env)
    print(json.dumps({k: v for k, v in out.items() if k != "error"}), "error" in out and "(see Slack)" or "")
    sys.exit(0 if out["status"] in ("ok", "checks_failed") else 1)


if __name__ == "__main__":
    main()
