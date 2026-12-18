"""Customer Success datasets: everything the CS pages show, worked out from the deals and services tables (load.py) with the team's settings.

    build(d, s, companies, today, settings, portals) -> {dataset name: payload}

meta        dates and labels of the period (the last complete month before the last report date) and when the data was taken
overview    the Overview page and its five sections (Summary, Reports, Customers & health, Retention, Data quality)
practices   the All practices list, one row per practice code, with its needs-attention reasons and conversion tier
conversion  the Freemium conversion page
p_<CODE>    one practice's profile and practice report figures, loaded when that practice is opened
Nothing here is typed in: every value comes from the HubSpot records of the run."""
import re

import pandas as pd

from . import attention, expansion, figures, names, practice
from .codes import resolve
from .props import MERGED_CLOSED
from .rules import BREACH_SIG, NOTICE_STAGE, NV, PILOT, half_up, pct

TYPE_ORDER = ["SAR", "PIP", "Insurance", "UC & ESA", "DWP – Health Assessment", "Patient Reports", "MoD", "Legal, Court & Police", "Occupational Health", "Other", "Not recorded"]
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTH_NAME = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def n(v):
    return f"{int(v):,}"


def gbp(v, dp=0):
    v = float(v)
    s = format(abs(v), f",.{dp}f") if dp else format(half_up(abs(v)), ",")
    return ("−" if v < 0 else "") + "£" + s


def sgn_pct(a, b):
    if not b:
        return "+0%"
    c = half_up((a - b) / b * 100) if a >= b else -half_up((b - a) / b * 100)
    return ("+" if c > 0 else "") + str(c) + "%"


def day(ts):
    return f"{ts.day} {ts.strftime('%b %Y')}"


def millions(v):
    return f"{v / 1e6:.2f}m"


def period(d, today):
    """The period: the last complete calendar month before the last report date (Report data ends 2 Nov: the period is October)."""
    end = d["created"].max()
    first = pd.Timestamp(end.year, end.month, 1)
    last_full = (first - pd.Timedelta(days=1)) if end < first + pd.offsets.MonthEnd(0) else first
    m = last_full.strftime("%Y-%m")
    months = [f"{last_full.year}-{k:02d}" for k in range(1, last_full.month + 1)]
    if len(months) < 2:   # January: compare with December of the year before
        months = [(last_full - pd.DateOffset(months=1)).strftime("%Y-%m"), m]
    prev = months[-2]
    t = pd.Timestamp(today)
    return {"month": m, "prev": prev, "months": months, "monthShort": [MON[int(x[5:]) - 1] for x in months], "monthLabel": f"{MONTH_NAME[last_full.month - 1]} {last_full.year}",
            "monthName": MONTH_NAME[last_full.month - 1], "prevShort": MON[int(prev[5:]) - 1], "prevName": MONTH_NAME[int(prev[5:]) - 1], "year": last_full.year,
            "quarter": f"Q{(last_full.month - 1) // 3 + 1} {last_full.year}", "today": t.strftime("%Y-%m-%d"), "todayLabel": day(t), "dataTo": day(end), "dataToIso": end.strftime("%Y-%m-%d"),
            "window90": day(t + pd.Timedelta(days=90)), "periodStart": f"1 {MON[last_full.month - 1]}", "monthTag": MON[last_full.month - 1].upper() + str(last_full.year)[2:]}


def _short_stage(st):
    return {NOTICE_STAGE: "Within 4 wks of notice"}.get(st, st)


