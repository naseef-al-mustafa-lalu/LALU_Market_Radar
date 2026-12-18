"""One practice's figures: its profile (the four profile tabs), its timeline, its conversion position and its practice report.
A practice is a GP practice code (ODS code). Its reports are every report deal linked to its company (a deal shared with another practice
counts for both: owner rule); its plan comes from its current service (Joins sheet)."""
import re
import pandas as pd

from .figures import TIERS, avg_tat, credit_notes, gross_credit, invoice_counts, rejections, reports, tat_spread, time_saved, tier
from .load import PILOT_ENTERED
from .rules import NV, PLAN, PROFILE_KEY, REP, half_up, pct, sub_cost

CHIP = {"free": "FREEMIUM", "payg": "PAY AS YOU GO", "all": "REPORTSURE · ALL REPORTS", "sar": "REPORTSURE · SAR ONLY", "none": "NO SERVICE"}
TAB3 = {"free": "Fees & conversion", "payg": "Spend & revenue", "all": "Subscription & practice revenue", "sar": "Subscription & practice revenue", "none": "Revenue & invoicing"}
MODEL_LABEL = {"free": "Freemium", "payg": "PAYG", "all": "All reports", "sar": "SAR only", "none": "No service"}
HA = "DWP – Health Assessment"


def fmt_day(ts):
    if ts is None or pd.isna(ts):
        return None
    return f"{ts.day} {ts.strftime('%b %Y')}"


def fee_pct_flagged(r):
    """Profile, practice reports and breach test basis: Yes ÷ (Yes + No)."""
    return pct(int((r["fee"] == "Yes").sum()), int(r["fee"].isin(["Yes", "No"]).sum()))


POSTCODE = re.compile(r"\s*[-–]?\s*\((?:[A-Z]{1,2}[0-9][0-9A-Z]? ?[0-9][A-Z]{2})\).*$")


def clean_name(n):
    """A practice's display name: the company name without the postcode (and anything after it), dashes as en dashes."""
    n = POSTCODE.sub("", str(n or "")).strip()
    n = re.sub(r"\s+-\s+", " – ", n)
    return re.sub(r"[\s\-–.]+$", "", n).strip()


def practice_name(rows, svc, code):
    """The name on the ops portal's report deals (the most used one), else the service's company, else the code."""
    if len(rows):
        vc = rows["Company name"][~rows["Company name"].isin(["", NV])].value_counts()
        if len(vc):
            return clean_name(vc.index[0])
    if svc is not None and svc["Company"] not in ("", NV):
        return clean_name(svc["Company"])
    return code


def sources_of(d, code, name):
    """The ops companies the practice's reports are recorded under, as [{"n": name, "c": code}], only when one of them carries a branch code (a code that is not the practice's own);
    a practice whose ops companies all carry its own code gets nothing (no line on its profile), whatever the company's name."""
    x = d[(d["practice"] == code) & d["bucket"].isin(REP)].drop_duplicates("Company ID")
    out = []
    for _, r in x.iterrows():
        raw = str(r["GP Practice Code"] if str(r["GP Practice Code"]).strip() not in ("", NV) else r.get("ODS code", "")).strip().upper()
        nm = clean_name(r["Company name"]) if r["Company name"] not in ("", NV) else ""
        item = {"n": nm or "(no name)", "c": raw if raw not in ("", NV.upper()) else code, "flag": raw not in ("", NV.upper()) and raw != code}
        if (item["n"], item["c"]) not in [(o["n"], o["c"]) for o in out]:
            out.append(item)
    if not any(o["flag"] for o in out):
        return []
    return [{"n": o["n"], "c": o["c"]} for o in sorted(out, key=lambda o: (o["c"], o["n"]))]


def rows_of(d, code):
    return d[d["practice"] == code].drop_duplicates("Deal ID")


def _ren(k):
    return "Health Assessment" if k == HA else k


