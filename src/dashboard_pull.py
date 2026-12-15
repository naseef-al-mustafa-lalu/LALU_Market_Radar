"""HubSpot -> dashboard_sync_snapshot: the records the Sales dashboard is built from (contacts, deals, leads, companies, services) with their associations.

Full run: list every record (GET /crm/v3/objects/<type>, 100 a page). Daily run: records modified since the last cut minus one hour (search API; a window that would pass the search's
10,000-result limit is split in two by time). Each record is stored once in dashboard_sync_snapshot with the run that last saw it, so a full run can remove what HubSpot no longer has.
Only the properties the dashboard uses are read and stored (the list below is every property named in tools/dashboard_sync/queries.sql); email addresses are reduced to a has-email flag.
Counts only in logs: no names, no email addresses."""
import json
from datetime import datetime, timedelta, timezone

from .hubspot_sync import SERVICE_OBJECT, Hub, chunks
from .snapshot_write import changed_only

LEAD_PIPELINE_STAGES = ["new_stage_id_1318266061", "attempting_stage_id_745667965", "connected_stage_id_2058487257", "2218634480", "4992794873", "qualified_stage_id_233247981", "unqualified_stage_id_1675714327"]
DEAL_STAGES = ["appointmentscheduled", "2158769374", "2218635455", "2218635456", "4099842278", "contractsent", "closedwon", "closedlost"]
CONTACT_STAGES = ["lead", "2207373534", "marketingqualifiedlead", "salesqualifiedlead", "opportunity", "customer"]

CONTACT_PROPS = (["lifecyclestage", "createdate", "lastmodifieddate", "email", "firstname", "lastname", "company", "hs_email_optout", "hs_email_bounce", "num_associated_deals", "source_category", "um_source_detail_1",
                  "um_lt_source_category", "um_lt_source_detail_1", "job_role_standardised", "hs_analytics_source", "hs_latest_disqualified_lead_date", "hs_merged_object_ids", "hs_v2_date_entered_current_stage",
                  "hs_v2_time_in_current_stage", "hs_v2_cumulative_time_in_marketingqualifiedlead", "hs_v2_latest_time_in_marketingqualifiedlead", "hs_v2_cumulative_time_in_salesqualifiedlead",
                  "hs_v2_cumulative_time_in_opportunity", "hs_v2_cumulative_time_in_lead",
                  "recent_conversion_date", "hs_email_last_click_date", "hs_sales_email_last_clicked", "engagements_last_meeting_booked",   # the first four give mql_action
                  "jobtitle", "is_marketing_influenced", "is_marketing_sourced", "recent_um_campaign", "recent_conversion_event_name"]   # a contact new to MQL gets its row from these
                 + [f"hs_v2_date_entered_{s}" for s in CONTACT_STAGES] + [f"hs_v2_date_exited_{s}" for s in CONTACT_STAGES])
DEAL_PROPS = ["dealname", "pipeline", "dealstage", "dealtype", "hubspot_owner_id", "contracted_patient_list_size", "patient_list_size", "amount", "hs_acv", "actual_annual_contract_value__acv_", "standard_acv", "closedate",
              "createdate", "contract_signed_date", "contract_start_date", "contract_end_date", "standard_mrr", "actual_mrr_agreed_new", "actual_mrr_agreed", "actual_value_per_patient_calculated", "commercial_model",
              "hs_deal_stage_probability", "hs_forecast_probability", "hs_manual_forecast_category", "hs_v2_date_entered_current_stage", "hs_v2_time_in_current_stage", "lt_source_category", "lt_source_detail_1",
              "ft_source_category", "ft_source_detail_1", "hs_lastmodifieddate", "hs_is_closed", "hs_is_closed_won", "notes_last_contacted", "hs_v2_cumulative_time_in_appointmentscheduled",
              "hs_v2_latest_time_in_appointmentscheduled",
              # attribution copied from the deal's primary lead (Sales Bible v2): what the dashboard groups deals by
              "lead_source_category", "lead_source_detail_1", "lead_source_detail_2", "converting_touch_category", "converting_touch_detail_1", "deal_prospecting_campaign",
              "deal_initial_sdr", "originating_lead_pipeline"] + [f"hs_v2_date_entered_{s}" for s in DEAL_STAGES]