def overview(d, s, companies, P, settings, portals, cur, attn, conv, exp_gaps=(), atlas_pum=None, merged_ids=frozenset(), areas=None, contact_lookup=None):
    today, month, prev, year = P["today"], P["month"], P["prev"], P["year"]
    t = pd.Timestamp(today)
    a, ap = figures.activity(d, month, today, settings), figures.activity(d, prev, today, settings)
    sv = figures.services(s, today, month)
    svp = figures.services(s, today, prev)
    pu, puc = figures.pum(s), figures.pum(s, True)
    hl = figures.health(s)
    pl = figures.pilots(s, today, settings)
    ch = figures.churn_breakdown(s, year)
    rep = figures.reports(d)
    mrows = rep[rep["month"] == month].drop_duplicates("Deal ID")
    # report types by month
    by_type = rep.drop_duplicates("Deal ID").groupby(["type_group", "month"]).size()
    type_series = [[g, [int(by_type.get((g, m), 0)) for m in P["months"]]] for g in TYPE_ORDER]
    vol = [int(rep[rep["month"] == m]["Deal ID"].nunique()) for m in P["months"]]
    # renewals (live services, next 90 days)
    win = t + pd.Timedelta(days=int(settings["a"].get("renewal", 90)))
    ren = s[s["live"] & s["Contract Renewal Date _d"].between(t, win)].sort_values(["Contract Renewal Date _d", "Company"])
    ren_month = ren["Contract Renewal Date _d"].dt.strftime("%Y-%m").value_counts()
    peak = (MONTH_NAME[int(ren_month.idxmax()[5:]) - 1], int(ren_month.max())) if len(ren_month) else None
    confirmed = int((~ren["Contract Renewal"].isin(["", NV])).sum()) if "Contract Renewal" in ren else 0
    ren_risk = int((ren["CSM Sentiment"] == "At-Risk").sum())
    conf_txt = "none confirmed yet" if not confirmed else f"{confirmed} confirmed"
    later = s[s["live"] & (s["Contract Renewal Date _d"] >= t)]
    start_m = t.to_period("M") if (later["Contract Renewal Date _d"].dt.to_period("M") == t.to_period("M")).any() else t.to_period("M") + 1
    renew_months = []
    for k in range(7):
        pm = start_m + k
        x = later[later["Contract Renewal Date _d"].dt.to_period("M") == pm]
        renew_months.append([MON[pm.month - 1], int((x["Contract Renewal Date _d"] <= win).sum()), int((x["Contract Renewal Date _d"] > win).sum()), str(pm)])   # the month key (YYYY-MM) lets the chart open All practices at that month
    sent_of = ren["CSM Sentiment"].replace({NV: "Not set", "": "Not set", "Unknown": "Not set"})
    renew_sent = [[k, int((sent_of == k).sum())] for k in ["Evangelist", "Healthy", "Neutral", "At-Risk", "Not set"]]
    renewals = [{"name": _nm(r["GP ODS Code"], r["Company"]), "code": r["GP ODS Code"] if r["GP ODS Code"] not in ("", NV) else "No code", "rd": day(r["Contract Renewal Date _d"]),
                 "nd": day(r["Cancellation Notice Date _d"]) if pd.notna(r["Cancellation Notice Date _d"]) else "–", "model": r["Commercial Model"] if r["Commercial Model"] != NV else "Not recorded",
                 "st": _short_stage(r["stage"]), "se": r["CSM Sentiment"] if r["CSM Sentiment"] not in (NV, "") else "Not set",
                 "en": r["Customer Engagement"] if r["Customer Engagement"] not in (NV, "") else "Not set", "acv": gbp(r["acv"]) if pd.notna(r["acv"]) and r["acv"] > 0 else "–",
                 **pilot_figures(rep, r, t)} for _, r in ren.iterrows()]
    churn_m = s[s["Date Churned _d"].dt.strftime("%Y-%m") == month]
    churn_since = s[s["Date Churned _d"] >= pd.Timestamp(month + "-01")]
    sub_pum = pu["by_model"].get("eMR+ Subscription", 0) + pu["by_model"].get("eMR+ SAR Only", 0)
    usage = sv["usage"]
    sig, sli = usage.get(BREACH_SIG, 0), usage.get("Slightly breaching contract", 0)
    eng = hl["engagement"]
    sen = hl["sentiment"]
    in_p, out_p = pl["outcomes"], pl["entered"] or 1
    retained = in_p.get("In Contract", 0) + in_p.get("Renewed", 0)
    pcn = s["PCN Pilot Status"][~s["PCN Pilot Status"].isin(["", NV])].value_counts()
    reports_tile = {"label": "Reports submitted", "value": n(a["reports"]), "sub": f"{P['prevShort']} {n(ap['reports'])} ({sgn_pct(a['reports'], ap['reports'])})", "badge": "Period"}
    kpis = [
        reports_practices(a, ap, P["prevShort"], True),
        {"label": "Fee paying", "pair": [f"{a['fee_pct_all']}%", "Fee paying", n(a["fee_yes"]), "Reports"], "value": f"{a['fee_pct_all']}%", "sub": f"{n(a['fee_blank'])} not recorded", "badge": "Period"},
        {"label": "Avg turnaround", "value": f"{a['turnaround_days']} days", "sub": f"Fee {a['tat_fee']} · non-fee {a['tat_nonfee']}", "badge": "Period"},
        {"label": "Net revenue", "value": gbp(a["net"]), "sub": f"After {gbp(a['credit_notes'])} credit notes", "badge": "Period"},
        {"label": "Services churned", "pair": [n(sv["churned_month"]), "Services", n(half_up(churn_m["pls"].fillna(0).sum())), "PuM"], "value": n(sv["churned_month"]),
         "sub": f"{P['prevShort']} {svp['churned_month']} · {sv['churned_year']} so far in {year}", "badge": "Period"},
        {"label": "Customer health", "segs": [sv["healthy"], sv["neutral"], sv["at_risk"]], "sub": f"CSM sentiment · Healthy includes {sv['evangelist']} Evangelist", "badge": "Today"},
        {"label": "Renewals due", "pair": [n(sv["renewals"]), "Renewals", n(sv["renewal_patients"]), "PuM"], "value": n(sv["renewals"]),
         "sub": " · ".join(x for x in [f"{peak[1]} in {peak[0]}" if peak else "", f"{ren_risk} At-Risk" if ren_risk else "", conf_txt] if x), "badge": "Next 90 days"},
        pilot_tile(pl, settings)]
    report_kpis = [
        reports_tile,
        {"label": "Gross amount", "value": gbp(a["gross"]), "sub": f"{P['prevShort']} {gbp(ap['gross'])} ({sgn_pct(a['gross'], ap['gross'])})", "badge": "Period"},
        {"label": "Net after credit notes", "value": gbp(a["net"]), "sub": f"Credit notes {gbp(a['credit_notes'])}", "badge": "Period"},
        kpis[1], kpis[2],
        {"label": "Rejected", "value": n(a["rejected"]), "sub": f"{round(100 * a['rejected'] / a['reports'], 1) if a['reports'] else 0}% of submitted", "badge": "Period"},
        {"label": "Average report amount (gross)", "value": gbp(a["avg_amount"] or 0, 2), "sub": f"Per fee-paying report · {P['prevShort']} {gbp(ap['avg_amount'] or 0, 2)} · median {gbp(a['median_amount'] or 0)}", "badge": "Period"},
        {"label": "Open over 30 days", "value": n(a["open_over_30"]), "sub": f"Of {n(a['open'])} open · across {n(a['open_practices_over_30'])} practices", "badge": "Today"}]
    customer_kpis = [
        {"label": "Patients under management", "pair": [millions(pu["total"]), "PuM", n(pu["companies"]), "Practices"], "value": millions(pu["total"]),
         "sub": f"{millions(sub_pum)} on subscription ({round(100 * sub_pum / pu['total'], 1) if pu['total'] else 0}%)", "badge": "Today"},
        {"label": "Services", "value": n(hl["services"]), "sub": f"{n(hl['live'])} not ceased or churned", "badge": "Today"},
        {"label": "Health status At-Risk", "value": n(hl["status"].get("At-Risk", 0)), "sub": f"{n(hl['status'].get('Not scored', 0))} not scored", "badge": "Today"},
        {"label": "Healthy or Evangelist", "value": n(sv["healthy"]), "sub": f"CSM sentiment · {sv['at_risk']} At-Risk", "badge": "Today"},
        {"label": "Engaged or better", "value": n(eng.get("Super Engaged", 0) + eng.get("Engaged", 0)), "sub": f"{n(eng.get('Not recorded', 0))} engagement not recorded", "badge": "Today"},
        {"label": "Low or no engagement", "value": n(eng.get("Minimal Engagement", 0) + eng.get("No Engagement", 0)), "sub": f"{eng.get('Minimal Engagement', 0)} minimal · {eng.get('No Engagement', 0)} none", "badge": "Today"},
        {"label": "No CSM sentiment", "value": n(sen.get("Unknown", 0) + sen.get("Not recorded", 0)), "sub": f"{sen.get('Unknown', 0)} Unknown · {sen.get('Not recorded', 0)} not recorded", "badge": "Today"},
        {"label": "Breaching freemium", "value": n(sig), "sub": f"Significantly · {sli} slightly", "badge": "Today"}]
    risk_bits = [f"{pl['overdue']} overdue" if pl["overdue"] else "", f"{pl['ending']} ending within {settings['a'].get('pilotEnd', 30)} days" if pl["ending"] else ""]
    risk_sub = ", ".join(x for x in risk_bits if x) + (" · no CSM sentiment on any" if pl["in_pilot"] and pl["no_sentiment"] == pl["in_pilot"] else "")
    acv_note = lambda k, of, what: (f"No ACV is recorded on any of these services." if k == 0 else f"ACV is recorded for {k} of the {of} {what}.")   # noqa: E731,F541
    retention_kpis = [
        {"label": "In the 90-day pilot", "value": n(pl["in_pilot"]), "sub": f"{pl['ending']} ending in the next {settings['a'].get('pilotEnd', 30)} days", "badge": "Today", "color": "#232A42"},
        {"label": "Pilots at risk", "value": f"{pl['at_risk']} of {pl['in_pilot']}", "sub": risk_sub, "badge": "Today", "color": "#8A3B00"},
        {"label": "Renewals due", "pair": [n(sv["renewals"]), "Renewals", n(sv["renewal_patients"]), "PuM"], "value": n(sv["renewals"]),
         "sub": " · ".join(x for x in [f"{peak[1]} in {peak[0]}" if peak else "", conf_txt] if x), "badge": "Next 90 days", "color": "#232A42"},
        {"label": "ACV up for renewal", "value": gbp(sv["renewal_acv"]), "sub": f"{n(sv['renewal_patients'])} patients across the {sv['renewals']} renewals",
         "note": acv_note(sv["renewal_acv_count"], sv["renewals"], "services"), "badge": "Next 90 days", "color": "#232A42"},
        {"label": "Notice dates passed", "value": n(sv["notice_passed"]), "sub": "Stage still “Within 4 weeks of notice date”", "badge": "Today", "color": "#8A3B00"},
        {"label": "Leaving on 31st Jan", "pair": [n(sv["leaving_31_jan"]), "Services", n(sv["leaving_patients"]), "PuM"], "value": n(sv["leaving_31_jan"]), "sub": "GP eMR Conversion stage",
         "note": "No ACV is recorded on any of these services." if not sv["leaving_acv_count"] else f"ACV is recorded for {sv['leaving_acv_count']} of these services.", "badge": "Today", "color": "#8A3B00"},
        {"label": "Services churned", "value": n(sv["churned_year"]), "sub": f"{len(churn_since)} since {P['periodStart']}", "badge": "Year to date", "color": "#232A42"},
        {"label": "ACV lost", "pair": [gbp(sv["acv_lost"]), "ACV lost", n(sv["patients_lost"]), "PuM"], "value": gbp(sv["acv_lost"]), "sub": f"across {sv['patients_lost_count']} churned services",
         "note": f"ACV is recorded for only {sv['acv_lost_count']} of the {sv['churned_year']} churned services, so this understates the loss." if sv["acv_lost_count"] < sv["churned_year"] else "",
         "badge": "Year to date", "color": "#8A3B00"}]
    pilot_results = [
        {"label": "Retained (in contract or renewed)", "value": f"{retained} of {pl['entered']} · {pct(retained, out_p)}%"},
        {"label": "Churned", "value": f"{in_p.get('Churned', 0)} · {round(100 * in_p.get('Churned', 0) / out_p, 1)}%"},
        {"label": "Now near their notice date", "value": f"{in_p.get(NOTICE_STAGE, 0)} · {pct(in_p.get(NOTICE_STAGE, 0), out_p)}%"},
        {"label": "Still in the pilot", "value": n(in_p.get(PILOT, 0))},
        {"label": "Pilot end dates in the next 60 days", "value": f"{pl['end_next_60']} (all services)"},
        {"label": "PCN pilot status recorded", "value": f"{int(pcn.sum())} of {hl['services']}" + (" · " + ", ".join(f"{v} {'in pilot' if k == 'In Pilot' else 'not' if k == 'Not in Pilot' else k}" for k, v in pcn.sort_values().items()) if len(pcn) else "")},
        {"label": "Group pilot", "value": "Not recorded on any service" if not pl["group_recorded"] else f"Recorded on {pl['group_recorded']} services"}]
    # needs attention: counts and the practices list
    win_txt = P["window90"]
    counts = [["Notice date soon", "Cancellation notice date in next %d days" % settings["a"].get("notice", 90), "Before " + win_txt],
              ["Leaving on 31st Jan", "Leaving on 31st Jan", "GP eMR Conversion stage"],
              ["Renewal due", "Renewals due in the next %d days" % settings["a"].get("renewal", 90), "Contract renewal date before " + win_txt],
              ["Breaching freemium", "Significantly breaching freemium", "eMR+ Freemium Usage"],
              ["Backlog", "Reports open over %d days" % settings["b"].get("backlog", 30), "All practices"],
              ["Pilot ending", "Pilot ending in next %d days" % settings["a"].get("pilotEnd", 30), "Services in the 90-day pilot"],
              ["CSM sentiment At-Risk", "CSM sentiment At-Risk", "Set by the CSM"]]
    count_rows = [{"fl": k, "label": lab, "sub": sub, "n": (n(a["open_over_30"]) if k == "Backlog" else attn[k]["services"])} for k, lab, sub in counts if k in attn]
    att_rows = attention_rows(d, s, attn, cur, P, settings)
    # top practices by reports this month
    top = top_practices(d, mrows, rep, month, prev, settings)
    top_other = top_senders(rep, month, prev)
    # report types (this month: fee / non-fee / not recorded, the month before's total, revenue)
    prev_type = rep[rep["month"] == prev].drop_duplicates("Deal ID")["type_group"].value_counts()
    types = sorted([[g, *a["type_fee"].get(g, [0, 0, 0]), int(prev_type.get(g, 0)), a["type_revenue"].get(g, 0)] for g in TYPE_ORDER if g in a["type_fee"] or g in prev_type],
                   key=lambda r: -(r[1] + r[2] + r[3]))
    scores = [[str(k), hl["score"].get(str(k), 0)] for k in range(0, 9)]
    sentiment = [[k, sen.get(k, 0)] for k in ["Evangelist", "Healthy", "Neutral", "At-Risk", "Unknown", "Not recorded"]]
    engagement = [[lab, eng.get(k, 0)] for lab, k in [("Super Engaged", "Super Engaged"), ("Engaged", "Engaged"), ("Minimal", "Minimal Engagement"), ("No Engagement", "No Engagement"), ("Not recorded", "Not recorded")]]
    pil = s[s["stage"] == PILOT].copy()
    pil = pil[pil["Pilot End Date _d"].notna()]
    pil["over"] = pil["Pilot End Date _d"] < t
    pil = pil.sort_values(["over", "Pilot End Date _d"])
    pilots = [{"name": _nm(r["GP ODS Code"], r["Company"]), "code": r["GP ODS Code"] if r["GP ODS Code"] not in ("", NV) else "No code", "svc": r["Commercial Model"] if r["Commercial Model"] != NV else "Not recorded",
               "end": day(r["Pilot End Date _d"]), "days": "Overdue" if r["over"] else str((r["Pilot End Date _d"] - t).days),
               "color": "#8A3B00" if r["over"] or (r["Pilot End Date _d"] - t).days <= int(settings["a"].get("pilotEnd", 30)) else "#232A42",
               "sent": r["CSM Sentiment"] if r["CSM Sentiment"] not in ("", NV) else "Not recorded"} for _, r in pil.iterrows()]
    outcomes = [["In Contract", in_p.get("In Contract", 0)], ["Within 4 wks of notice date", in_p.get(NOTICE_STAGE, 0)], ["Renewed", in_p.get("Renewed", 0)],
                ["Churned", in_p.get("Churned", 0)], ["Still in pilot", in_p.get(PILOT, 0)]]
    named = {"In Contract", NOTICE_STAGE, "Renewed", "Churned", PILOT}
    outcomes += sorted(([k, v] for k, v in in_p.items() if k not in named and v), key=lambda x: (-x[1], x[0]))   # a stage the five bars do not name gets its own bar, under its real name, so the bars add to the services that entered
    last_churn_m = max([int(k[5:]) for k in ch["by_month"]] + [int(month[5:])])
    churn_months = [[MON[k - 1], ch["by_month"].get(f"{year}-{k:02d}", 0), f"{year}-{k:02d}"] for k in range(1, last_churn_m + 1)]
    cr = s[s["Date Churned _d"].dt.year == year].sort_values("Date Churned _d", ascending=False).head(6)
    churn_recent = [{"name": _nm(r["GP ODS Code"], r["Company"] if r["Company"] not in ("", NV) else r["Name"]), "code": r["GP ODS Code"] if r["GP ODS Code"] not in ("", NV) else "No code",
                     "date": day(r["Date Churned _d"]), "model": r["Commercial Model"] if r["Commercial Model"] != NV else "Not recorded",
                     "reason": r["Churn Reason"] if r["Churn Reason"] != NV else "Not recorded", "detail": r["Churn Reason Other Detail"] if r["Churn Reason Other Detail"] not in ("", NV) else "–"} for _, r in cr.iterrows()]
    models = sorted([[k, v] for k, v in hl["models"].items() if k != "Not recorded"], key=lambda x: -x[1]) + [["Not recorded", hl["models"].get("Not recorded", 0)]]
    dq = attention.data_quality(d, s, companies, today, year, merged_ids, areas, contact_lookup)
    if exp_gaps:
        dq[expansion.GAP] = list(exp_gaps)   # customers whose signed size is not on the deal (the Expansion page cannot assess them)
    url = lambda o, rid, issue: dq_link(portals, o, rid, issue)   # noqa: E731
    dq_rows = [{"a": acct if acct not in ("", NV, None) else "–", "i": issue, "d": det, "n": cnt, "u": url(obj, rid, issue), "o": obj, "s": sev}
               for issue, lst in dq.items() for rid, acct, det, cnt, obj, sev in lst]
    dq_rows.sort(key=lambda r: (r["s"], r["i"], r["a"]))
    dd_blank = int(s["DD Status"].isin(["", NV]).sum()) if "DD Status" in s else 0
    scored = sum(v for k, v in hl["status"].items() if k != "Not scored")
    gaps = [{"area": "HEALTH SCORE", "fig": f"{hl['status'].get('At-Risk', 0)} of {scored}", "color": "#C2410C", "label": "Every scored service shows At-Risk" if hl["status"].get("At-Risk", 0) == scored else "Scored services that show At-Risk",
             "sub": f"{hl['score'].get('0', 0)} score 0 and the highest is {max([int(k) for k in hl['score'] if k.isdigit()] or [0])}, so the status can’t tell healthy from unhealthy yet. A setup fix, not per account."},
            {"area": "SERVICES", "fig": n(len(dq["No company linked"])), "color": "#F0A04B", "label": "Services with no company linked", "sub": "With no company there’s no ODS code, so their reports can’t be linked.", "issue": "No company linked"},
            {"area": "REPORT DEALS", "fig": n(int(((mrows["practice"] == "") & attention.practice_like(mrows, s)).sum())), "color": "#F0A04B", "label": f"{P['monthName']} reports with no GP practice code", "sub": "From customers and Modality sites. They can’t be filtered to a practice.", "issue": "Practice code missing on company"},
            {"area": "BILLING", "fig": n(dd_blank), "color": "#9AA5B1", "label": "Finance records with no DD status", "sub": f"Of {n(hl['services'])}. Most billing fields are empty."},
            {"area": "FEE PAYING", "fig": n(a["fee_blank"]), "color": "#9AA5B1", "label": f"{P['monthName']} reports with Fee Paying blank", "sub": "The field is never filled on OMEG or Bupa deals."}]
    own = {"patient": {"ar": pu["by_model"].get("eMR+ Subscription", 0), "sar": pu["by_model"].get("eMR+ SAR Only", 0), "fr": pu["by_model"].get("eMR+ Freemium", 0),
                       "pg": pu["by_model"].get("eMR+ PAYG", 0), "ss": pu["by_model"].get("GP eMR", 0)},
           "contracted": {"ar": puc["by_model"].get("eMR+ Subscription", 0), "sar": puc["by_model"].get("eMR+ SAR Only", 0), "fr": puc["by_model"].get("eMR+ Freemium", 0),
                          "pg": puc["by_model"].get("eMR+ PAYG", 0), "ss": puc["by_model"].get("GP eMR", 0)}}
    # the whole PuM by product card (header total, row counts, row PuM, the All practices click-through) comes from one set of companies: the live services of this sync (pum_services);
    # the Sales dashboard's own rows are kept under "sales" for comparison only
    pum_rows = {**own, "total": {"patient": sum(own["patient"].values()), "contracted": sum(own["contracted"].values())}, "companies": int(pum_services(s)["Company ID"].nunique()), "cos": pum_companies(s),
                "sales": atlas_pum}
    lab_of = pum_labels(s)
    pum_rows = {**pum_rows, "inList": {k: sum(1 for v in lab_of.values() if label in v) for k, (_, label) in PUM_ROWS.items()}, "csCos": pum_companies(s)}   # practices the All practices filter lists per row, and this sync's own company count (to compare with the Sales figures)
    renewal_past = s[s["live"] & (s["Contract Renewal Date _d"] < t)]
    past_by = renewal_past["Contract Renewal Date _d"].dt.strftime("%Y-%m").value_counts()
    reason_counts = {k: (v["services"] if v["services"] is not None else len(v["practices"])) for k, v in attn.items()}
    return {"reasonCounts": reason_counts, "kpis": kpis, "reportKpis": report_kpis, "customerKpis": customer_kpis, "retentionKpis": retention_kpis, "pilotResults": pilot_results,
            "typeSeries": type_series, "vol": vol, "renewMonths": renew_months, "renewSent": renew_sent, "renewals": renewals,
            "fu": [usage.get("Adering to contact", usage.get("Adhering to contract", 0)), sli, sig, usage.get("No longer sending", 0)],
            "fuTotal": sum(v for k, v in usage.items() if k != NV),
            "counts": count_rows, "attention": att_rows, "flagged": len({(r["code"], r["why"]) for r in att_rows}), "top": top, "topOther": top_other, "types": types, "scores": scores, "sentiment": sentiment,
            "engagement": engagement, "pilots": pilots, "outcomes": outcomes, "churnMonths": churn_months, "churnModels": sorted(ch["by_model"].items(), key=lambda x: (x[0] == "Not recorded", -x[1])),
            "churnRecent": churn_recent, "models": models, "churn": sorted(ch["by_reason"].items(), key=lambda x: -x[1]), "gaps": gaps, "dq": dq_rows, "pum": pum_rows,
            "counts_of": {"reports": a["reports"], "services": hl["services"], "renewals": sv["renewals"], "inPilot": pl["in_pilot"], "churnedYear": sv["churned_year"],
                          "pilotEntered": pl["entered"], "scored": scored, "notScored": hl["status"].get("Not scored", 0), "atRiskStatus": hl["status"].get("At-Risk", 0),
                          "noType": a["type_mix"].get("Not recorded", 0), "practices": a["practices"], "practicesAll": None, "renewalAcv": sv["renewal_acv"],
                          "renewalPastLive": len(renewal_past), "renewalPastBy": {k: int(v) for k, v in past_by.items()}, "renewAllAtRisk": int((ren["Customer Health Score Status"] == "At-Risk").sum()),
                          "renewNoDecision": int(ren["Contract Renewal"].isin(["", NV]).sum()) if "Contract Renewal" in ren else 0,
                          "churnPeakMonth": max(ch["by_month"].items(), key=lambda x: x[1])[0] if ch["by_month"] else None, "churnPeak": max(ch["by_month"].values()) if ch["by_month"] else 0,
                          "usageWithStatus": sum(v for k, v in usage.items() if k != NV), "monthReports": a["reports"], "monthReportsPrev": ap["reports"], "feePct": a["fee_pct_all"],
                          "tat": a["turnaround_days"], "gross": a["gross"], "grossPrev": ap["gross"], "credit": a["credit_notes"], "net": a["net"], "inProgress": a["in_progress"]}}




