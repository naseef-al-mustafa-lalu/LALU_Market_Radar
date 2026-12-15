"""The independent control totals of the dashboard sync, asked of HubSpot's search API directly (counts from the search `total`, sums from a fresh filtered read), never taken from the snapshot the
datasets are built from. Written as the ctl_* files in the layout tools/dashboard_sync/sync.controls_from_pulls reads, so the reconciliation checks compare two separate routes to the same figure.
Also the label maps (pipelines, stages, owners, option labels) read from HubSpot's definitions at run time. Counts only in logs."""
import json
import os
from datetime import date, datetime, timezone

SALES = "default"
LEAD_PIPE = "lead-pipeline-id"
STRAT_PIPE = "3996662008"
LEAD_STAGE_QUAL = "hs_v2_date_entered_qualified_stage_id_233247981"
UNQUAL = "unqualified-stage-id"


def headers():
    """The header line of each pull file, kept in tools/dashboard_sync/pull_headers.json."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "dashboard_sync", "pull_headers.json"), encoding="utf-8") as fh:
        return json.load(fh)


def f(prop, op, value=None):
    d = {"propertyName": prop, "operator": op}
    if value is not None:
        d["value"] = str(value)
    return d


def search_total(hub, obj, groups):
    """HubSpot's own count: a list of filter groups (OR of ANDs)."""
    body = {"limit": 1, "properties": ["hs_object_id"], "filterGroups": [{"filters": g} for g in groups]}
    return int(hub.call("POST", f"/crm/v3/objects/{obj}/search", json=body).get("total", 0))


def search_rows(hub, obj, groups, props):
    """Every matching record's properties (paged; the filters used here stay under the search's 10,000 limit)."""
    out, after = [], None
    while True:
        body = {"limit": 100, "properties": props, "filterGroups": [{"filters": g} for g in groups], "sorts": [{"propertyName": "hs_object_id", "direction": "ASCENDING"}]}
        if after:
            body["after"] = after
        d = hub.call("POST", f"/crm/v3/objects/{obj}/search", json=body)
        out += [r.get("properties") or {} for r in d.get("results", [])]
        after = (d.get("paging") or {}).get("next", {}).get("after")
        if not after:
            return out


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def not_import():
    return [[f("source_category", "NEQ", "Import")], [f("source_category", "NOT_HAS_PROPERTY")]]


def fetch_labels(hub):
    """{'pipelines': {id: name}, 'stages': {id: name} (deal and lead stages), 'owners': {id: name}, 'options': {property: {value: label}}}."""
    pipes, stages = {}, {}
    for obj in ("deals", "leads"):
        for p in hub.call("GET", f"/crm/v3/pipelines/{obj}").get("results", []):
            pipes[p["id"]] = p["label"]
            for s in p.get("stages", []):
                stages[s["id"]] = s["label"]
    owners, after = {}, None
    while True:
        d = hub.call("GET", "/crm/v3/owners", params={"limit": 500, **({"after": after} if after else {})})
        for o in d.get("results", []):
            owners[str(o["id"])] = (" ".join(x for x in (o.get("firstName"), o.get("lastName")) if x) or o.get("email") or "").strip()
        after = (d.get("paging") or {}).get("next", {}).get("after")
        if not after:
            break
    options = {}
    for obj, props in (("contacts", ("lifecyclestage", "source_category", "job_role_standardised", "hs_analytics_source", "recent_um_campaign")), ("deals", ("dealtype", "originating_lead_pipeline")), ("companies", ("lifecyclestage", "current_subscription")), ("leads", ("hs_lead_label", "hs_lead_disqualification_reason", "lead_source_category", "lead_source_detail_1", "converting_touch_category", "converting_touch_detail_1", "original_lead_pipeline", "prospecting_campaign", "initial_sdr"))):
        for pr in props:
            d = hub.call("GET", f"/crm/v3/properties/{obj}/{pr}")   # a failed lookup stops the run: labels must come from HubSpot, never fall back to raw values
            options.setdefault(pr, {}).update({o["value"]: o["label"] for o in d.get("options", [])})
    options["recent_campaign"] = dict(options.get("recent_um_campaign") or {})   # the Recent Campaign options under a name of their own: the attribution builders read this, never the old field's name
    return {"pipelines": pipes, "stages": stages, "owners": owners, "options": options}


