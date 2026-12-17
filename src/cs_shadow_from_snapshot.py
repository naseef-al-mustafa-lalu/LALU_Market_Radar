"""Customer Success: build the datasets from the LIVE snapshot (no HubSpot read at all), publish them to the shadow dashboard cs_shadow only, and compare them with the live datasets.

    python -m src.cs_shadow_from_snapshot        (GitHub: Dashboard sync with from_snapshot = 1; needs only the Supabase settings)

The comparison holds names (practices, services), so the full result goes to one private row (kv_state 'cs_stage_compare', read in Atlas / by the owner) and the log gets counts only.
Nothing is written to dashboard 'cs'."""
import json
import os
import sys

from . import cs_sync
from .common import Rest, need_env


def _leaves(x, path=""):
    """Every number in a JSON-like value with its path, for the per-dataset change count (booleans and text are left out)."""
    if isinstance(x, bool):
        return
    if isinstance(x, (int, float)):
        yield path, x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield from _leaves(v, f"{path}/{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _leaves(v, f"{path}[{i}]")


def compare(live, new, moved=None, pilot_other=None, tasks=None):
    """live, new: {dataset name: payload}. -> the private comparison dict and its counts-only summary."""
    lp, np_ = {r["c"]: r for r in (live.get("practices") or [])}, {r["c"]: r for r in (new.get("practices") or [])}
    added, removed = sorted(set(np_) - set(lp)), sorted(set(lp) - set(np_))
    renamed = [{"code": c, "was": lp[c]["n"], "now": np_[c]["n"]} for c in sorted(set(lp) & set(np_)) if lp[c]["n"] != np_[c]["n"]]
    out = {"practices": {"added": [{"code": c, "name": np_[c]["n"]} for c in added], "removed": [{"code": c, "name": lp[c]["n"]} for c in removed], "renamed": renamed}}
    keys = lambda d: {k for k in d if k.startswith("p_")}   # noqa: E731
    ak, rk = sorted(keys(new) - keys(live)), sorted(keys(live) - keys(new))
    trim = [k for k in rk if ("p_" + k[2:].strip().upper()) in ak]
    out["profile_keys"] = {"added": ak, "removed": rk, "changed_only_by_trimming_or_case": trim}
    dq = lambda d: {(r["i"], r["a"]) for r in ((d.get("overview") or {}).get("dq") or [])}   # noqa: E731
    out["dq"] = {"added": sorted(dq(new) - dq(live)), "removed": sorted(dq(live) - dq(new))}
    tot = {}
    for name in ("overview", "conversion", "monthly", "expansion", "meta"):
        a, b = dict(_leaves(live.get(name))), dict(_leaves(new.get(name)))
        tot[name] = {"changed": sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))[:200], "n_changed": sum(1 for k in set(a) | set(b) if a.get(k) != b.get(k))}
    out["totals_per_dataset"] = tot
    issue = "Reporting practice not in Commercial"
    rows = [r for r in ((new.get("overview") or {}).get("dq") or []) if r["i"] == issue]
    out["dq_not_in_commercial"] = sorted(({"company": r["a"], "report_deals": r["n"], "detail": r["d"]} for r in rows), key=lambda r: -r["report_deals"])
    out["moved_services"] = moved or []
    out["pilot_other"] = pilot_other or []
    out["tasks"] = tasks or {}
    summary = {"practices_added": len(added), "practices_removed": len(removed), "practices_renamed": len(renamed), "profile_keys_added": len(ak), "profile_keys_removed": len(rk), "profile_keys_trim_only": len(trim),
               "dq_added": len(out["dq"]["added"]), "dq_removed": len(out["dq"]["removed"]), "services_moved": len(out["moved_services"]), "pilot_other_services": len(out["pilot_other"]), "tasks_matched": (tasks or {}).get("matched"), "tasks_total": (tasks or {}).get("total"), "tasks_by_route": (tasks or {}).get("routes"), "tasks_unlinked": (tasks or {}).get("unlinked"), "profiles_with_tasks": (tasks or {}).get("profiles_with_tasks"),
               "not_in_commercial_issues": len(out["dq_not_in_commercial"]), "not_in_commercial_report_deals": sum(r["report_deals"] for r in out["dq_not_in_commercial"]), "figures_changed": {k: v["n_changed"] for k, v in tot.items()}}
    return out, summary


def main():
    need_env("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY")
    if os.environ.get("CS_SYNC_PUBLISH") == "1":
        raise SystemExit("this build writes cs_shadow only; CS_SYNC_PUBLISH must not be 1")
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    assoc = rest.select_all("kv_state", "value", params={"key": "eq.cs_task_routes"}, order="key")   # from the one-off read (src/cs_probe.py), if it has run
    mc = rest.select_all("kv_state", "value", params={"key": "eq.cs_probe_merged_closed"}, order="key")   # the one-off read of the Merged/Closed companies, until the sync stores them
    so = rest.select_all("kv_state", "value", params={"key": "eq.cs_conv_stage_order"}, order="key")   # the one-off read of the stage order (src/cs_conv_stages.py), until the sync stores it
    built = cs_sync.build(rest, "changes", cs_sync.SHADOW, source=cs_sync.LIVE, task_routes=assoc[0]["value"] if assoc else None, merged_closed=mc[0]["value"] if mc else None,
                          conv_stage_order=so[0]["value"].get("order") if so else None)
    live = {r["name"]: r["payload"] for r in rest.select_all("dashboard_datasets", "name,payload", order="name", params={"dashboard": f"eq.{cs_sync.LIVE}"}, page=50)}
    result, summary = compare(live, built["datasets"], built.get("moved_services"), built.get("pilot_other"), built.get("tasks"))
    agree = sum(1 for c in built["checks"] if c.get("agree"))
    n = cs_sync.publish(built["datasets"], cs_sync.SHADOW, rest)   # cs_shadow only
    rest.upsert("kv_state", [{"key": "cs_stage_compare", "value": result}], "key")
    print(json.dumps({"checks": f"{agree} of {len(built['checks'])} agree", "datasets_written_to_cs_shadow": n, **summary}))
    sys.exit(0)


if __name__ == "__main__":
    main()
