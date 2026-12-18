"""Needs-attention reasons and data quality checks (Calculations sheet), with the thresholds from the team's settings."""
import html
import re
from difflib import SequenceMatcher

import pandas as pd

from .figures import live_service, reports
from .rules import BREACH_SIG, FREEMIUM_PIPE, LEAVING, MODEL_RANK, ENDED, NOTICE_STAGE, NV, PILOT, REP, money

REASONS = ["Notice date soon", "Notice date passed", "Renewal due", "Volume drop", "Backlog", "Breaching freemium", "Pilot ending", "Pilot overdue",
           "CSM sentiment At-Risk", "Leaving on 31st Jan", "Health status At-Risk"]
SETTING_OF = {"Notice date soon": "notice", "Renewal due": "renewal", "Notice date passed": "passed", "Volume drop": "drop", "Backlog": "backlog",
              "Breaching freemium": "breach", "Pilot ending": "pilotEnd", "Pilot overdue": "pilotOver", "CSM sentiment At-Risk": "sentiment",
              "Leaving on 31st Jan": "leaving", "Health status At-Risk": "health"}


def current_services(s):
    """{practice code: its current service row} (Joins: Subscription, GP eMR, Modality, PAYG, SAR only, Freemium; converted, ceased or churned last)."""
    x = s[~s["GP ODS Code"].isin(["", NV])].copy()
    x["_ended"] = x["stage"].isin(ENDED)
    x["_rank"] = x["Commercial Model"].map(lambda m: MODEL_RANK.index(m) if m in MODEL_RANK else len(MODEL_RANK))
    x["_order"] = range(len(x))
    x = x.sort_values(["GP ODS Code", "_ended", "_rank", "_order"])
    return {c: g.iloc[0] for c, g in x.groupby("GP ODS Code", sort=False)}


def needs_attention(d, s, today, month, prev, settings, cur=None):
    """{reason: {'services': n or None, 'practices': {code}, 'service_ids': [...]}} for the reasons switched on in Settings."""
    a, b, on = settings["a"], settings["b"], settings["on"]
    t = pd.Timestamp(today)
    win = lambda k: t + pd.Timedelta(days=int(a.get(k, 90)))   # noqa: E731
    sv = {"Notice date soon": s[s["Cancellation Notice Date _d"].between(t, win("notice"))],
          "Notice date passed": s[(s["stage"] == NOTICE_STAGE) & (s["Cancellation Notice Date _d"] < t)],
          "Renewal due": s[s["live"] & s["Contract Renewal Date _d"].between(t, win("renewal"))],
          "Breaching freemium": s[s["eMR+ Freemium Usage"] == BREACH_SIG],
          "Pilot ending": s[(s["stage"] == PILOT) & s["Pilot End Date _d"].between(t, win("pilotEnd"))],
          "Pilot overdue": s[(s["stage"] == PILOT) & (s["Pilot End Date _d"] < t)],
          "CSM sentiment At-Risk": s[s["CSM Sentiment"] == "At-Risk"],
          "Leaving on 31st Jan": s[s["stage"] == LEAVING],
          "Health status At-Risk": s[s["Customer Health Score Status"] == "At-Risk"]}
    cur = cur if cur is not None else current_services(s)
    out = {}
    for k, v in sv.items():
        ids = set(v["Service ID"])
        out[k] = {"services": len(v), "service_ids": sorted(ids), "practices": {c for c in set(v["GP ODS Code"]) - {"", NV} if c in cur and cur[c]["Service ID"] in ids}}
    rep = reports(d)
    by = rep[rep["practice"] != ""].groupby(["practice", "month"])["Deal ID"].nunique().unstack(fill_value=0)
    cur_m = by[month] if month in by else pd.Series(0, index=by.index)
    before = by[prev] if prev in by else pd.Series(0, index=by.index)
    drop = by[(before >= int(b.get("drop", 40))) & (cur_m <= before * (1 - float(a.get("drop", 30)) / 100))].index
    op = rep[(rep["bucket"] == "in_progress") & (rep["practice"] != "")].drop_duplicates(["Deal ID", "practice"])
    old = op[(t - op["created"]).dt.days > int(b.get("backlog", 30))].groupby("practice").size()
    out["Volume drop"] = {"services": None, "service_ids": [], "practices": set(drop), "detail": {c: [int(before.get(c, 0)), int(cur_m.get(c, 0))] for c in drop}}
    out["Backlog"] = {"services": None, "service_ids": [], "practices": set(old[old >= int(a.get("backlog", 20))].index), "detail": {c: int(n) for c, n in old.items()}}
    return {k: v for k, v in out.items() if on.get(SETTING_OF[k], True)}


