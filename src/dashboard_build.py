"""The `build` and `publish` of dashboard_sync.run: the snapshot -> the pull files the validated build reads -> the datasets -> the publish gate.
1. the datasets as last published (base) and the dashboard's own page code are read from Supabase into a run folder;
2. snapshot records are written as pull files in the layout of HubSpot's SQL tool (pull_writers), the aggregate and control files from the snapshot and from HubSpot's own API totals;
3. tools/dashboard_sync (the validated build rules) and the snapshot builders make every dataset; this run's row is added to Latest syncs by dashboard_sync.run;
4. the headless gate (tools/dashboard_sync/gate.py) opens the dashboard on them and reads its reconciliation panel: the checks come from there.
Nothing business-specific is written to the repo; the run folder is temporary. Counts only in logs."""
import json
import os
import sys
import tempfile
from datetime import date, datetime, timezone

from .common import Rest
from .dashboard_controls import deliverable_counts, f as hs_filter, fetch_labels, live_controls, month_range, search_total, stage_counts, write_controls
from .dashboard_pull import KINDS, snapshot
from . import activity, marketing_events, monday_activity
from .hubspot_sync import Hub

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "dashboard_sync")
BASE_DASHBOARD = "sales"   # the published datasets a build starts from (the live dashboard), whichever dashboard is being written
STAGES_SQL = ("salesqualifiedlead", "opportunity")


def _tools(workdir):
    """The toolkit modules, imported once the run folder is set (their settings read DS_WORKDIR when first imported)."""
    os.environ["DS_WORKDIR"] = workdir
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    import aggregate_pulls as AG
    import gate
    import pipeline as PL
    import pull_writers as PW
    import snapshot_builders as SB
    import sync as SY
    return AG, gate, PL, PW, SB, SY


def load_base(rest, workdir, dashboard=BASE_DASHBOARD):
    """The published datasets (and the dashboard's page code) into <workdir>/published/<name>.json; returns the names."""
    folder = os.path.join(workdir, "published")
    os.makedirs(folder, exist_ok=True)
    names = []
    for r in rest.select_all("dashboard_datasets", "name,payload", order="name", params={"dashboard": f"eq.{dashboard}"}, page=20):
        with open(os.path.join(folder, r["name"] + ".json"), "w", encoding="utf-8") as fh:
            json.dump(r["payload"], fh, ensure_ascii=False, separators=(",", ":"))
        names.append(r["name"])
    return names


def contact_for_tool(c):
    """A snapshot contact as the tool returned it: the stored has-email flag becomes a non-empty `email` (the builds read only whether there is one)."""
    out = {k: v for k, v in c.items() if k != "em"}
    if c.get("em"):
        out["email"] = "on file"
    return out


def label_maps(labels):
    """{property: {value: label}} for the `_formatted` twins the builds read."""
    o = labels["options"]
    return {"pipeline": labels["pipelines"], "dealstage": labels["stages"], "hubspot_owner_id": labels["owners"], "hs_pipeline": labels["pipelines"], "hs_pipeline_stage": labels["stages"],
            "lifecyclestage": o.get("lifecyclestage", {}), "source_category": o.get("source_category", {}), "hs_lead_label": o.get("hs_lead_label", {}), "dealtype": o.get("dealtype", {})}