def named(m, v):
    return "%s (%s)" % (m.get(v, v), v)


def stage_counts(hub, lifecycle_labels):
    """HubSpot's own number of contacts at each lifecycle stage ({stage code: count}), for c_stage_totals."""
    return {code: search_total(hub, "contacts", [[f("lifecyclestage", "EQ", code)]]) for code in lifecycle_labels}


def write_controls(hub, p, outdir, labels, today=None):
    """Write every ctl_* file for the run parameters p (sync.params). Returns {file: rows}."""
    today = today or date.fromisoformat(p["today"])
    pipes, stages = labels["pipelines"], labels["stages"]
    opt = labels["options"]
    wrote = {}

    def put(name, header, lines, footer=False):
        with open(os.path.join(outdir, name + ".tsv"), "w", encoding="utf-8") as fh:
            fh.write(header + "\n" + "".join(l + "\n" for l in lines) + ("\nShowing %d of %d total results.\n" % (len(lines), len(lines)) if footer else ""))
        wrote[name] = len(lines)

    def count_file(name, n):
        with open(os.path.join(outdir, name + ".tsv"), "w", encoding="utf-8") as fh:
            fh.write("The total count is %d.\n" % n)
        wrote[name] = 1
    H = headers()
    # contacts
    ever = lambda k: search_total(hub, "contacts", [[f("hs_v2_date_entered_" + k, "HAS_PROPERTY")]])  # noqa: E731
    put("ctl_contact_ever", H["ctl_contact_ever"], ["\t".join(str(ever(k)) for k in ("opportunity", "salesqualifiedlead", "marketingqualifiedlead"))], True)
    sql, mql, opp, cust = (f("hs_v2_date_entered_%s" % k, "HAS_PROPERTY") for k in ("salesqualifiedlead", "marketingqualifiedlead", "opportunity", "customer"))
    nodeal = f("num_associated_deals", "NOT_HAS_PROPERTY")
    count_file("ctl_sql_nodeal", search_total(hub, "contacts", [[sql, nodeal]]))
    pop = [sql, mql, f("hs_v2_date_entered_opportunity", "NOT_HAS_PROPERTY"), f("hs_v2_date_entered_customer", "NOT_HAS_PROPERTY"), nodeal]
    count_file("ctl_sqldrop_pop", search_total(hub, "contacts", [pop]))
    # the contacts of those who also have a lead at Disqualified: leads first, then their contacts (the search cannot filter contacts by their leads)
    ids = set()
    leads = search_rows(hub, "leads", [[f("hs_pipeline_stage", "EQ", UNQUAL)]], ["hs_object_id"])
    lead_ids = [r["hs_object_id"] for r in leads]
    for i in range(0, len(lead_ids), 1000):
        d = hub.call("POST", "/crm/v4/associations/leads/contacts/batch/read", json={"inputs": [{"id": x} for x in lead_ids[i:i + 1000]]})
        for res in d.get("results", []):
            ids |= {str(t["toObjectId"]) for t in res.get("to", [])}
    ok = 0
    ids = sorted(ids)
    for i in range(0, len(ids), 100):
        d = hub.call("POST", "/crm/v3/objects/contacts/batch/read", json={"inputs": [{"id": x} for x in ids[i:i + 100]], "properties": ["hs_v2_date_entered_marketingqualifiedlead", "hs_v2_date_entered_salesqualifiedlead", "hs_v2_date_entered_opportunity", "hs_v2_date_entered_customer", "num_associated_deals"]})
        for r in d.get("results", []):
            pr = r.get("properties") or {}
            if pr.get("hs_v2_date_entered_marketingqualifiedlead") and pr.get("hs_v2_date_entered_salesqualifiedlead") and not pr.get("hs_v2_date_entered_opportunity") and not pr.get("hs_v2_date_entered_customer") and not pr.get("num_associated_deals"):
                ok += 1
    count_file("ctl_sqldrop_dq", ok)
    lead_from = f("hs_v2_date_entered_lead", "GTE", "2025-04-01T00:00:00Z")
    eng = f("hs_v2_date_entered_2207373534", "HAS_PROPERTY")
    count_file("ctl_f_e", search_total(hub, "contacts", [[lead_from, eng]]))
    count_file("ctl_f_ni_n", search_total(hub, "contacts", [[lead_from, g[0]] for g in not_import()]))
    count_file("ctl_f_ni_e", search_total(hub, "contacts", [[lead_from, eng, g[0]] for g in not_import()]))
    # deals
    D = ["pipeline", "dealstage", "amount", "patient_list_size", "contracted_patient_list_size", "hs_acv", "actual_annual_contract_value__acv_", "standard_acv", "standard_mrr", "actual_mrr_agreed_new", "actual_mrr_agreed", "createdate", "closedate"]
    won = search_rows(hub, "deals", [[f("hs_is_closed_won", "EQ", "true")]], D)
    by = {}
    for d in won:
        a = by.setdefault(d.get("pipeline"), [0, 0.0, 0.0])
        a[0] += 1
        a[1] += num(d.get("amount"))
        a[2] += num(d.get("contracted_patient_list_size"))
    put("ctl_won_by_pipeline", H["ctl_won_by_pipeline"], ["%s\t%d\t%s\tUnassigned\t%d" % (named(pipes, k), a[0], round(a[1], 2), a[2]) for k, a in sorted(by.items(), key=lambda x: str(x[0]))], True)
    recent = [d for d in won if (d.get("closedate") or "") >= "2025-01-01"]
    s = lambda k: round(sum(num(d.get(k)) for d in recent), 2)  # noqa: E731
    put("ctl_won_sums", H["ctl_won_sums"], ["\t".join([str(s("hs_acv")), "Unassigned", str(s("actual_annual_contract_value__acv_")), "GBP", str(s("standard_acv")), str(s("standard_mrr")), str(s("actual_mrr_agreed_new")), str(s("actual_mrr_agreed")), str(s("amount"))])], True)
    open_ = search_rows(hub, "deals", [[f("hs_is_closed", "EQ", "false")]], D)
    ob = {}
    for d in open_:
        a = ob.setdefault(d.get("pipeline"), [0, 0.0, 0.0, 0.0, 0.0])
        a[0] += 1
        a[1] += num(d.get("amount"))
        a[2] += num(d.get("patient_list_size"))
        a[3] += num(d.get("contracted_patient_list_size"))
        a[4] += num(d.get("contracted_patient_list_size")) if d.get("contracted_patient_list_size") not in (None, "") else num(d.get("patient_list_size"))
    put("ctl_open_by_pipeline", H["ctl_open_by_pipeline"], ["%s\t%d\t%s\tUnassigned\t%d\t%d" % (named(pipes, k), a[0], round(a[1], 2), a[2], a[3]) for k, a in sorted(ob.items(), key=lambda x: str(x[0]))])
    put("ctl_open_pum", H["ctl_open_pum"], ["%s\t%d\t%d" % (named(pipes, k), a[0], a[4]) for k, a in sorted(ob.items(), key=lambda x: str(x[0]))], True)
    lost = search_rows(hub, "deals", [[f("hs_is_closed", "EQ", "true"), f("hs_is_closed_won", "EQ", "false"), f("closedate", "HAS_PROPERTY")]], D)
    lc = {}
    for d in lost:
        k = (d.get("pipeline"), d.get("dealstage"))
        lc[k] = lc.get(k, 0) + 1
    put("ctl_lost_by_stage", H["ctl_lost_by_stage"], ["%s\t%s\t%d" % (named(pipes, a), named(stages, b), n) for (a, b), n in sorted(lc.items(), key=lambda x: str(x[0]))])
    fy = [d for d in search_rows(hub, "deals", [[f("pipeline", "EQ", SALES), f("createdate", "GTE", p["fy_from"] + "T00:00:00Z"), f("createdate", "LT", p["fy_to"] + "T00:00:00Z")]], D + ["hs_is_closed", "hs_is_closed_won"])]
    wn = [d for d in fy if d.get("hs_is_closed_won") == "true"]
    ls = [d for d in fy if d.get("hs_is_closed") == "true" and d.get("hs_is_closed_won") != "true"]
    put("ctl_fy", H["ctl_fy"], ["%d\t%d\t%d\t%d" % (len(fy), len(wn), len(ls), sum(num(d.get("contracted_patient_list_size")) for d in wn))], True)
    # leads
    for name, pipe, hdr in (("ctl_lead_stages", LEAD_PIPE, "ctl_lead_stages"), ("ctl_strat_stages", STRAT_PIPE, "ctl_strat_stages")):
        rows = []
        if pipe == LEAD_PIPE:
            # MQL leads are those that STARTED in the MQL pipeline or are in it now; where they are now is their stage, which can be a stage of another pipeline, so every pipeline's stages are counted (by the stage's name, as the dashboard groups them)
            agg, by_label = {}, {}
            for sp in (LEAD_PIPE, "1654501563", STRAT_PIPE):
                for sid, label in stage_ids(hub, sp):
                    k = by_label.setdefault(label, named(stages, sid))   # a stage of another pipeline with the same name as an MQL stage counts with it, as the dashboard groups by name
                    agg[k] = agg.get(k, 0) + search_total(hub, "leads", [[f("original_lead_pipeline", "EQ", LEAD_PIPE), f("hs_pipeline_stage", "EQ", sid)], [f("hs_pipeline", "EQ", LEAD_PIPE), f("hs_pipeline_stage", "EQ", sid)]])
            rows = ["%s\t%d" % (k, v) for k, v in agg.items()]
        else:
            for sid, label in stage_ids(hub, pipe):
                rows.append("%s\t%d" % (named(stages, sid), search_total(hub, "leads", [[f("hs_pipeline", "EQ", pipe), f("hs_pipeline_stage", "EQ", sid)]])))
        put(name, H[hdr], rows)
    qm = [f(LEAD_STAGE_QUAL, "GTE", month_range(shift_month(today, 0))[0]), f(LEAD_STAGE_QUAL, "LT", month_range(shift_month(today, 0))[1])]
    count_file("ctl_lead_qual_month", search_total(hub, "leads", [[f("original_lead_pipeline", "EQ", LEAD_PIPE)] + qm, [f("hs_pipeline", "EQ", LEAD_PIPE)] + qm]))   # started in MQL or in MQL now
    # companies by Commercial Model and lifecycle stage (the PuM rule is applied in sync.py)
    comp = search_rows(hub, "companies", [[f("current_subscription", "HAS_PROPERTY")]], ["current_subscription", "lifecyclestage", "patient_list_size"])
    cm = {}
    for c in comp:
        a = cm.setdefault((c.get("current_subscription"), c.get("lifecyclestage") or ""), [0, 0.0])
        a[0] += 1
        a[1] += num(c.get("patient_list_size"))
    put("ctl_pum_by_stage", H["ctl_pum_by_stage"], ["%s\t%s\t%d\t%d" % (named(opt.get("current_subscription", {}), m), named(opt.get("lifecyclestage", {}), lc_) if lc_ else "Unassigned", a[0], a[1]) for (m, lc_), a in sorted(cm.items())])   # no footer: sync._tsv reads every line
    return wrote


