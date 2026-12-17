"""Portfolio figures (Calculations sheet): report activity, revenue, turnaround spread, rejections, time saved, invoice status, PuM, health,
renewals, notice dates, churn, pilots, freemium usage and conversion. Every function takes the deals and services tables of load.py.

Owner rules: a deal linked to two practices counts for both practices when practices are counted, and once in totals (reports, revenue, open
reports). Lalu Hub is left out of everything; credit notes offset revenue and are never reports; finance stages are kept apart from report status."""
import pandas as pd

from .rules import (BANDS, BREACHING, CONV_STAGES, FREEMIUM_PIPE, LEAVING, NOTICE_STAGE, NV, PILOT, REP, SUB_MODELS, credit_stage_counts, half_up, invoice_status, pct,
                    sub_cost)
from .load import PILOT_ENTERED


def reports(d):
    return d[d["bucket"].isin(REP)]


def credit_notes(d, settings):
    c = d[d["bucket"] == "credit"]
    return c[[credit_stage_counts(s, settings) for s in c["Deal Stage"]]] if len(c) else c


def gross_credit(d, settings):
    """(gross, credit): gross = Amounts of £0 or more on reports; credit = the negative Amounts on credit-note deals that count."""
    r = reports(d).drop_duplicates("Deal ID")
    c = credit_notes(d, settings).drop_duplicates("Deal ID")
    return float(r["amount"][r["amount"] >= 0].sum()), float(c["amount"][c["amount"] < 0].sum())


def avg_tat(rows, fee=None):
    x = rows if fee is None else rows[rows["fee"] == fee]
    t = x["tat_days"].dropna()
    return round(float(t.mean()), 1) if len(t) else None


def activity(d, month, today, settings):
    rep = reports(d)
    rows = rep[rep["month"] == month]
    m = rows.drop_duplicates("Deal ID")
    n = len(m)
    yes = int((m["fee"] == "Yes").sum())
    blank = int((~m["fee"].isin(["Yes", "No"])).sum())
    g, c = gross_credit(d[d["month"] == month], settings)
    paid = m[m["amount"].fillna(0) > 0]["amount"]
    opr = rep[rep["bucket"] == "in_progress"]
    op = opr.drop_duplicates("Deal ID")
    age = (pd.Timestamp(today) - op["created"]).dt.days
    agr = (pd.Timestamp(today) - opr["created"]).dt.days
    return {"month": month, "reports": n, "practices": int(rows.loc[rows["practice"] != "", "practice"].nunique()),
            "completed": int((m["bucket"] == "completed").sum()), "rejected": int((m["bucket"] == "rejected").sum()), "in_progress": int((m["bucket"] == "in_progress").sum()),
            "fee_yes": yes, "fee_no": int((m["fee"] == "No").sum()), "fee_blank": blank, "fee_pct_all": pct(yes, n),
            "turnaround_days": avg_tat(m), "tat_fee": avg_tat(m, "Yes"), "tat_nonfee": avg_tat(m, "No"),
            "gross": half_up(g), "credit_notes": half_up(c), "net": half_up(g + c), "gross_exact": round(g, 2), "credit_exact": round(c, 2),
            "avg_amount": round(g / len(paid), 2) if len(paid) else None, "median_amount": float(paid.median()) if len(paid) else None,
            "open": len(op), "open_over_30": int((age > 30).sum()), "open_practices_over_30": int(opr.loc[(agr > 30) & (opr["practice"] != ""), "practice"].nunique()),
            "type_mix": {k: int(v) for k, v in m["type_group"].value_counts().items()},
            "type_fee": {k: [int((g_["fee"] == "Yes").sum()), int((g_["fee"] == "No").sum()), int((~g_["fee"].isin(["Yes", "No"])).sum())] for k, g_ in m.groupby("type_group")},
            "type_revenue": {k: round(float(v), 2) for k, v in m[m["amount"] > 0].groupby("type_group")["amount"].sum().items()}}


def tat_spread(rows):
    """Completed reports with a turnaround, by band (unrounded days; upper bound included)."""
    t = rows[rows["bucket"] == "completed"].drop_duplicates("Deal ID")["tat_days"].dropna()
    out = {}
    for name, lo, hi in BANDS:
        m = (t > lo) if lo else (t >= 0)
        if hi is not None:
            m = m & (t <= hi)
        out[name] = int(m.sum())
    return out