def write_pulls(snap, labels, d, PW, SB):
    """Every pull file of the build, from the snapshot, into folder d. Returns {file: rows}."""
    lm = label_maps(labels)
    C = {i: contact_for_tool(c) for i, c in snap["contact"].items()}
    wrote = {}
    wrote["deals_full"] = PW.write_rows(os.path.join(d, "deals_full.json"), "0-3", snap["deal"], lm)
    wrote["deal_lastc"] = PW.write_rows(os.path.join(d, "deal_lastc.json"), "0-3", snap["deal"], lm, keep=lambda p: p.get("notes_last_contacted"))
    wrote["leads_changed"] = PW.write_rows(os.path.join(d, "leads_changed.json"), "0-136", snap["lead"], lm)
    mql = {i: c for i, c in C.items() if c.get("hs_v2_date_entered_marketingqualifiedlead")}
    ids = sorted(mql, key=int)
    half = {k: mql[k] for k in ids[:500]}, {k: mql[k] for k in ids[500:]}
    for n, part in (("c_mql_p1", half[0]), ("c_mql_p2", half[1])):
        wrote[n] = PW.write_rows(os.path.join(d, n + ".json"), "0-1", part, lm)
    wrote["c_sqo"] = PW.write_rows(os.path.join(d, "c_sqo.json"), "0-1", C, lm, keep=lambda p: p.get("hs_v2_date_entered_salesqualifiedlead") or p.get("hs_v2_date_entered_opportunity"))
    leads = {i: dict(l, _id=i) for i, l in snap["lead"].items()}
    stage_l, reason_l = labels["stages"], lambda v: SB.reason_label(v, labels["options"].get("hs_lead_disqualification_reason", {})) if v else ""   # noqa: E731
    skipped = []
    lines = PW.dq_rows(C, leads, stage_l, reason_l, skipped=skipped)
    wrote["dq_skipped"] = len(skipped)
    with open(os.path.join(d, "dq_full.tsv"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    wrote["dq_full"] = len(lines)
    with open(os.path.join(d, "strat_pull.tsv"), "w", encoding="utf-8") as fh:
        fh.write(PW.strat_rows(leads, C, stage_l, labels["owners"], labels["options"].get("hs_lead_label", {})))
    wrote["strat_no_contact"] = sum(1 for l in leads.values() if l.get("hs_pipeline") == PW.STRAT_PIPELINE and str(l.get("hs_primary_contact_id") or next(iter((l.get("_assoc") or {}).get("contacts", [])), "")) not in C)
    return wrote


def build_datasets(rest, mode, hub=None, today=None, workdir=None, target=None):
    """-> {'datasets': {name: payload}, 'checks': [...], 'open': [...]} for dashboard_sync.run."""
    from .dashboard_sync import publish_enabled, target_dashboard
    target = target or target_dashboard(publish_enabled(os.environ))
    workdir = workdir or tempfile.mkdtemp(prefix="dashsync_")
    today = today or datetime.now(timezone.utc).date()
    AG, gate, PL, PW, SB, SY = _tools(workdir)
    hub = hub or Hub(os.environ["HUBSPOT_TOKEN"])
    names = load_base(rest, workdir)
    snap = {k: snapshot(rest, target, k) for k in KINDS}
    labels = fetch_labels(hub)
    d = SY.pdir(today)
    wrote = write_pulls(snap, labels, d, PW, SB)
    p = SY.params(today, SY.last_sync_date())
    contacts_full = snap["contact"]
    ms_contacts = {i: PW.tool_props(c, i) for i, c in contacts_full.items()}   # the aggregate rules read times in milliseconds
    totals = stage_counts(hub, labels["options"].get("lifecyclestage", {}))
    deliverable = deliverable_counts(hub, labels["options"].get("lifecyclestage", {}))
    AG.write_all(ms_contacts, p, datetime.now(timezone.utc), aggregate_labels(labels), d, totals, deliverable)
    snapdir = SY.ST.SNAP   # the rows for contacts new to MQL (mql_new.py) read the contact and lead detail from here
    os.makedirs(snapdir, exist_ok=True)
    for fn, obj in (("contacts.json", ms_contacts), ("contact_detail.json", ms_contacts), ("leads.json", {i: PW.tool_props(l, i) for i, l in snap["lead"].items()})):
        with open(os.path.join(snapdir, fn), "w", encoding="utf-8") as fh:
            json.dump(obj, fh, separators=(",", ":"))
    leads = snap["lead"]
    AG.entity_files(contacts_full, {i: dict(l) for i, l in leads.items()}, snap["company"], snap["deal"], p, d, labels["pipelines"], labels["options"].get("current_subscription", {}), labels["stages"])
    write_controls(hub, p, d, labels)
    extra = live_controls(hub, p, today, labels)
    base = SY.load_base()
    enrich = lead_enrich(snap, base, labels)
    json.dump(enrich, open(os.path.join(d, "lead_enrich.json"), "w"))
    json.dump(sorted(set(base["lead_labels"]) - set(leads)), open(os.path.join(d, "lead_deleted.json"), "w"))
    notes_pum = []
    out, controls, notes = PL.build_all(today, base, extra_controls=extra, pum_models=lambda path, old: pum_models_from_snapshot(path, old, snap, SY, notes_pum))
    notes += notes_pum
    for k, v in sorted(controls.items()):   # HubSpot counts the dashboard has no check for: say so, never leave them unmentioned
        if (k == "lead_new" or k.startswith("lead_unknown_")) and v:
            notes.append("MQL pipeline leads at %s: %d in HubSpot, counted in the lead total, but the dashboard has no check or figure for this stage" % ("New" if k == "lead_new" else k[len("lead_unknown_"):], v))
    reasons = labels["options"].get("hs_lead_disqualification_reason", {})
    lab = {"analytics_source": labels["options"].get("hs_analytics_source", {}), "reasons": reasons, "lead_stage": labels["stages"],
           "lead_reason": {v: SB.reason_label(v, reasons) for v in reasons}, "options": labels["options"], "pipelines": labels["pipelines"], "owners": labels["owners"]}
    for name in ("sql_src", "mql_action", "mql_src", "mkt_mql_lt", "lead_reason", "deal_org", "event_deals"):
        out[name] = getattr(SB, name)(snap, lab)
    for name in SB.NEW_BUILDERS:   # the lead's own attribution (Sales Bible v2): new datasets, read by the page alongside the old ones until the switch-over
        out[name] = getattr(SB, name)(snap, lab)
    board, why = monday_activity.dataset()   # Cost only (and the board's own counts, for the comparison in the run notes)
    if board is not None:
        out["mkt_activity"] = board
    else:
        notes.append(why)
    events, why = marketing_events.dataset(hub)   # HubSpot marketing events with an event_slug: registrations and attendance
    if events is not None:
        out["act_events"] = events
    else:
        notes.append(why)
    out["svc_churn"] = SB.svc_churn(snap, lab, prev=load_published(workdir, "svc_churn"))
    out["cohort_days"] = SB.cohort_days(snap, lab, today=today)
    out["dq_segment"] = SB.dq_segment(snap, lab, today=today)
    datasets = overlay(workdir, out, names)
    folder = os.path.join(workdir, "gate")
    os.makedirs(folder, exist_ok=True)
    for n, v in datasets.items():
        with open(os.path.join(folder, n + ".json"), "w", encoding="utf-8") as fh:
            json.dump(v, fh, ensure_ascii=False, separators=(",", ":"))
    result = gate.gate(folder, os.path.join(workdir, "published", "_page.json"))
    extra, warns = attribution_checks(hub, snap, out)
    return {"datasets": datasets, "checks": gate.as_checks(result) + extra, "open": notes + warns + unhandled(snap, wrote) + (["page errors: %d" % len(result["page_errors"])] if result.get("page_errors") else [])}


PROSP_PIPE = "1654501563"


def attribution_checks(hub, snap, out):
    """Checks before the attribution datasets are published: (checks that must agree, warnings that only go in the run notes). Counts only, nothing named.
    lead_attr: every lead the snapshot holds has a source category (none blank). prosp_leads: HubSpot's own count of leads in, or created in, the Prospecting pipeline.
    Atlas's own activity figures against the monday board are warnings only: a monday problem must never stop the dashboard being published."""
    checks, warns = [], []
    la = (out.get("lead_attr") or {}).get("leads") or {}
    checks.append({"name": "Leads with a source category in lead_attr (none blank)", "hubspot": len(snap["lead"]), "dashboard": sum(1 for a in la.values() if a.get("c")),
                   "agree": len(snap["lead"]) == sum(1 for a in la.values() if a.get("c"))})
    n_hub = search_total(hub, "leads", [[hs_filter("hs_pipeline", "EQ", PROSP_PIPE)], [hs_filter("original_lead_pipeline", "EQ", PROSP_PIPE)]])
    n_dash = len(out.get("prosp_leads") or [])
    checks.append({"name": "Prospecting pipeline leads in prosp_leads", "hubspot": n_hub, "dashboard": n_dash, "agree": n_hub == n_dash})
    warns += activity.warnings(out.get("lead_attr"), out.get("deal_attr"), out.get("act_events"), out.get("mkt_activity"))   # Atlas's figures against the monday board: notes only, never a block
    warns += activity.cohort_notes(out.get("deal_lead"), out.get("lead_attr"), out.get("act_events"), out.get("mkt_activity"), datetime.now(timezone.utc).date())
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    lo, hi = month_range(month)
    warns += activity.total_warnings(out.get("lead_attr"), out.get("deal_attr"), out.get("act_events"), len(snap["lead"]), search_total(hub, "leads", [[hs_filter("hs_createdate", "GTE", lo), hs_filter("hs_createdate", "LT", hi)]]), month)
    return checks, warns


def pum_models_from_snapshot(pull_path, old, snap, SY, notes):
    """pum_models: n and pum from the product pull. The contracted size is the one on the deal: for each counted company on the model (not Opportunity or Past Customer) the contracted patient list size of its most
    recently closed Closed-won deal; cn = companies with such a deal. Models with no won deals (Freemium, PAYG) use the patient list size."""
    import re
    head, rows = SY._tsv(pull_path)
    got = {r[0]: (int(r[1]), int(float(r[2]))) for r in rows}
    won = {i: d for i, d in snap["deal"].items() if d.get("hs_is_closed_won") == "true"}
    if set(got) != {o["model"] for o in old}:
        raise RuntimeError("the Commercial Models in HubSpot changed: new %d, missing %d (the dashboard needs a decision on each)" % (len(set(got) - {o["model"] for o in old}), len({o["model"] for o in old} - set(got))))
    out = []
    for o in old:
        n, pum = got[o["model"]]
        r = dict(o, n=n, pum=pum)
        value = re.search(r"\(([^()]*)\)\s*$", o["model"]).group(1)
        cpum = cn = 0
        for c in snap["company"].values():
            if c.get("current_subscription") != value or c.get("lifecyclestage") in ("opportunity", "4726262995"):
                continue
            ds = sorted((won[i] for i in (c.get("_assoc") or {}).get("deals", []) if i in won), key=lambda d: d.get("closedate") or "")
            if ds:
                cn += 1
                cpum += int(float(ds[-1].get("contracted_patient_list_size") or 0))
        r["cpum"], r["cn"] = (cpum, cn) if cn else (pum, 0)
        if (r["cpum"], r["cn"]) != (o["cpum"], o["cn"]):
            notes.append("pum_models %s: contracted size %d over %d companies (was %d over %d)" % (o["m"], r["cpum"], r["cn"], o["cpum"], o["cn"]))
        out.append(r)
    return out


def load_published(workdir, name):
    with open(os.path.join(workdir, "published", name + ".json"), encoding="utf-8") as fh:
        return json.load(fh)


KNOWN_LEAD_PIPELINES = {"lead-pipeline-id", "1654501563", "3996662008"}   # MQL, Prospecting, Strategic
KNOWN_DEAL_PIPELINES = {"default", "2298660077", "3784347852"}           # Sales, Conversion (CS), Renewals


def unhandled(snap, wrote):
    """HubSpot records the dashboard has no place for, counted so they are reported and never silently left out."""
    notes = []
    n = sum(1 for l in snap["lead"].values() if l.get("hs_pipeline") not in KNOWN_LEAD_PIPELINES)
    if n:
        notes.append("%d leads are in a lead pipeline the dashboard does not use" % n)
    n = sum(1 for d in snap["deal"].values() if d.get("pipeline") not in KNOWN_DEAL_PIPELINES)
    if n:
        notes.append("%d deals are in a deal pipeline the dashboard does not use" % n)
    if wrote.get("dq_skipped"):
        notes.append("%d contacts with a Sales Qualified date and no deal are at a lifecycle stage the drop-off table has no column for" % wrote["dq_skipped"])
    if wrote.get("strat_no_contact"):
        notes.append("%d Strategic leads have no contact in the snapshot (shown as Unassigned)" % wrote["strat_no_contact"])
    return notes


def overlay(workdir, built, names):
    """Every published dataset with the rebuilt ones laid over it (the dashboard page needs all of them), without the page code."""
    out = {}
    for n in names:
        if n != "_page":
            out[n] = json.load(open(os.path.join(workdir, "published", n + ".json"), encoding="utf-8"))
    out.update(built)
    return out


def aggregate_labels(labels):
    """The two label rules of the aggregate files, both read from HubSpot's own option labels: the first-touch source category as the SQL tool prints it ('Label (value)', the value alone when the two are the same),
    and HubSpot's analytics source as 'Label (CODE)'."""
    cat = labels["options"].get("source_category", {})
    m = {v: "%s (%s)" % (lab, v) for v, lab in labels["options"].get("hs_analytics_source", {}).items()}

    def src(c):
        v = c.get("source_category") or ""
        lab = cat.get(v, v)
        return v if lab == v else "%s (%s)" % (lab, v)
    stl = {v: "%s (%s)" % (lab, v) for v, lab in labels["options"].get("lifecyclestage", {}).items()}
    return {"src": src, "stl": stl, "has": lambda c: m.get(c.get("hs_analytics_source") or "", c.get("hs_analytics_source") or "")}


def lead_enrich(snap, base, labels):
    """{lead id: {camp, lc, ld, fc, fd, jr, cid}} for MQL-pipeline leads the stored datasets do not know yet: their contact's source fields."""
    jr = labels["options"].get("job_role_standardised", {})
    out = {}
    for i, l in snap["lead"].items():
        if i in base["lead_labels"] or "lead-pipeline-id" not in (l.get("original_lead_pipeline"), l.get("hs_pipeline")):   # an MQL lead started in the MQL pipeline or is in it now
            continue
        cid = l.get("hs_primary_contact_id") or next(iter((l.get("_assoc") or {}).get("contacts", [])), "")
        c = snap["contact"].get(str(cid), {})
        out[i] = {"camp": c.get("recent_um_campaign") or "No campaign recorded", "lc": c.get("um_lt_source_category") or "Unassigned", "ld": c.get("um_lt_source_detail_1") or "Unassigned", "fc": c.get("source_category") or "Unassigned",
                  "fd": c.get("um_source_detail_1") or "Unassigned", "jr": jr.get(c.get("job_role_standardised"), c.get("job_role_standardised") or "Unassigned"), "cid": str(cid)}
    return out


def publish_datasets(datasets, target, rest=None):
    """Write the datasets that changed (compared with what is stored) to dashboard_datasets for `target`, bumping each one's version. A dashboard being filled for the first time (the shadow) also gets the page code."""
    rest = rest or Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    stored = {r["name"]: r for r in rest.select_all("dashboard_datasets", "name,version,payload", order="name", params={"dashboard": f"eq.{target}"}, page=20)}
    todo = dict(datasets)
    if target != BASE_DASHBOARD and "_page" not in stored:
        page = rest.select_all("dashboard_datasets", "name,payload", order="name", params={"dashboard": f"eq.{BASE_DASHBOARD}", "name": "eq._page"})
        if page:
            todo["_page"] = page[0]["payload"]
    now = datetime.now(timezone.utc).isoformat()
    rows = [{"dashboard": target, "name": n, "version": (stored[n]["version"] + 1) if n in stored else 1, "payload": v, "updated_at": now}
            for n, v in sorted(todo.items()) if n not in stored or stored[n]["payload"] != v]
    if rows:
        rest.upsert("dashboard_datasets", rows, "dashboard,name", batch=5)
    return len(rows)


__all__ = ["build_datasets", "publish_datasets", "date"]
