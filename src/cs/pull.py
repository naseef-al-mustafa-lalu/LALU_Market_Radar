"""HubSpot -> dashboard_sync_snapshot for the Customer Success dashboard (kinds: report_deal and ops_company from the ops portal; service and
company from the sales portal; meta: labels, pipelines and HubSpot's own counts for the checks).

Report deals: those in every deal pipeline of the ops portal except the Lalu Hub ones (owner rule), created on or after 1 January of the year
before the run (so January can still compare with December). Full run (Mondays, UK): every one, by search windows of creation date that stay
under HubSpot's 10,000-result limit, and the snapshot drops what HubSpot no longer has. Daily run: what changed since the last cut minus an hour;
then the stored count of each pipeline is compared with HubSpot's own total and a pipeline that differs is read again in full.
Services and their companies are few (hundreds) and are read in full every run. So are the CS team's tasks (owned by the members of the HubSpot team
"Customer Success") and the Conversion (CS) pipeline deals, with their contacts' name, email and phone and their companies' names embedded (kinds
cs_task and conv_deal), for the Tasks and Conversion pipeline pages. Counts only in logs."""
import os
from datetime import datetime, timedelta, timezone

from ..hubspot_sync import chunks
from .props import CONV_ENUMS, ENUM_ROLES, SALES, SALES_PILOT_STAGE_LABEL, TASK_ENUMS, resolve_ops
from .work import CONV_PIPELINE, CONV_STAGES

SEARCH_LIMIT = 9500
KIND_OBJ = {"report_deal": "deals", "ops_company": "companies", "service": "0-162", "company": "companies", "cs_task": "tasks", "conv_deal": "deals"}


def _ms(d):
    return int(d.timestamp() * 1000)


def _iso_ms(s):
    return _ms(datetime.fromisoformat(s.replace("Z", "+00:00")))


# ---------------- labels ----------------
def pipelines(hub, obj):
    """({pipeline id: label}, {stage id: 'Stage (Pipeline)'})"""
    d = hub.call("GET", f"/crm/v3/pipelines/{obj}")
    pl, st = {}, {}
    for p in d.get("results", []):
        pl[str(p["id"])] = p["label"]
        for s in p.get("stages", []):
            st[str(s["id"])] = f"{s['label']} ({p['label']})"
    return pl, st


def options(hub, obj, names):
    out = {}
    for n in names:
        d = hub.call("GET", f"/crm/v3/properties/{obj}/{n}")
        out[n] = {str(o["value"]): o["label"] for o in d.get("options", [])}
        if n.startswith("hs_v2_date_entered_") and d.get("label") != SALES_PILOT_STAGE_LABEL:
            raise RuntimeError(f"sales portal: {n} is now labelled {d.get('label')!r}, not the pilot stage date: update src/cs/props.py")
    return out


def owners(hub):
    out, after = {}, None
    while True:
        d = hub.call("GET", "/crm/v3/owners", params={"limit": 500, **({"after": after} if after else {})})
        for o in d.get("results", []):
            out[str(o["id"])] = (" ".join(x for x in (o.get("firstName"), o.get("lastName")) if x) or o.get("email") or str(o["id"])).strip()
        after = (d.get("paging") or {}).get("next", {}).get("after")
        if not after:
            return out


CS_TEAM = "Customer Success"   # the HubSpot team (sales portal) whose members' tasks the Tasks page shows; membership is managed in HubSpot


def task_owners(hub):
    """HubSpot owner ids of the members of the Customer Success team. No such team, or no member, stops the run."""
    out, found, after = [], False, None
    while True:
        d = hub.call("GET", "/crm/v3/owners", params={"limit": 500, **({"after": after} if after else {})})
        for o in d.get("results", []):
            if any(str(tm.get("name", "")).strip() == CS_TEAM for tm in o.get("teams") or []):
                found = True
                out.append(str(o["id"]))
        after = (d.get("paging") or {}).get("next", {}).get("after")
        if not after:
            break
    if not found:
        raise RuntimeError(f"sales portal: no HubSpot owner is on a team named {CS_TEAM!r}; the Tasks page shows that team's tasks")
    return sorted(set(out))