def rejections(rows):
    r = rows[rows["bucket"] == "rejected"].drop_duplicates("Deal ID")["Rejection reason"]
    return {k: int(v) for k, v in r.where(~r.isin(["", NV]), "No reason recorded").value_counts().items()}


def time_saved(rows, settings):
    c = rows[rows["bucket"] == "completed"].drop_duplicates("Deal ID")
    hours = float(c["type_group"].map(settings["mins"]).fillna(0).sum()) / 60
    return {"hours": round(hours, 1), "working_days": round(hours / settings["workday"], 1), "completed": len(c)}


def invoice_counts(rows):
    r = reports(rows).drop_duplicates("Deal ID")
    st = [invoice_status(s, p) for s, p in zip(r["Deal Stage"], r["pipe"])]
    return {k: int(v) for k, v in pd.Series([x for x in st if x], dtype=object).value_counts().items()}


# ---------------- services ----------------
def services(s, today, month):
    t = pd.Timestamp(today)
    end = t + pd.Timedelta(days=90)
    ren = s[s["live"] & s["Contract Renewal Date _d"].between(t, end)]
    leave = s[s["stage"] == LEAVING]
    year = int(month[:4])
    ch = s[s["Date Churned _d"].dt.year == year]
    sent = s["CSM Sentiment"].replace({"Evangelist": "Healthy"})
    return {"renewals": len(ren), "renewal_patients": half_up(ren["pls"].fillna(0).sum()), "renewal_acv": half_up(ren["acv"].fillna(0).sum()),
            "renewal_acv_count": int((ren["acv"].fillna(0) > 0).sum()),
            "leaving_31_jan": len(leave), "leaving_patients": half_up(leave["pls"].fillna(0).sum()), "leaving_acv_count": int((leave["acv"].fillna(0) > 0).sum()),
            "churned_year": len(ch), "churned_month": int((ch["Date Churned _d"].dt.strftime("%Y-%m") == month).sum()),
            "acv_lost": half_up(ch["acv"].fillna(0).sum()), "acv_lost_count": int(ch["acv"].notna().sum() - (ch["acv"] == 0).sum()),
            "patients_lost": half_up(ch["pls"].fillna(0).sum()), "patients_lost_count": int((ch["pls"].fillna(0) > 0).sum()),
            "healthy": int((sent == "Healthy").sum()), "evangelist": int((s["CSM Sentiment"] == "Evangelist").sum()), "neutral": int((sent == "Neutral").sum()),
            "at_risk": int((sent == "At-Risk").sum()),
            "notice_passed": int(((s["stage"] == NOTICE_STAGE) & (s["Cancellation Notice Date _d"] < t)).sum()),
            "usage": {k: int(v) for k, v in s["eMR+ Freemium Usage"].value_counts().items()}}


def live_service(s):
    """Live Service? = true on the service (the source of truth for PuM by product); a table without that column (an export) falls back to the stage rule."""
    return s["live_svc"] if "live_svc" in s else s["live"]


def pum(s, contracted=False):
    """Patients under management: services with Live Service? = true (whatever their stage), not Converted to Subscription; each company once per commercial model, largest list size.
    Contracted view: contracted size for Subscription, SAR only and GP eMR; Freemium and PAYG always the patient list size."""
    x = s[live_service(s) & (s["stage"] != "Converted to Subscription")].copy()
    x = x[~x["Commercial Model"].isin([NV, ""]) & ~x["Commercial Model"].str.contains("Modality", case=False)]
    sub = x["Commercial Model"].isin(SUB_MODELS)
    x["size"] = x["cpls"].where(sub & x["cpls"].notna(), x["pls"]) if contracted else x["pls"]
    x["size"] = x["size"].fillna(0)
    per = x.groupby(["Commercial Model", "Company ID"])["size"].max()
    by = per.groupby(level=0).sum()
    cos = per.groupby(level=0).size()
    return {"total": half_up(by.sum()), "by_model": {k: half_up(v) for k, v in by.items()}, "companies_by_model": {k: int(v) for k, v in cos.items()},
            "companies": int(per.index.get_level_values(1).nunique())}


