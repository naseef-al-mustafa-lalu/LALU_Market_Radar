"""HubSpot -> dashboard_sync_snapshot for the Customer Success dashboard (kinds: report_deal and ops_company from the ops portal; service and
company from the sales portal; meta: labels, pipelines and HubSpot's own counts for the checks).

Report deals: those in the six fixed ReportSure pipelines of the ops portal (CS_PIPELINES; nothing else is read or stored), created in the last 13 months (from the first day of the month 12 months back), plus every report still in progress whatever its age (read separately each run). Full run (Mondays, UK): every one, by search windows of creation date that stay
under HubSpot's 10,000-result limit, and the snapshot drops what HubSpot no longer has. Daily run: what changed since the last cut minus an hour;
then the stored count of each pipeline is compared with HubSpot's own total and a pipeline that differs is reconciled by creation month: only the months whose counts differ are compared by ID
(IDs only; details are fetched just for deals the copy lacks), with a call budget and one attempt per run. The Monday full run is the weekly safety net.
Services and their companies are few (hundreds) and are read in full every run. So are the CS team's tasks (owned by the members of the HubSpot team
"Customer Success") and the Conversion (CS) pipeline deals, with their contacts' name, email and phone and their companies' names embedded (kinds
cs_task and conv_deal), for the Tasks and Conversion pipeline pages. Counts only in logs."""
import bisect
import os
import time
from datetime import datetime, timedelta, timezone

from ..hubspot_sync import chunks
from ..snapshot_write import changed_only
from .rules import bucket, pipeline as stage_pipeline
from .props import CONV_ENUMS, CS_PIPELINES, ENUM_ROLES, MERGED_CLOSED, SALES, SALES_PILOT_STAGE_LABEL, TASK_ENUMS, resolve_ops
from .work import CONV_PIPELINE, CONV_STAGES

SEARCH_LIMIT = 9500
LEAF_MAX = 300         # a creation range with this many deals or fewer is compared by IDs (about 3 light calls), not split further
CALL_BUDGET = 400      # HubSpot calls one run may spend reconciling report deals, all pipelines together
LAG_WAIT = 120         # seconds to wait, once per run, before one recount when nothing explained a difference (HubSpot's search counts can lag a few minutes)
HOUR = 3600 * 1000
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
    """(pipeline id, {stage id: 'Stage (Conversion (CS) Pipeline)'}, {stage label: stage id}, [stage labels in HubSpot's display order]) of the Conversion (CS) pipeline (sales portal)."""
    d = hub.call("GET", "/crm/v3/pipelines/deals")
    hits = [p for p in d.get("results", []) if p["label"].strip() == CONV_PIPELINE]
    if len(hits) != 1:
        raise RuntimeError(f"sales portal: {len(hits)} deal pipelines are labelled {CONV_PIPELINE!r}; there must be exactly one")
    p = hits[0]
    ids = {s["label"].strip(): str(s["id"]) for s in p.get("stages", [])}
    miss = [s for s in CONV_STAGES if s not in ids]
    if miss:
        raise RuntimeError(f"sales portal: the {CONV_PIPELINE} has no stage {miss}")
    order = [s["label"].strip() for s in sorted(p.get("stages", []), key=lambda s: (int(s.get("displayOrder", 0)), str(s["id"])))]   # the order of the stages in HubSpot (the stored stage object loses it)
    return str(p["id"]), {str(s["id"]): f"{s['label']} ({p['label']})" for s in p.get("stages", [])}, {s: ids[s] for s in CONV_STAGES}, order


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
            cs.append({"id": c, "name": " ".join(x for x in (p.get("firstname"), p.get("lastname")) if x), "email": p.get("email") or "", "phone": p.get("phone") or "", "company": p.get("company") or ""})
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


def search_filter(hub, obj, filters, props):
    """Every record that matches the filters (no date window): used for a short list, here the companies at Merged/Closed."""
    out, after = [], None
    while True:
        body = {"filterGroups": [{"filters": filters}], "properties": props, "limit": 100}
        if after:
            body["after"] = after
        d = hub.call("POST", f"/crm/v3/objects/{obj}/search", json=body)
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