def reports_practices(a, ap, pshort, has_prev):
    """The Overview's first tile: reports submitted and the practices sending them, side by side. The first bracket of the line under it is the change on the month before (the Reports page reads it)."""
    chg = f"{sgn_pct(a['reports'], ap['reports'])}" if ap else ""
    sub = (f"{pshort} {n(ap['reports'])} ({chg}) · {pshort} {n(ap['practices'])} practices" if ap else "No earlier month in the data")
    return {"label": "Reports and practices", "pair": [n(a["reports"]), "Reports submitted", n(a["practices"]), "Practices sending"], "value": n(a["reports"]), "sub": sub, "badge": "Period"}


def pilot_tile(pl, settings):
    """The Overview's pilot tile: how many services are in the 90-day pilot and their CSM sentiment, as on the Customer health tile (Healthy, Neutral, At-Risk chips; Healthy includes Evangelist).
    The services with no score (Unknown, Not recorded, any other value) are counted in the line under the tile, so the counts still add up to the Pilots table's rows."""
    days = settings["a"].get("pilotEnd", 30)
    sent = pl["sentiment"]
    scored = ("Healthy", "Neutral", "At-Risk", "Evangelist")
    other = {k: v for k, v in sent.items() if k not in scored and v}
    unscored = sum(other.values())
    parts = [f"{n(v)} {k.lower()}" for k, v in sorted(other.items(), key=lambda kv: (kv[0] != "Unknown", kv[0] != "Not recorded", kv[0]))]
    bits = [f"{n(unscored)} not scored" if unscored else "",
            f"{pl['ending']} ending ≤{days} days" if pl["ending"] else "", f"{pl['overdue']} overdue" if pl["overdue"] else ""]
    info = "; ".join(x for x in (f"Not scored: {', '.join(parts)}" if unscored else "", f"Healthy includes {sent['Evangelist']} Evangelist" if sent.get("Evangelist") else "") if x)
    segs = [(n(sent.get("Healthy", 0) + sent.get("Evangelist", 0)), "Healthy", "#E3F4EE", "#0F5B45", "#2A9D8F"), (n(sent.get("Neutral", 0)), "Neutral", "#EEF2F6", "#3D4752", "#8A949E"), (n(sent.get("At-Risk", 0)), "At-Risk", "#FBE7D5", "#8A3B00", "#C2410C")]
    return {"label": "In the 90-day pilot", "value": n(pl["in_pilot"]), "badge": "Today", "info": info, "sub": " · ".join(x for x in bits if x) or "None ending soon",
            "segList": [{"n": c, "l": l, "bg": bg, "fg": fg, "dot": dot} for c, l, bg, fg, dot in segs]}