LEAD_PROPS = (["hs_lead_name", "hs_createdate", "hs_pipeline", "hs_pipeline_stage", "hs_lead_label", "patient_list_size", "hs_primary_contact_id", "hs_v2_date_entered_current_stage", "hs_lead_disqualification_reason",
               "disqualified_lead_reengagement_date", "hs_lastmodifieddate", "hubspot_owner_id", "hs_lead_outreach_activity_count", "hs_lead_first_outreach_date", "hs_last_activity_date", "marketing_lead_source",
               "marketing_lead_source_detail_1", "marketing_lead_source_other", "marketing_lead_source_detail_1_other",
               # the lead's own attribution, stamped once at creation (Sales Bible v2): source, campaign or event slug (detail 2), converting touch, pipeline at creation, prospecting campaign
               "lead_source_category", "lead_source_detail_1", "lead_source_detail_2", "converting_touch_category", "converting_touch_detail_1", "original_lead_pipeline",
               "prospecting_campaign", "initial_sdr"]
              + [f"hs_v2_date_entered_{s}" for s in LEAD_PIPELINE_STAGES] + [f"hs_v2_date_exited_{s}" for s in LEAD_PIPELINE_STAGES[:3]]
              + [f"hs_v2_cumulative_time_in_{s}" for s in LEAD_PIPELINE_STAGES[:5]] + [f"hs_v2_latest_time_in_{s}" for s in LEAD_PIPELINE_STAGES[:3]])
COMPANY_PROPS = ["name", "lifecyclestage", "current_subscription", "patient_list_size", "org_type", "hs_lastmodifieddate", "createdate"]
SERVICE_PROPS = ["hs_name", "hs_pipeline_stage", "date_churned", "current_subscription", "contracted_patient_list_size", "contract_start_date", "hs_start_date", "hs_createdate", "hs_lastmodifieddate",
                 "actual_annual_contract_value__acv_"]

#            kind: (object type, last-modified property, properties, associations to keep)
for _props in (DEAL_PROPS, LEAD_PROPS, COMPANY_PROPS, SERVICE_PROPS):   # every kind carries the list of records merged into it, so a merge is seen on the surviving record
    if "hs_merged_object_ids" not in _props:
        _props.append("hs_merged_object_ids")

KINDS = {
    "contact": ("contacts", "lastmodifieddate", CONTACT_PROPS, ["deals", "leads"]),
    "deal": ("deals", "hs_lastmodifieddate", DEAL_PROPS, ["contacts", "companies"]),
    "lead": ("leads", "hs_lastmodifieddate", LEAD_PROPS, ["contacts", "companies"]),
    "company": ("companies", "hs_lastmodifieddate", COMPANY_PROPS, ["deals"]),
    "service": (SERVICE_OBJECT, "hs_lastmodifieddate", SERVICE_PROPS, ["deals", "companies", "contacts"]),
}
# Candidate properties read only when DS_DISCOVERY=1, to work out which one(s) give a dataset's value (mql_action): not part of the normal snapshot.
DISCOVERY_CONTACT = ["recent_conversion_event_name", "first_conversion_event_name", "recent_conversion_date", "first_conversion_date", "hs_email_last_click_date", "hs_email_first_click_date", "hs_sales_email_last_clicked",
                     "engagements_last_meeting_booked", "hs_latest_source", "hs_latest_source_data_1", "hs_latest_source_data_2", "hs_analytics_source_data_1", "hs_analytics_source_data_2",
                     "hs_analytics_first_touch_converting_campaign", "hs_analytics_last_touch_converting_campaign", "hs_email_last_open_date", "notes_last_contacted", "hs_latest_meeting_activity",
                     "hs_analytics_first_timestamp", "hs_analytics_last_timestamp", "hs_analytics_num_event_completions", "hs_email_first_send_date", "hs_sales_email_last_replied"]
SEARCH_LIMIT = 9500   # HubSpot's search stops at 10,000 results: a window with this many is split in two by time


def _ms(d):
    return int(d.timestamp() * 1000)


def keep(kind, rec):
    """A record as stored: the wanted properties that have a value, the email reduced to a flag, and its associations."""
    props = {k: v for k, v in (rec.get("properties") or {}).items() if v not in (None, "")}
    if kind == "contact":
        props["em"] = 1 if props.pop("email", None) else 0
    for k in ("hs_object_id",):
        props.pop(k, None)
    assoc = {a: list(dict.fromkeys(str(x["id"]) for x in ((rec.get("associations") or {}).get(a) or {}).get("results", []))) for a in KINDS[kind][3] if (rec.get("associations") or {}).get(a)}   # HubSpot lists a link once for each of its association types: keep each id once
    if assoc:
        props["_assoc"] = assoc
    return str(rec["id"]), props