def primary_company(hub, contact_ids):
    """{contact ID: its primary company ID} (the association labelled Primary, type 1); a contact with no primary company is left out."""
    out = {}
    for ch in chunks(sorted(contact_ids), 1000):
        d = hub.call("POST", "/crm/v4/associations/contacts/companies/batch/read", json={"inputs": [{"id": i} for i in ch]})
        for r in d.get("results", []):
            for to in r.get("to", []):
                if any(a.get("typeId") == 1 for a in to.get("associationTypes", [])):
                    out[str(r["from"]["id"])] = str(to["toObjectId"])
                    break
    return out


TASK_ROUTES = ("company", "service", "deal", "contact")   # the order a task is linked to a practice: its company, else its service's company, else its deal's company, else its contact's primary company


def task_routes(hub, task_ids, task_contacts=None):
    """{task ID: {route: [practice codes as recorded in HubSpot]}} for the CS tasks. The codes are the sales-portal company's partner organisation code; no name is ever matched."""
    ids = {str(i) for i in task_ids}
    t_comp, t_svc, t_deal = assoc(hub, "tasks", "companies", ids), assoc(hub, "tasks", "0-162", ids), assoc(hub, "tasks", "deals", ids)
    t_con = task_contacts if task_contacts is not None else assoc(hub, "tasks", "contacts", ids)
    s_comp = assoc(hub, "0-162", "companies", set().union(*t_svc.values()) if t_svc else set())
    d_comp = assoc(hub, "deals", "companies", set().union(*t_deal.values()) if t_deal else set())
    p_comp = primary_company(hub, set().union(*t_con.values()) if t_con else set())
    via = {"company": lambda i: t_comp.get(i, []), "service": lambda i: [c for s in t_svc.get(i, []) for c in s_comp.get(s, [])],
           "deal": lambda i: [c for d in t_deal.get(i, []) for c in d_comp.get(d, [])], "contact": lambda i: [p_comp[c] for c in t_con.get(i, []) if c in p_comp]}
    cos = {c for i in ids for r in TASK_ROUTES for c in via[r](i)}
    code = {str(c["id"]): ((c.get("properties") or {}).get(SALES["company"]["practice_code"]) or "").strip() for c in batch_read(hub, "companies", cos, [SALES["company"]["practice_code"]])}
    return {i: {r: sorted({code[c] for c in via[r](i) if code.get(c)}) for r in TASK_ROUTES} for i in ids}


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


def newest_by_id(records):
    """One record per id: the one with the latest HubSpot modified date (a record repeated by paged search is the same record read at two moments); on a tie, or with no date, the one that came last."""
    best = {}
    for r in records:
        i = str(r["id"])
        if i not in best or str((r.get("properties") or {}).get("hs_lastmodifieddate") or "") >= str((best[i].get("properties") or {}).get("hs_lastmodifieddate") or ""):
            best[i] = r
    return list(best.values())


def store(rest, dashboard, kind, rows, run_id, now):
    # a record can come back twice from HubSpot's paged search when it is changed while the pages are read; Postgres refuses one upsert that names a row twice, so the copy of each id with the latest modified date is kept
    newest = {}
    for i, p in rows:   # the copy with the latest HubSpot modified date; on a tie (or no date) the one that came last
        old = newest.get(i)
        if old is None or str(p.get("hs_lastmodifieddate") or "") >= str(old[1].get("hs_lastmodifieddate") or ""):
            newest[i] = (i, p)
    rows = list(newest.values())
    out = [{"dashboard": dashboard, "kind": kind, "id": i, "props": p, "modified_at": p.get("hs_lastmodifieddate"), "seen_run": run_id, "updated_at": now.isoformat()} for i, p in rows]
    written = changed_only(rest, dashboard, kind, out)   # a row that has not changed is not written again (disk IO)
    if written:
        rest.upsert("dashboard_sync_snapshot", written, "dashboard,kind,id", batch=300)
    return len(out)


def stored(rest, dashboard, kind, cols="id"):
    return rest.select_keyset("dashboard_sync_snapshot", cols, key="id", params={"dashboard": f"eq.{dashboard}", "kind": f"eq.{kind}"}, page=1000)


def stored_slim(rest, dashboard, P):
    """The stored report deals' id, pipeline, creation date and linked companies only (pulled out of the saved record by the database), a tenth of the volume of reading every saved field."""
    d = P["deal"]
    cols = f"id,pipe:props->>{d['pipeline']},created:props->>{d['create_date']},companies:props->_assoc->companies"
    return [{"id": r["id"], "pipe": r.get("pipe"), "created": r.get("created"), "companies": r.get("companies") or []} for r in stored(rest, dashboard, "report_deal", cols)]