def monthly(d, s, P, settings):
    """Month by month figures for the Period dropdown: every month of the sync window (13 months, the current one to date), each with what the Period tiles, the
    report-type mix, the top senders and the All practices columns show for it. The 'Today' tiles do not change with the month. A month with no earlier month in
    the window has no comparison."""
    rep = figures.reports(d)
    today = P["today"]
    first = (pd.Timestamp(today[:7] + "-01") - pd.DateOffset(months=12)).strftime("%Y-%m")   # the window is 13 months; reports still open from before it would add months of a handful of rows
    months = sorted({m for m in rep["month"] if m and first <= m <= today[:7]})
    ty_names = [("Health Assessment" if g == "DWP – Health Assessment" else g) for g in TYPE_ORDER]
    out = {}
    credits = credit_by_practice(d, settings)
    for i, m in enumerate(months):
        prev = months[i - 1] if i and months[i - 1] == (pd.Timestamp(m + "-01") - pd.DateOffset(months=1)).strftime("%Y-%m") else None
        out[m] = _month(d, s, rep, m, prev, today, settings, partial=(m == today[:7]), ty_names=ty_names, credits=credits)
    return {"months": months, "tyNames": ty_names, "by": out}


def _month(d, s, rep, m, prev, today, settings, partial, ty_names, credits=None):
    a = figures.activity(d, m, today, settings)
    ap = figures.activity(d, prev, today, settings) if prev else None
    sv = figures.services(s, today, m)
    svp = figures.services(s, today, prev) if prev else None
    year = int(m[:4])
    short, pshort = MON[int(m[5:]) - 1], (MON[int(prev[5:]) - 1] if prev else "")
    name = MONTH_NAME[int(m[5:]) - 1]
    vs = lambda txt: txt if prev else "No earlier month in the data"   # noqa: E731
    churn_m = s[s["Date Churned _d"].dt.strftime("%Y-%m") == m]
    to_date = f" (to {pd.Timestamp(today).day} {short})" if partial else ""
    reports = {"label": "Reports submitted", "value": n(a["reports"]), "sub": vs(f"{pshort} {n(ap['reports']) if ap else ''} ({sgn_pct(a['reports'], ap['reports']) if ap else ''})"), "badge": "Period"}
    fee = {"label": "Fee paying", "pair": [f"{a['fee_pct_all']}%", "Fee paying", n(a["fee_yes"]), "Reports"], "value": f"{a['fee_pct_all']}%", "sub": f"{n(a['fee_blank'])} not recorded", "badge": "Period"}
    tat = {"label": "Avg turnaround", "value": f"{a['turnaround_days']} days", "sub": f"Fee {a['tat_fee']} · non-fee {a['tat_nonfee']}", "badge": "Period"}
    net = {"label": "Net revenue", "value": gbp(a["net"]), "sub": f"After {gbp(a['credit_notes'])} credit notes", "badge": "Period"}
    kpis = [reports_practices(a, ap, pshort, bool(prev)),
            fee, tat, net,
            {"label": "Services churned", "pair": [n(sv["churned_month"]), "Services", n(half_up(churn_m["pls"].fillna(0).sum())), "PuM"], "value": n(sv["churned_month"]),
             "sub": vs(f"{pshort} {svp['churned_month'] if svp else ''}") + f" · {sv['churned_year']} so far in {year}", "badge": "Period"}]
    report_kpis = [reports,
                   {"label": "Gross amount", "value": gbp(a["gross"]), "sub": vs(f"{pshort} {gbp(ap['gross']) if ap else ''} ({sgn_pct(a['gross'], ap['gross']) if ap else ''})"), "badge": "Period"},
                   {"label": "Net after credit notes", "value": gbp(a["net"]), "sub": f"Credit notes {gbp(a['credit_notes'])}", "badge": "Period"},
                   fee, tat,
                   {"label": "Rejected", "value": n(a["rejected"]), "sub": f"{round(100 * a['rejected'] / a['reports'], 1) if a['reports'] else 0}% of submitted", "badge": "Period"},
                   {"label": "Average report amount (gross)", "value": gbp(a["avg_amount"] or 0, 2),
                    "sub": "Per fee-paying report · " + vs(f"{pshort} {gbp(ap['avg_amount'] or 0, 2) if ap else ''}") + f" · median {gbp(a['median_amount'] or 0)}", "badge": "Period"}]
    prev_type = rep[rep["month"] == prev].drop_duplicates("Deal ID")["type_group"].value_counts() if prev else pd.Series(dtype=int)
    types = sorted([[g, *a["type_fee"].get(g, [0, 0, 0]), int(prev_type.get(g, 0)), a["type_revenue"].get(g, 0)] for g in TYPE_ORDER if g in a["type_fee"] or g in prev_type],
                   key=lambda r: -(r[1] + r[2] + r[3]))
    credits = credits if credits is not None else credit_by_practice(d, settings)
    byp = rep[(rep["month"] == m) & (rep["practice"] != "")].drop_duplicates(["Deal ID", "practice"])
    pm = {}
    for c, g in byp.groupby("practice"):
        row = [len(g), pct(int((g["fee"] == "Yes").sum()), len(g)), figures.avg_tat(g), half_up(float(g["amount"][g["amount"] >= 0].sum()) + credits.get((c, m), 0.0)), sorted({TYPE_ORDER.index(x) for x in g["type_group"] if x in TYPE_ORDER}), int((g["fee"] == "Yes").sum()), round(float(g["amount"][g["amount"] >= 0].sum()) + credits.get((c, m), 0.0), 2)]   # [6]: the exact amount, so a year adds exact figures and rounds once
        pm[c] = row
    return {"meta": {"monthLabel": f"{name} {year}" + to_date, "monthName": name, "prevShort": pshort, "prevName": MONTH_NAME[int(prev[5:]) - 1] if prev else "", "selShort": short, "partial": partial, "prev": prev},
            "kpis": kpis, "reportKpis": report_kpis, "types": types,
            "top": top_practices(d, None, rep, m, prev, settings), "topOther": top_senders(rep, m, prev), "pm": pm,
            "c": {"monthReports": a["reports"], "monthReportsPrev": ap["reports"] if ap else 0, "gross": a["gross"], "grossPrev": ap["gross"] if ap else 0, "credit": a["credit_notes"], "net": a["net"],
                  "noType": a["type_mix"].get("Not recorded", 0), "practices": a["practices"], "feePct": a["fee_pct_all"], "tat": a["turnaround_days"]}}