def conv_pipeline(hub):
    """(pipeline id, {stage id: 'Stage (Conversion (CS) Pipeline)'}, {stage label: stage id}) of the Conversion (CS) pipeline (sales portal)."""
    d = hub.call("GET", "/crm/v3/pipelines/deals")
    hits = [p for p in d.get("results", []) if p["label"].strip() == CONV_PIPELINE]
    if len(hits) != 1:
        raise RuntimeError(f"sales portal: {len(hits)} deal pipelines are labelled {CONV_PIPELINE!r}; there must be exactly one")
    p = hits[0]
    ids = {s["label"].strip(): str(s["id"]) for s in p.get("stages", [])}
    miss = [s for s in CONV_STAGES if s not in ids]
    if miss:
        raise RuntimeError(f"sales portal: the {CONV_PIPELINE} has no stage {miss}")
    return str(p["id"]), {str(s["id"]): f"{s['label']} ({p['label']})" for s in p.get("stages", [])}, {s: ids[s] for s in CONV_STAGES}


def embed_people(hub, recs, links, company_links=None):
    """Each record's linked contacts (name, email, phone: practice staff) and, for deals, its companies' names, kept on the record."""
    cids = set().union(*links.values()) if links else set()
    cprops = sorted(SALES["contact"].values())
    people = {str(c["id"]): c.get("properties") or {} for c in batch_read(hub, "contacts", cids, cprops)}
    names = {}
    if company_links:
        coids = set().union(*company_links.values())
        names = {str(c["id"]): (c.get("properties") or {}).get("name") or "" for c in batch_read(hub, "companies", coids, ["name"])}
    rows = []
    for r in recs:
        i = str(r["id"])
        i_, props = keep(r)
        cs = []
        for c in links.get(i, []):
            p = people.get(c, {})
            cs.append({"name": " ".join(x for x in (p.get("firstname"), p.get("lastname")) if x), "email": p.get("email") or "", "phone": p.get("phone") or ""})
        if cs:
            props["_contacts"] = cs
        if company_links is not None and company_links.get(i):
            props["_companies"] = [names.get(c, "") for c in company_links[i] if names.get(c)]
        rows.append((i_, props))
    return rows


def portal_id(hub, fallback=""):
    """The portal's id, for the "Open in HubSpot" links (CS_SALES_PORTAL_ID / CS_OPS_PORTAL_ID if the token may not read account details)."""
    try:
        return str(hub.call("GET", "/account-info/v3/details").get("portalId") or fallback)
    except RuntimeError:
        return fallback


def ops_props(hub_ops):
    lists = {o: hub_ops.call("GET", f"/crm/v3/properties/{o}").get("results", []) for o in ("deals", "companies")}
    return resolve_ops(lists)


# ---------------- reading ----------------
def search(hub, obj, filters, props, sort_prop, lo, hi, key):
    """Records with key in [lo, hi) (epoch ms) and the other filters; a window over the search limit is split in two."""
    flt = filters + [{"propertyName": key, "operator": "GTE", "value": str(lo)}, {"propertyName": key, "operator": "LT", "value": str(hi)}]
    out, after = [], None
    while True:
        body = {"filterGroups": [{"filters": flt}], "properties": props, "limit": 100, "sorts": [{"propertyName": sort_prop, "direction": "ASCENDING"}]}
        if after:
            body["after"] = after
        d = hub.call("POST", f"/crm/v3/objects/{obj}/search", json=body)
        if d.get("total", 0) > SEARCH_LIMIT and hi - lo > 1:
            mid = (lo + hi) // 2
            return search(hub, obj, filters, props, sort_prop, lo, mid, key) + search(hub, obj, filters, props, sort_prop, mid, hi, key)
        out += d.get("results", [])
        after = (d.get("paging") or {}).get("next", {}).get("after")
        if not after:
            return out


def total(hub, obj, filters):
    return int(hub.call("POST", f"/crm/v3/objects/{obj}/search", json={"filterGroups": [{"filters": filters}], "properties": ["hs_object_id"], "limit": 1}).get("total", 0))