def axis_for(today, year):
    """Timeline axis: 1 January of the year to the point where today sits at 60% (the profile's layout)."""
    start = pd.Timestamp(f"{year}-01-01")
    span = (pd.Timestamp(today) - start).days / 0.6
    pos = lambda t: round((pd.Timestamp(t) - start).days / span * 100, 1)   # noqa: E731
    ticks, m = [], start
    while (m - start).days <= span:
        ticks.append([m.strftime("%b %Y") if m.month == 1 else m.strftime("%b"), pos(m)])
        m = m + pd.DateOffset(months=3)
    return {"today": pos(today), "ticks": ticks}, pos


def current_service(s, code, cur=None):
    if cur is not None:
        return cur.get(code)
    from .attention import current_services
    return current_services(s[s["GP ODS Code"] == code]).get(code)


def month_snapshot(m):
    """The figures one month of a practice's reports gives (report types, completed and rejected per type, fees, rejection reasons, turnaround spread): the profile pages show the month chosen in the Period dropdown."""
    comp = m[m["bucket"] == "completed"]
    return {"octTypes": {_ren(k): int(v) for k, v in m["type_group"].value_counts().items()},
            "octFeeTypes": {_ren(k): int(v) for k, v in m.groupby("type_group")["fee"].apply(lambda f: int((f == "Yes").sum())).items()},
            "octCompTypes": {_ren(k): int(v) for k, v in m.groupby("type_group")["bucket"].apply(lambda f: int((f == "completed").sum())).items()},
            "octRejTypes": {_ren(k): int(v) for k, v in m.groupby("type_group")["bucket"].apply(lambda f: int((f == "rejected").sum())).items()},
            "revTypes": {_ren(k): round(float(v), 2) for k, v in m[m["amount"] > 0].groupby("type_group")["amount"].sum().items()},
            "rejR": rejections(m), "spread": list(tat_spread(m).values()),
            "nTat": int(comp["tat_days"].notna().sum()), "nComp": len(comp),
            "feeSub": int((m["fee"] == "Yes").sum()), "feeComp": int(((m["fee"] == "Yes") & (m["bucket"] == "completed")).sum())}


def deal_url(portals, deal_id):
    """The HubSpot record of a report deal (ops portal, deal object), as the Data quality rows build theirs; '' when the portal id is not known."""
    ops = (portals or {}).get("ops")
    return f"https://app.hubspot.com/contacts/{ops}/record/0-3/{deal_id}" if ops and deal_id not in ("", NV, None) else ""


