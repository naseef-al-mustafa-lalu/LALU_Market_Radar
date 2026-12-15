"""Datasets built straight from the snapshot ({kind: {record id: properties}}), each a pure function. validate_builders.py checks each one against the published dataset (counts only in the output)."""
import collections
import re
from datetime import datetime, timedelta, timezone

UTC = timezone.utc


def _ms(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _date_utc(v):
    """A HubSpot timestamp (ms since 1970, or an ISO string) as 'YYYY-MM-DD' in UTC; blank when missing."""
    if v in (None, ""):
        return ""
    ms = _ms(v)
    if ms is not None:
        return datetime.fromtimestamp(ms / 1000, UTC).strftime("%Y-%m-%d")
    return str(v)[:10]


MQL = "hs_v2_date_entered_marketingqualifiedlead"


MQL_PIPELINE = "lead-pipeline-id"   # the MQL lead pipeline's id in HubSpot (queries.sql uses it literally)


def label_of(labels, group, value):
    """The label HubSpot shows for an option value (read from the property definition), else the value itself."""
    return (labels.get(group) or {}).get(value, value)


def mql_src(snap, labels=None, since="2025-04-01"):
    """[{month, hs_analytics_source, count}]: contacts by month of their first MQL date and analytics source (as HubSpot labels it)."""
    labels, cnt = labels or {}, collections.Counter()
    for c in snap["contact"].values():
        d = _date_utc(c.get(MQL))
        if d and d >= since:
            cnt[(d[:7], label_of(labels, "analytics_source", c.get("hs_analytics_source") or ""))] += 1
    return [{"month": m, "hs_analytics_source": s, "count": n} for (m, s), n in sorted(cnt.items())]


def mkt_mql_lt(snap, labels=None):
    """{contact id: [latest-touch category, latest-touch detail]} for every contact that has an MQL date."""
    return {i: [c.get("um_lt_source_category") or "", c.get("um_lt_source_detail_1") or ""] for i, c in snap["contact"].items() if c.get(MQL)}


REASON_LABELS = {   # HubSpot's value -> the wording the dashboard shows (read off the published dataset: every pair seen there agrees)
    "Stale Contact": "Stale contact", "BAD_TIMING": "Bad timing", "NOT_A_GOOD_FIT": "Not a good fit", "Other": "Other", "NO_INTEREST": "No interest", "COMPETITOR_PREFERENCE": "Competitor preference",
    "BUDGET_CONSTRAINTS": "Budget constraints", "No Response / Ghosted": "No response", "NO_DECISION_MAKING_POWER": "No decision-maker", "Engaged With Another Contact at Practice": "Engaged via another contact",
    "Unsubscribed": "Unsubscribed", "PRIOR_NEGATIVE_EXPERIENCE": "Prior bad experience", "No Email": "No email", "TECHNICAL_LIMITATIONS": "Technical limitations", "Churned Customer": "Churned customer",
    "Practice Closed/Merged": "Practice closed or merged"}


def reason_label(v, options=None):
    """The dashboard's wording for a disqualification reason (the table above, kept for the shortened wording); a reason not in the table is shown with HubSpot's own option label, so a new option appears as HubSpot names it."""
    return REASON_LABELS.get(v) or (options or {}).get(v) or v


def lead_reason(snap, labels=None):
    """[{id, r}]: the disqualification reason (as HubSpot labels it) of each MQL-pipeline lead that has one."""
    labels = labels or {}
    return [{"id": i, "r": reason_label(l["hs_lead_disqualification_reason"], labels.get("reasons"))} for i, l in sorted(snap["lead"].items(), key=lambda x: int(x[0]))
            if l.get("hs_lead_disqualification_reason") and l.get("hs_pipeline") == MQL_PIPELINE]


def deal_org(snap, labels=None):
    """[{id, t}]: open deals and 'Group' when any associated company is a group, else 'Practice'."""
    out = []
    for i, d in sorted(snap["deal"].items(), key=lambda x: int(x[0])):
        if str(d.get("hs_is_closed")).lower() == "true":
            continue
        orgs = {str((snap["company"].get(c) or {}).get("org_type") or "").lower() for c in (d.get("_assoc") or {}).get("companies", [])}
        out.append({"id": i, "t": "Group" if any("group" in o for o in orgs) else "Practice"})
    return out


_PRODUCT_TAIL = re.compile(r"\s*[-\u2013]\s*(?:\n|\s)*(?:GP\s+)?(?:eMR|ReportSure|Freemium|PAYG|Pay as you go|Subscri|Self Service|SAR)\b.*$", re.I | re.S)


def service_name(hs_name, company_name):
    """A short display name: the service's own name without the product part ("... - eMR+ - Subscription"), else the company's name. The published names were shortened by hand in places, so exact agreement is not expected."""
    n = _PRODUCT_TAIL.sub("", (hs_name or "").replace("\n", " ")).strip(" -\u2013")
    return n or company_name or ""


def svc_churn(snap, labels=None, prev=None):
    """[{id, name, created, churned, deal, company}]: every Service that is linked to a deal. Dates are UTC dates (churned is blank until it churns). A service already in the previous dataset keeps its name
    (those were shortened by hand); a new one gets the derived name."""
    kept = {r["id"]: r["name"] for r in (prev or [])}
    out = []
    for i, sv in sorted(snap["service"].items(), key=lambda x: int(x[0])):
        a = sv.get("_assoc") or {}
        if not a.get("deals"):
            continue
        comp = (a.get("companies") or [""])[0]
        out.append({"id": i, "name": kept.get(i) or service_name(sv.get("hs_name"), (snap["company"].get(comp) or {}).get("name")), "created": _date_utc(sv.get("hs_createdate")), "churned": _date_utc(sv.get("date_churned")), "deal": a["deals"][0], "company": comp})
    return out


ACTIONS = (("Marketing email click", "hs_email_last_click_date"), ("Sales email click", "hs_sales_email_last_clicked"), ("Meeting booked", "engagements_last_meeting_booked"), ("Form submission", "recent_conversion_date"))   # order = preference on an exact tie
ACTION_WINDOW_MS = 2 * 86400000    # the activity that led to the MQL is within two days of it (published gaps: 0 to 1.8 days) ...
ACTION_AFTER_MS = 3600000          # ... or at most an hour after it (a form or click is stamped seconds either side of the MQL moment)


def _ts(v):
    if v in (None, ""):
        return None
    try:
        return int(v)
    except ValueError:
        return int(datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp() * 1000)


def mql_action(snap, labels=None):
    """{contact id: what led to the MQL}: of form conversion, marketing email click, sales email click and meeting booked, the one whose time is CLOSEST to the MQL date (within two days before or an hour after);
    otherwise 'Event registration' for a contact whose source category is Webinar, else 'Not identifiable'. Read off the published labels (see DATASETS.md for how closely it reproduces them)."""
    out = {}
    for i, c in snap["contact"].items():
        m = _ts(c.get(MQL))
        if m is None:
            continue
        best = None
        for rank, (label, prop) in enumerate(ACTIONS):
            t = _ts(c.get(prop))
            if t is not None and -ACTION_AFTER_MS <= m - t <= ACTION_WINDOW_MS:
                key = (abs(m - t), rank)
                if best is None or key < best[0]:
                    best = (key, label)
        if best:
            out[i] = best[1]
            continue
        out[i] = "Event registration" if c.get("source_category") == "Webinar" else "Not identifiable"
    return out


DISCOVERY_SCHEDULED = "hs_v2_date_entered_2218634480"   # MQL pipeline stage "Discovery Call Scheduled"


def sql_src(snap, labels=None, start="2025-01", today=None):
    """[{month, count}] from `start` to the current month: MQL-pipeline leads by the month they entered Discovery Call Scheduled. Matches the published months exactly except the latest, which the published copy had not refreshed."""
    cnt = collections.Counter(_date_utc(l.get(DISCOVERY_SCHEDULED))[:7] for l in snap["lead"].values() if l.get("hs_pipeline") == MQL_PIPELINE and l.get(DISCOVERY_SCHEDULED))
    now = today or datetime.now(UTC)
    y, m, out = int(start[:4]), int(start[5:7]), []
    while (y, m) <= (now.year, now.month):
        k = "%04d-%02d" % (y, m)
        out.append({"month": k, "count": cnt.get(k, 0)})
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


COHORT_FIELDS = ["month", "sql", "nA", "sumA", "nB", "sumB", "nC", "sumC"]
COHORT_NOTE = ("Per cohort month (month the contact entered New): [month, contacts that reached SQL, then the number of contacts and total days for MQL to SQL (MQL date to SQL date), SQL to Opportunity "
               "(SQL date to the first Sales deal created) and Opportunity to Won (that deal created to closed won)]. Contacts whose first Sales deal was created before they reached SQL are left out of SQL to Opportunity.")
SALES_PIPELINE = "default"


def _day(v, tz):
    """A HubSpot timestamp as a date in the given time zone (UTC or Europe/London); None when blank."""
    t = _ts(v)
    if t is None:
        return None
    return datetime.fromtimestamp(t / 1000, tz).date()


def cohort_days(snap, labels=None, today=None, tz="Europe/London", start="2025-04"):
    """{note, fields, rows}: for each month contacts entered New (from `start` to the last complete month), [month, contacts that reached SQL, n and total days MQL->SQL, n and total days SQL->first Sales deal created
    (only when that deal was created on or after the SQL date), n and total days first Sales deal created->closed won (only when that deal is won)]. Dates are whole days in `tz` (default UK time, as the runbook says; UTC gives the same figures on the published data)."""
    from zoneinfo import ZoneInfo
    tz = tz or UTC
    if isinstance(tz, str):
        tz = ZoneInfo(tz)
    now = today or datetime.now(UTC)
    rows = {}
    for c in snap["contact"].values():
        sql, new = _day(c.get("hs_v2_date_entered_salesqualifiedlead"), tz), _day(c.get("hs_v2_date_entered_lead"), tz)
        if sql is None or new is None or new.strftime("%Y-%m") < start:
            continue
        r = rows.setdefault(new.strftime("%Y-%m"), [0, 0, 0, 0, 0, 0, 0])
        r[0] += 1
        mql = _day(c.get(MQL), tz)
        if mql is not None and sql >= mql:
            r[1] += 1
            r[2] += (sql - mql).days
        deals = [snap["deal"][d] for d in (c.get("_assoc") or {}).get("deals", []) if d in snap["deal"] and snap["deal"][d].get("pipeline") == SALES_PIPELINE and snap["deal"][d].get("createdate")]
        if deals:
            first = min(deals, key=lambda d: _ts(d["createdate"]))
            created = _day(first["createdate"], tz)
            if created >= sql:
                r[3] += 1
                r[4] += (created - sql).days
            won = _day(first.get("closedate"), tz) if str(first.get("hs_is_closed_won")).lower() == "true" else None
            if won is not None:
                r[5] += 1
                r[6] += (won - created).days
    out, y, m = [], int(start[:4]), int(start[5:7])
    while (y, m) < (now.year, now.month):
        k = "%04d-%02d" % (y, m)
        out.append([k] + rows.get(k, [0] * 7))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return {"note": COHORT_NOTE, "fields": COHORT_FIELDS, "rows": out}


DQ_WAIT_DAYS = 56
DQ_LIFECYCLE = {"lead": "New", "marketingqualifiedlead": "MQL", "salesqualifiedlead": "SQL", "5640141025": "Prospecting"}   # New, MQL, SQL or Prospecting (the reset segment's lifecycle stages)
DQ_RULE = ("Matches the reset segment 4947: New, MQL, SQL or Prospecting; every lead in an allowed stage; no open deal; overdue = latest disqualified date {cut} or earlier (or SQL date {cut} or earlier with no "
           "disqualified date and no direct Service); a Bad Timing lead is held only until its requested re-engagement date.")


def dq_segment(snap, labels=None, today=None):
    """{asof, wait, left, n, names, members, rule}: contacts who reached SQL and are at New, MQL, SQL or Prospecting. Those with an open lead, an open deal or a direct Service are listed as left out; the rest are members:
    overdue (the latest disqualified date, or with no disqualified lead the SQL date, is 56 or more days back) or waiting (inside the 56 days, or a Bad Timing lead before its re-engagement date)."""
    labels = labels or {}
    if today is None:
        today = datetime.now(UTC).date()
    elif isinstance(today, datetime):
        today = today.date()
    cut = today - timedelta(days=DQ_WAIT_DAYS)
    stage_label = labels.get("lead_stage") or {}
    svc_contacts = {c for sv in snap["service"].values() for c in (sv.get("_assoc") or {}).get("contacts", [])}
    members, left = [], {"open_lead": [], "open_deal": [], "service": []}
    for cid, c in snap["contact"].items():
        lc = DQ_LIFECYCLE.get(c.get("lifecyclestage"))
        sql = _day(c.get("hs_v2_date_entered_salesqualifiedlead"), UTC)
        if lc is None or sql is None:
            continue
        name = " ".join(x for x in (c.get("firstname"), c.get("lastname")) if x)
        leads = [snap["lead"][i] for i in (c.get("_assoc") or {}).get("leads", []) if i in snap["lead"]]
        stages = [stage_label.get(l.get("hs_pipeline_stage"), l.get("hs_pipeline_stage")) for l in leads]
        deals = [snap["deal"][i] for i in (c.get("_assoc") or {}).get("deals", []) if i in snap["deal"]]
        if any(st not in ("Disqualified", "Qualified") for st in stages):
            left["open_lead"].append(name)
            continue
        if any(str(d.get("hs_is_closed")).lower() != "true" for d in deals):
            left["open_deal"].append(name)
            continue
        if cid in svc_contacts:
            left["service"].append(name)
            continue
        dqs = [l for l, st in zip(leads, stages) if st == "Disqualified"]
        row = {"id": cid, "name": name, "co": c.get("company") or "", "lc": lc, "sql": sql.isoformat(), "dq": "", "reason": "", "days": (today - sql).days,
               "lead": ("Disqualified" if dqs else (stages[0] if stages else "none")), "deal": ("closed" if deals else "none")}
        if dqs:
            last = max(dqs, key=lambda l: _day(l.get("hs_v2_date_entered_unqualified_stage_id_1675714327") or l.get("hs_v2_date_entered_current_stage"), UTC))
            dq = _day(last.get("hs_v2_date_entered_unqualified_stage_id_1675714327") or last.get("hs_v2_date_entered_current_stage"), UTC)
            reason = (labels.get("lead_reason") or {}).get(last.get("hs_lead_disqualification_reason"), last.get("hs_lead_disqualification_reason") or "")
            reeng = _day(last.get("disqualified_lead_reengagement_date"), UTC) if str(reason).lower().startswith("bad timing") else None
            row.update(dq=dq.isoformat(), reason=reason, path="dq")
            row["st"] = "waiting" if (reeng and reeng > today) or dq > cut else "overdue"
        else:
            row.update(path="sql", st="overdue" if sql <= cut else "waiting")
        members.append(row)
    n_over_dq = sum(1 for m in members if m["st"] == "overdue" and m["path"] == "dq")
    n_over_sql = sum(1 for m in members if m["st"] == "overdue" and m["path"] == "sql")
    n_left = sum(len(v) for v in left.values())
    return {"asof": today.isoformat(), "wait": DQ_WAIT_DAYS, "left": {k: len(v) for k, v in left.items()},
            "n": {"overdue_dq": n_over_dq, "overdue_sql": n_over_sql, "waiting": sum(1 for m in members if m["st"] == "waiting"), "left": n_left, "sql_total": len(members) + n_left},
            "names": {k: ", ".join(sorted(v)) for k, v in left.items()}, "members": sorted(members, key=lambda m: (m["st"] != "overdue", m["sql"], m["id"])), "rule": DQ_RULE.format(cut=cut.strftime("%-d %b"))}


EVENT_NAMES = (("best practice", "Best Practice"), ("lmc", "LMC Conference"), ("management in practice", "Management In Practice"), ("digital transformation", "Digital Transformation Summit (Pathfinder)"))
EVENT_TEXT_FIELDS = ("first_conversion_event_name", "recent_conversion_event_name", "um_source_detail_1", "um_lt_source_detail_1", "hs_analytics_first_touch_converting_campaign", "hs_analytics_last_touch_converting_campaign")
EVENT_PIPELINES = ("default", "2298660077")   # Sales and Conversion
EVENT_NOTE = ("Contacts and deals linked to an event: contacts whose first or latest touch category is Event (the event is named by the form, source or campaign text where it says one). touch: for each contact linked to an event, the event and the date of that touch. "
              "deals: Sales and Conversion pipeline deals linked to the event, [event, deal id, status, created, closed or expected close, amount, PuM (contracted patient list size, else patient list size), contact's MQL date, event date].")


def _event_in(text):
    low = (text or "").lower()
    return next((name for key, name in EVENT_NAMES if key in low), None)


def event_of(c):
    """(event, the field that named it) for a contact linked to an event: its first-touch or latest-touch category is Event (the figure HubSpot gives independently, so the sync can check it).
    The event is the one named in its form, source or campaign text; else its latest-touch detail; else the first-touch detail; else Other."""
    if "Event" not in (c.get("source_category"), c.get("um_lt_source_category")):
        return None, None
    for f in EVENT_TEXT_FIELDS:
        e = _event_in(c.get(f))
        if e:
            return e, f
    for cat, det in (("um_lt_source_category", "um_lt_source_detail_1"), ("source_category", "um_source_detail_1")):
        if c.get(cat) == "Event":
            return (_event_in(c.get(det)) or "Other"), cat
    return None, None


def _num(v):
    f = float(v or 0)
    return int(f) if f == int(f) else round(f, 2)


def event_deals(snap, labels=None):
    """{note, contacts, deals, touch}: see EVENT_NOTE. A deal is linked to an event through an associated contact that is linked to it, or through its own first or latest source category being Event."""
    ev, touch, counts = {}, {}, collections.Counter()
    for i, c in snap["contact"].items():
        e, field = event_of(c)
        if not e:
            continue
        ev[i] = e
        counts[e] += 1
        prop = "recent_conversion_date" if field == "recent_conversion_event_name" else "first_conversion_date"
        touch[i] = {e: _date_utc(c.get(prop)) or _date_utc(c.get("createdate"))}
    deals = []
    for i, d in snap["deal"].items():
        if d.get("pipeline") not in EVENT_PIPELINES:
            continue
        linked = sorted((c for c in (d.get("_assoc") or {}).get("contacts", []) if c in ev), key=int)
        c = snap["contact"].get(linked[0]) if linked else None
        if linked:
            event, when = ev[linked[0]], list(touch[linked[0]].values())[0]
        elif d.get("ft_source_category") == "Event" or d.get("lt_source_category") == "Event":
            event, when = (_event_in(d.get("lt_source_detail_1")) or _event_in(d.get("ft_source_detail_1")) or "Other"), ""
        else:
            continue
        won = str(d.get("hs_is_closed_won")).lower() == "true"
        status = "won" if won else ("lost" if str(d.get("hs_is_closed")).lower() == "true" else "open")
        deals.append([event, i, status, _date_utc(d.get("createdate")), _date_utc(d.get("closedate")), _num(d.get("amount")), _num(d.get("contracted_patient_list_size") or d.get("patient_list_size")),
                      _date_utc((c or {}).get(MQL)), when])
    deals.sort(key=lambda r: (r[3], int(r[1])))
    return {"note": EVENT_NOTE, "contacts": dict(counts), "deals": deals, "touch": touch}


PROSP_PIPELINE = "1654501563"   # the Prospecting lead pipeline's id in HubSpot
CLOSED_LEAD_STAGES = ("qualified", "disqualified", "unqualified", "re-engage")   # stage names (lower case) that end or park a lead (Re-engage waits for its return date)
ATTR_NOTE = ("The lead's own attribution (Sales Bible v2), stamped once when the lead is created; deals carry a copy from their primary lead (New Business deals only). "
             "Fields hold HubSpot's internal values (stable); `labels` maps them to the names HubSpot shows. c source category, d1 source detail 1, d2 campaign or event slug "
             "(Lead Source Detail 2, the key of the monday ROI board), ct converting touch, ctd its detail 1, op pipeline at creation (pipeline id), pc prospecting campaign, sdr initial SDR. "
             "A blank field is left out.")
ATTR_PROPS = {"c": "lead_source_category", "d1": "lead_source_detail_1", "ct": "converting_touch_category", "ctd": "converting_touch_detail_1"}
# Source category value -> the group the Marketing page reports (rule agreed 14 Dec 2026). Website-button and marketing-email bookings are already
# recorded as Direct Traffic or Email Marketing, so Meeting Link is the sales team's own booking links.
SOURCE_GROUP = {"Event": "Marketing sourced", "Webinar": "Marketing sourced", "Email Marketing": "Marketing sourced", "Paid Media": "Marketing sourced",
                "Direct Traffic": "Marketing sourced", "Organic": "Marketing sourced",
                "Import": "Outbound and sales-led", "Oscar API": "Outbound and sales-led", "Sales": "Outbound and sales-led", "Meeting Link": "Outbound and sales-led",
                "Referrals": "Other", "Other": "Other", "Workflow": "Other", "Unknown": "Unknown"}   # Unknown is an exception (should be 0): shown on its own, never hidden


def _attr(rec, extra):
    out = {}
    for key, prop in list(ATTR_PROPS.items()) + list(extra):
        v = (rec.get(prop) or "").strip()
        if v:
            out[key] = v
    if rec.get("lead_source_detail_2"):
        out["d2"] = rec["lead_source_detail_2"].strip()
    return out


def _attr_labels(labels, extra):
    opts = labels.get("options") or {}
    out = {k: dict(opts.get(p) or {}) for k, p in list(ATTR_PROPS.items()) + [(k, p) for k, p in extra if k != "op"]}
    out["op"] = dict(labels.get("pipelines") or {})
    out["rc"] = dict(opts.get("recent_campaign") or {})   # the Recent Campaign options: email leads carry that value as their code, as it is
    out["group"] = dict(SOURCE_GROUP)
    return out


LEAD_EXTRA = (("op", "original_lead_pipeline"), ("pc", "prospecting_campaign"), ("sdr", "initial_sdr"))
DEAL_EXTRA = (("op", "originating_lead_pipeline"), ("pc", "deal_prospecting_campaign"), ("sdr", "deal_initial_sdr"))
NEW_BUILDERS = ("lead_attr", "deal_attr", "prosp_leads", "deal_lead")   # new datasets with no published copy yet: built in dashboard_build, kept out of BUILDERS (validate_builders compares those with the published copy)


MQL_LEAD_PIPELINE = "lead-pipeline-id"


LEAD_SQL_DATES = ("hs_v2_date_entered_2218634480", "hs_v2_date_entered_4992794873", "hs_v2_date_entered_qualified_stage_id_233247981")   # Discovery Call Scheduled, Discovery Call Completed, Qualified


def _org(rec, own):
    """The organisation a lead or deal belongs to, for counting PuM once: its first linked company, else itself (own: a key no company can have)."""
    cos = (rec.get("_assoc") or {}).get("companies") or []
    return str(cos[0]) if cos else own


def _lead_figs(l, lid=""):
    """cr created date, mq 1 when the lead started in the MQL pipeline or is in it now (the MQL rule), pl its Patient List Size, co its organisation (a company id, or l<lead id>), sq the date it reached SQL
    (the earliest of Discovery Call Scheduled, Completed and Qualified), cu its pipeline now: what the Marketing page's cohort figures count per lead."""
    out = {"cr": _date_utc(l.get("hs_createdate")), "co": _org(l, "l" + str(lid)), "cu": l.get("hs_pipeline") or ""}
    if MQL_LEAD_PIPELINE in (l.get("original_lead_pipeline"), l.get("hs_pipeline")):
        out["mq"] = 1
    if l.get("patient_list_size"):
        out["pl"] = _num(l["patient_list_size"])
    if l.get("hubspot_owner_id"):
        out["ow"] = str(l["hubspot_owner_id"])   # the lead's HubSpot owner (a name is in the labels); no ow = no owner
    sq = sorted(d for d in (_date_utc(l.get(k)) for k in LEAD_SQL_DATES) if d)
    if sq:
        out["sq"] = sq[0]
    return {k: v for k, v in out.items() if v not in ("", None)}


def _deal_figs(d):
    """cr created date, st won, lost or open, am the amount, cp the contracted patient list size (Won PuM)."""
    won = str(d.get("hs_is_closed_won")).lower() == "true"
    out = {"cr": _date_utc(d.get("createdate")), "st": "won" if won else ("lost" if str(d.get("hs_is_closed")).lower() == "true" else "open"), "am": _num(d.get("amount"))}
    if d.get("contracted_patient_list_size"):
        out["cp"] = _num(d["contracted_patient_list_size"])
    return {k: v for k, v in out.items() if v not in ("", None)}


def lead_attr(snap, labels=None):
    """{note, labels, leads: {lead id: {c, d1, d2, ct, ctd, op, pc, sdr}}}: every lead's own attribution (see ATTR_NOTE). Replaces the contact first and latest touch for Source and Campaign."""
    labels = labels or {}
    rows = {i: dict(a, **_lead_figs(snap["lead"][i], i)) for i, a in ((i, _attr(l, LEAD_EXTRA)) for i, l in sorted(snap["lead"].items(), key=lambda x: int(x[0]))) if a}
    lab = _attr_labels(labels, LEAD_EXTRA)
    used = {a["ow"] for a in rows.values() if a.get("ow")}
    lab["ow"] = {k: v for k, v in (labels.get("owners") or {}).items() if k in used}   # owner names for the owners that appear
    return {"note": ATTR_NOTE + " cr created, mq 1 for an MQL (started in the MQL pipeline or in it now), pl Patient List Size, co organisation, sq date it reached SQL, cu pipeline now, ow HubSpot owner id.", "labels": lab, "leads": rows}


def deal_attr(snap, labels=None):
    """{note, labels, deals: {deal id: {c, d1, d2, ct, ctd, op, pc, sdr}}}: each deal's attribution copied from its primary lead (see ATTR_NOTE). Replaces the deal first and latest touch fields."""
    labels = labels or {}
    rows = {i: dict(a, **_deal_figs(snap["deal"][i])) for i, a in ((i, _attr(d, DEAL_EXTRA)) for i, d in sorted(snap["deal"].items(), key=lambda x: int(x[0]))) if a}
    return {"note": ATTR_NOTE + " cr created, st won, lost or open, am amount, cp contracted patient list size.", "labels": _attr_labels(labels, DEAL_EXTRA), "deals": rows}


def is_new_business(d, types=None):
    """True for a New Business deal: its Deal Type (or the label of that option) reads New Business ("newbusiness", "New Business GP eMR" ...). A deal with no type is not New Business."""
    raw = str(d.get("dealtype") or "")
    text = raw + " " + str((types or {}).get(raw) or "")
    return bool(re.search(r"new\s*business", text, re.I))


def deal_lead(snap, labels=None):
    """{note, deals: {deal id: {cr, st, am, cp, cd, pp, co, pl?, mp?}}}: every deal with its primary lead (the lead linked with the primary association, deal to lead type 583). A deal with two primary leads is credited to the
    earliest-created one and flagged (mp 1); a deal with no primary lead in the snapshot has no pl (an unattributed deal). cr created, st won, lost or open, am amount, cp contracted patient list size (else the
    patient list size), cd close date, pp pipeline, co organisation (its first company, else itself, so PuM is counted once per organisation)."""
    leads, rows = snap["lead"], {}
    types = ((labels or {}).get("options") or {}).get("dealtype") or {}
    for i, d in sorted(snap["deal"].items(), key=lambda x: int(x[0])):
        a = d.get("_assoc") or {}
        row = {"cr": _date_utc(d.get("createdate")), "st": _deal_figs(d).get("st"), "am": _num(d.get("amount")), "pp": d.get("pipeline") or "", "co": _org(d, "d" + str(i)), "nb": 1 if is_new_business(d, types) else None}
        cp = d.get("contracted_patient_list_size") or d.get("patient_list_size")
        if cp:
            row["cp"] = _num(cp)
        if d.get("closedate"):
            row["cd"] = _date_utc(d.get("closedate"))
        prim = [x for x in a.get("lead_primary") or [] if x in leads]
        if prim:
            row["pl"] = min(prim, key=lambda x: (str(leads[x].get("hs_createdate") or "~"), int(x)))
            if len(prim) > 1:
                row["mp"] = 1
        rows[i] = {k: v for k, v in row.items() if v not in ("", None)}
    return {"note": "Each deal once, by id, with its primary lead (pl): the lead linked as the primary lead (association 583). mp 1 = more than one primary lead (the earliest-created is credited). "
                    "No pl = an unattributed deal. nb 1 = a New Business deal (the Marketing figures count these only). cr created, st won/lost/open, am amount, cp contracted patient list size, cd close date, pp pipeline, co organisation.", "deals": rows}


def prosp_leads(snap, labels=None):
    """[{id, name, created, stage, since, pum, camp, owner, sdr, open, c, d1, d2}]: every lead created in, or now in, the Prospecting pipeline, for the Origination › Prospecting tab
    (in place of its sample data). camp is the Prospecting Campaign's internal value (a slug: the page shows the monday item's name for it, else the slug; '' when blank);
    sdr is the Initial SDR value (lead_attr's labels name it); open is false at Qualified, Disqualified, Unqualified and Re-engage."""
    labels = labels or {}
    stage_label, owners = labels.get("lead_stage") or {}, labels.get("owners") or {}
    out = []
    for i, l in sorted(snap["lead"].items(), key=lambda x: int(x[0])):
        if l.get("hs_pipeline") != PROSP_PIPELINE and l.get("original_lead_pipeline") != PROSP_PIPELINE:
            continue
        stage = stage_label.get(l.get("hs_pipeline_stage"), l.get("hs_pipeline_stage") or "")
        row = {"id": i, "name": (l.get("hs_lead_name") or "").strip(), "created": _date_utc(l.get("hs_createdate")), "stage": stage,
               "since": _date_utc(l.get("hs_v2_date_entered_current_stage")), "pum": _num(l.get("patient_list_size")) if l.get("patient_list_size") else None,
               "camp": (l.get("prospecting_campaign") or "").strip(), "owner": owners.get(str(l.get("hubspot_owner_id") or ""), "") or "Unassigned",
               "sdr": (l.get("initial_sdr") or "").strip(), "open": stage.lower() not in CLOSED_LEAD_STAGES}
        row.update({k: v for k, v in _attr(l, ()).items() if k in ("c", "d1", "d2")})
        out.append(row)
    return out


def sync_run_row(run, id_suffix=""):
    """One row of the Latest syncs table from a dashboard_sync_runs row: id (the UK date, with a suffix when there are several that day), start time in UK time, mode, HubSpot calls, records read, what was pulled, checks passed and total, and the report."""
    from zoneinfo import ZoneInfo
    start = datetime.fromisoformat(str(run["started_at"]).replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/London"))
    recs = run.get("records") or {}
    kinds = {k: v for k, v in recs.items() if k != "api_calls" and isinstance(v, int)}
    full = run.get("mode") == "full"
    pulled = ", ".join(f"{v:,} {k}{'' if v == 1 else 's'}" for k, v in kinds.items() if v) or "nothing"
    return {"id": start.strftime("%Y-%m-%d") + id_suffix, "at": start.strftime("%Y-%m-%d %H:%M"), "mode": "Full rebuild" if full else "Changes only", "calls": int(recs.get("api_calls") or 0), "read": sum(kinds.values()),
            "changed": ("Full rebuild of the snapshot: " if full else "Changed since the last run: ") + pulled, "pass": int(run.get("checks_agree") or 0), "total": int(run.get("checks_total") or 0), "note": run.get("report") or ""}


def sync_runs(snap, labels=None, prev=None, runs=None):
    """The Latest syncs table: the earlier rows (written by hand in chat) kept as they are, then one row for each finished automatic run (ok or checks_failed), oldest first. A run already listed is not added again."""
    rows = list(prev or [])
    have = {r["at"] for r in rows}   # a run is identified by its start minute
    per_day = collections.Counter(r["id"][:10] for r in rows)
    for run in sorted((x for x in (runs or []) if x.get("status") in ("ok", "checks_failed")), key=lambda x: x["started_at"]):
        row = sync_run_row(run)
        if row["at"] in have:
            continue
        n = per_day[row["id"][:10]]
        if n:
            row = sync_run_row(run, "-run%d" % (n + 1))
        per_day[row["id"][:10]] += 1
        have.add(row["at"])
        rows.append(row)
    return rows


def add_current_run(datasets, run):
    """The `add_run` hook of dashboard_sync.run: put this run's own row into datasets['sync_runs'] (the rows already there are kept), so the Latest syncs table shows the run that published it."""
    datasets["sync_runs"] = sync_runs(None, prev=datasets.get("sync_runs"), runs=[run])


BUILDERS = {"sql_src": sql_src, "mql_action": mql_action, "svc_churn": svc_churn, "mql_src": mql_src, "mkt_mql_lt": mkt_mql_lt, "lead_reason": lead_reason, "deal_org": deal_org}