PUM_ROWS = {"fm": (["eMR+ Subscription", "eMR+ SAR Only", "eMR+ Freemium", "eMR+ PAYG"], "ReportSure Fully Managed"), "sub": (["eMR+ Subscription", "eMR+ SAR Only"], "Subscription"),
            "ar": (["eMR+ Subscription"], "eMR+ Subscription (All Reports)"), "sar": (["eMR+ SAR Only"], "eMR+ SAR Only"), "fr": (["eMR+ Freemium"], "eMR+ Freemium"),
            "pg": (["eMR+ PAYG"], "eMR+ PAYG"), "ss": (["GP eMR"], "GP eMR (Self Service)")}   # PuM by product row -> (commercial models, the name the All practices filter chip shows)


def pum_services(s):
    """The services the PuM by product counts: Live Service? = true on the service, whatever its stage, a model that is not blank or Modality's, not Converted to Subscription. """
    x = s[figures.live_service(s) & (s["stage"] != "Converted to Subscription") & ~s["Commercial Model"].isin([NV, ""]) & ~s["Commercial Model"].str.contains("Modality", case=False)]
    return x


def pum_companies(s):
    """Companies per PuM product row (each company once per row)."""
    x = pum_services(s)
    return {k: int(x[x["Commercial Model"].isin(models)]["Company ID"].nunique()) for k, (models, _) in PUM_ROWS.items()}


def pum_labels(s):
    """{practice code: [the PuM product rows that count it]}: the All practices filter 'Live service: <product>' lists exactly the practices the chart counts in that row."""
    x = pum_services(s)
    x = x[~x["GP ODS Code"].isin([NV, ""])]
    out = {}
    for k, (models, label) in PUM_ROWS.items():
        for code in set(x[x["Commercial Model"].isin(models)]["GP ODS Code"]):
            out.setdefault(code, []).append(label)
    return {c: sorted(v) for c, v in out.items()}