def assoc(hub, obj, to, ids):
    out = {}
    for ch in chunks(sorted(ids), 1000):
        d = hub.call("POST", f"/crm/v4/associations/{obj}/{to}/batch/read", json={"inputs": [{"id": i} for i in ch]})
        for r in d.get("results", []):
            out[str(r["from"]["id"])] = list(dict.fromkeys(str(t["toObjectId"]) for t in r.get("to", [])))
    return out


def batch_read(hub, obj, ids, props):
    out = []
    for ch in chunks(sorted(ids), 100):
        out += hub.call("POST", f"/crm/v3/objects/{obj}/batch/read", json={"inputs": [{"id": i} for i in ch], "properties": props}).get("results", [])
    return out


def list_all(hub, obj, props, assoc_to=None):
    after, out = None, []
    while True:
        params = {"limit": 100, "properties": ",".join(props), **({"associations": ",".join(assoc_to)} if assoc_to else {}), **({"after": after} if after else {})}
        d = hub.call("GET", f"/crm/v3/objects/{obj}", params=params)
        out += d.get("results", [])
        after = (d.get("paging") or {}).get("next", {}).get("after")
        if not after:
            return out


# ---------------- snapshot ----------------
def keep(rec, links=None):
    props = {k: v for k, v in (rec.get("properties") or {}).items() if v not in (None, "") and k != "hs_object_id"}
    if links is None and rec.get("associations"):
        links = {a: list(dict.fromkeys(str(x["id"]) for x in v.get("results", []))) for a, v in rec["associations"].items()}
    if links:
        props["_assoc"] = links
    return str(rec["id"]), props


def store(rest, dashboard, kind, rows, run_id, now):
    out = [{"dashboard": dashboard, "kind": kind, "id": i, "props": p, "modified_at": p.get("hs_lastmodifieddate"), "seen_run": run_id, "updated_at": now.isoformat()} for i, p in rows]
    if out:
        rest.upsert("dashboard_sync_snapshot", out, "dashboard,kind,id", batch=300)
    return len(out)


def stored(rest, dashboard, kind, cols="id"):
    return rest.select_all("dashboard_sync_snapshot", cols, order="id", params={"dashboard": f"eq.{dashboard}", "kind": f"eq.{kind}"}, page=1000)


def drop_unseen(rest, dashboard, kind, seen):
    stale = [r["id"] for r in stored(rest, dashboard, kind) if r["id"] not in seen]
    if stale:
        rest.delete_in("dashboard_sync_snapshot", "id", stale, extra={"dashboard": f"eq.{dashboard}", "kind": f"eq.{kind}"})
    return len(stale)