def stage_ids(hub, pipeline_id):
    """The stage ids and labels of a lead pipeline, in order."""
    for pl in hub.call("GET", "/crm/v3/pipelines/leads").get("results", []):
        if pl["id"] == pipeline_id:
            return [(s["id"], s["label"]) for s in sorted(pl.get("stages", []), key=lambda s: s.get("displayOrder", 0))]
    return []


def now_utc():
    return datetime.now(timezone.utc)


FIVE_STAGES = ("lead", "2207373534", "marketingqualifiedlead", "salesqualifiedlead", "opportunity")
SQL_RESET_STAGES = ("lead", "marketingqualifiedlead", "salesqualifiedlead", "5640141025")   # New, MQL, SQL, Prospecting: the drop-off segment's lifecycle stages


def deliverable_counts(hub, lifecycle_labels):
    """HubSpot's own number of deliverable contacts (an email, not opted out, no bounce) at each of the five stages, {stage code: count}. Search filters are ANDed inside a group and groups are ORed, so each
    of the four ways of being 'not opted out' x 'not bounced' is a group."""
    out = {}
    for code in FIVE_STAGES:
        if code not in lifecycle_labels:
            continue
        groups = [[f("lifecyclestage", "EQ", code), f("email", "HAS_PROPERTY"), o, b]
                  for o in (f("hs_email_optout", "EQ", "false"), f("hs_email_optout", "NOT_HAS_PROPERTY"))
                  for b in (f("hs_email_bounce", "EQ", "0"), f("hs_email_bounce", "NOT_HAS_PROPERTY"))]
        out[code] = search_total(hub, "contacts", groups)
    return out