def profile(d, s, code, today, months, settings, data_end, cur=None, name=None, portals=None):
    """The profile in the shape the profile pages read (the design's PROFILES entry)."""
    rows = rows_of(d, code)
    r = reports(rows)
    month = months[-1]
    i = len(months) - 1
    m = r[r["month"] == month]
    svc = current_service(s, code, cur)
    year = int(month[:4])
    by = lambda f: [f(r[r["month"] == mm]) for mm in months]   # noqa: E731
    gc = [gross_credit(rows[rows["month"] == mm], settings) for mm in months]
    ytd = r[r["created"].dt.year == year]
    plan = PLAN.get(svc["Commercial Model"]) if svc is not None else None
    key = PROFILE_KEY.get(plan, "all")   # a practice with no service (or a Modality one) is shown on the All reports layout, marked noService
    sval = lambda c: (svc[c] if svc is not None and svc[c] not in ("", NV) else None)   # noqa: E731
    nm = name or practice_name(rows, svc, code)
    t = pd.Timestamp(today)
    opn = r[r["bucket"] == "in_progress"].copy()
    opn["days"] = (t - opn["created"]).dt.days
    opn = opn.sort_values(["created", "Deal ID"])
    stg = lambda x: re.sub(r"\s*\([^()]*(?:\([^()]*\)[^()]*)*\)\s*$", "", x).strip()   # noqa: E731
    feelab = {"Yes": "Fee paying", "No": "Non-fee"}
    p = {"key": key, "noService": svc is None, "code": code, "name": nm, "model": MODEL_LABEL["none" if svc is None else key], "chip": CHIP["none" if svc is None else key], "tab": TAB3[key],
         "csm": sval("Owner") or NV, "sent": sval("CSM Sentiment") or "Not set", "eng": sval("Customer Engagement") or "Not set",
         "hs": sval("Customer Health Score Status") or "Not scored", "hscore": sval("Customer Health Score") or "–", "stage": svc["stage"] if svc is not None else "No service",
         "usage": sval("eMR+ Freemium Usage"), "gp": sval("GP Operating System") or "Not recorded",
         "patients": half_up(svc["pls"]) if svc is not None and pd.notna(svc["pls"]) else None,
         "start": fmt_day(svc["Contract Start Date _d"]) if svc is not None else None, "notice": fmt_day(svc["Cancellation Notice Date _d"]) if svc is not None else None,
         "renewal": fmt_day(svc["Contract Renewal Date _d"]) if svc is not None else None,
         "acv": float(svc["acv"]) if svc is not None and pd.notna(svc["acv"]) else None, "mrr": float(svc["mrr"]) if svc is not None and pd.notna(svc["mrr"]) else None,
         "dd": sval("DD Status"), "sageCust": (str(svc.get("Sage Customer Code")).strip() if svc is not None and str(svc.get("Sage Customer Code", "")).strip() not in ("", NV, "None", "nan") else None), "sageSupp": (str(svc.get("Sage Supplier Code")).strip() if svc is not None and str(svc.get("Sage Supplier Code", "")).strip() not in ("", NV, "None", "nan") else None), "pilotEnd": fmt_day(svc["Pilot End Date _d"]) if svc is not None else None,
         "pilotStart": fmt_day(pd.to_datetime(svc.get(PILOT_ENTERED), errors="coerce")) if svc is not None and svc.get(PILOT_ENTERED) not in (None, "", NV) else None,
         "svcid": svc["Service ID"] if svc is not None else None,
         "months": [pd.Timestamp(mm + "-01").strftime("%b") for mm in months], "month": month,
         "tot": by(len), "comp": by(lambda x: int((x["bucket"] == "completed").sum())), "prog": by(lambda x: int((x["bucket"] == "in_progress").sum())),
         "rej": by(lambda x: int((x["bucket"] == "rejected").sum())), "hrs": by(lambda x: float(time_saved(x, settings)["hours"])),
         "fee": by(lambda x: fee_pct_flagged(x) or 0), "feeYes": by(lambda x: int((x["fee"] == "Yes").sum())), "feeN": by(lambda x: int(x["fee"].isin(["Yes", "No"]).sum())), "tatF": by(lambda x: avg_tat(x, "Yes") or 0), "tatN": by(lambda x: avg_tat(x, "No") or 0), "tatA": by(lambda x: avg_tat(x) or 0),
         "sar": by(lambda x: int((x["type_group"] == "SAR").sum())), "oth": by(lambda x: int((x["type_group"] != "SAR").sum())),
         "gross": [round(g, 2) for g, c in gc], "credit": [round(c, 2) for g, c in gc],
         "rejYtd": rejections(ytd),
         "open": [{"id": x["Deal ID"], "u": deal_url(portals, x["Deal ID"]), "type": x["Report Type"] if x["Report Type"] not in ("", NV) else "Not recorded", "fee": feelab.get(x["fee"], "Not recorded"),
                   "stage": stg(x["Deal Stage"]), "days": int(x["days"])} for _, x in opn.head(8).iterrows()],
         "openN": len(opn), "ytdFee": fee_pct_flagged(ytd) or 0, "ytdN": len(ytd), "ytdHrs": round(sum(by(lambda x: time_saved(x, settings)["hours"])), 1),
         "inv": invoice_counts(ytd)}
    # year to date to the END of each month (1 January to that month's end), on the same rules as the month: the average turnaround over every report of the period, not an average of months
    ytd_to = [r[(r["month"] >= months[0]) & (r["month"] <= mm)] for mm in months]
    p["ytdTatA"], p["ytdTatF"], p["ytdTatN"] = ([avg_tat(x, fee) or 0 for x in ytd_to] for fee in (None, "Yes", "No"))
    src = sources_of(d, code, nm)
    if src:
        p["sources"] = src
    p.update(month_snapshot(m))   # the latest month, as before
    p["byM"] = [month_snapshot(r[r["month"] == mm]) for mm in months]   # every month, so the Period dropdown moves the report types, rejections, fees and turnaround spread too
    gy, cy = gross_credit(rows[rows["month"].isin(months)], settings)
    p["grossYtd"], p["creditYtd"] = round(gy, 2), round(cy, 2)
    p["net"] = round(p["gross"][i] + p["credit"][i], 2)
    p["passedBack"] = p["net"] if plan in ("All reports", "SAR only") else 0.0 if plan == "Freemium" else None
    p["subAll"] = sub_cost(p["patients"], settings, "All reports")
    p["subSar"] = sub_cost(p["patients"], settings, "SAR only")
    p["conv"] = conversion_block(rows, svc, settings, months)
    ax, pos = axis_for(today, year)
    p["axis"] = ax
    p["phases"] = phase_list(d, rows, svc, s, data_end, today, year, settings, pos)
    marks = [{"label": "Today", "date": fmt_day(t), "left": ax["today"], "color": "#15202B"}]
    if svc is not None and key in ("all", "sar"):
        if pd.notna(svc["Cancellation Notice Date _d"]):
            marks.append({"label": "Notice date", "date": fmt_day(svc["Cancellation Notice Date _d"]), "left": pos(svc["Cancellation Notice Date _d"]), "color": "#C2410C"})
        if pd.notna(svc["Contract Renewal Date _d"]):
            marks.append({"label": "Renewal", "date": fmt_day(svc["Contract Renewal Date _d"]), "left": pos(svc["Contract Renewal Date _d"]), "color": "#3D4752"})
    p["marks"] = marks
    hist = s[s["GP ODS Code"] == code]
    p["history"] = [{"id": h["Service ID"], "pipeline": str(h["Pipeline"]), "stage": h["stage"], "model": h["Commercial Model"],
                     "churn": fmt_day(h["Date Churned _d"]) or "–", "current": False,
                     "live": bool(h["live_svc"] if "live_svc" in h else h["live"]), "start": fmt_day(h["Contract Start Date _d"]) or "–",
                     "end": fmt_day(h["Date Churned _d"]) or (fmt_day(h["Contract Renewal Date _d"]) if bool(h["live_svc"] if "live_svc" in h else h["live"]) else None) or "–",
                     "endLabel": "Ended" if fmt_day(h["Date Churned _d"]) else "Renews" if bool(h["live_svc"] if "live_svc" in h else h["live"]) and fmt_day(h["Contract Renewal Date _d"]) else ""} for _, h in hist.iterrows()]
    if key in ("all", "sar") and p["mrr"] and p["start"]:
        p["cover"] = cover(rows, p, svc, settings, months, data_end)
        p["subM"] = subscription_by_month(p["mrr"], svc["Contract Start Date _d"], svc["Date Churned _d"] if "Date Churned _d" in svc else pd.NaT, months)   # Lalu's subscription per month, for the Summary and Finance tiles
    return p