ATLAS_PUM_KEY = {"all": "ar", "sar": "sar", "freemium": "fr", "payg": "pg", "self": "ss"}   # Atlas's product names against the Overview's PuM rows


def atlas_pum(atlas):
    """Patients under management the way the commercial dashboard counts them (Atlas, Revenue > PuM): every current customer once, at the size it signed for (contracted) or its NHS list size (patient,
    the signed size when the list is unknown). Returns the Overview's PuM block, or None when Atlas rows are not available."""
    if not atlas:
        return None
    pat, con, cos = ({k: 0 for k in ATLAS_PUM_KEY.values()} for _ in range(3))
    for a in atlas.values():
        k = ATLAS_PUM_KEY.get(a.get("hubspot_product"))
        signed = float(a.get("hubspot_signed_size") or 0)
        if not a.get("hubspot_customer") or not k or signed <= 0:
            continue
        con[k] += signed
        pat[k] += float(a["total_patients"]) if a.get("total_patients") and float(a["total_patients"]) > 0 else signed
        cos[k] += 1
    r = lambda d: {k: half_up(v) for k, v in d.items()}   # noqa: E731
    pat, con = r(pat), r(con)   # the total is the sum of the rounded products, so the sync's 'total = sum of products' check holds
    return {"patient": pat, "contracted": con, "total": {"patient": sum(pat.values()), "contracted": sum(con.values())}, "companies": sum(cos.values()),
            "cos": {"fm": cos["ar"] + cos["sar"] + cos["fr"] + cos["pg"], "sub": cos["ar"] + cos["sar"], "ar": cos["ar"], "sar": cos["sar"], "fr": cos["fr"], "pg": cos["pg"], "ss": cos["ss"]}}


SALES_PUM_KEY = {"All reports": "ar", "SAR Only": "sar", "Freemium": "fr", "PAYG": "pg", "GP eMR": "ss"}   # the Sales dashboard's models against the Overview's PuM rows


def sales_pum(models):
    """Patients under management exactly as the Sales (commercial) dashboard reports them: its published `pum_models` rows (companies n, patients pum, contracted size cpum per model),
    so the two dashboards cannot disagree. Returns the Overview's PuM block, or None when the rows are not there."""
    if not models:
        return None
    pat, con, cos = ({k: 0 for k in SALES_PUM_KEY.values()} for _ in range(3))
    for m in models:
        k = SALES_PUM_KEY.get(m.get("m"))
        if k:
            pat[k] += float(m.get("pum") or 0)
            con[k] += float(m.get("cpum") or 0)
            cos[k] += int(m.get("n") or 0)
    r = lambda d: {k: half_up(v) for k, v in d.items()}   # noqa: E731
    pat, con = r(pat), r(con)   # the total is the sum of the rounded products, so the sync's 'total = sum of products' check holds
    return {"patient": pat, "contracted": con, "total": {"patient": sum(pat.values()), "contracted": sum(con.values())}, "companies": sum(cos.values()),
            "cos": {"fm": cos["ar"] + cos["sar"] + cos["fr"] + cos["pg"], "sub": cos["ar"] + cos["sar"], "ar": cos["ar"], "sar": cos["sar"], "fr": cos["fr"], "pg": cos["pg"], "ss": cos["ss"]}}


def health(s):
    st = s["Customer Health Score Status"].replace({NV: "Not scored", "": "Not scored"})
    sc = s["Customer Health Score"].replace({NV: "Not scored", "": "Not scored"})
    en = s["Customer Engagement"].replace({NV: "Not recorded", "": "Not recorded"})
    se = s["CSM Sentiment"].replace({NV: "Not recorded", "": "Not recorded"})
    return {"status": {k: int(v) for k, v in st.value_counts().items()}, "score": {k: int(v) for k, v in sc.value_counts().items()},
            "engagement": {k: int(v) for k, v in en.value_counts().items()}, "sentiment": {k: int(v) for k, v in se.value_counts().items()},
            "models": {k: int(v) for k, v in s["Commercial Model"].replace({NV: "Not recorded"}).value_counts().items()},
            "services": len(s), "live": int(s["live"].sum())}