def drop_unseen(rest, dashboard, kind, seen):
    stale = [r["id"] for r in stored(rest, dashboard, kind) if r["id"] not in seen]
    if stale:
        rest.delete_in("dashboard_sync_snapshot", "id", stale, extra={"dashboard": f"eq.{dashboard}", "kind": f"eq.{kind}"})
    return len(stale)


# ---------------- reconciling the stored report deals with HubSpot, by creation month ----------------
def merged_away(records, key="hs_merged_object_ids"):
    """The IDs of records merged into the given (changed) records, from their merged-IDs property (semicolon-separated): they no longer exist in HubSpot."""
    out = set()
    for rec in records:
        for i in str((rec.get("properties") or {}).get(key) or "").replace(",", ";").split(";"):
            i = i.strip()
            if i.isdigit() and i != str(rec["id"]):
                out.add(i)
    return out


def drop_merged(rest, dashboard, recs, key, per_pipeline):
    """Report deals merged into a deal that changed are removed from the snapshot (and from `per_pipeline`, {pipeline: {id: created ms}}) now, without a re-read. Returns the IDs removed."""
    stored_ids = set().union(*[set(d) for d in per_pipeline.values()]) if per_pipeline else set()
    gone = sorted(merged_away(recs, key) & stored_ids)
    if gone:
        rest.delete_in("dashboard_sync_snapshot", "id", gone, extra={"dashboard": f"eq.{dashboard}", "kind": "eq.report_deal"})
        for d in per_pipeline.values():
            for i in gone:
                d.pop(i, None)
    return gone


class BudgetExceeded(Exception):
    pass


class Budget:
    """Counts the HubSpot calls made through it and refuses the one after the limit."""

    def __init__(self, hub, limit):
        self.hub, self.limit, self.used = hub, limit, 0

    def call(self, method, path, **kw):
        if self.used >= self.limit:
            raise BudgetExceeded()
        self.used += 1
        return self.hub.call(method, path, **kw)


def month_edges(start, end_ms):
    """[(lo, hi)] in epoch ms, one per calendar month from `start` (UTC) up to end_ms (the last one ends at end_ms)."""
    out, m = [], start
    while _ms(m) < end_ms:
        nxt = (m.replace(day=28) + timedelta(days=4)).replace(day=1)
        out.append((_ms(m), min(_ms(nxt), end_ms)))
        m = nxt
    return out


class StoredCopy:
    """The stored deals of one pipeline: id -> creation time (ms), with counts per creation range."""

    def __init__(self, items):
        self.ms = dict(items)
        self._sorted = None

    def count(self, lo, hi):
        if self._sorted is None:
            self._sorted = sorted(self.ms.values())
        return bisect.bisect_left(self._sorted, hi) - bisect.bisect_left(self._sorted, lo)

    def ids(self, lo, hi):
        return {i for i, t in self.ms.items() if lo <= t < hi}

    def add(self, i, t):
        self.ms[i], self._sorted = t, None

    def remove(self, i):
        self.ms.pop(i, None)
        self._sorted = None