def top_practices(d, mrows, rep, month, prev, settings, k=6):
    """The practices that sent the most reports this month: a company is a practice when its deals carry a GP practice code. Reports with no code come from other senders
    (a company named Patient, PIP assessment providers, insurers), listed apart by top_senders so they do not stand in for practices."""
    rr = rep[rep["practice"] != ""]
    m = rr[rr["month"] == month]
    cnt = m.groupby("practice")["Deal ID"].nunique()
    nm = {kk: _nm(kk, g["Company name"].value_counts().index[0]) for kk, g in m.groupby("practice")}
    order = sorted(cnt.index, key=lambda kk: (-int(cnt[kk]), nm[kk].lower(), kk))   # most reports first; equal counts go by practice name (then code), so a tie never depends on the order of the data
    out = []
    for kk in order[:k]:
        x = m[m["practice"] == kk].drop_duplicates("Deal ID")
        allr = rr[rr["practice"] == kk].drop_duplicates("Deal ID")
        out.append(_sender_row(x, allr, prev, kk))
    return out


def top_senders(rep, month, prev, k=6):
    """Companies with no GP practice code that sent the most reports this month, grouped by company."""
    rr = rep[rep["practice"] == ""]
    m = rr[rr["month"] == month]
    cnt = m.groupby("Company ID")["Deal ID"].nunique().sort_values(ascending=False)
    return [_sender_row(m[m["Company ID"] == kk].drop_duplicates("Deal ID"), rr[rr["Company ID"] == kk].drop_duplicates("Deal ID"), prev, "No code") for kk in list(cnt.index[:k])]


def _sender_row(x, allr, prev, code):
    nm = _nm("" if code == "No code" else code, x["Company name"].value_counts().index[0])
    return {"name": nm, "code": code, "oct": len(x), "sep": int((allr["month"] == prev).sum()),
            "fee": f"{pct(int((x['fee'] == 'Yes').sum()), len(x))}%", "tat": f"{figures.avg_tat(x)} days" if figures.avg_tat(x) is not None else "–",
            "open": int((x["bucket"] == "in_progress").sum()), "rev": gbp(x["amount"][x["amount"] >= 0].sum())}


FL_ORDER = ["Notice date soon", "Notice date passed", "CSM sentiment At-Risk", "Renewal due", "Breaching freemium", "Pilot ending", "Pilot overdue", "Leaving on 31st Jan", "Health status At-Risk", "Volume drop", "Backlog"]   # a practice's own reasons: service ones first
REASON_ORDER = ["Notice date soon", "Notice date passed", "Renewal due", "Volume drop", "Backlog", "Breaching freemium", "Pilot ending", "Pilot overdue", "CSM sentiment At-Risk", "Leaving on 31st Jan", "Health status At-Risk"]


def attention_rows(d, s, attn, cur, P, settings):
    """One row per practice and reason, most urgent first within each reason (the page shows the first ten, or a reason's own list)."""
    t = pd.Timestamp(P["today"])
    rows = []
    for why in REASON_ORDER:
        if why not in attn:
            continue
        for c in sorted(attn[why]["practices"]):
            sv = cur.get(c)
            model = (sv["Commercial Model"] if sv is not None and sv["Commercial Model"] != NV else "–") + " · " + (sv["CSM Sentiment"] if sv is not None and sv["CSM Sentiment"] not in (NV, "") else "–") if sv is not None else "–"
            name = _nm(c, sv["Company"] if sv is not None else c)
            urg, det = 0, ""
            if why == "Notice date soon":
                nd = sv["Cancellation Notice Date _d"]
                urg, det = (nd - t).days, f"Notice date {day(nd)}" + (f" ({(nd - t).days} days)" if (nd - t).days <= 7 else "")
            elif why == "Notice date passed":
                nd = sv["Cancellation Notice Date _d"]
                urg, det = (nd - t).days, f"Notice date {day(nd)} has passed; stage still within 4 weeks"
            elif why == "Renewal due":
                rd = sv["Contract Renewal Date _d"]
                urg, det = (rd - t).days, f"Renewal {day(rd)}"
            elif why == "Volume drop":
                b, a = attn[why]["detail"][c]
                urg, det = a - b, f"{b} reports in {P['prevShort']} → {a} in {P['monthName'][:3]}"
            elif why == "Backlog":
                k = attn[why]["detail"][c]
                urg, det = -k, f"{k} reports open over {settings['b'].get('backlog', 30)} days"
            elif why == "Breaching freemium":
                det = "Significantly breaching contract"
            elif why == "Pilot ending":
                pe = sv["Pilot End Date _d"]
                urg, det = (pe - t).days, f"90-day pilot ends {day(pe)} ({(pe - t).days} days)"
            elif why == "Pilot overdue":
                pe = sv["Pilot End Date _d"]
                urg, det = (pe - t).days, f"Pilot ended {day(pe)}, still in pilot stage"
            elif why == "Leaving on 31st Jan":
                det = "GP eMR Conversion stage"
            elif why == "CSM sentiment At-Risk":
                det = "Set by the CSM"
            elif why == "Health status At-Risk":
                det = "Customer Health Score status"
            rows.append({"name": name, "code": c, "why": why, "detail": det, "model": model, "_u": urg})
    rows.sort(key=lambda r: (REASON_ORDER.index(r["why"]), r["_u"], r["name"]))
    for r in rows:
        r.pop("_u")
    return rows


def add_unlinked_tasks(out, tasks, portals):
    """The CS tasks that reach no practice (no company, service, deal or contact route) become one Data quality issue, each row opening the task in the sales portal."""
    tasks = [t for t in tasks if t.get("open")]   # completed tasks (for example the merger alerts) are not listed
    if not tasks:
        return
    dq = out["overview"]["dq"]
    for t in tasks:
        dq.append({"a": t["title"] or "–", "i": "CS task not linked to a practice", "d": "No company, service, deal or contact on the task leads to a practice", "n": 1,
                   "u": dq_link(portals, "Task", t["id"], "CS task not linked to a practice"), "o": "Task", "s": 3})
    dq.sort(key=lambda r: (r["s"], r["i"], r["a"]))


def dq_link(portals, obj, rid, issue):
    """The HubSpot record a Data quality row opens: a Service or Task in the sales portal, a Deal or Company in the ops portal."""
    if obj == "Service":
        return f"https://app.hubspot.com/contacts/{portals.get('sales', '')}/record/0-162/{rid}"
    if obj == "Deal":
        return f"https://app.hubspot.com/contacts/{portals.get('ops', '')}/record/0-3/{rid}"
    if obj == "Task":
        return f"https://app.hubspot.com/contacts/{portals.get('sales', '')}/record/0-27/{rid}"
    if obj == "Contact":
        return f"https://app.hubspot.com/contacts/{portals.get('sales', '')}/record/0-1/{rid}"
    return f"https://app.hubspot.com/contacts/{portals.get('ops', '')}/record/0-2/{rid}"


def credit_by_practice(d, settings):
    """{(practice, month): the credit notes (negative Amounts) raised for the practice in the month}: they offset its revenue, so every practice amount is net, as the Overview's Net revenue is."""
    c = figures.credit_notes(d, settings)
    if not len(c):
        return {}
    c = c[c["practice"] != ""].drop_duplicates(["Deal ID", "practice"])
    c = c[c["amount"] < 0]
    return {k: float(v) for k, v in c.groupby(["practice", "month"])["amount"].sum().items()}


def _nm(code, fallback):
    """The practice's one name (names.name_of): Commercial, else NHS; the fallback only when the code has neither."""
    return names.name_of(code, practice.clean_name(fallback))


def practice_label(code, ops_names, sv):
    """A practice's display name: its one name; with neither a Commercial nor an NHS name, its most-used ops company name, else its current service's company, else the code."""
    fb = practice.clean_name(ops_names[code]) if code in ops_names else (practice.clean_name(sv["Company"]) if sv is not None else code)
    return names.name_of(code, fb)


