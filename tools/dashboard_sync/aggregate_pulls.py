"""The aggregate pull files (daily, monthly, cohort, breakdown, funnel and stage tables) written from the contact snapshot, in the text layout of HubSpot's grouped results, with windows taken from the run date.
The grouping rules are those of agg.py / emit.py (proven against HubSpot's own grouped results in the chat); what changed is that the fixed dates became parameters and the header lines are kept in pull_headers.json.
Stage counts come from HubSpot's own totals when given (independent of the snapshot); everything else is counted from the snapshot."""
import collections
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agg  # noqa: E402
from agg import E, STAGES, dt, month, day, deliverable, nonimport, role  # noqa: E402

HEADERS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pull_headers.json"), encoding="utf-8"))
UTC = datetime.timezone.utc
STL = {"lead": "New (lead)", "2207373534": "Engaged (2207373534)", "marketingqualifiedlead": "Marketing Qualified Lead (marketingqualifiedlead)", "salesqualifiedlead": "Sales Qualified Lead (salesqualifiedlead)",
       "opportunity": "Opportunity (opportunity)"}


def stl(labels):
    """The lifecycle stage names as the tool prints them ('Label (value)'): from HubSpot's option labels when given (labels['stl']), else the fixed names above."""
    return {**STL, **(labels.get("stl") or {})}


def windows(p):
    """The dates the pulls start from, from sync.params(today): rolling day window, last three months, last nine months, and the fixed April 2025 start of the cohort tables."""
    d = lambda s: datetime.datetime.fromisoformat(s).replace(tzinfo=UTC)  # noqa: E731
    return {"cohort": d("2025-04-01"), "window": d(p["window"]), "day_from": d(p["day_from"]), "month_from": d(p["month_from"]), "eng_from": d(p["eng_from"])}


def series(C, labels, W):
    """{pull name: {key tuple: count}} from contacts whose times are milliseconds (pull_writers.tool_props)."""
    A = list(C.values())
    out = {}

    def put(name, rows, keyf):
        out[name] = dict(collections.Counter(keyf(r) for r in rows))
    has = lambda c, k: bool(c.get(E[k]))  # noqa: E731
    ge = lambda c, k, t: has(c, k) and dt(c[E[k]]) >= t  # noqa: E731
    mo = lambda k: (lambda c: (month(c[E[k]]),))  # noqa: E731
    dy = lambda k: (lambda c: (day(c[E[k]]),))  # noqa: E731
    for nm, ks in (("k_N", "N"), ("k_E", "NE"), ("k_M", "NM"), ("k_EM", "NEM")):
        rows = [c for c in A if all(has(c, k) for k in ks) and ge(c, "N", W["cohort"])]
        put(nm, rows, mo("N"))
        put(nm[:3] + "d" if len(nm) == 3 else nm + "d", [c for c in rows if deliverable(c)], mo("N"))
    put("k_Nd_daily", [c for c in A if ge(c, "N", W["window"]) and deliverable(c)], dy("N"))
    for nm, k in (("c_daily_new", "N"), ("c_daily_engaged", "E"), ("c_daily_mql", "M")):
        put(nm, [c for c in A if ge(c, k, W["window"])], dy(k))
    S, R = labels["src"], role
    put("b_new_src", [c for c in A if ge(c, "N", W["month_from"])], lambda c: (month(c[E["N"]]), S(c)))
    put("b_new_role", [c for c in A if ge(c, "N", W["month_from"])], lambda c: (month(c[E["N"]]), R(c)))
    put("b_eng_src", [c for c in A if ge(c, "E", W["eng_from"])], lambda c: (month(c[E["E"]]), S(c)))
    put("b_eng_role", [c for c in A if ge(c, "E", W["eng_from"])], lambda c: (month(c[E["E"]]), R(c)))
    put("b_new_src_d", [c for c in A if ge(c, "N", W["day_from"])], lambda c: (day(c[E["N"]]), S(c)))
    put("b_new_role_d", [c for c in A if ge(c, "N", W["day_from"])], lambda c: (day(c[E["N"]]), R(c)))
    put("b_eng_src_d", [c for c in A if ge(c, "E", W["day_from"])], lambda c: (day(c[E["E"]]), S(c)))
    put("b_eng_role_d", [c for c in A if ge(c, "E", W["day_from"])], lambda c: (day(c[E["E"]]), R(c)))
    for suf, t0 in (("", W["month_from"]), ("_w", W["cohort"])):
        put("f_es" + suf, [c for c in A if ge(c, "N", t0) and has(c, "E")], lambda c: (month(c[E["N"]]), S(c)))
        put("f_er" + suf, [c for c in A if ge(c, "N", t0) and has(c, "E")], lambda c: (month(c[E["N"]]), R(c)))
        put("f_er2" + suf, [c for c in A if ge(c, "N", t0) and has(c, "E") and nonimport(c)], lambda c: (month(c[E["N"]]), R(c)))
    put("f_nr", [c for c in A if ge(c, "N", W["month_from"]) and nonimport(c)], lambda c: (month(c[E["N"]]), R(c)))
    put("f_nr_w", [c for c in A if ge(c, "N", W["cohort"]) and nonimport(c)], lambda c: (month(c[E["N"]]), R(c)))   # from April 2025, so the older months follow HubSpot every run (the check against HubSpot counts from April 2025)
    put("f_nr_d", [c for c in A if ge(c, "N", W["window"]) and nonimport(c)], lambda c: (day(c[E["N"]]), R(c)))
    ha = labels["has"]
    put("s_cust_src", [c for c in A if ge(c, "C", W["month_from"])], lambda c: (month(c[E["C"]]), ha(c)))
    put("s_mql_src", [c for c in A if ge(c, "M", W["cohort"])], lambda c: (month(c[E["M"]]), ha(c)))
    five = [c for c in A if c.get("lifecyclestage") in STAGES]
    dl = [c for c in five if deliverable(c)]
    put("x_role_nd", dl, lambda c: (stl(labels)[c["lifecyclestage"]], R(c)))
    put("x_src_nd", dl, lambda c: (stl(labels)[c["lifecyclestage"]], S(c)))
    put("x_nir_nd", [c for c in dl if nonimport(c)], lambda c: (stl(labels)[c["lifecyclestage"]], R(c)))
    put("c_stage_deliverable", dl, lambda c: (stl(labels)[c["lifecyclestage"]],))
    return out