def reconcile_pipeline(rest, hub, dashboard, P, pid, copy, start, end_ms, deal_props, run_id, now, waited, sleep=time.sleep):
    """Bring the stored deals of one pipeline in step with HubSpot without reading the pipeline again: compare HubSpot's count with the stored count for each creation month
    (one call each), split a differing month in halves by count until a range is small, then compare that range's IDs (IDs only) and fetch details only for the deals the
    copy is missing; stored deals HubSpot no longer returns are removed. One attempt per run: the only repeat is a single recount after a short wait when the IDs explained
    nothing (search counts lag). Returns a summary dict; stops quietly when the budget is spent."""
    cd, pl = P["deal"]["create_date"], P["deal"]["pipeline"]
    flt = [{"propertyName": pl, "operator": "EQ", "value": pid}]
    res = {"months": [], "added": 0, "removed": 0, "stopped": False, "final": None, "waited": False}

    def hs_count(lo, hi):
        return total(hub, "deals", flt + [{"propertyName": cd, "operator": "GTE", "value": str(lo)}, {"propertyName": cd, "operator": "LT", "value": str(hi)}])

    def compare_ids(lo, hi):
        listed = {str(r["id"]): _iso_ms(r["properties"][cd]) for r in search(hub, "deals", flt, [cd], cd, lo, hi, cd)}
        have = copy.ids(lo, hi)
        stale = sorted(have - set(listed))
        missing = sorted(set(listed) - have)
        if stale:
            rest.delete_in("dashboard_sync_snapshot", "id", stale, extra={"dashboard": f"eq.{dashboard}", "kind": "eq.report_deal"})
            for i in stale:
                copy.remove(i)
        if missing:
            recs = batch_read(hub, "deals", missing, deal_props)
            links = assoc(hub, "deals", "companies", {str(r["id"]) for r in recs})
            store(rest, dashboard, "report_deal", [keep(r, {"companies": links.get(str(r["id"]), [])}) for r in recs], run_id, now)
            for r in recs:
                copy.add(str(r["id"]), listed.get(str(r["id"])) or _iso_ms(r["properties"][cd]))
        res["added"] += len(missing)
        res["removed"] += len(stale)

    def narrow(lo, hi, hs_n, st_n):
        if hs_n == st_n:
            return
        if hs_n <= LEAF_MAX or hi - lo <= HOUR:
            compare_ids(lo, hi)
            return
        mid = (lo + hi) // 2
        left = hs_count(lo, mid)
        narrow(lo, mid, left, copy.count(lo, mid))
        narrow(mid, hi, hs_n - left, copy.count(mid, hi))

    def one_pass():
        differing = []
        for lo, hi in month_edges(start, end_ms):
            hs_n, st_n = hs_count(lo, hi), copy.count(lo, hi)
            if hs_n != st_n:
                differing.append((abs(hs_n - st_n), lo, hi, hs_n, st_n))
        for _, lo, hi, hs_n, st_n in sorted(differing):   # the smallest differences first: a spent budget leaves the largest for the next run
            res["months"].append(datetime.fromtimestamp(lo / 1000, timezone.utc).strftime("%Y-%m"))
            narrow(lo, hi, hs_n, st_n)

    try:
        before = res["added"] + res["removed"]
        one_pass()
        res["final"] = (hs_count(start_ms := _ms(start), end_ms), len(copy.ms))
        if res["final"][0] != res["final"][1] and res["added"] + res["removed"] == before and not waited:
            waited.append(pid)   # one wait per run, whichever pipeline needs it first
            res["waited"] = True
            sleep(LAG_WAIT)
            one_pass()
            res["final"] = (hs_count(start_ms, end_ms), len(copy.ms))
    except BudgetExceeded:
        res["stopped"] = True
    return res


def window_start(now):
    """The first day (UTC) of the month 12 months before the current one: 13 months in all, always more than the year to date and the previous month the figures use."""
    y, m = now.year, now.month - 12
    if m <= 0:
        y, m = y - 1, m + 12
    return datetime(y, m, 1, tzinfo=timezone.utc)


def open_stage_ids(d_st, d_pl, keep_pl):
    """The stage ids of the kept pipelines whose reports are 'in progress' by the rules sheet (stage labels read 'Stage (Pipeline)')."""
    names = {d_pl[i].strip() for i in keep_pl}
    return sorted(sid for sid, label in d_st.items() if stage_pipeline(label) in names and bucket(label, stage_pipeline(label)) == "in_progress")


def read_open_old(hub, P, keep_pl, open_ids, deal_props, start_ms):
    """Report deals still in progress that were created BEFORE the window: an old report can still be open, so the window must not hide it. Read in full every run (a few hundred deals);
    the stage list goes in groups of 100 because HubSpot's IN filter takes at most 100 values."""
    base = [{"propertyName": P["deal"]["pipeline"], "operator": "IN", "values": keep_pl}]
    out = []
    for ch in chunks(open_ids, 100):
        out += search(hub, "deals", base + [{"propertyName": P["deal"]["stage"], "operator": "IN", "values": ch}], deal_props, P["deal"]["create_date"], 0, start_ms, P["deal"]["create_date"])
    return out