def churn_breakdown(s, year):
    ch = s[s["Date Churned _d"].dt.year == year]
    return {"by_model": {k: int(v) for k, v in ch["Commercial Model"].replace({NV: "Not recorded"}).value_counts().items()},
            "by_reason": {k: int(v) for k, v in ch["Churn Reason"].replace({NV: "Not recorded"}).value_counts().items()},
            "by_month": {k: int(v) for k, v in ch["Date Churned _d"].dt.strftime("%Y-%m").value_counts().sort_index().items()}}


def pilots(s, today, settings):
    """Pilots at risk (rule as set in Settings): end date passed, or ending within the window without Healthy/Evangelist sentiment, or At-Risk."""
    t = pd.Timestamp(today)
    days = int(settings["a"].get("pilotEnd", 30))
    p = s[s["stage"] == PILOT]
    end = p["Pilot End Date _d"]
    good = p["CSM Sentiment"].isin(["Healthy", "Evangelist"])
    overdue = end < t
    ending = end.between(t, t + pd.Timedelta(days=days))
    risk = overdue | (ending & ~good) | (p["CSM Sentiment"] == "At-Risk")
    e = s[~s[PILOT_ENTERED].isin(["", NV])] if PILOT_ENTERED in s else s.iloc[0:0]
    in60 = s[s["Pilot End Date _d"].between(t, t + pd.Timedelta(days=60))]
    status = p["Customer Health Score Status"].replace({NV: "Not scored", "": "Not scored"}).value_counts() if "Customer Health Score Status" in p else pd.Series(dtype=int)
    return {"in_pilot": len(p), "sentiment": {k: int(v) for k, v in p["CSM Sentiment"].replace({NV: "Not recorded", "": "Not recorded"}).value_counts().items()}, "health": {k: int(v) for k, v in status.items()}, "at_risk": int(risk.sum()), "overdue": int(overdue.sum()), "ending": int(ending.sum()), "no_sentiment": int(p["CSM Sentiment"].isin([NV, "", "Unknown"]).sum()),
            "entered": len(e), "outcomes": {k: int(v) for k, v in e["stage"].value_counts().items()}, "at_risk_ids": p.loc[risk, "Service ID"].tolist(),
            "end_next_60": len(in60), "pcn_recorded": int((~s["PCN Pilot Status"].isin(["", NV])).sum()) if "PCN Pilot Status" in s else 0,
            "group_recorded": int((~s["Group Pilot"].isin(["", NV])).sum()) if "Group Pilot" in s else 0}


def funnel(s):
    fr = s[(s["Pipeline"] == FREEMIUM_PIPE) & ~s["stage"].isin(["PAYG", "Modality"])]
    act = fr[fr["stage"] != "Ceased Contract"]
    conv = act["stage"].isin(["In discussions to convert", "Converted to Subscription"])
    br = act["eMR+ Freemium Usage"].isin(BREACHING)
    done = act[act["stage"] == "Converted to Subscription"]
    return {"freemium_services": len(fr), "still_active": len(act), "ceased": len(fr) - len(act), "breaching": int(br.sum()), "breaching_or_in_conversion": int((br | conv).sum()),
            "in_discussions": int((act["stage"] == "In discussions to convert").sum()), "in_discussions_or_converted": int(conv.sum()), "converted": len(done),
            "converted_patients": half_up(done["pls"].fillna(0).sum()), "converted_mrr": round(float(done["mrr"].fillna(0).sum()), 2), "converted_mrr_count": int(done["mrr"].notna().sum())}