def fmt_avg(ms):
    """'11263h 16m (40547763198 ms)': the way HubSpot prints an average time."""
    ms = int(ms)
    return "%dh %dm (%d ms)" % (ms // 3600000, (ms % 3600000) // 60000, ms)


def stage_stats(C, now_ms, labels):
    """{name: {key tuple: (count, average ms in the current stage)}} for the contacts at the five stages."""
    five = [c for c in C.values() if c.get("lifecyclestage") in STAGES]
    out = {}

    def stat(name, rows, keyf):
        cnt, tot = collections.Counter(), collections.defaultdict(float)
        for c in rows:
            k = keyf(c)
            cnt[k] += 1
            e = agg.ms(c.get("hs_v2_date_entered_current_stage"))
            tot[k] += (now_ms - e) if e else 0
        out[name] = {k: (cnt[k], tot[k] / cnt[k]) for k in cnt}
    stat("c_stage_totals", five, lambda c: (stl(labels)[c["lifecyclestage"]],))
    stat("x_role_n", five, lambda c: (stl(labels)[c["lifecyclestage"]], role(c)))
    stat("x_src_n", five, lambda c: (stl(labels)[c["lifecyclestage"]], labels["src"](c)))
    stat("x_nir_n", [c for c in five if nonimport(c)], lambda c: (stl(labels)[c["lifecyclestage"]], role(c)))
    return out


def write_all(C, p, now, labels, outdir, stage_counts=None, deliverable_counts=None):
    """Write every aggregate pull into outdir; returns {name: rows written}. stage_counts: {lifecycle label: HubSpot's own count} replaces the counts in c_stage_totals (independent of the snapshot)."""
    W = windows(p)
    now_ms = int(now.timestamp() * 1000)
    S = series(C, labels, W)
    wrote = {}

    def write(name, lines):
        with open(os.path.join(outdir, name + ".tsv"), "w", encoding="utf-8") as f:
            f.write(HEADERS[name] + "\n" + "".join(l + "\n" for l in lines))
        wrote[name] = len(lines)
    own_d = {stl(labels)[code]: n for code, n in (deliverable_counts or {}).items() if code in stl(labels)}   # HubSpot's own deliverable counts, by the stage name the file prints
    for name, cnt in S.items():
        if name in HEADERS:
            write(name, ["\t".join(k + (str(own_d.get(k[0], n) if name == "c_stage_deliverable" else n),)) for k, n in sorted(cnt.items())])
    own = {stl(labels)[code]: n for code, n in (stage_counts or {}).items() if code in stl(labels)}   # HubSpot's own totals, by the stage name the file prints
    for name, rows in stage_stats(C, now_ms, labels).items():
        if name in HEADERS:
            write(name, ["\t".join(k + (str(own.get(k[0], n)) if name == "c_stage_totals" else str(n), fmt_avg(a))) for k, (n, a) in sorted(rows.items())])
    return wrote


PUM_EXCLUDED_LIFECYCLE = ("opportunity", "4726262995")   # Opportunity and Past Customer companies are not counted as customers (see sync.PUM_RULE_EXCLUDED)


def entity_files(contacts, leads, companies, deals, p, outdir, pipeline_label, model_label, lead_stage_label):
    """The aggregate pulls that do not come from the contact timestamps alone: c_alltime (contacts that ever entered each stage), leads_count (leads per pipeline),
    s_pum_models (companies per Commercial Model: count and patient list size, customers only) and the deal cohorts dc_* (contacts created in the window, by month,
    that reached MQL and are linked to a Sales-pipeline deal / one at Closed won / one at Closed lost / have a disqualified lead). `contacts` carries full properties (createdate, _assoc).
    Labels come from HubSpot's definitions: pipeline_label {id: name}, model_label {value: label}, lead_stage_label {stage id: name}. Returns {name: rows}."""
    def write(name, lines):
        with open(os.path.join(outdir, name + ".tsv"), "w", encoding="utf-8") as f:
            f.write(HEADERS[name] + "\n" + "".join(l + "\n" for l in lines))
        return len(lines)
    wrote = {}
    A = list(contacts.values())
    wrote["c_alltime"] = write("c_alltime", ["\t".join(str(sum(1 for c in A if c.get(E[k]))) for k in "NEMSO")])
    cnt = collections.Counter(l.get("hs_pipeline") for l in leads.values())
    wrote["leads_count"] = write("leads_count", ["%s (%s)\t%d" % (pipeline_label.get(k, k), k, n) for k, n in sorted(cnt.items(), key=lambda x: str(x[0]))])
    agg_m = {}
    for c in companies.values():
        m = c.get("current_subscription")
        if m and c.get("lifecyclestage") not in PUM_EXCLUDED_LIFECYCLE:
            a = agg_m.setdefault(m, [0, 0])
            a[0] += 1
            a[1] += int(float(c.get("patient_list_size") or 0))
    wrote["s_pum_models"] = write("s_pum_models", ["%s (%s)\t%d\t%d" % (model_label.get(m, m), m, n, s) for m, (n, s) in sorted(agg_m.items())])
    lo = p["month_from"][:7]
    sales = {i: d for i, d in deals.items() if d.get("pipeline") == "default"}
    dq_stage = {s for s, n in lead_stage_label.items() if n.startswith("Disqualified")}
    dq_contacts = {i for l in leads.values() if l.get("hs_pipeline_stage") in dq_stage for i in (l.get("_assoc") or {}).get("contacts", [])}

    def deal_in(c, stage=None):   # a Sales-pipeline deal (optionally at one stage) on the contact
        return any(i in sales and (stage is None or sales[i].get("dealstage") == stage) for i in (c.get("_assoc") or {}).get("deals", []))
    sets = {"dc_linked": lambda i, c: deal_in(c), "dc_won": lambda i, c: deal_in(c, "closedwon"), "dc_lost": lambda i, c: deal_in(c, "closedlost"), "dc_dq": lambda i, c: i in dq_contacts}
    contacts = {i: c for i, c in contacts.items() if c.get(E["M"]) and str(c[E["M"]]) > "2020-01-01"}   # the deal cohorts are of contacts that reached MQL
    for name, test in sets.items():
        m = collections.Counter(str(c["createdate"])[:7] for i, c in contacts.items() if c.get("createdate") and str(c["createdate"])[:7] >= lo and test(i, c))
        wrote[name] = write(name, ["%s-01\t%d" % (k, n) for k, n in sorted(m.items())])
    return wrote