def phase_list(d, rows, svc, s, data_end, today, year, settings, pos):
    """Timeline phases with positions on the axis (a running phase reaches today's mark)."""
    if svc is None or pd.isna(svc["Contract Start Date _d"]):
        return []
    st = svc["Contract Start Date _d"].normalize()
    end = pd.Timestamp(data_end).normalize()
    prev = s[(s["GP ODS Code"] == svc["GP ODS Code"]) & (s["Service ID"] != svc["Service ID"]) & (s["stage"] == "Converted to Subscription")]
    before = "Freemium" if (prev["Commercial Model"] == "eMR+ Freemium").any() else "Pay as you go" if (prev["Commercial Model"] == "eMR+ PAYG").any() else "Before contract"
    plan = PLAN.get(svc["Commercial Model"])
    pe = svc["Pilot End Date _d"]
    ps = pd.to_datetime(svc.get(PILOT_ENTERED), errors="coerce") if svc.get(PILOT_ENTERED) not in (None, "", NV) else None
    spans = [(before, pd.Timestamp(f"{year}-01-01"), st - pd.Timedelta(days=1), False, "#B8C0C9")]
    if plan == "All reports" and ps is not None and not pd.isna(ps) and not pd.isna(pe):
        ps = ps.normalize()
        spans += [("Contract, before pilot", st, ps - pd.Timedelta(days=1), False, "#7F9BD8"), ("90-day pilot", ps, pe, True, "#1F4FB8"),
                  ("In contract after pilot", pe + pd.Timedelta(days=1), end, False, "#4A6FC4")]
    else:
        spans.append((f"{plan or 'Contract'} plan", st, end, False, "#4A6FC4"))
    out = []
    for i, (name, a, b, hl, col) in enumerate(spans):
        if b < a:
            continue
        pr = rows[(rows["created"] >= a) & (rows["created"] < b + pd.Timedelta(days=1))]
        x = reports(pr)
        g, c = gross_credit(pr, settings)
        days = (b - a).days + 1
        tf, tn = x[x["fee"] == "Yes"]["tat_days"].dropna(), x[x["fee"] == "No"]["tat_days"].dropna()
        running = i == len(spans) - 1 and b >= end
        left = pos(a)
        right = pos(pd.Timestamp(today)) if running else pos(b)
        out.append({"days": days, "n": len(x), "pm": round(len(x) / days * 30.44, 1), "fee": fee_pct_flagged(x) or 0,
                    "rej": round(100 * int((x["bucket"] == "rejected").sum()) / len(x), 1) if len(x) else 0,
                    "tf": round(float(tf.mean()), 1) if len(tf) else None, "tn": round(float(tn.mean()), 1) if len(tn) else None, "rev": round(g + c, 2),
                    "name": name, "dates": f"{fmt_day(a)} – " + ("today" if running else fmt_day(b)),
                    "badge": "Ongoing" if running else ("Completed " + f"{b.day} {b.strftime('%b')}" if hl else "Completed"),
                    "color": col, "hl": hl, "left": left if i else 0, "width": round(right - left, 1)})
    return out