def pilot_figures(rep, svc, today):
    """What a renewal row shows about the service's 90-day pilot: when it started, the report deals the practice sent in it (start to the pilot end, or today if it has not ended) and their average turnaround in days."""
    from .load import PILOT_ENTERED
    raw = svc.get(PILOT_ENTERED) if hasattr(svc, "get") else None
    start = pd.to_datetime(raw, errors="coerce") if raw not in (None, "", NV) else pd.NaT
    if pd.isna(start):
        return {"ps": "–", "pr": None, "pt": None}
    start = start.normalize()
    end = svc["Pilot End Date _d"] if pd.notna(svc.get("Pilot End Date _d")) else today
    end = min(pd.Timestamp(end).normalize(), pd.Timestamp(today).normalize()) + pd.Timedelta(days=1)
    code = svc["GP ODS Code"]
    x = rep[(rep["practice"] == code) & (rep["created"] >= start) & (rep["created"] < end)].drop_duplicates(["Deal ID", "practice"]) if code not in ("", NV) else rep.iloc[0:0]
    return {"ps": f"{start.day} {start.strftime('%b %Y')}", "pr": int(len(x)), "pt": figures.avg_tat(x)}


def contact_lookup(gp_rows, branch_rows):
    """What a contact's free-text Company name may be for a practice (Data quality): {"practices": {code: {"name", "codes", "names"}}, "owner": {code: practice name}}. The names that fit a practice are its own, its branch sites
    (Atlas branch resolution), its provider group, brand and network (PCN, federation); the other practices of the same group, PCN or federation are kept apart as "sisters" (Data quality lists them, Low priority)."""
    branches = {}
    for b in branch_rows or []:
        if b.get("practice_code"):
            branches.setdefault(b["practice_code"], []).append(b)
    by_key = {}   # the practices of each provider group, PCN and federation
    for r in gp_rows or []:
        for k in ("group_name", "pcn_name", "gp_federation"):
            if r.get(k) and r.get("practice_name"):
                by_key.setdefault((k, r[k]), []).append((r["practice_name"], r["ods_code"]))
    out, owner = {}, {}
    for r in gp_rows or []:
        code = r["ods_code"]
        bs = branches.get(code, [])
        codes = {code} | {b["branch_code"] for b in bs}
        owner[code] = r.get("practice_name") or code
        for b in bs:
            owner[b["branch_code"]] = r.get("practice_name") or code
        names = [r.get("practice_name")] + [b.get("branch_name") for b in bs] + [r.get(k) for k in ("group_name", "cqc_provider_name", "cqc_brand_name", "pcn_name", "gp_federation")]
        sisters = {}   # another practice of the same provider group, PCN or federation: {its name: the group it shares}
        for k in ("group_name", "pcn_name", "gp_federation"):
            for n, c in by_key.get((k, r.get(k)), []) if r.get(k) else []:
                if c != code and n != r.get("practice_name"):
                    sisters.setdefault(n, r[k])
        out[code] = {"name": r.get("practice_name"), "codes": codes, "names": [n for n in dict.fromkeys(names) if n], "sisters": sisters}
    return {"practices": out, "owner": owner}


def network_rows(gp_rows, fed_rows):
    """{ODS code: {"pc": PCN code, "pn": PCN name, "ib": ICB, "fd": [federations]}} for the All practices filters and network search: the PCN and ICB Atlas holds for the practice, and its federations (the one Atlas names, plus any federation whose PCN list covers its PCN, joined by ODS code)."""
    by_pcn = {}
    for r in fed_rows or []:
        if r.get("pcn_code") and r.get("federation"):
            by_pcn.setdefault(r["pcn_code"], set()).add(r["federation"])
    out = {}
    for r in gp_rows or []:
        fd = set(by_pcn.get(r.get("pcn_code"), ())) | ({r["gp_federation"]} if r.get("gp_federation") else set())
        n = {k: v for k, v in (("pc", r.get("pcn_code")), ("pn", r.get("pcn_name")), ("ib", r.get("icb_name")), ("fd", sorted(fd))) if v}
        if n:
            out[r["ods_code"]] = n
    return out


def practice_rows(d, s, P, settings, attn, cur, conv_rows, merged_codes=frozenset(), network=None):
    """All practices: every practice with reports in the period or the month before, plus every practice with a service."""
    rep = figures.reports(d)
    month, prev = P["month"], P["prev"]
    rows = rep[rep["month"].isin([month, prev])]
    codes = (set(rows["practice"]) | set(s["GP ODS Code"])) - {"", NV}
    pum_of = pum_labels(s)
    tiers = {r["code"]: r["tier"].replace("–", "-").replace("over 100%", ">100%") for _, r in conv_rows.iterrows()}
    fr = s[(s["Pipeline"] == "eMR+ Service (Freemium & PAYG)") & ~s["stage"].isin(["PAYG", "Modality"])]
    act = fr[fr["stage"] != "Ceased Contract"]
    br_or_conv = act[act["eMR+ Freemium Usage"].isin(["Significantly breaching contract", "Slightly breaching contract"]) | act["stage"].isin(["In discussions to convert", "Converted to Subscription"])]
    disc = br_or_conv[br_or_conv["stage"].isin(["In discussions to convert", "Converted to Subscription"])]
    done = disc[disc["stage"] == "Converted to Subscription"]
    fz = {}
    for lab, x in [("Freemium services", fr), ("Still active", act), ("Breaching or in conversion", br_or_conv), ("In discussions or converted", disc), ("Converted to subscription", done)]:
        for c in set(x["GP ODS Code"]) - {"", NV}:
            fz.setdefault(c, []).append(lab)
    from .load import PILOT_ENTERED
    ent = s[~s[PILOT_ENTERED].isin(["", NV]) & ~s["GP ODS Code"].isin(["", NV])] if PILOT_ENTERED in s else s.iloc[0:0]
    pilot_of = {}
    for c, g in ent.groupby("GP ODS Code"):
        pilot_of[c] = "In 90-day pilot" if (g["stage"] == PILOT).any() else "Pilot completed"
    chs = s[(s["Date Churned _d"].dt.year == P["year"]) & ~s["GP ODS Code"].isin(["", NV])].sort_values("Date Churned _d")
    churn_of = {c: (g["Churn Reason"].iloc[-1] if g["Churn Reason"].iloc[-1] != NV else "Not recorded") for c, g in chs.groupby("GP ODS Code")}
    lv = s[s["live"] & ~s["GP ODS Code"].isin(["", NV]) & s["Contract Renewal Date _d"].notna()]
    ren_of = {c: sorted(set(g["Contract Renewal Date _d"].dt.strftime("%Y-%m"))) for c, g in lv.groupby("GP ODS Code")}   # the months of the practice's live services' renewal dates (the Overview renewals chart opens these)
    past_of = {c for c, g in lv.groupby("GP ODS Code") if (g["Contract Renewal Date _d"] < pd.Timestamp(P["today"])).any()}   # a live service already past its renewal date
    churn_m_of = {c: g["Date Churned _d"].iloc[-1].strftime("%Y-%m") for c, g in chs.groupby("GP ODS Code")}
    byp = rep[rep["practice"].isin(codes)].drop_duplicates(["Deal ID", "practice"])
    ops_names = byp[~byp["Company name"].isin(["", NV])].groupby("practice")["Company name"].agg(lambda x: x.value_counts().index[0])
    credits = credit_by_practice(d, settings)
    out = []
    for c in sorted(codes):
        r = byp[byp["practice"] == c]
        m = r[r["month"] == month]
        sv = cur.get(c)
        nm = practice_label(c, ops_names, sv)
        row = {"n": nm, "c": c, "o": len(m), "s": int((r["month"] == prev).sum()), "op": int((r["bucket"] == "in_progress").sum()), "a": half_up(float(m["amount"][m["amount"] >= 0].sum()) + credits.get((c, month), 0.0))}   # net of credit notes
        if len(m):
            row["f"] = pct(int((m["fee"] == "Yes").sum()), len(m))
            row["ty"] = sorted({("Health Assessment" if g == "DWP – Health Assessment" else g) for g in m["type_group"]})
            t = figures.avg_tat(m)
            if t is not None:
                row["t"] = t
        if sv is not None:
            row.update({"m": sv["Commercial Model"] if sv["Commercial Model"] != NV else None, "st": re.sub(r"\s*\(Ex-gratia\)$", "", sv["stage"]),
                        "se": sv["CSM Sentiment"] if sv["CSM Sentiment"] != NV else None, "hs": sv["Customer Health Score Status"] if sv["Customer Health Score Status"] != NV else None,
                        "sc": sv["Customer Health Score"] if sv["Customer Health Score"] != NV else None, "fu": sv["eMR+ Freemium Usage"] if sv["eMR+ Freemium Usage"] != NV else None})
            row = {k: v for k, v in row.items() if v is not None}
            if sv["Customer Engagement"] not in (NV, ""):
                row["en"] = sv["Customer Engagement"]
        if network and c in network:
            row.update(network[c])   # PCN code and name, ICB, federations: filters and the network search
        if c in pum_of:
            row["pm"] = pum_of[c]   # the PuM by product rows that count this practice (live service, same product)
        if c in merged_codes:
            row["hist"] = 1   # a sales-portal company with this code is at Merged/Closed: the practice keeps its own reports and profile, labelled historic
        if c in pilot_of:
            row["pi"] = pilot_of[c]
        if c in churn_of:
            row["ch"] = churn_of[c]
            row["cm"] = [churn_m_of[c]]
        if c in ren_of:
            row["rm"] = ren_of[c]
        if c in past_of:
            row["rp"] = ["Yes"]
        if c in tiers:
            row["ti"] = tiers[c]
        fl = [k for k in FL_ORDER if k in attn and c in attn[k]["practices"]]
        if fl:
            row["fl"] = fl
        if c in fz:
            row["fz"] = fz[c]
        out.append(row)
    return out