def pull(rest, mode, state, run_id, hub_ops, hub_sales, now=None, guard=None):
    """The `pull` of dashboard_sync.run for dashboard state['dashboard'] ('cs' or 'cs_shadow'). hub_ops / hub_sales are GuardedHub clients
    (guard(props_map) re-wraps the ops one once its properties are resolved)."""
    now = now or datetime.now(timezone.utc)
    dashboard = state.get("dashboard") or "cs_shadow"
    notes, counts = [], {}
    P = ops_props(hub_ops)
    if guard:
        hub_ops = guard(P)
    d_pl, d_st = pipelines(hub_ops, "deals")
    keep_pl = sorted(i for i, label in d_pl.items() if not label.strip().startswith("Lalu Hub"))
    s_pl, s_st = pipelines(hub_sales, "0-162")
    labels = {"deal_stages": d_st, "deal_pipelines": {i: d_pl[i] for i in keep_pl}, "stages": s_st, "pipelines": s_pl,
              "options": {**options(hub_ops, "deals", [P["deal"][r] for r in ENUM_ROLES["deal"]]),
                          **options(hub_sales, "0-162", [SALES["service"][r] for r in ENUM_ROLES["service"]] + [SALES["service"]["pilot_entered"]])},
              "company_options": options(hub_sales, "companies", [SALES["company"][r] for r in ENUM_ROLES["company"]]),
              "owners": owners(hub_sales), "props": P,
              "portals": {"ops": portal_id(hub_ops, os.environ.get("CS_OPS_PORTAL_ID", "")), "sales": portal_id(hub_sales, os.environ.get("CS_SALES_PORTAL_ID", ""))}}
    start = datetime(now.year - 1, 1, 1, tzinfo=timezone.utc)
    deal_props = sorted(set(P["deal"].values()))
    base = [{"propertyName": P["deal"]["pipeline"], "operator": "IN", "values": keep_pl}]
    since = state.get("last_cut")
    full = mode == "full" or not since
    seen = set()
    if full:
        recs = []
        m = start
        while m < now:
            nxt = (m.replace(day=28) + timedelta(days=4)).replace(day=1)
            recs += search(hub_ops, "deals", base, deal_props, P["deal"]["create_date"], _ms(m), _ms(min(nxt, now + timedelta(minutes=1))), P["deal"]["create_date"])
            m = nxt
    else:
        lo = _iso_ms(since) - 3600 * 1000
        recs = search(hub_ops, "deals", base + [{"propertyName": P["deal"]["create_date"], "operator": "GTE", "value": str(_ms(start))}], deal_props,
                      P["deal"]["modified"], lo, _ms(now) + 1, P["deal"]["modified"])
    links = assoc(hub_ops, "deals", "companies", {str(r["id"]) for r in recs})
    rows = [keep(r, {"companies": links.get(str(r["id"]), [])}) for r in recs]
    seen |= {i for i, _ in rows}
    counts["report_deal"] = store(rest, dashboard, "report_deal", rows, run_id, now)
    # HubSpot's own count per pipeline (the checks compare it with the snapshot); a daily run that disagrees reads that pipeline again in full
    totals = {pid: total(hub_ops, "deals", [{"propertyName": P["deal"]["pipeline"], "operator": "EQ", "value": pid}, {"propertyName": P["deal"]["create_date"], "operator": "GTE", "value": str(_ms(start))}]) for pid in keep_pl}
    if full:
        removed = drop_unseen(rest, dashboard, "report_deal", seen)
        if removed:
            notes.append(f"{removed} report deals no longer in HubSpot (or outside the window) removed from the snapshot")
    else:
        have = {}
        for r in stored(rest, dashboard, "report_deal", "id,props"):
            pid = (r["props"] or {}).get(P["deal"]["pipeline"])
            have[pid] = have.get(pid, 0) + 1
        for pid in keep_pl:
            if have.get(pid, 0) != totals[pid]:
                again = search(hub_ops, "deals", [{"propertyName": P["deal"]["pipeline"], "operator": "EQ", "value": pid}], deal_props, P["deal"]["create_date"], _ms(start), _ms(now) + 1, P["deal"]["create_date"])
                ln = assoc(hub_ops, "deals", "companies", {str(r["id"]) for r in again})
                rr = [keep(r, {"companies": ln.get(str(r["id"]), [])}) for r in again]
                store(rest, dashboard, "report_deal", rr, run_id, now)
                ids = {i for i, _ in rr}
                gone = [r["id"] for r in stored(rest, dashboard, "report_deal", "id,props") if (r["props"] or {}).get(P["deal"]["pipeline"]) == pid and r["id"] not in ids]
                if gone:
                    rest.delete_in("dashboard_sync_snapshot", "id", gone, extra={"dashboard": f"eq.{dashboard}", "kind": "eq.report_deal"})
                notes.append(f"pipeline {labels['deal_pipelines'][pid]}: the snapshot's count differed from HubSpot's, so it was read again ({len(gone)} removed)")
    # the companies of every stored report deal (practices): read again each run, they are few
    co_ids = set()
    for r in stored(rest, dashboard, "report_deal", "id,props"):
        co_ids |= set(((r["props"] or {}).get("_assoc") or {}).get("companies") or [])
    co = batch_read(hub_ops, "companies", co_ids, sorted(set(P["company"].values())))
    counts["ops_company"] = store(rest, dashboard, "ops_company", [keep(c) for c in co], run_id, now)
    drop_unseen(rest, dashboard, "ops_company", {str(c["id"]) for c in co})
    # services and the sales companies: all of them, every run
    sv = list_all(hub_sales, "0-162", sorted(set(SALES["service"].values())), ["companies"])
    counts["service"] = store(rest, dashboard, "service", [keep(r) for r in sv], run_id, now)
    drop_unseen(rest, dashboard, "service", {str(r["id"]) for r in sv})
    sc_ids = set()
    for r in sv:
        sc_ids |= {str(x["id"]) for x in ((r.get("associations") or {}).get("companies") or {}).get("results", [])}
    cprops = sorted(set(SALES["company"].values()))
    modelled = search(hub_sales, "companies", [{"propertyName": SALES["company"]["commercial_model"], "operator": "HAS_PROPERTY"}], cprops, "hs_lastmodifieddate", 0, _ms(now) + 1, "hs_lastmodifieddate")
    sc = {str(c["id"]): c for c in batch_read(hub_sales, "companies", sc_ids, cprops)}
    sc.update({str(c["id"]): c for c in modelled})
    counts["company"] = store(rest, dashboard, "company", [keep(c) for c in sc.values()], run_id, now)
    drop_unseen(rest, dashboard, "company", set(sc))
    # the CS team's tasks and the Conversion (CS) pipeline (sales portal): read in full every run
    owner_ids = task_owners(hub_sales)
    tflt = [{"propertyName": SALES["task"]["owner"], "operator": "IN", "values": owner_ids}]
    tk = search(hub_sales, "tasks", tflt, sorted(set(SALES["task"].values())), "hs_createdate", 0, _ms(now) + 1, "hs_createdate")
    rows = embed_people(hub_sales, tk, assoc(hub_sales, "tasks", "contacts", {str(r["id"]) for r in tk}))
    counts["cs_task"] = store(rest, dashboard, "cs_task", rows, run_id, now)
    drop_unseen(rest, dashboard, "cs_task", {i for i, _ in rows})
    conv_id, conv_stages, conv_ids = conv_pipeline(hub_sales)
    stage_props = [f"hs_v2_{k}_{sid}" for sid in conv_ids.values() for k in ("date_entered", "cumulative_time_in")]
    if hasattr(hub_sales, "allow_stage_props"):
        hub_sales.allow_stage_props(stage_props)
    cflt = [{"propertyName": "pipeline", "operator": "EQ", "value": conv_id}]
    cv = search(hub_sales, "deals", cflt, sorted(set(SALES["conv_deal"].values()) | set(stage_props)), "createdate", 0, _ms(now) + 1, "createdate")
    ids = {str(r["id"]) for r in cv}
    rows = embed_people(hub_sales, cv, assoc(hub_sales, "deals", "contacts", ids), assoc(hub_sales, "deals", "companies", ids))
    counts["conv_deal"] = store(rest, dashboard, "conv_deal", rows, run_id, now)
    drop_unseen(rest, dashboard, "conv_deal", {i for i, _ in rows})
    labels.update({"task_options": options(hub_sales, "tasks", TASK_ENUMS), "conv_options": options(hub_sales, "deals", CONV_ENUMS),
                   "conv_stages": conv_stages, "conv_stage_ids": conv_ids})
    controls = {"cs_tasks": total(hub_sales, "tasks", tflt), "conv_deals": total(hub_sales, "deals", cflt),
                "deals_by_pipeline": totals, "services": total(hub_sales, "0-162", []),
                "companies_with_model": total(hub_sales, "companies", [{"propertyName": SALES["company"]["commercial_model"], "operator": "HAS_PROPERTY"}]),
                "window_start": start.date().isoformat(), "taken_at": now.isoformat()}
    store(rest, dashboard, "meta", [("labels", labels), ("controls", controls)], run_id, now)
    counts["api_calls"] = getattr(hub_ops, "calls", 0) + getattr(hub_sales, "calls", 0)
    return {"records": counts, "cut": now.isoformat(), "notes": notes}