def conversion_block(rows, svc, settings, months):
    """Conversion position of one practice (same rules as the Freemium conversion page)."""
    pr = rows[(rows["month"] >= months[0]) & (rows["month"] <= months[-1])]
    r = reports(pr)
    n_m = r["month"].nunique()
    g, c = gross_credit(pr, settings)
    mrev = (g + c) / n_m if n_m else 0
    yn = int(r["fee"].isin(["Yes", "No"]).sum())
    nonfee = 100 * int((r["fee"] == "No").sum()) / yn if yn else None
    ls = svc["pls"] if svc is not None and pd.notna(svc["pls"]) and svc["pls"] > 0 else None
    dsub = sub_cost(ls, settings, "All reports", exact=True)
    contract = "Breach" if nonfee is not None and nonfee > 100 - settings["minShare"] else "Compliant"
    p = mrev / dsub * 100 if dsub else None
    return {"tier": tier(contract, dsub, p).replace("–", "-").replace("over 100%", ">100%"), "avgRev": round(mrev, 2), "dsub": round(dsub, 2) if dsub else None,
            "pct": round(p, 1) if p is not None else None, "uplift": round(max(dsub - mrev, 0), 2) if dsub else None,
            "annual": round(max(dsub - mrev, 0) * 12, 2) if dsub else None, "contract": contract, "months": n_m, "nonfee": round(nonfee, 1) if nonfee is not None else None}