def props_for(kind):
    import os
    props = KINDS[kind][2]
    return props + [p for p in DISCOVERY_CONTACT if p not in props] if (kind == "contact" and os.environ.get("DS_DISCOVERY") == "1") else props


def list_all(hub, kind, page=100):
    """Every record of this kind, with its associations (the list API returns them with the record)."""
    obj, _, _, assoc = KINDS[kind]
    props = props_for(kind)
    after = None
    while True:
        params = {"limit": page, "properties": ",".join(props), "associations": ",".join(assoc)}
        if after:
            params["after"] = after
        d = hub.call("GET", f"/crm/v3/objects/{obj}", params=params)
        yield from d.get("results", [])
        after = (d.get("paging") or {}).get("next", {}).get("after")
        if not after:
            return


def search_window(hub, kind, lo, hi):
    """Records modified in [lo, hi) as raw records; a window holding more than SEARCH_LIMIT is split in two (a time window, so no record falls between the halves)."""
    obj, mod, _, _ = KINDS[kind]
    props = props_for(kind)
    flt = [{"propertyName": mod, "operator": "GTE", "value": str(lo)}, {"propertyName": mod, "operator": "LT", "value": str(hi)}]
    out, after = [], None
    while True:
        body = {"filterGroups": [{"filters": flt}], "properties": props, "limit": 100, "sorts": [{"propertyName": mod, "direction": "ASCENDING"}]}
        if after:
            body["after"] = after
        d = hub.call("POST", f"/crm/v3/objects/{obj}/search", json=body)
        out += d.get("results", [])
        if d.get("total", 0) > SEARCH_LIMIT and hi - lo > 1:
            mid = (lo + hi) // 2
            return search_window(hub, kind, lo, mid) + search_window(hub, kind, mid, hi)
        after = (d.get("paging") or {}).get("next", {}).get("after")
        if not after:
            return out


def add_associations(hub, kind, records):
    """Search results carry no associations: read them for the records found (v4 batch, 1000 a call)."""
    obj, _, _, assoc = KINDS[kind]
    by_id = {str(r["id"]): r for r in records}
    for a in assoc:
        for ch in chunks(sorted(by_id), 1000):
            d = hub.call("POST", f"/crm/v4/associations/{obj}/{a}/batch/read", json={"inputs": [{"id": i} for i in ch]})
            for res in d.get("results", []):
                rec = by_id.get(str((res.get("from") or {}).get("id")))
                if rec is not None and res.get("to"):
                    rec.setdefault("associations", {})[a] = {"results": [{"id": t["toObjectId"]} for t in res["to"]]}
    return records


def total(hub, kind, filters=None):
    """HubSpot's own count for the kind (search total): the independent figure the checks compare with."""
    obj = KINDS[kind][0]
    body = {"limit": 1, "properties": ["hs_object_id"], **({"filterGroups": [{"filters": filters}]} if filters else {"filterGroups": []})}
    return int(hub.call("POST", f"/crm/v3/objects/{obj}/search", json=body).get("total", 0))


def store(rest, dashboard, kind, records, run_id, now):
    rows = []
    for rec in records:
        rid, props = keep(kind, rec)
        rows.append({"dashboard": dashboard, "kind": kind, "id": rid, "props": props, "modified_at": props.get(KINDS[kind][1]) or props.get("hs_lastmodifieddate"), "seen_run": run_id, "updated_at": now.isoformat()})
    # HubSpot's paged search can return a record twice when it changes while the pages are read, and Postgres refuses one upsert that names a row twice: keep the copy of each id with the latest modified date
    newest = {}
    for r in rows:   # the copy with the latest HubSpot modified date; on a tie (or no date) the one that came last
        old = newest.get(r["id"])
        if old is None or str(r.get("modified_at") or "") >= str(old.get("modified_at") or ""):
            newest[r["id"]] = r
    rows = list(newest.values())
    written = changed_only(rest, dashboard, kind, rows)   # a row that has not changed is not written again (disk IO)
    if written:
        rest.upsert("dashboard_sync_snapshot", written, "dashboard,kind,id", batch=300)
    return len(rows)


def stored_ids(rest, dashboard, kind):
    return [r["id"] for r in rest.select_all("dashboard_sync_snapshot", "id", order="id", params={"dashboard": f"eq.{dashboard}", "kind": f"eq.{kind}"}, page=1000)]


