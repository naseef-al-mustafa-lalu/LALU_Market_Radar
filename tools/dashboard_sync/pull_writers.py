"""Snapshot records -> the pull files the build reads, in the layout of HubSpot's SQL tool: a JSON envelope of rows whose properties hold the raw value plus a `_iso` form for dates and a `_formatted` form (the label) for
options, pipelines, stages and owners. Writing exactly that layout lets every validated build rule run unchanged on API data. Counts only in logs: rows carry names and ids (as the pulls always did) and are never printed."""
import json
import re
from datetime import datetime, timezone

ISO_DT = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]00:00)$")
ESCAPED = ("dealname", "hs_lead_name", "firstname", "lastname", "company")
ISO_D = re.compile(r"^\d{4}-\d\d-\d\d$")


def _ms(v):
    s = str(v).replace("Z", "+00:00")
    return int(datetime.fromisoformat(s).astimezone(timezone.utc).timestamp() * 1000)


def _iso(ms):
    """ISO time in UTC with milliseconds, and no fraction at all when it is a whole second (as the tool writes it)."""
    base = datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    return base + ("Z" if ms % 1000 == 0 else ".%03dZ" % (ms % 1000))


def tool_props(props, record_id, labels=None, wanted=()):
    """One record's properties as the SQL tool returns them. Strings are trimmed (the API keeps trailing spaces the tool dropped); date-times become milliseconds with a `_iso` twin; date-only values become midnight UTC
    in milliseconds with a `_iso` twin; `labels` ({property: {value: label}}) add the `_formatted` label; every property in `wanted` that has no value is an empty string, as the tool returns it."""
    out = {"hs_object_id": str(record_id)}
    for k, v in props.items():
        if k == "_assoc" or v in (None, ""):
            continue
        if isinstance(v, str):
            v = v.strip()
            if k in ESCAPED:
                v = v.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")   # the tool HTML-escapes name text; the build unescapes it
        if isinstance(v, str) and ISO_DT.match(v):
            ms = _ms(v)
            out[k], out[k + "_iso"] = str(ms), _iso(ms)
        elif isinstance(v, str) and ISO_D.match(v):
            ms = _ms(v + "T00:00:00Z")
            out[k], out[k + "_iso"] = str(ms), v + "T00:00:00Z"
        else:
            out[k] = v
    for k, m in (labels or {}).items():
        if out.get(k) in m:
            out[k + "_formatted"] = m[out[k]]
    for k in wanted:
        out.setdefault(k, "")
    return out


def envelope(object_type, rows):
    """The saved-result file: [{'text': '{"results":[{"content": "<row json>"}]}', 'type': 'text'}] (what leads.load reads)."""
    results = [{"content": json.dumps({"objectTypeId": object_type, "properties": r})} for r in rows]
    return [{"text": json.dumps({"results": results}), "type": "text"}]


def write_rows(path, object_type, records, labels=None, keep=None, wanted=()):
    """records: {id: props}. keep: a filter on the properties. Rows are in id order. Returns how many were written."""
    rows = [tool_props(p, i, labels, wanted) for i, p in sorted(records.items(), key=lambda x: int(x[0])) if keep is None or keep(p)]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(envelope(object_type, rows), f)
    return len(rows)


# ---- the drop-off pull (dq_full.tsv, pipe format read by dq.py) -------------------------------------------------------------------------------------------------------------------------------------------------
DQ_LC = {"2207373534": "E", "salesqualifiedlead": "S", "marketingqualifiedlead": "M", "lead": "N", "opportunity": "O", "5640141025": "P"}
DQ_PIPE = {"lead-pipeline-id": "M", "1654501563": "R", "3996662008": "S"}


def _uk_date(v):
    """A HubSpot time (ISO or milliseconds) as a UK date 'YYYY-MM-DD'; empty when missing."""
    if v in (None, ""):
        return ""
    from zoneinfo import ZoneInfo
    ms = int(v) if str(v).isdigit() else _ms(v)
    return datetime.fromtimestamp(ms / 1000, timezone.utc).astimezone(ZoneInfo("Europe/London")).strftime("%Y-%m-%d")