def pull(rest, mode, state, run_id, hub_ops, hub_sales, now=None, guard=None):
    """The `pull` of dashboard_sync.run for dashboard state['dashboard'] ('cs'). hub_ops / hub_sales are GuardedHub clients
    (guard(props_map) re-wraps the ops one once its properties are resolved)."""
    now = now or datetime.now(timezone.utc)
    dashboard = state.get("dashboard") or "cs"
    notes, counts = [], {}
    steps, mark = [], [time.monotonic(), 0]

    def lap(name):
        """Time and HubSpot calls (both portals) since the previous lap, logged at the end (counts and seconds only)."""
        calls = getattr(hub_ops, "calls", 0) + getattr(hub_sales, "calls", 0)
        steps.append(f"{name} {time.monotonic() - mark[0]:.0f}s/{calls - mark[1]} calls")
        mark[0], mark[1] = time.monotonic(), calls
    P = ops_props(hub_ops)
    if guard:
        hub_ops = guard(P)
    d_pl, d_st = pipelines(hub_ops, "deals")
    missing = sorted(i for i in CS_PIPELINES if i not in d_pl)
    if missing:
        raise RuntimeError(f"{len(missing)} of the {len(CS_PIPELINES)} Customer Success pipelines are not in the HubSpot account any more (ids {', '.join(missing)}); stop and update Atlas before syncing")
    keep_pl = sorted(CS_PIPELINES)
    renamed = [f"{i} is now '{d_pl[i].strip()}', expected '{CS_PIPELINES[i]}'" for i in keep_pl if d_pl[i].strip() != CS_PIPELINES[i]]
    if renamed:   # the stage rules recognise Credit notes, Finance and High Priority by name: a renamed pipeline would be counted as ordinary reports and change revenue, so the run stops like a missing one
        raise RuntimeError(f"{len(renamed)} Customer Success pipeline(s) renamed in HubSpot ({'; '.join(renamed)}); stop and update Atlas before syncing")
    s_pl, s_st = pipelines(hub_sales, "0-162")
    labels = {"deal_stages": d_st, "deal_pipelines": {i: d_pl[i] for i in keep_pl}, "stages": s_st, "pipelines": s_pl,
              "options": {**options(hub_ops, "deals", [P["deal"][r] for r in ENUM_ROLES["deal"]]),
                          **options(hub_sales, "0-162", [SALES["service"][r] for r in ENUM_ROLES["service"]] + [SALES["service"]["pilot_entered"]])},
              "company_options": options(hub_sales, "companies", [SALES["company"][r] for r in ENUM_ROLES["company"]]),
              "owners": owners(hub_sales), "props": P,
              "portals": {"ops": portal_id(hub_ops, os.environ.get("CS_OPS_PORTAL_ID", "")), "sales": portal_id(hub_sales, os.environ.get("CS_SALES_PORTAL_ID", ""))}}
    lap("labels")
    start = window_start(now)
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
    # reports older than the window that are still in progress: read in full every run (they are not counted against HubSpot's window totals)
    open_stages = open_stage_ids(d_st, d_pl, keep_pl)
    open_old = read_open_old(hub_ops, P, keep_pl, open_stages, deal_props, _ms(start))
    open_old_total = sum(total(hub_ops, "deals", [{"propertyName": P["deal"]["pipeline"], "operator": "IN", "values": keep_pl}, {"propertyName": P["deal"]["stage"], "operator": "IN", "values": ch},
                                                  {"propertyName": P["deal"]["create_date"], "operator": "LT", "value": str(_ms(start))}]) for ch in chunks(open_stages, 100))
    if open_old_total != len(open_old):
        notes.append(f"older open report deals: read {len(open_old):,} but HubSpot counts {open_old_total:,} (search lag; the next run reads them again)")
    open_ids = {str(r["id"]) for r in open_old}
    recs = newest_by_id(recs + open_old)   # one copy of each record (paged search can repeat one that changed meanwhile)
    lap("report deals read")
    links = assoc(hub_ops, "deals", "companies", {str(r["id"]) for r in recs})
    rows = [keep(r, {"companies": links.get(str(r["id"]), [])}) for r in recs]
    seen |= {i for i, _ in rows}
    counts["report_deal"] = store(rest, dashboard, "report_deal", rows, run_id, now)
    # HubSpot's own count per pipeline (the checks compare it with the snapshot); a daily run that disagrees reads that pipeline again in full
    totals = {pid: total(hub_ops, "deals", [{"propertyName": P["deal"]["pipeline"], "operator": "EQ", "value": pid}, {"propertyName": P["deal"]["create_date"], "operator": "GTE", "value": str(_ms(start))}]) for pid in keep_pl}
    lap("store, totals")
    if full:
        removed = drop_unseen(rest, dashboard, "report_deal", seen)
        if removed:
            notes.append(f"{removed} report deals no longer in HubSpot (or outside the window and no longer in progress) removed from the snapshot")
    # both modes: stored deals from before the window are dropped, merges removed, and each pipeline's count is checked against HubSpot's and reconciled by ID
    # stored deals from before the window (it moves on 1 January) are dropped now, and never counted
    start_ms, end_ms = _ms(start), _ms(now) + 60000
    per_pipeline, old, gone = {}, [], []
    for r in stored_slim(rest, dashboard, P):
        t = _iso_ms(r["created"]) if r["created"] else None
        if r["pipe"] not in CS_PIPELINES:
            gone.append(r["id"])   # a pipeline that is not Customer Success's (read by an earlier version): out of the copy
        elif t is not None and t < start_ms:
            if str(r["id"]) not in open_ids:
                old.append(r["id"])
        else:
            per_pipeline.setdefault(r["pipe"], {})[r["id"]] = t if t is not None else end_ms
    lap("first stored read (counts)")
    if gone:
        rest.delete_in("dashboard_sync_snapshot", "id", gone, extra={"dashboard": f"eq.{dashboard}", "kind": "eq.report_deal"})
        notes.append(f"{len(gone)} report deals of pipelines that are not Customer Success's removed from the snapshot")
    if old:
        rest.delete_in("dashboard_sync_snapshot", "id", old, extra={"dashboard": f"eq.{dashboard}", "kind": "eq.report_deal"})
        notes.append(f"{len(old)} report deals created before {start.date().isoformat()} (outside the window and no longer in progress) removed from the snapshot")
    merged = drop_merged(rest, dashboard, recs, P["deal"]["merged"], per_pipeline)   # merges first: they are seen on the surviving deal
    if merged:
        notes.append(f"{len(merged)} report deals merged away in HubSpot removed from the snapshot (from hs_merged_object_ids)")
    budget, waited = Budget(hub_ops, CALL_BUDGET), []
    for pid in keep_pl:
        copy = StoredCopy(per_pipeline.get(pid, {}).items())
        if len(copy.ms) == totals[pid]:
            continue
        name = labels["deal_pipelines"][pid]
        res = reconcile_pipeline(rest, budget, dashboard, P, pid, copy, start, end_ms, deal_props, run_id, now, waited)
        where = ", ".join(res["months"]) or "no month"
        if res["final"]:
            totals[pid] = res["final"][0]   # HubSpot's count up to this run's cut-off: a deal created while the run was reading belongs to the next run
        if res["stopped"]:
            notes.append(f"pipeline {name}: the snapshot's count differed from HubSpot's; the {CALL_BUDGET}-call budget was spent while reconciling (months {where}: {res['added']} added, {res['removed']} removed so far), the rest waits for the next run")
        elif res["final"] and res["final"][0] != res["final"][1]:
            notes.append(f"pipeline {name}: still differs after reconciling months {where} (HubSpot {res['final'][0]:,}, snapshot {res['final'][1]:,}; {res['added']} added, {res['removed']} removed" + ("; waited once for HubSpot's counts to settle" if res["waited"] else "") + ")")
        else:
            notes.append(f"pipeline {name}: the snapshot's count differed from HubSpot's; reconciled months {where} by ID ({res['added']} added, {res['removed']} removed, {budget.used} HubSpot calls so far)")
    lap("merges, reconcile")
    # the companies of every stored report deal (practices): read again each run, they are few
    co_ids = set()
    for r in stored_slim(rest, dashboard, P):
        co_ids |= set(r["companies"])
    lap("second stored read (company ids)")
    co = batch_read(hub_ops, "companies", co_ids, sorted(set(P["company"].values())))
    counts["ops_company"] = store(rest, dashboard, "ops_company", [keep(c) for c in co], run_id, now)
    drop_unseen(rest, dashboard, "ops_company", {str(c["id"]) for c in co})
    lap("practice companies read, store")
    # services and the sales companies: all of them, every run
    sv = list_all(hub_sales, "0-162", sorted(set(SALES["service"].values())), ["companies", "contacts"])
    s_links = {str(r["id"]): [str(x["id"]) for x in ((r.get("associations") or {}).get("contacts") or {}).get("results", [])] for r in sv}
    counts["service"] = store(rest, dashboard, "service", embed_people(hub_sales, sv, s_links), run_id, now)   # each service keeps its contacts (name, email, the free-text company name): Data quality compares that name with the linked practice
    drop_unseen(rest, dashboard, "service", {str(r["id"]) for r in sv})
    sc_ids = set()
    for r in sv:
        sc_ids |= {str(x["id"]) for x in ((r.get("associations") or {}).get("companies") or {}).get("results", [])}
    cprops = sorted(set(SALES["company"].values()))
    modelled = search(hub_sales, "companies", [{"propertyName": SALES["company"]["commercial_model"], "operator": "HAS_PROPERTY"}], cprops, "hs_lastmodifieddate", 0, _ms(now) + 1, "hs_lastmodifieddate")
    sc = {str(c["id"]): c for c in batch_read(hub_sales, "companies", sc_ids, cprops)}
    sc.update({str(c["id"]): c for c in modelled})
    sc.update({str(c["id"]): c for c in search_filter(hub_sales, "companies", [{"propertyName": SALES["company"]["lifecycle"], "operator": "EQ", "value": MERGED_CLOSED}], cprops)})   # companies at Merged/Closed (a practice that merged or closed keeps its own reports and profile)
    counts["company"] = store(rest, dashboard, "company", [keep(c) for c in sc.values()], run_id, now)
    drop_unseen(rest, dashboard, "company", set(sc))
    lap("services, sales companies")
    # the CS team's tasks and the Conversion (CS) pipeline (sales portal): read in full every run
    owner_ids = task_owners(hub_sales)
    tflt = [{"propertyName": SALES["task"]["owner"], "operator": "IN", "values": owner_ids}]
    tk = search(hub_sales, "tasks", tflt, sorted(set(SALES["task"].values())), "hs_createdate", 0, _ms(now) + 1, "hs_createdate")
    tids = {str(r["id"]) for r in tk}
    t_con = assoc(hub_sales, "tasks", "contacts", tids)
    routes = task_routes(hub_sales, tids, t_con)
    rows = embed_people(hub_sales, tk, t_con)
    for i, p in rows:
        p["_routes"] = routes.get(str(i), {})   # how the task reaches a practice (see TASK_ROUTES)
    counts["cs_task"] = store(rest, dashboard, "cs_task", rows, run_id, now)
    drop_unseen(rest, dashboard, "cs_task", {i for i, _ in rows})
    conv_id, conv_stages, conv_ids, conv_order = conv_pipeline(hub_sales)
    stage_props = [f"hs_v2_{k}_{sid}" for sid in conv_ids.values() for k in ("date_entered", "cumulative_time_in")]
    if hasattr(hub_sales, "allow_stage_props"):
        hub_sales.allow_stage_props(stage_props)
    cflt = [{"propertyName": "pipeline", "operator": "EQ", "value": conv_id}]
    cv = search(hub_sales, "deals", cflt, sorted(set(SALES["conv_deal"].values()) | set(stage_props)), "createdate", 0, _ms(now) + 1, "createdate")
    ids = {str(r["id"]) for r in cv}
    rows = embed_people(hub_sales, cv, assoc(hub_sales, "deals", "contacts", ids), assoc(hub_sales, "deals", "companies", ids))
    counts["conv_deal"] = store(rest, dashboard, "conv_deal", rows, run_id, now)
    drop_unseen(rest, dashboard, "conv_deal", {i for i, _ in rows})
    lap("tasks, conversion")
    labels.update({"task_options": options(hub_sales, "tasks", TASK_ENUMS), "conv_options": options(hub_sales, "deals", CONV_ENUMS),
                   "conv_stages": conv_stages, "conv_stage_ids": conv_ids, "conv_stage_order": conv_order})
    controls = {"cs_tasks": total(hub_sales, "tasks", tflt), "conv_deals": total(hub_sales, "deals", cflt),
                "deals_by_pipeline": totals, "services": total(hub_sales, "0-162", []),
                "companies_with_model": total(hub_sales, "companies", [{"propertyName": SALES["company"]["commercial_model"], "operator": "HAS_PROPERTY"}]),
                "open_before_window": open_old_total, "window_start": start.date().isoformat(), "taken_at": now.isoformat()}
    store(rest, dashboard, "meta", [("labels", labels), ("controls", controls)], run_id, now)
    counts["api_calls"] = getattr(hub_ops, "calls", 0) + getattr(hub_sales, "calls", 0)
    notes.append("pull timings: " + "; ".join(steps))
    return {"records": counts, "cut": now.isoformat(), "notes": notes}