def shift_month(today, k):
    """'YYYY-MM' of the month k months from today's (k = 0 this month, -1 last month, -2 the month before): the same anchor the dashboard page uses (the data's own date)."""
    t = today.year * 12 + today.month - 1 + k
    return "%04d-%02d" % (t // 12, t % 12 + 1)


def month_range(ym):
    y, m = int(ym[:4]), int(ym[5:7])
    nxt = "%04d-%02d" % (y + (m == 12), m % 12 + 1)
    return ym + "-01T00:00:00Z", nxt + "-01T00:00:00Z"


def contact_ids(hub, groups):
    return [r["hs_object_id"] for r in search_rows(hub, "contacts", groups, ["hs_object_id"])]


def assoc_to(hub, from_obj, to_obj, ids):
    """{from id: [to ids]} (v4 batch read, 1000 a call)."""
    out = {}
    for i in range(0, len(ids), 1000):
        d = hub.call("POST", f"/crm/v4/associations/{from_obj}/{to_obj}/batch/read", json={"inputs": [{"id": x} for x in ids[i:i + 1000]]})
        for res in d.get("results", []):
            out[str((res.get("from") or {}).get("id"))] = [str(t["toObjectId"]) for t in res.get("to", [])]
    return out


EVENT_PIPELINES = ("default", "2298660077")   # Sales and Conversion (the same two the event table uses)


def event_controls(hub):
    """HubSpot's own counts for the two event checks: contacts whose first or latest touch category is Event, and Sales or Conversion deals linked to one of them or with an Event first or latest touch of their own."""
    ids = sorted({r["hs_object_id"] for r in search_rows(hub, "contacts", [[f("source_category", "EQ", "Event")], [f("um_lt_source_category", "EQ", "Event")]], ["hs_object_id"])})
    own = {r["hs_object_id"] for r in search_rows(hub, "deals", [[f("pipeline", "EQ", pl), f(cat, "EQ", "Event")] for pl in EVENT_PIPELINES for cat in ("ft_source_category", "lt_source_category")], ["hs_object_id"])}
    linked = sorted({d for ds in assoc_to(hub, "contacts", "deals", ids).values() for d in ds})
    for i in range(0, len(linked), 100):
        r = hub.call("POST", "/crm/v3/objects/deals/batch/read", json={"inputs": [{"id": x} for x in linked[i:i + 100]], "properties": ["pipeline"]})
        own |= {str(x["id"]) for x in r.get("results", []) if (x.get("properties") or {}).get("pipeline") in EVENT_PIPELINES}
    return {"event_contacts": len(ids), "event_deals": len(own)}


def live_controls(hub, p, today, labels):
    """Controls for the checks the pull files do not cover, each asked of HubSpot directly: leads created this month by pipeline, the contact cohort funnel (September to November), the drop-off segment and the
    five-stage totals. Months are relative to the run date (this month, last month, the month before), as on the dashboard page; a month boundary is UTC midnight."""
    c = {}
    today = date.fromisoformat(p["today"])
    lo, hi = month_range(shift_month(today, 0))
    made = [f("hs_createdate", "GTE", lo), f("hs_createdate", "LT", hi)]
    c["leads_new_m"] = search_total(hub, "leads", [[f("original_lead_pipeline", "EQ", LEAD_PIPE)] + made, [f("hs_pipeline", "EQ", LEAD_PIPE)] + made])   # started in MQL or in MQL now
    for key, pipe in (("leads_new_r", "1654501563"), ("leads_new_s", STRAT_PIPE)):
        c[key] = search_total(hub, "leads", [[f("original_lead_pipeline", "EQ", pipe)] + made])   # by the pipeline the lead started in
    mql = f("hs_v2_date_entered_marketingqualifiedlead", "HAS_PROPERTY")
    for name, ym in (("sep", shift_month(today, -2)), ("oct", shift_month(today, -1)), ("nov", shift_month(today, 0))):   # the checks keep the names sep/oct/nov; the months are relative to the run date
        a, b = month_range(ym)
        entered = [f("hs_v2_date_entered_lead", "GTE", a), f("hs_v2_date_entered_lead", "LT", b)]
        c["coh_new_" + name] = search_total(hub, "contacts", [entered])
        c["coh_mql_" + name] = search_total(hub, "contacts", [entered + [mql]])
    c["dq_seg_sql"] = search_total(hub, "contacts", [[f("hs_v2_date_entered_salesqualifiedlead", "HAS_PROPERTY"), f("lifecyclestage", "EQ", s)] for s in SQL_RESET_STAGES])
    # deal and disqualification cohorts: MQL contacts created in the month, linked (in HubSpot) to a Sales-pipeline deal at a stage, or to a lead at Disqualified
    dq_leads = [r["hs_object_id"] for r in search_rows(hub, "leads", [[f("hs_pipeline_stage", "EQ", UNQUAL)]], ["hs_object_id"])]
    dq_contacts = {cid for tos in assoc_to(hub, "leads", "contacts", dq_leads).values() for cid in tos}
    for name, ym in (("sep", shift_month(today, -2)), ("oct", shift_month(today, -1))):
        a, b = month_range(ym)
        ids = contact_ids(hub, [[mql, f("createdate", "GTE", a), f("createdate", "LT", b)]])
        links = assoc_to(hub, "contacts", "deals", ids)
        deal_ids = sorted({d for ds in links.values() for d in ds})
        deals = {}
        for i in range(0, len(deal_ids), 100):
            r = hub.call("POST", "/crm/v3/objects/deals/batch/read", json={"inputs": [{"id": x} for x in deal_ids[i:i + 100]], "properties": ["pipeline", "dealstage"]})
            deals.update({str(x["id"]): x.get("properties") or {} for x in r.get("results", [])})

        def linked(cid, stage=None):
            return any((deals.get(d) or {}).get("pipeline") == SALES and (stage is None or deals[d].get("dealstage") == stage) for d in links.get(cid, []))
        c["coh_opp_" + name] = sum(1 for i in ids if linked(i))
        c["coh_won_" + name] = sum(1 for i in ids if linked(i, "closedwon"))
        c["coh_lost_" + name] = sum(1 for i in ids if linked(i, "closedlost"))
        c["coh_disq_" + name] = sum(1 for i in ids if i in dq_contacts)
    c.update(event_controls(hub))
    d = deliverable_counts(hub, labels["options"].get("lifecyclestage", {}))
    totals = stage_counts(hub, labels["options"].get("lifecyclestage", {}))
    c["stagex_src_nd"] = c["stagex_role_nd"] = sum(d.values())
    c["stagex_src_n"] = c["stagex_role_n"] = sum(totals[k] for k in FIVE_STAGES if k in totals)
    return c