def relist(rest, hub, dashboard, kind, run_id, now):
    """Every record of the kind from HubSpot, stored with this run; what the snapshot holds that HubSpot no longer lists (deleted or merged there) is removed at once, so the build never sees it.
    Returns (records stored, records removed)."""
    seen, n, buf = set(), 0, []
    for rec in list_all(hub, kind):
        buf.append(rec)
        seen.add(str(rec["id"]))
        if len(buf) >= 1000:
            n += store(rest, dashboard, kind, buf, run_id, now)
            buf = []
    n += store(rest, dashboard, kind, buf, run_id, now)
    stale = [i for i in stored_ids(rest, dashboard, kind) if i not in seen]
    if stale:
        rest.delete_in("dashboard_sync_snapshot", "id", stale, extra={"dashboard": f"eq.{dashboard}", "kind": f"eq.{kind}"})
    return n, len(stale)


def merged_away(records):
    """The IDs of records merged into the given (changed) records, from their hs_merged_object_ids (semicolon-separated): they no longer exist in HubSpot."""
    out = set()
    for rec in records:
        for i in str((rec.get("properties") or {}).get("hs_merged_object_ids") or "").replace(",", ";").split(";"):
            i = i.strip()
            if i.isdigit() and i != str(rec["id"]):
                out.add(i)
    return out


def pull_snapshot(rest, mode, state, run_id, hub=None, now=None, kinds=None):
    """The `pull` of dashboard_sync.run: fill the snapshot. Returns {'records': {kind: count}, 'cut': when this pull began, 'notes': what was removed} so the next daily run starts from here (minus an hour).
    A full run lists everything. A daily run reads what changed; then, because a search cannot show a deletion, each kind's stored count is compared with HubSpot's own total and a kind that differs is listed in full."""
    now = now or datetime.now(timezone.utc)
    dashboard = state.get("dashboard") or "sales_shadow"
    if hub is None:
        import os
        hub = Hub(os.environ["HUBSPOT_TOKEN"])
    counts, notes = {}, []
    since = state.get("last_cut")
    lo = _ms(datetime.fromisoformat(since.replace("Z", "+00:00")) - timedelta(hours=1)) if (mode == "changes" and since) else None
    for kind in kinds or KINDS:
        removed = 0
        if mode == "full" or lo is None:
            n, removed = relist(rest, hub, dashboard, kind, run_id, now)
        else:
            recs = add_associations(hub, kind, search_window(hub, kind, lo, _ms(now) + 1))
            n = store(rest, dashboard, kind, recs, run_id, now)
            have = stored_ids(rest, dashboard, kind)
            merged = sorted(merged_away(recs) & set(have))   # a merge shows on the surviving record: its merged-away records are removed now, without a re-read
            if merged:
                rest.delete_in("dashboard_sync_snapshot", "id", merged, extra={"dashboard": f"eq.{dashboard}", "kind": f"eq.{kind}"})
                have = [i for i in have if i not in set(merged)]
                notes.append("%d %s record%s merged away in HubSpot removed from the snapshot (from hs_merged_object_ids)" % (len(merged), kind, "" if len(merged) == 1 else "s"))
            if total(hub, kind) != len(have):   # HubSpot has a different number of records than the snapshot: something was deleted or merged there
                n, removed = relist(rest, hub, dashboard, kind, run_id, now)
                notes.append("%s: the snapshot's count differed from HubSpot's, so every %s was read again" % (kind, kind))
        if removed:
            notes.append("%d %s record%s no longer in HubSpot removed from the snapshot" % (removed, kind, "" if removed == 1 else "s"))
        counts[kind] = n
    if "deal" in (kinds or KINDS):
        try:
            n = sync_lead_links(rest, hub, dashboard, run_id, now)
            if n:
                notes.append("%d deals had their links to leads updated" % n)
        except Exception as e:   # an extra read: its failure must not stop the sync (the links stored last time stay)
            notes.append("deal links to leads not refreshed: %s" % str(e)[:200])
    if isinstance(getattr(hub, "calls", None), int):
        counts["api_calls"] = hub.calls   # HubSpot requests this pull made (shown in Latest syncs)
    return {"records": counts, "cut": now.isoformat(), "notes": notes}


PRIMARY_LEAD = 583   # the deal-to-lead association type that marks a deal's primary lead