def conversion(d, s, settings, months, cohorts=None):
    """Freemium conversion: practices in scope, monthly revenue, contract status, % of subscription, tiers, annualised opportunity.
    `cohorts` ({ODS code: group 1 to 6}) is the Google sheet's list: a practice on it is in the group the sheet gives it, whatever its own figures work out to; the rest keep the group worked out here."""
    rows = d[(d["month"] >= months[0]) & (d["month"] <= months[-1])]
    rep = reports(rows)
    cn = credit_notes(rows, settings)
    f = s[(s["Pipeline"] == FREEMIUM_PIPE) & s["stage"].isin(CONV_STAGES) & ~s["GP ODS Code"].isin(["", NV])]
    out = []
    seen_r, seen_c = set(), set()   # a deal linked to two practices of this list counts once in the totals (the first practice by code); each practice's own row keeps all its deals
    f = f.assign(_pos=range(len(f)))   # rows keep this order; only the shared-deal count below goes by code
    for _, v in f.sort_values("GP ODS Code", kind="stable").iterrows():
        c = v["GP ODS Code"]
        r = rep[rep["practice"] == c].drop_duplicates("Deal ID")
        n_m = r["month"].nunique()
        if n_m < settings["minMonths"]:
            continue
        cc = cn[cn["practice"] == c].drop_duplicates("Deal ID")
        net = float(r["amount"][r["amount"] >= 0].sum() + cc["amount"][cc["amount"] < 0].sum())
        r1, c1 = r[~r["Deal ID"].isin(seen_r)], cc[~cc["Deal ID"].isin(seen_c)]
        seen_r |= set(r["Deal ID"])
        seen_c |= set(cc["Deal ID"])
        net_once = float(r1["amount"][r1["amount"] >= 0].sum() + c1["amount"][c1["amount"] < 0].sum())
        yn = int(r["fee"].isin(["Yes", "No"]).sum())
        nonfee = 100 * int((r["fee"] == "No").sum()) / yn if yn else None
        ls = v["pls"] if pd.notna(v["pls"]) and v["pls"] > 0 else None
        out.append({"_pos": v["_pos"], "code": c, "service_id": v["Service ID"], "name": v["Company"], "stage": v["stage"], "usage": v["eMR+ Freemium Usage"], "months": n_m, "reports": len(r),
                    "net": net, "monthly_revenue": net / n_m, "net_once": net_once, "monthly_revenue_once": net_once / n_m, "nonfee_pct": nonfee, "fee_pct": (100 - nonfee) if nonfee is not None else None, "list_size": ls,
                    "sub": sub_cost(ls, settings, "All reports", exact=True)})
    out.sort(key=lambda x: x.pop("_pos"))
    o = pd.DataFrame(out, columns=["code", "service_id", "name", "stage", "usage", "months", "reports", "net", "monthly_revenue", "net_once", "monthly_revenue_once", "nonfee_pct", "fee_pct", "list_size", "sub"])
    lim = 100 - settings["minShare"]
    o["contract"] = ["Breach" if (x is not None and not pd.isna(x) and x > lim) else "Compliant" for x in o["nonfee_pct"]]
    o["pct_sub"] = o["monthly_revenue"] / o["sub"] * 100
    o["tier"] = [cohort_tier(code, tier(c, s_, p), cohorts) for code, c, s_, p in zip(o["code"], o["contract"], o["sub"], o["pct_sub"])]
    o["gap_year"] = ((o["sub"] - o["monthly_revenue"]).clip(lower=0) * 12).fillna(0)
    o["gap_year_once"] = ((o["sub"] - o["monthly_revenue_once"]).clip(lower=0) * 12).fillna(0)   # for the totals only
    o["converted"] = o["stage"] == "Converted to Subscription"
    nc = o[~o["converted"]]
    return {"practices": len(o), "converted": int(o["converted"].sum()), "in_discussions": int((o["stage"] == "In discussions to convert").sum()),
            "not_converted": len(nc), "below_subscription": int((nc["gap_year"] > 0).sum()), "opportunity": half_up(nc["gap_year_once"].sum()),
            "opportunity_exact": round(float(nc["gap_year_once"].sum()), 2), "rows": o}


TIERS = ["Priority 1 (0–25%)", "Priority 2 (25–50%)", "Priority 3 (50–75%)", "Priority 4 (75–100%)", "Priority 5 (over 100%)", "Priority 6 (Compliant)", "No list size"]


def cohort_tier(code, worked_out, cohorts):
    """The group the Google sheet gives a practice (1 to 6) as its label; the group worked out from the practice's own figures when the sheet does not list it."""
    g = (cohorts or {}).get(code)
    return TIERS[int(g) - 1] if g is not None and 1 <= int(g) <= 6 else worked_out


def tier(contract, sub, p):
    if contract == "Compliant":
        return TIERS[5]
    if sub is None or pd.isna(sub):
        return TIERS[6]
    return TIERS[0] if p < 25 else TIERS[1] if p < 50 else TIERS[2] if p < 75 else TIERS[3] if p < 100 else TIERS[4]
