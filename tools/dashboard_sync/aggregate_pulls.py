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
    put("f_nr_d", [c for c in A if ge(c, "N", W["window"]) and nonimport(c)], lambda c: (day(c[E["N"]]), R(c)))
    ha = labels["has"]
    put("s_cust_src", [c for c in A if ge(c, "C", W["month_from"])], lambda c: (month(c[E["C"]]), ha(c)))
    put("s_mql_src", [c for c in A if ge(c, "M", W["cohort"])], lambda c: (month(c[E["M"]]), ha(c)))
    five = [c for c in A if c.get("lifecyclestage") in STAGES]
    dl = [c for c in five if deliverable(c)]
    put("x_role_nd", dl, lambda c: (STL[c["lifecyclestage"]], R(c)))
    put("x_src_nd", dl, lambda c: (STL[c["lifecyclestage"]], S(c)))
    put("x_nir_nd", [c for c in dl if nonimport(c)], lambda c: (STL[c["lifecyclestage"]], R(c)))
    put("c_stage_deliverable", dl, lambda c: (STL[c["lifecyclestage"]],))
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
    stat("c_stage_totals", five, lambda c: (STL[c["lifecyclestage"]],))
    stat("x_role_n", five, lambda c: (STL[c["lifecyclestage"]], role(c)))
    stat("x_src_n", five, lambda c: (STL[c["lifecyclestage"]], labels["src"](c)))
    stat("x_nir_n", [c for c in five if nonimport(c)], lambda c: (STL[c["lifecyclestage"]], role(c)))
    return out


def write_all(C, p, now, labels, outdir, stage_counts=None):
    """Write every aggregate pull into outdir; returns {name: rows written}. stage_counts: {lifecycle label: HubSpot's own count} replaces the counts in c_stage_totals (independent of the snapshot)."""
    W = windows(p)
    now_ms = int(now.timestamp() * 1000)
    S = series(C, labels, W)
    wrote = {}

    def write(name, lines):
        with open(os.path.join(outdir, name + ".tsv"), "w", encoding="utf-8") as f:
            f.write(HEADERS[name] + "\n" + "".join(l + "\n" for l in lines))
        wrote[name] = len(lines)
    for name, cnt in S.items():
        if name in HEADERS:
            write(name, ["\t".join(k + (str(n),)) for k, n in sorted(cnt.items())])
    for name, rows in stage_stats(C, now_ms, labels).items():
        if name in HEADERS:
            write(name, ["\t".join(k + (str((stage_counts or {}).get(k[0], n)) if name == "c_stage_totals" else str(n), fmt_avg(a))) for k, (n, a) in sorted(rows.items())])
    return wrote