def dq_rows(contacts, leads, stage_label, reason_label, tz_date=_uk_date, skipped=None):
    """Lines of the drop-off pull: every contact that reached SQL and has no deal, one line per associated lead (one blank-lead line when it has none).
    cid|name|company|lifecycle code|lead id|pipeline code|stage (D, Q or the stage name)|reason|date entered current stage|SQL date|re-engagement date|date entered Disqualified."""
    out = []
    for cid, c in sorted(contacts.items(), key=lambda x: int(x[0])):
        if not c.get("hs_v2_date_entered_salesqualifiedlead") or c.get("num_associated_deals"):
            continue
        lc = DQ_LC.get(c.get("lifecyclestage"))
        if lc is None:
            if skipped is not None:
                skipped.append(cid)   # counted and reported by the run, never silently dropped
            continue
        name = " ".join(x.strip() for x in (c.get("firstname"), c.get("lastname")) if x and x.strip())
        base = [cid, name, (c.get("company") or "").strip(), lc]
        sql = tz_date(c.get("hs_v2_date_entered_salesqualifiedlead"))
        ls = [leads[i] for i in (c.get("_assoc") or {}).get("leads", []) if i in leads]
        if not ls:
            out.append("|".join(base + ["", "", "", "", "", sql, "", ""]))
        for l in sorted(ls, key=lambda l: l.get("_id", "")):
            st = stage_label.get(l.get("hs_pipeline_stage"), l.get("hs_pipeline_stage") or "")
            st = "D" if st.startswith("Disqualified") else "Q" if st.startswith("Qualified") else st
            out.append("|".join(base + [l.get("_id", ""), DQ_PIPE.get(l.get("hs_pipeline"), ""), st, reason_label(l.get("hs_lead_disqualification_reason")), tz_date(l.get("hs_v2_date_entered_current_stage")), sql,
                                        tz_date(l.get("disqualified_lead_reengagement_date")), tz_date(l.get("hs_v2_date_entered_unqualified_stage_id_1675714327"))]))
    return out


STRAT_PIPELINE = "3996662008"
STRAT_HEADER = ["Lead Name [hs_lead_name]", "Record ID [hs_object_id]", "Object create date/time [hs_createdate]", "Lead Label [hs_lead_label]", "Company Name [company]",
                "Last Name [lastname]", "Lead Owner [hubspot_owner_id]", "First Name [firstname]", "Lead Status [hs_pipeline_stage]", "Patient List Size [patient_list_size]",
                "Object last modified date/time [hs_lastmodifieddate]", "Last Activity Date [hs_last_activity_date]", "First Touch Source Category [source_category]",
                "First Touch Source Detail 1 [um_source_detail_1]", "First Outreach Date [hs_lead_first_outreach_date]", "Job Role [job_role_standardised]",
                "Outreach activity count [hs_lead_outreach_activity_count]", "Date entered current stage [hs_v2_date_entered_current_stage]"]


def strat_rows(leads, contacts, stage_label, owner_label, label_label, tz_date=_uk_date):
    """Strategic-pipeline leads with their primary contact, as the SQL-tool table the Strategic build reads (tab-separated, header first, 'Showing n of n' footer).
    Labels: stage_label {stage id: 'Name'}, owner_label {owner id: 'Name'}, label_label {HOT: 'Hot'}; written 'Name (code)', 'Unassigned' when blank."""
    def lab(m, v):
        return "Unassigned" if not v else "%s (%s)" % (m.get(v, v), v)

    def clean(v):
        return (v or "").replace("\t", " ").replace("\n", " ")   # trailing spaces are kept, as the tool keeps them
    rows = []
    for lid, l in sorted(leads.items(), key=lambda x: int(x[0])):
        if l.get("hs_pipeline") != STRAT_PIPELINE:
            continue
        cid = l.get("hs_primary_contact_id") or next(iter((l.get("_assoc") or {}).get("contacts", [])), "")
        c = contacts.get(cid, {})
        rows.append("\t".join([
            clean(l.get("hs_lead_name")), lid, tz_date(l.get("hs_createdate")), lab(label_label, l.get("hs_lead_label")),
            clean(c.get("company")) or "Unassigned", clean(c.get("lastname")) or "Unassigned", lab(owner_label, l.get("hubspot_owner_id")),
            clean(c.get("firstname")) or "Unassigned", lab(stage_label, l.get("hs_pipeline_stage")), clean(l.get("patient_list_size")) or "Unassigned",
            tz_date(l.get("hs_lastmodifieddate")), tz_date(l.get("hs_last_activity_date")), clean(c.get("source_category")) or "Unassigned",
            clean(c.get("um_source_detail_1")) or "Unassigned", tz_date(l.get("hs_lead_first_outreach_date")) or "Unassigned", clean(c.get("job_role_standardised")) or "Unassigned",
            clean(l.get("hs_lead_outreach_activity_count")) or "0", tz_date(l.get("hs_v2_date_entered_current_stage"))]))
    return "\n".join(["\t".join(STRAT_HEADER)] + rows + ["", "Showing %d of %d total results." % (len(rows), len(rows))]) + "\n"