def lead_links(hub, deal_ids):
    """{deal id: {'leads': [every linked lead id], 'primary': [the ones linked as the primary lead]}} from the v4 batch read of deal to lead associations (1000 deals a call). A deal with no lead is not in it."""
    out = {}
    for ch in chunks(sorted(deal_ids), 1000):
        d = hub.call("POST", "/crm/v4/associations/deals/leads/batch/read", json={"inputs": [{"id": i} for i in ch]})
        for res in d.get("results", []):
            leads = [t for t in res.get("to") or []]
            if leads:
                out[str((res.get("from") or {}).get("id"))] = {"leads": sorted({str(t["toObjectId"]) for t in leads}),
                                                                "primary": sorted({str(t["toObjectId"]) for t in leads if any(a.get("typeId") == PRIMARY_LEAD for a in t.get("associationTypes") or [])})}
    return out


def sync_lead_links(rest, hub, dashboard, run_id, now):
    """Every deal's links to leads, read on every run and stored with the deal (_assoc.leads, and _assoc.lead_primary for the primary lead): a deal is few enough to read all of them in one call, and HubSpot does not
    always move a deal's modified date when a lead is linked or unlinked, so a changes-only read would miss it. Only a row whose links differ from the stored ones is written. Returns the number of deals updated."""
    rows = rest.select_all("dashboard_sync_snapshot", "id,props,modified_at", order="id", params={"dashboard": f"eq.{dashboard}", "kind": "eq.deal"}, page=1000)
    links = lead_links(hub, [r["id"] for r in rows])
    out = []
    for r in (r for r in rows if "props" in r):
        props = json.loads(json.dumps(r["props"]))
        assoc = props.setdefault("_assoc", {})
        link = links.get(r["id"]) or {}
        for key, val in (("leads", link.get("leads")), ("lead_primary", link.get("primary"))):
            if val:
                assoc[key] = val
            else:
                assoc.pop(key, None)
        if not assoc:
            props.pop("_assoc", None)
        if props != r["props"]:
            out.append({"dashboard": dashboard, "kind": "deal", "id": r["id"], "props": props, "modified_at": r.get("modified_at"), "seen_run": run_id, "updated_at": now.isoformat()})
    out = changed_only(rest, dashboard, "deal", out)
    if out:
        rest.upsert("dashboard_sync_snapshot", out, "dashboard,kind,id", batch=300)
    return len(out)


def snapshot(rest, dashboard, kind):
    """The stored records of one kind as {id: properties}."""
    out = {r["id"]: r["props"] for r in rest.select_all("dashboard_sync_snapshot", "id,props", order="id", params={"dashboard": f"eq.{dashboard}", "kind": f"eq.{kind}"}, page=1000)}
    for props in out.values():   # records stored before the de-duplication hold each linked id once per association type
        for k, ids in (props.get("_assoc") or {}).items():
            props["_assoc"][k] = list(dict.fromkeys(ids))
    return out


def main():
    """python -m src.dashboard_pull  with DS_PULL=count (default: HubSpot's totals only, no database writes) or DS_PULL=snapshot (a full pull into the shadow snapshot, then a count comparison).
    DS_KINDS limits the kinds (comma separated). Prints counts only."""
    import os
    kinds = [k for k in (os.environ.get("DS_KINDS") or "").split(",") if k in KINDS] or list(KINDS)
    h = Hub(os.environ["HUBSPOT_TOKEN"])
    totals = {k: total(h, k) for k in kinds}
    print("HubSpot totals:", json.dumps(totals))
    if (os.environ.get("DS_PULL") or "count") != "snapshot":
        return
    from .common import Rest
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    started = datetime.now(timezone.utc)
    got = pull_snapshot(rest, "full", {"dashboard": "sales_shadow"}, 0, hub=h, kinds=kinds)["records"]
    stored = {k: len(rest.select_all("dashboard_sync_snapshot", "id", order="id", params={"dashboard": "eq.sales_shadow", "kind": f"eq.{k}"}, page=1000)) for k in kinds}
    print("Pulled:", json.dumps(got), "| stored:", json.dumps(stored), "| minutes:", round((datetime.now(timezone.utc) - started).total_seconds() / 60, 1))
    for k in kinds:
        print(f"  {k}: HubSpot {totals[k]}, pulled {got[k]}, stored {stored[k]}" + ("" if totals[k] == got[k] == stored[k] else "  <-- differs"))


if __name__ == "__main__":
    main()