def conversion_page(d, s, conv, fu, P, settings):
    """The Freemium conversion page: funnel, tiles, priority cohorts, the largest gaps, those in discussions."""
    o = conv["rows"]
    ms = P["months"]
    gbp0 = lambda v: None if v is None or pd.isna(v) else round(float(v), 2)   # noqa: E731
    cohorts = []
    for tname in figures.TIERS:
        x = o[o["tier"] == tname]
        if not len(x) and tname == "No list size":
            continue
        cohorts.append([tname.replace("over 100%", "over 100%"), len(x), int(x["converted"].sum()), gbp0(x["monthly_revenue_once"].sum()), gbp0(x["net_once"].sum()),
                        gbp0(x["sub"].mean()) if x["sub"].notna().any() else None, gbp0(x["gap_year_once"].sum()) if x["sub"].notna().any() else None])   # totals count each deal once
    cohorts.append(["Total", len(o), int(o["converted"].sum()), gbp0(o["monthly_revenue_once"].sum()), gbp0(o["net_once"].sum()), gbp0(o["sub"].mean()), gbp0(o["gap_year_once"].sum())])
    nc = o[~o["converted"]].sort_values("gap_year", ascending=False)
    short = {t: "P" + t.split(" ")[1] for t in figures.TIERS[:6]}
    rows = [[_nm(r["code"], r["name"]), r["code"], short.get(r["tier"], "–"), int(r["list_size"]) if pd.notna(r["list_size"]) and r["list_size"] else None, gbp0(r["monthly_revenue"]), gbp0(r["sub"]),
             gbp0(max(r["sub"] - r["monthly_revenue"], 0)) if pd.notna(r["sub"]) else None, gbp0(r["gap_year"]), r["contract"], round(r["reports"] / r["months"], 1), r["reports"],
             half_up(r["fee_pct"]) if pd.notna(r["fee_pct"]) else None] for _, r in nc.iterrows()]
    disc = o[o["stage"] == "In discussions to convert"].sort_values("gap_year", ascending=False)
    discussions = [[_nm(r["code"], r["name"]), half_up(r["gap_year"]), r["code"]] for _, r in disc.iterrows()]   # the code lets the page open the practice
    return {"funnel": fu, "practices": conv["practices"], "converted": conv["converted"], "inDiscussions": conv["in_discussions"], "notConverted": conv["not_converted"],
            "belowSub": conv["below_subscription"], "opportunity": conv["opportunity"], "cohorts": cohorts, "rows": rows, "discussions": discussions,
            "discussionsTotal": sum(half_up(g) for g in disc["gap_year_once"]),   # each deal counted once; rows are rounded as before
            "noListSize": int(o["sub"].isna().sum()),
            "range": f"{MON[int(ms[0][5:]) - 1]} – {MON[int(ms[-1][5:]) - 1]} {P['year']}", "minMonths": settings["minMonths"], "minShare": settings["minShare"]}


def build(d, s, companies, today, settings, portals, atlas=None, tiers=None, pum_models=None, cohorts=None, areas=None, network=None, contact_lookup=None):
    """Every Customer Success dataset for one run."""
    P = period(d, today)
    cur = attention.current_services(s)
    rep0 = figures.reports(d)
    codes0 = (set(rep0["practice"]) | set(s["GP ODS Code"])) - {"", NV}
    merged = companies[companies["Lifecycle"] == MERGED_CLOSED] if "Lifecycle" in companies else companies.iloc[0:0]
    merged_ids, merged_codes = set(merged["Company ID"]), {resolve(c) for c in merged["GP ODS Code"]} - {""}
    nm_map, nm_stats = names.build_names(companies, atlas, codes0)
    names.set_names(nm_map)
    attn = attention.needs_attention(d, s, today, P["month"], P["prev"], settings, cur)
    conv = figures.conversion(d, s, settings, P["months"], cohorts)
    fu = figures.funnel(s)
    data_end = d["created"].max()
    out = {"meta": P}
    out["practices"] = practice_rows(d, s, P, settings, attn, cur, conv["rows"], merged_codes, network)
    exp = expansion.build(cur, atlas or {}, tiers or [], settings, P["today"], {r["c"]: r["n"] for r in out["practices"]})
    out["overview"] = overview(d, s, companies, P, settings, portals, cur, attn, conv, exp["gaps"], figures.sales_pum(pum_models), merged_ids, areas, contact_lookup)   # area of each NHS code (every practice, not only customers): its ICB (Welsh health boards too), else its country
    out["expansion"] = {"params": exp["params"], "rows": exp["rows"], "counts": exp["counts"], "unassessed": exp["unassessed"], "tiers": [t for t in (tiers or []) if t.get("route", "practice") == "practice"]}
    out["monthly"] = monthly(d, s, P, settings)
    out["overview"]["counts_of"]["practicesAll"] = len(out["practices"])
    out["conversion"] = conversion_page(d, s, conv, fu, P, settings)
    profiles = []
    for row in out["practices"]:
        c = row["c"]
        p = practice.profile(d, s, c, today, P["months"], settings, data_end, cur, name=row["n"], portals=portals)
        p["report"] = practice.report_figures(d, s, p, settings)
        p["flags"] = row.get("fl", [])
        if row.get("hist"):
            p["hist"] = True
        if c in exp["by"]:
            p["expansion"] = {k: v for k, v in exp["by"][c].items() if k != "gap"} | {"pctLimit": exp["params"]["pct"], "months": exp["params"]["months"]}
        out["p_" + c] = p
        profiles.append(p)
    out["expansion"]["offset"] = expansion.offset(profiles, exp["params"], atlas)
    ov = expansion.offset_overage(d, settings, out["expansion"]["offset"]["rows"])
    if ov:
        out["expansion"]["offset"] = expansion.offset(profiles, exp["params"], atlas, ov)
    by_off = {r["c"]: r for r in out["expansion"]["offset"]["rows"]}
    for p in profiles:   # each subscription customer's profile carries its fee offset figures beside the list-size ones (Account & health › Expansion)
        fee = expansion.fee_block(p, exp["params"], by_off.get(p["code"]))
        if fee and (p.get("expansion") or fee["tier"]):
            p["expansion"] = (p.get("expansion") or {"status": "unknown", "pctLimit": exp["params"]["pct"], "months": exp["params"]["months"]}) | {"fee": fee}
    return out
