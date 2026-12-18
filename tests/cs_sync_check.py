"""The whole Customer Success sync, end to end, on the owner's 24 Nov 2026 exports served by a fake HubSpot (both portals) and a fake Supabase:
pull -> snapshot -> build -> checks -> publish. The published datasets must equal the ones built straight from the exports (what the workbook
check verifies), which proves the pull and the snapshot read HubSpot the same way the saved reports do. Private files, so not in CI:

    CS_EXPORTS_DIR=<exports> CS_SETTINGS=<settings.json> CS_EXPECTED_DIR=<datasets built from the exports> \
    [CS_TASK_EXPORTS=<task report>,<task export>  CS_CONV_EXPORT=<Conversion (CS) pipeline deal report>] python tests/cs_sync_check.py
With the task and conversion exports it also serves those records from the fake sales portal and compares the synced 'tasks' and 'pipeline'
datasets with tools/build_cs_tasks.py and tools/build_cs_pipeline.py run on the same exports."""
import hashlib
import json
import os
import pathlib
import sys
import warnings
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
warnings.filterwarnings("ignore")
from cs_fakes import FakeHub, FakeRest  # noqa: E402
from src import cs_sync, dashboard_sync  # noqa: E402
from src.cs.props import SALES, GuardedHub  # noqa: E402
from src.cs.rules import NV, pipeline  # noqa: E402

UK, UTC = ZoneInfo("Europe/London"), ZoneInfo("UTC")
R = os.environ["CS_EXPORTS_DIR"].rstrip("/") + "/"
hid = lambda s: str(int(hashlib.md5(s.encode()).hexdigest()[:10], 16))   # noqa: E731


def iso(local):
    if local in ("", NV, None) or pd.isna(local):
        return None
    s = str(local)
    t = datetime.strptime(s[:16], "%Y-%m-%d %H:%M") if len(s) > 10 else datetime.strptime(s, "%Y-%m-%d")
    return t.replace(tzinfo=UK).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z") if len(s) > 10 else s


def ms(tat):
    if tat in ("", NV):
        return None
    h, m, s = (tat.split(":") + ["0", "0"])[:3]
    return str(int((int(h) * 3600 + int(m) * 60 + float(s)) * 1000))


def stages(labels):
    pls = {}
    for st in labels:
        p = pipeline(st)
        pls.setdefault(p, {})[hid(st)] = st[:len(st) - len(p) - 2]
    from src.cs.props import CS_PIPELINES
    real = {v: k for k, v in CS_PIPELINES.items()}
    for name in real:
        pls.setdefault(name, {})
    return [{"id": real.get(p) or hid("P" + p), "label": p, "stages": [{"id": i, "label": label} for i, label in s.items()]} for p, s in pls.items()]