def notice_after_renewal(live):
    """Live services whose cancellation notice date falls after the contract renewal date (a data entry slip in HubSpot; the notice has to come first)."""
    bad = live[live["Cancellation Notice Date _d"].notna() & live["Contract Renewal Date _d"].notna() & (live["Cancellation Notice Date _d"] > live["Contract Renewal Date _d"])]
    return [(r["Service ID"], r["Company"] if r["Company"] not in ("", NV) else r["Name"],
             "Notice date %s is after the renewal date %s" % (r["Cancellation Notice Date _d"].strftime("%-d %b %Y"), r["Contract Renewal Date _d"].strftime("%-d %b %Y")), 1, "Service", 2)
            for _, r in bad.iterrows()]


NAME_STOP = {"medical", "centre", "center", "surgery", "surgeries", "practice", "group", "health", "healthcare", "the", "partnership", "modality", "general", "family", "road", "street"}


def _name_tokens(n):
    return {w for w in re.sub(r"[^a-z0-9 ]", " ", html.unescape(n or "").lower()).split() if len(w) >= 4 and w not in NAME_STOP}


def _edit_distance(a, b, limit=2):
    """The Levenshtein distance between two words, or limit + 1 once it is certain to exceed the limit."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        if min(cur) > limit:
            return limit + 1
        prev = cur
    return prev[-1]


def _similar_word(w, others):
    """A significant word matches when it is within an edit distance of 2 of a word of the other name (a typo), or about 80% similar for longer words."""
    return any(_edit_distance(w, o) <= 2 or SequenceMatcher(None, w, o).ratio() >= 0.8 for o in others)


def names_differ(name, other):
    """True when a name shares no significant word with the other. Abbreviations, case, punctuation and `&` do not count, and neither does a typo: a word within an edit distance of 2 (or about 80% similar) of a word in the other name matches."""
    if not name or not other:
        return False
    a, b = re.sub(r"[^a-z0-9]", "", html.unescape(name).lower()), re.sub(r"[^a-z0-9]", "", html.unescape(other).lower())
    if a in b or b in a:
        return False
    ta, tb = _name_tokens(name), _name_tokens(other)
    return not (ta & tb or any(_similar_word(w, tb) for w in ta))


PLACEHOLDER = re.compile(r"^(nhs\s*mail|nhs(\.net)?|n/?a|none|unknown|tbc|test|self|private|home|other|gp|surgery|-+|\.+|\?+|x+)$", re.I)
ODS = re.compile(r"^(?=[a-z0-9]*\d)(?=[a-z0-9]*[a-z])[a-z0-9]{5,9}$", re.I)   # a practice code (letter and 5 digits) or a branch code (up to 9 characters, with a digit)


def _norm(n):
    return re.sub(r"[^a-z0-9]", "", html.unescape(n or "").lower())


def contact_company_mismatches(live, lookup=None):
    """The contacts whose free-text Company name does not fit any live service they are linked to: HubSpot workflows copy a service's contact into the notes of its tasks, so a wrong company name there follows the contact into the
    team's tasks. A contact linked to several services is judged against every one of them and flagged only when the name fits none (the row names the first service). One row per contact, opening the contact record.
    `lookup` is {"practices": {practice code: {"name", "codes": {the practice's code and its branch codes}, "names": [names that fit: the practice, its branch sites, its provider group, network, PCN and federation],
    "sisters": {another practice of the same group, PCN or federation: that group}}}, "owner": {any code: the practice it belongs to}}. A company name that is an ODS code fits when it is the practice's code or one of its branch
    codes, otherwise it says which practice the code belongs to; a placeholder (NHSmail, blank-ish) is "not a practice"; a typo or an abbreviation fits; a sister practice of the same group is listed as such.
    -> [(contact ID, name, detail, 1, "Contact", priority)]: Medium (2) for a mismatch and for a code that belongs to another practice, Low (3) for the rest"""
    from .codes import resolve
    if "Contacts" not in live:
        return []
    lookup = lookup or {}

    def judge(free, company, info, ods):
        """None when the name fits this service, else (detail, priority)."""
        if ODS.match(free):
            code = free.upper()
            if code in (info.get("codes") or set()) or (not info and code == (ods or "").upper()):
                return None
            owner = (lookup.get("owner") or {}).get(code)
            return (("Company name “%s” is a practice code that belongs to %s; the service is linked to %s" % (free, owner, company), 2) if owner
                    else ("Company name “%s” is a practice code that is not a known practice; the service is linked to %s" % (free, company), 3))
        if PLACEHOLDER.match(free) or not re.search(r"[a-z]{3}", free, re.I):
            return ("Company name “%s” isn't a practice (the service is linked to %s)" % (free, company), 3)
        if any(not names_differ(free, n) or _norm(free) in _norm(n) for n in [company] + list(info.get("names") or [])):
            return None
        sis = next(((n, g) for n, g in (info.get("sisters") or {}).items() if not names_differ(free, n)), None)
        if sis:
            return ("Company name “%s” is a sister practice in the same group (%s); the service is linked to %s" % (free, sis[1], company), 3)
        return ("Company name “%s” on the contact; the service is linked to %s" % (free, company), 2)

    found, fits = {}, set()
    for _, r in live.iterrows():
        company = r["Company"] if r["Company"] not in ("", NV) else ""
        ods = r.get("GP ODS Code") if r.get("GP ODS Code") not in ("", NV, None) else ""
        info = (lookup.get("practices") or {}).get(resolve(ods) if ods else "") or {}
        for c in r["Contacts"] if isinstance(r["Contacts"], list) else []:
            free = (c.get("company") or "").strip()
            if not company or not free or c.get("id") in fits:
                continue
            verdict = judge(free, company, info, ods)
            if verdict is None:
                fits.add(c.get("id"))   # fits one of its services: not flagged
                found.pop(c.get("id"), None)
            elif c.get("id") not in found:
                found[c.get("id")] = (c.get("id"), c.get("name") or c.get("email") or "–", verdict[0], 1, "Contact", verdict[1])
    return list(found.values())


def renewal_leftovers(live):
    """Live services with no Commercial Model that sit beside a current service (one with a Commercial Model) of the same company: the old Service a renewal left in a live
    stage when it created a new one. A renewal should extend the existing Service. Only the same pipeline counts: a Freemium or PAYG service beside the subscription it converted to is not a leftover.
    -> [(old Service row, the current Service row)]"""
    out = []
    for _, g in live[~live["Company ID"].isin(["", NV])].groupby("Company ID"):
        cur = g[~g["Commercial Model"].isin(["", NV])]
        old = g[g["Commercial Model"].isin(["", NV])]
        if len(cur) and len(old):
            c = cur.sort_values("Contract Start Date _d").iloc[-1]
            for _, r in old.iterrows():
                if "Pipeline" in g and (r["Pipeline"] == FREEMIUM_PIPE or r["Pipeline"] != c["Pipeline"]):
                    continue   # a Freemium or PAYG service beside the subscription it converted to, or a service in another pipeline, is not a renewal's leftover
                out.append((r, c))
    return out


def practice_like(rows, s):
    """Which report-deal rows come from a company that should have a GP practice code: one that is a customer (its resolved practice code, or its name, is on a Service) or a Modality site.
    The rest of the companies that send reports (patients, insurers, PIP assessors, DWP, solicitors) are not practices and never have one."""
    from .work import _norm_practice
    codes = set(s.loc[~s["GP ODS Code"].isin(["", NV]), "GP ODS Code"])
    names = {_norm_practice(x) for x in s["Company"] if x not in ("", NV)} - {""}
    nm = rows["Company name"].map(_norm_practice)
    return rows["practice"].isin(codes) | nm.isin(names) | rows["Company name"].astype(str).str.contains("modality", case=False, na=False)


# stages that are finished or not live by design, so a service there with Live Service? = false is expected: Ceased Contract, Churned (and its older spelling Churn), the converted stages, Renewed, Leaving on 31st Jan, and the Modality group's stage
CLOSED_STAGES = {"Ceased Contract", "Churned", "Churn", "Converted to Subscription", "Converted to GP eMR Subscription", "Converted to eMR+", "Renewed", "Leaving on 31st Jan", "Modality"}


def data_quality(d, s, companies, today, year, merged_ids=frozenset(), areas=None, contact_lookup=None):
    """{issue: [(record id, account name, detail, records, object, severity)]} - one entry per account and issue."""
    t = pd.Timestamp(today)
    nocode = lambda x: x.isin(["", NV])   # noqa: E731
    live = s[s["live"] & ~((s["Pipeline"] == FREEMIUM_PIPE) & s["stage"].isin(ENDED))]   # a Freemium service that converted to a subscription is finished: the subscription is the live one
    out = {}
    out["No company linked"] = [(r["Service ID"], r["Name"], "Service has no associated company, so no ODS code to link its reports", 1, "Service", 2) for _, r in s[nocode(s["Company ID"])].iterrows()]
    left = renewal_leftovers(live)
    leftover_ids = {r["Service ID"] for r, _ in left}
    out["Commercial model missing"] = [(r["Service ID"], r["Company"] if r["Company"] not in ("", NV) else r["Name"], "No Commercial Model on a live service", 1, "Service", 3)
                                       for _, r in live[nocode(live["Commercial Model"]) & ~live["Pipeline"].astype(str).str.startswith("GP eMR")].iterrows() if r["Service ID"] not in leftover_ids]   # GP eMR pipelines (conversion and subscription) have no commercial model by design
    out["Renewed service still live"] = [(o["Service ID"], o["Company"] if o["Company"] not in ("", NV) else o["Name"],
                                          "Still in a live stage beside the current service (%s)%s: a renewal should extend the existing Service" % (c["Name"], ", both at £%s ACV" % format(o["acv"], ",.2f") if pd.notna(o["acv"]) and o["acv"] == c["acv"] else ""), 1, "Service", 1)
                                         for o, c in left]
    out["Contact's company name doesn't match their linked practice"] = contact_company_mismatches(live, contact_lookup)
    late = s[(s["stage"] == NOTICE_STAGE) & (s["Cancellation Notice Date _d"] < t)]
    out["Stage out of date"] = [(r["Service ID"], r["Company"], "Notice date %s has passed; stage still “%s”" % (r["Cancellation Notice Date _d"].strftime("%-d %b %Y"), NOTICE_STAGE), 1, "Service", 1)
                                for _, r in late.iterrows()]
    out["Notice date after renewal date"] = notice_after_renewal(live)
    mrr = s["stage"].isin(["In Contract", "Converted to Subscription", PILOT]) & s["Actual MRR Agreed"].map(money).isna() & (s["Pipeline"] != FREEMIUM_PIPE)   # a Freemium service has no contracted list size or MRR (its subscription is a separate service), so it is not flagged
    out["MRR missing"] = [(r["Service ID"], r["Company"], "%s but no Actual MRR Agreed on the finance record" % r["stage"], 1, "Service", 1) for _, r in s[mrr].iterrows()]
    over = s[(s["stage"] == PILOT) & (s["Pilot End Date _d"] < t)]
    out["Pilot overdue"] = [(r["Service ID"], r["Company"], "Pilot ended %s; still in the 90-day pilot stage" % r["Pilot End Date _d"].strftime("%-d %b %Y"), 1, "Service", 1) for _, r in over.iterrows()]
    rep = reports(d)
    co = rep.drop_duplicates(["Deal ID", "Company ID"])
    feb = co[(co["created"] >= pd.Timestamp(f"{year}-02-01")) & (co["type_group"] == "Not recorded")].groupby(["Company ID", "Company name"]).size()
    out["Report type missing"] = [(k[0], k[1], "%d report deals since Feb with no Report Type" % n, int(n), "Company", 3) for k, n in feb[feb >= 5].items()]
    rj = co[(co["created"] >= pd.Timestamp(f"{year}-07-01")) & (co["bucket"] == "rejected") & nocode(co["Rejection reason"])].groupby(["Company ID", "Company name"]).size()
    out["Rejection reason missing"] = [(k[0], k[1], "%d rejected deals since July with no reason" % n, int(n), "Company", 3) for k, n in rj[rj >= 3].items()]
    nonhub = d[~d["bucket"].isin(["hub", "credit"])].drop_duplicates(["Deal ID", "Company ID"])
    pc = nonhub[(nonhub["created"].dt.year == year) & (nonhub["practice"] == "") & ~nocode(nonhub["Company ID"]) & practice_like(nonhub, s)].groupby(["Company ID", "Company name"]).size()
    out["Practice code missing on company"] = [(k[0], k[1], "%d report deals in %d can’t be filtered to a practice" % (n, year), int(n), "Company", 1) for k, n in pc.items()]
    from .codes import resolve   # a reporting practice (an ops company whose report deals carry a practice code) that has no company in the sales portal (Commercial) under that code
    comm = {resolve(c) for c in companies["GP ODS Code"]} - {"", NV} if len(companies) else set()
    nc = nonhub[(nonhub["created"].dt.year == year) & (nonhub["practice"] != "") & ~nonhub["practice"].isin(comm)].groupby(["Company ID", "Company name", "practice"]).size()
    out["Reporting practice not in Commercial"] = [(k[0], k[1], "%d report deals in %d under practice code %s, which has no company in the Commercial (sales) portal, so its name comes from the NHS list" % (n, year, k[2]), int(n), "Company", 2)
                                                   for k, n in nc.items()]
    if merged_ids:
        on = s[live_service(s) & s["Company ID"].isin(set(merged_ids))]   # Live Service? = true (as PuM and the "not live" rule), whatever the stage; the company Atlas files the service under (its practice), not every company it is linked to
        out["Live service on a Merged/Closed company"] = [(r["Service ID"], r["Company"] if r["Company"] not in ("", NV) else r["Name"], "A live service (%s) is filed under a company whose lifecycle stage is Merged/Closed" % r["stage"], 1, "Service", 2)
                                                          for _, r in on.iterrows()]   # a service with Live Service? = false on such a company is expected, so no row
    if areas:   # a deal linked to two NHS practices in different areas (ICB; Wales, Scotland and the like are their own area); a non-NHS code is left out
        from itertools import combinations
        rp = d[d["bucket"].isin(REP) & (d["created"].dt.year == year) & (d["practice"] != "")].drop_duplicates(["Deal ID", "Company ID"])
        n_codes = rp.groupby("Deal ID")["practice"].nunique()
        pairs = {}
        for deal, g in rp[rp["Deal ID"].isin(n_codes[n_codes > 1].index)].groupby("Deal ID"):
            nhs = [r for _, r in g.sort_values("Company ID").iterrows() if r["practice"] in areas]
            for a_, b_ in combinations(nhs, 2):
                if a_["practice"] != b_["practice"] and areas[a_["practice"]] != areas[b_["practice"]]:
                    pairs.setdefault((a_["Company ID"], b_["Company ID"]), {"a": a_, "b": b_, "deals": set()})["deals"].add(deal)
        out["Report deal linked to practices in different areas"] = [
            (sorted(v["deals"])[0], "%s [%s] + %s [%s]" % (v["a"]["Company name"], v["a"]["practice"], v["b"]["Company name"], v["b"]["practice"]),
             "%d report deal%s in %d link these two practices, which are in different areas (%s; %s)" % (len(v["deals"]), "" if len(v["deals"]) == 1 else "s", year, areas[v["a"]["practice"]], areas[v["b"]["practice"]]),
             len(v["deals"]), "Deal", 2) for v in pairs.values()]
    if "Live Service" in s:   # Live Service? = false on a service still at an open stage: it should be moved to Ceased Contract or Churned (a Freemium Inactive service that is live is fine)
        nl = s[s["Live Service"].astype(str).str.strip().str.lower().eq("false") & ~s["stage"].isin(CLOSED_STAGES)]
        out["Service not live but stage still open"] = [(r["Service ID"], r["Company"] if r["Company"] not in ("", NV) else r["Name"], "Service not live but still at '%s' – move to Ceased Contract or Churned" % r["stage"], 1, "Service", 2)
                                                        for _, r in nl.iterrows()]
    return out