def subscription_by_month(mrr, start, end, months):
    """The subscription Lalu bills the practice in each month (the monthly fee, pro-rata by day in the month the contract starts and the month it ends; nothing before the start or after the end).
    Exact values: the pages add them up and round once."""
    start = pd.Timestamp(start).normalize()
    end = pd.Timestamp(end).normalize() if pd.notna(end) else None
    out = []
    for mm in months:
        ms = pd.Timestamp(mm + "-01")
        me = ms + pd.offsets.MonthEnd(0)
        first, last = max(ms, start), min(me, end) if end is not None else me
        out.append(mrr * ((last - first).days + 1) / me.day if last >= first else 0.0)
    return out


def cover(rows, p, svc, settings, months, data_end):
    """Report fees against the subscription: each month, since go-live (days from contract start to the last report date), year at pace."""
    mrr, acv = p["mrr"], p["acv"]
    st = svc["Contract Start Date _d"].normalize()
    net = [round(g + c, 2) for g, c in zip(p["gross"], p["credit"])]
    mon = [(pd.Timestamp(mm + "-01").strftime("%b"), pct(n, mrr)) for mm, n in zip(months, net) if pd.Timestamp(mm + "-01") >= st.replace(day=1)]
    since = rows[rows["created"] >= st]
    gs, cs = gross_credit(since, settings)
    days = (pd.Timestamp(data_end).normalize() - st).days
    cost = mrr * days / 30.44
    gy, cy = gross_credit(rows[rows["month"].isin(months)], settings)
    k = len(months)
    return {"mrr": mrr, "oct": pct(net[-1], mrr), "since": pct(gs + cs, cost), "months": [[a, b] for a, b in mon], "sinceFees": round(gs + cs, 2),
            "sinceCost": round(cost, 2), "sinceDays": days, "yearPace": pct((gy + cy) * 12 / k, acv) if acv else None}


def report_figures(d, s, p, settings):
    """The extra figures the four practice report types print (everything else they show comes from the profile)."""
    i = len(p["tot"]) - 1
    rows = rows_of(d, p["code"])
    r = reports(rows)
    out = {"perMonthAvg": round(sum(p["tot"]) / len(p["tot"]), 1), "hrsWorkDays": round(p["hrs"][i] / settings["workday"], 1),
           "costAfterFees": half_up(p["subAll"] - p["net"]) if p.get("subAll") is not None else None,
           "sarYtd": int((r[r["created"].dt.year == int(p["month"][:4])]["type_group"] == "SAR").sum())}
    if p.get("start") and p["key"] in ("all", "sar"):
        svc = s[s["Service ID"] == p["svcid"]].iloc[0]
        st = svc["Contract Start Date _d"].normalize()
        m_end = pd.Timestamp(p["month"] + "-01") + pd.offsets.MonthEnd(0)
        since = r[(r["created"] >= st) & (r["month"] <= p["month"])]
        before = r[(r["created"].dt.year == st.year) & (r["created"].dt.month < st.month)]
        out.update({"perMonthSince": round(len(since) / ((m_end - st).days + 1) * 30.44, 1), "perMonthBefore": round(len(before) / (st.month - 1), 1) if st.month > 1 else None,
                    "beforeMonths": [pd.Timestamp(f"{st.year}-01-01").strftime("%B"), pd.Timestamp(f"{st.year}-{max(st.month - 1, 1):02d}-01").strftime("%B")],
                    "sarSince": int((since["type_group"] == "SAR").sum()), "otherSince": int((since["type_group"] != "SAR").sum()), "hrsSince": time_saved(since, settings)["hours"]})
    return out


__all__ = ["profile", "report_figures", "current_service", "fee_pct_flagged", "conversion_block", "cover", "TIERS", "credit_notes"]