def main():
    d = pd.read_csv(R + "1_report-deals_cs-mi-dashboard-data.csv", dtype=str, keep_default_na=False)
    deals, ocos = {}, {}
    for _, r in d.iterrows():
        x = deals.setdefault(r["Deal ID"], {"properties": {"createdate": iso(r["Create Date"]), "dealstage": hid(r["Deal Stage"]), "pipeline": {v: k for k, v in __import__("src.cs.props", fromlist=["x"]).CS_PIPELINES.items()}.get(pipeline(r["Deal Stage"])) or hid("P" + pipeline(r["Deal Stage"])),
                                                            "amount": None if r["Amount"] == NV else r["Amount"], "report_type": None if r["Report Type"] == NV else r["Report Type"],
                                                            "turnaround_time": ms(r["Turnaround time"]), "rejection_reason": None if r["Rejection reason"] == NV else r["Rejection reason"],
                                                            "fee_paying_deal_": None if r["Fee Paying Deal? "] == NV else r["Fee Paying Deal? "], "hs_lastmodifieddate": iso(r["Create Date"])},
                                             "assoc": {"companies": []}})
        if r["Company ID"] != NV:
            x["assoc"]["companies"].append(r["Company ID"])
            ocos[r["Company ID"]] = {"properties": {"name": r["Company name"], "gp_practice_code": None if r["GP Practice Code"] == NV else r["GP Practice Code"],
                                                    "ods_code": None if r["ODS code"] == NV else r["ODS code"], "hs_lastmodifieddate": "2026-11-01T00:00:00.000Z"}}
    ops = FakeHub({"deals": deals, "companies": ocos},
                  {"deals": [{"name": "report_type", "label": "Report Type", "options": []}, {"name": "turnaround_time", "label": "Turnaround time"}, {"name": "rejection_reason", "label": "Rejection reason", "options": []},
                             {"name": "fee_paying_deal_", "label": "Fee Paying Deal? ", "options": []}, {"name": "dealname", "label": "Deal Name"}],
                   "companies": [{"name": "gp_practice_code", "label": "GP Practice Code"}, {"name": "ods_code", "label": "ODS code"}]},
                  {"deals": stages(sorted(set(d["Deal Stage"])))}, "6373960")
    s = pd.read_csv(R + "2_services_cs-mi-dashboard-report-3-serv.csv", dtype=str, keep_default_na=False)
    s = s.loc[:, ~s.columns.duplicated()]
    f = pd.read_excel(R + "3_finance_cs-mi-dashboard-report-4-fina.xlsx", dtype=str).fillna(NV).drop_duplicates("Record ID").set_index("Record ID")
    f4 = pd.read_csv(R + "4_freemium-companies_reportsure-freemium-count-co.csv", dtype=str, keep_default_na=False)
    owners = {o: hid("O" + o) for o in set(s["Owner"]) if o != NV}
    S = SALES["service"]
    sv, scos = {}, {}
    col = {"name": "Name", "company": "Company", "csm_sentiment": "CSM Sentiment", "engagement": "Customer Engagement", "health_score": "Customer Health Score", "health_status": "Customer Health Score Status",
           "group_pilot": "Group Pilot", "pcn_pilot": "PCN Pilot Status", "freemium_usage": "eMR+ Freemium Usage", "commercial_model": "Commercial Model", "gp_system": "GP Operating System",
           "contract_renewal": "Contract Renewal", "churn_reason": "Churn Reason", "churn_detail": "Churn Reason Other Detail"}
    dates = {"pilot_end": "Pilot End Date", "contract_start": "Contract Start Date", "renewal_date": "Contract Renewal Date", "notice_date": "Cancellation Notice Date", "date_churned": "Date Churned",
             "pilot_entered": 'Date entered "Within 90 day Pilot (eMR+ Service (Subscription))"'}
    fin = {"acv": "Actual Annual Contract Value (ACV)", "mrr": "Actual MRR Agreed", "list_size": "Patient List Size", "contracted_size": "Contracted Patient List Size", "dd_status": "DD Status"}
    for _, r in s.iterrows():
        sid = r["Service ID"]
        if sid in sv:
            if r["Company ID"] != NV:
                sv[sid]["assoc"]["companies"].append(r["Company ID"])
        else:
            pr = {S[k]: (None if r[c] == NV else r[c]) for k, c in col.items()}
            pr.update({S[k]: iso(r[c]) for k, c in dates.items()})
            pr.update({S[k]: (None if f.loc[sid, c] == NV else f.loc[sid, c]) if sid in f.index else None for k, c in fin.items()})
            pr.update({S["pipeline"]: hid("P" + r["Pipeline"]), S["stage"]: hid(r["Pipeline Stage"]), S["owner"]: owners.get(r["Owner"]), S["modified"]: "2026-11-20T00:00:00.000Z"})
            sv[sid] = {"properties": pr, "assoc": {"companies": [r["Company ID"]] if r["Company ID"] != NV else []}}
        if r["Company ID"] != NV:   # report 2 repeats the service's own company name on a second company's row: that company's name is not in the exports
            scos.setdefault(r["Company ID"], {"properties": {"name": r["Company"] if sv[sid]["assoc"]["companies"][0] == r["Company ID"] else "–", "partner_organisation_code": None if r["GP ODS Code"] == NV else r["GP ODS Code"], "hs_lastmodifieddate": "2026-11-01T00:00:00.000Z"}})
    for c in f4["Company ID"]:
        scos.setdefault(c, {"properties": {"name": "–", "hs_lastmodifieddate": "2026-11-01T00:00:00.000Z"}})["properties"]["current_subscription"] = "ReportSure Freemium"
    tasks, contacts, conv = {}, {}, {}
    task_opts = {"hs_task_status": {"COMPLETED": "Completed", "NOT_STARTED": "Not Started", "IN_PROGRESS": "In Progress", "WAITING": "Waiting", "DEFERRED": "Deferred"},
                 "hs_task_type": {"TODO": "To Do", "EMAIL": "Email", "CALL": "Call"}, "hs_task_priority": {"NONE": "None", "LOW": "Low", "MEDIUM": "Medium", "HIGH": "High"}, "hs_created_by_user_id": {}}
    conv_opts = {"commercial_model": {"Subscription": "ReportSure - MS - All Reports", "Freemium": "ReportSure Freemium", "PAYG": "eMR+ - PAYG",
                                      "GP eMR - Subscripton": "ReportSure - Self Service", "eMR+ SAR Only": "ReportSure - MS - SAR Only"},
                 "dealtype": {"newbusiness": "New Business", **{x: x for x in ("New Business GP eMR", "Existing Business - Freemium", "Existing Business - PAYG", "Existing Business - SAR Only",
                                                                                 "Existing Business - GP eMR", "Renewal")}}}
    inv = lambda o, label: next((k for k, v in o.items() if v == label), None) if label else None   # noqa: E731
    val = lambda r, c: None if c not in r or pd.isna(r[c]) or r[c] in ("", NV) else str(r[c])   # noqa: E731
    conv_pl = None
    if os.environ.get("CS_TASK_EXPORTS"):
        merged = {}
        for src in os.environ["CS_TASK_EXPORTS"].split(","):
            for _, r in pd.read_csv(src, dtype=str).iterrows():
                m = merged.setdefault(r["Record ID"], {})
                for c in r.index:
                    if val(r, c) and not m.get(c):
                        m[c] = val(r, c)
        for i, r in merged.items():
            for name in filter(None, [r.get("Assigned to"), r.get("Created by")]):
                owners.setdefault(name, hid("O" + name))
            if r.get("Created by"):
                task_opts["hs_created_by_user_id"][hid("U" + r["Created by"])] = r["Created by"]
            pr = {"hs_task_subject": r.get("Task Title"), "hs_task_body": r.get("Task Notes") or r.get("Notes (preview)"), "hs_object_source_detail_1": r.get("Record source detail 1"),
                  "hs_task_status": inv(task_opts["hs_task_status"], r.get("Task Status")), "hs_task_type": inv(task_opts["hs_task_type"], r.get("Task Type")),
                  "hs_task_priority": inv(task_opts["hs_task_priority"], r.get("Priority")), "hubspot_owner_id": owners.get(r.get("Assigned to")),
                  "hs_timestamp": iso(r.get("Due date")), "hs_createdate": iso(r.get("Created at")), "hs_task_completion_date": iso(r.get("Completed at")),
                  "hs_lastmodifieddate": iso(r.get("Last modified at")), "hs_created_by_user_id": hid("U" + r["Created by"]) if r.get("Created by") else None}
            tasks[i] = {"properties": pr, "assoc": {}}
            if r.get("Contact email") or r.get("Contact phone number"):
                k = hid("K" + (r.get("Contact email") or "") + (r.get("Contact phone number") or ""))
                contacts[k] = {"properties": {"email": r.get("Contact email"), "phone": r.get("Contact phone number")}}
                tasks[i]["assoc"]["contacts"] = [k]
    if os.environ.get("CS_CONV_EXPORT"):
        cr = pd.read_csv(os.environ["CS_CONV_EXPORT"], dtype=str)
        conv_pl = {"id": "2298660077", "label": "Conversion (CS) Pipeline", "stages": [{"id": hid("CV" + s), "label": s} for s in ("Awaiting Conversion Decision", "Contract Sent", "Closed Won", "Closed Lost")]}
        sid = {s["label"]: s["id"] for s in conv_pl["stages"]}
        for _, r in cr.iterrows():
            owners.setdefault(r["Deal owner"], hid("O" + r["Deal owner"])) if val(r, "Deal owner") else None
            st = (val(r, "Deal Stage") or "").replace(" (Conversion (CS) Pipeline)", "")
            pr = {"dealname": val(r, "Deal Name"), "pipeline": conv_pl["id"], "dealstage": sid.get(st), "hubspot_owner_id": owners.get(val(r, "Deal owner")),
                  "commercial_model": inv(conv_opts["commercial_model"], val(r, "Commercial Model")), "dealtype": inv(conv_opts["dealtype"], val(r, "Deal Type")),
                  "amount": val(r, "Amount"), "createdate": iso(val(r, "Create Date")), "closedate": iso(val(r, "Close Date")), "contract_signed_date": val(r, "Contract Signed Date"),
                  "contracted_patient_list_size": val(r, "Contracted Patient List Size"), "term_length_years": val(r, "Term Length (Years)"), "days_to_close": val(r, "Days to Close"),
                  "hs_is_open_count": val(r, "Is Open (numeric)"), "hs_deal_stage_probability": val(r, "Deal probability"), "hs_lastmodifieddate": iso(val(r, "Create Date"))}
            for sg, si in sid.items():
                pr[f"hs_v2_cumulative_time_in_{si}"] = ms(val(r, f'Cumulative time in "{sg} (Conversion (CS) Pipeline)"') or "")
                pr[f"hs_v2_date_entered_{si}"] = iso(val(r, f'Date entered "{sg} (Conversion (CS) Pipeline)"'))
            a = {"contacts": [], "companies": []}
            for n in (val(r, "Associated Contacts") or "").split("; "):
                if n:
                    k = hid("KN" + n); contacts[k] = {"properties": {"firstname": n}}; a["contacts"].append(k)   # noqa: E702
            for n in (val(r, "Associated Companies") or "").split("; "):
                if n:
                    k = hid("CN" + n); scos.setdefault(k, {"properties": {"name": n}}); a["companies"].append(k)   # noqa: E702
            conv[r["Record ID"]] = {"properties": pr, "assoc": a}
    sales = FakeHub({"0-162": sv, "companies": scos, "tasks": tasks, "contacts": contacts, "deals": conv}, {"0-162": [{"name": S["pilot_entered"], "label": 'Date entered "Within 90 day Pilot (eMR+ Service (Subscription))"'}]},
                    {"0-162": stages(sorted(set(s["Pipeline Stage"])))}, "145802630", [{"id": i, "firstName": n, "lastName": "", "teams": [{"id": "196354147", "name": "Customer Success"}] if n == "Leah Nichols" else []} for n, i in owners.items()])
    sales.pl["0-162"] = [dict(p, id=hid("P" + p["label"])) for p in sales.pl["0-162"]]
    sales.pl["deals"] = [conv_pl] if conv_pl else [{"id": "2298660077", "label": "Conversion (CS) Pipeline", "stages": [{"id": str(n), "label": s} for n, s in
                                                                                                                   enumerate(("Awaiting Conversion Decision", "Contract Sent", "Closed Won", "Closed Lost"))]}]
    sales.p["tasks"] = [{"name": k, "label": k, "options": [{"value": a, "label": b} for a, b in o.items()]} for k, o in task_opts.items()]
    sales.p["deals"] = [{"name": k, "label": k, "options": [{"value": a, "label": b} for a, b in o.items()]} for k, o in conv_opts.items()]
    settings = json.load(open(os.environ["CS_SETTINGS"]))
    rest = FakeRest({"dashboard_sync_state": [{"dashboard": "cs_shadow", "last_cut": None, "last_full_at": None}], "dashboard_datasets": [{"dashboard": "cs", "name": "settings", "version": 1, "payload": settings},
                                                                                                                                         {"dashboard": "cs", "name": "_dc", "version": 1, "payload": {"pages": {}}}]})
    os.environ["CS_SYNC_TODAY"] = "2026-11-24T08:00:00"
    now = datetime(2026, 11, 28, 23, 0, tzinfo=UTC)   # the pull's clock: after the newest export (tasks 27 Nov, conversion deals 28 Nov); the build's "today" stays 24 Nov
    import src.cs.pull as P
    holder = {}

    def guard(m):
        holder["g"] = GuardedHub(ops, "ops", m)
        return holder["g"]

    out = dashboard_sync.run(rest, lambda r, mode, state, run_id: P.pull(r, mode, dict(state, dashboard="cs_shadow"), run_id, GuardedHub(ops, "ops"), GuardedHub(sales, "sales"), now=now, guard=guard),
                             lambda r, mode: cs_sync.build(r, mode, "cs_shadow"), lambda ds, tgt: cs_sync.publish(ds, tgt, rest), dashboard="cs_shadow", env={}, now=now, publish_on=True, post=lambda t: print(t))
    print(json.dumps(out))
    pub = {r["name"]: r["payload"] for r in rest.t["dashboard_datasets"] if r["dashboard"] == "cs_shadow"}
    exp = {f.stem: json.loads(f.read_text()) for f in pathlib.Path(os.environ["CS_EXPECTED_DIR"]).glob("*.json")}
    diffs = []
    for k, v in exp.items():
        if k in ("settings",):
            continue
        g = pub.get(k)
        if json.dumps(g, sort_keys=True, default=str) != json.dumps(v, sort_keys=True, default=str):
            diffs.append(k)
    work_ok = True
    for name, env, key in (("tasks", "CS_TASK_EXPORTS", "tasks"), ("pipeline", "CS_CONV_EXPORT", "deals")):
        if not os.environ.get(env):
            continue
        import subprocess
        import tempfile
        tmp = tempfile.mkdtemp()
        tool = "build_cs_tasks.py" if name == "tasks" else "build_cs_pipeline.py"
        args = os.environ[env].split(",") + (["--out", tmp] if name == "tasks" else [tmp])
        subprocess.run([sys.executable, str(pathlib.Path(__file__).resolve().parent.parent / "tools" / tool), *args], check=True, capture_output=True)
        want = json.loads((pathlib.Path(tmp) / f"{name}.json").read_text())[key]
        got = (pub.get(name) or {}).get(key) or []
        gi, wi = {x["id"]: x for x in got}, {x["id"]: x for x in want}
        bad = [i for i in wi if json.dumps(gi.get(i), sort_keys=True) != json.dumps(wi[i], sort_keys=True)]
        print(f"{name}: {len(got)} synced, {len(want)} from the exports, {len(wi) - len(bad)} equal" + ("" if set(gi) == set(wi) else f"; ids differ ({len(set(gi) ^ set(wi))})"))
        for i in bad[:5]:
            print("  differs:", name, i, {k: (gi.get(i, {}).get(k), wi[i].get(k)) for k in wi[i] if (gi.get(i) or {}).get(k) != wi[i].get(k)})
        work_ok = work_ok and not bad and set(gi) == set(wi)
        exp.pop(name, None)
    print(f"published {len(pub)} datasets; {len(exp) - len(diffs) - 1} of {len(exp) - 1} equal to the datasets built from the exports")
    if "overview" in diffs:
        a = {json.dumps(x, sort_keys=True) for x in pub["overview"]["dq"]}
        b = {json.dumps(x, sort_keys=True) for x in exp["overview"]["dq"]}
        print("  overview.dq only in the sync:", sorted(a - b)[:5])
        print("  overview.dq only from the exports:", sorted(b - a)[:5])
    for k in diffs[:15]:
        a, b = pub.get(k), exp[k]
        if isinstance(a, dict) and isinstance(b, dict):
            ks = [x for x in set(a) | set(b) if json.dumps(a.get(x), sort_keys=True, default=str) != json.dumps(b.get(x), sort_keys=True, default=str)]
            print("  differs:", k, {x: (str(a.get(x))[:160], str(b.get(x))[:160]) for x in ks[:4]})
        else:
            print("  differs:", k, str(a)[:200], "|", str(b)[:200])
    sys.exit(0 if out["status"] == "ok" and not diffs and work_ok else 1)


if __name__ == "__main__":
    main()
