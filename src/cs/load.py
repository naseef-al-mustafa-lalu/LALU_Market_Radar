"""The two tables every Customer Success figure is worked out from, in one shape whatever the source:

- deals: one row per report deal and linked practice company (a deal linked to two practices has two rows), with its stage bucket, month
  (UK time), amount, fee-paying flag, report type group, turnaround in days and practice code;
- services: one row per service, with the finance fields (ACV, MRR, list sizes) and the practice code of its company.

Sources: the saved HubSpot reports 1-4 (tests and the first build) or the sync's snapshot (the daily job). No patient data is read: report deals
carry dates, stages, amounts, flags, report type and company links only."""
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from .codes import deal_practice, resolve
from .rules import NV, NOT_LIVE, TYPE_OF, bucket, money, pipeline

UK = ZoneInfo("Europe/London")
SERVICE_DATES = ["Contract Renewal Date", "Date Churned", "Cancellation Notice Date", "Pilot End Date", "Contract Start Date"]
PILOT_ENTERED = 'Date entered "Within 90 day Pilot (eMR+ Service (Subscription))"'


def _days(t):
    """Turnaround as days: HubSpot's export shows hours:minutes:seconds; the API returns milliseconds."""
    if t is None or t in ("", NV):
        return None
    s = str(t).strip()
    if ":" in s:
        h, m, sec = (s.split(":") + ["0", "0"])[:3]
        return (int(h) + int(m) / 60 + float(sec) / 3600) / 24
    try:
        return float(s) / 1000 / 3600 / 24
    except ValueError:
        return None


def finish_deals(d):
    """Derived columns from the raw columns (Create Date in UK time, Deal Stage as 'Stage (Pipeline)')."""
    d = d.copy()
    d["pipe"] = d["Deal Stage"].map(pipeline)
    d["bucket"] = [bucket(s, p) for s, p in zip(d["Deal Stage"], d["pipe"])]
    d["created"] = pd.to_datetime(d["Create Date"], format="%Y-%m-%d %H:%M")
    d["month"] = d["created"].dt.strftime("%Y-%m")
    d["amount"] = d["Amount"].map(money)
    d["fee"] = d["Fee Paying Deal? "].astype(str).str.strip()
    d["practice"] = [deal_practice(g, o) for g, o in zip(d["GP Practice Code"], d["ODS code"] if "ODS code" in d else [""] * len(d))]   # GP Practice Code, else ODS code; branch codes roll up
    d["type_group"] = d["Report Type"].map(lambda t: "Not recorded" if t in ("", NV, None) else TYPE_OF.get(t, "Other"))
    d["tat_days"] = d["Turnaround time"].map(_days)
    return d


def load_deals_export(path, only_cs=False):
    """Report 1 (CS MI dashboard data, ops portal). only_cs: just the fixed Customer Success pipelines (what the sync reads)."""
    d = finish_deals(pd.read_csv(path, dtype=str, keep_default_na=False))
    if only_cs:
        from .props import CS_PIPELINES
        d = d[d["pipe"].isin(CS_PIPELINES.values())]
    return d


def finish_services(s):
    s = s.copy()
    s["GP ODS Code (as recorded)"] = s["GP ODS Code"]
    s["GP ODS Code"] = [resolve(c) or NV for c in s["GP ODS Code"]]   # a branch-site code rolls up to its practice
    num = lambda v: money(v) if isinstance(v, (str, int, float)) else None   # noqa: E731
    s["acv"] = s["Actual Annual Contract Value (ACV)"].map(num)
    s["mrr"] = s["Actual MRR Agreed"].map(num)
    s["pls"] = s["Patient List Size"].map(num)
    s["cpls"] = s["Contracted Patient List Size"].map(num)
    s["stage"] = s["Pipeline Stage"].map(lambda x: re.sub(r"\s*\([^()]*(?:\([^()]*\)[^()]*)*\)\s*$", "", str(x)).strip())
    for c in SERVICE_DATES:
        s[c + " _d"] = pd.to_datetime(s[c].where(~s[c].isin([NV, ""])), errors="coerce")
        if getattr(s[c + " _d"].dt, "tz", None) is not None:
            s[c + " _d"] = s[c + " _d"].dt.tz_convert(UK).dt.tz_localize(None)
    s["live"] = ~s["stage"].isin(NOT_LIVE)
    # Live Service? on the service (true / false) is the source of truth for the PuM by product; the stage rule above is kept for every other page and for exports that do not carry the property
    s["live_svc"] = s["Live Service"].astype(str).str.strip().str.lower().eq("true") if "Live Service" in s else s["live"]
    return s


def load_services_export(svc_path, fin_path):
    """Report 2 (services) joined to report 3 (finance) on Service ID = Record ID."""
    s = pd.read_csv(svc_path, dtype=str, keep_default_na=False)
    s = s.loc[:, ~s.columns.duplicated()].drop_duplicates("Service ID")
    f = pd.read_excel(fin_path, dtype=str).fillna(NV).drop_duplicates("Record ID")
    s = s.merge(f[["Record ID", "Actual Annual Contract Value (ACV)", "Actual MRR Agreed", "Patient List Size", "Contracted Patient List Size", "DD Status"]],
                left_on="Service ID", right_on="Record ID", how="left")
    return finish_services(s)


def load_companies_export(path):
    """Report 4 (companies marked ReportSure Freemium) as the companies table: Company ID and Commercial Model."""
    f = pd.read_csv(path, dtype=str, keep_default_na=False)
    return f[["Company ID", "Commercial Model"]].drop_duplicates("Company ID")


# ---------------- from the sync's snapshot ----------------
def uk_minute(iso):
    """HubSpot timestamp (UTC) -> 'YYYY-MM-DD HH:MM' in UK time, as the saved reports show it."""
    if not iso:
        return None
    s = str(iso)
    if s.isdigit():
        t = datetime.fromtimestamp(int(s) / 1000, tz=timezone.utc)
    else:
        t = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(UK).strftime("%Y-%m-%d %H:%M")


def day(v):
    """A HubSpot date property -> 'YYYY-MM-DD' (UK day)."""
    if v in (None, "", NV):
        return NV
    s = str(v)
    if len(s) == 10:
        return s
    return uk_minute(s)[:10]


def deals_from_snapshot(deals, companies, labels, props):
    """Snapshot report deals and ops-portal companies -> the deals table. `props` is cs.props.OPS (internal names by role); `labels` holds
    {'stages': {stage id: 'Stage (Pipeline)'}, 'options': {property: {value: label}}}."""
    P, C = props["deal"], props["company"]
    opt = lambda prop, v: (labels.get("options", {}).get(prop) or {}).get(v, v)   # noqa: E731
    rows = []
    for did, p in deals.items():
        links = (p.get("_assoc") or {}).get("companies") or [None]
        for cid in links:
            c = companies.get(cid) or {} if cid else {}
            rows.append({
                "Create Date": uk_minute(p.get(P["create_date"])), "ODS code": c.get(C["ods_code"]) or NV, "GP Practice Code": c.get(C["practice_code"]) or NV,
                "Company name": c.get(C["name"]) or NV, "Report Type": opt(P["report_type"], p.get(P["report_type"])) or NV,
                "Turnaround time": p.get(P["turnaround"]) or NV, "Deal Stage": labels["stages"].get(p.get(P["stage"]), p.get(P["stage"]) or ""),
                "Rejection reason": opt(P["rejection_reason"], p.get(P["rejection_reason"])) or NV, "Fee Paying Deal? ": opt(P["fee_paying"], p.get(P["fee_paying"])) or NV,
                "Amount": p.get(P["amount"]) if p.get(P["amount"]) not in (None, "") else NV, "Deal ID": did, "Company ID": cid or NV})
    d = pd.DataFrame(rows, columns=["Create Date", "ODS code", "GP Practice Code", "Company name", "Report Type", "Turnaround time", "Deal Stage", "Rejection reason",
                                    "Fee Paying Deal? ", "Amount", "Deal ID", "Company ID"])
    d = d[d["Create Date"].notna()]
    return finish_deals(d)


def services_from_snapshot(services, companies, labels, props):
    """Snapshot services and sales-portal companies -> the services table (the columns of reports 2 and 3)."""
    S, C = props["service"], props["company"]
    opt = lambda prop, v: (labels.get("options", {}).get(prop) or {}).get(v, v)   # noqa: E731
    rows = []
    for sid, p in services.items():
        cids = (p.get("_assoc") or {}).get("companies") or [None]
        cid = cids[0]
        c = companies.get(cid) or {} if cid else {}
        g = lambda role: p.get(S[role]) if p.get(S[role]) not in (None, "") else NV   # noqa: E731
        rows.append({
            "Service ID": sid, "Name": g("name"), "Owner": labels.get("owners", {}).get(p.get(S["owner"]), NV), "GP Operating System": opt(S["gp_system"], g("gp_system")),
            "DD Status": opt(S["dd_status"], g("dd_status")), "Company": c.get(C["name"]) or g("company"), "Pipeline": labels["pipelines"].get(p.get(S["pipeline"]), NV),
            "Pipeline Stage": labels["stages"].get(p.get(S["stage"]), NV), "CSM Sentiment": opt(S["csm_sentiment"], g("csm_sentiment")),
            "Customer Engagement": opt(S["engagement"], g("engagement")), "Customer Health Score": g("health_score"),
            "Customer Health Score Status": opt(S["health_status"], g("health_status")), "Group Pilot": g("group_pilot"), "PCN Pilot Status": opt(S["pcn_pilot"], g("pcn_pilot")),
            "Pilot End Date": day(g("pilot_end")), PILOT_ENTERED: uk_minute(p.get(S["pilot_entered"])) or NV, "eMR+ Freemium Usage": opt(S["freemium_usage"], g("freemium_usage")),
            "Commercial Model": opt(S["commercial_model"], g("commercial_model")), "Contract Start Date": day(g("contract_start")), "Contract Renewal Date": day(g("renewal_date")),
            "Cancellation Notice Date": day(g("notice_date")), "Date Churned": day(g("date_churned")), "Churn Reason": opt(S["churn_reason"], g("churn_reason")),
            "Churn Reason Other Detail": g("churn_detail"), "Contract Renewal": opt(S["contract_renewal"], g("contract_renewal")), "GP ODS Code": c.get(C["practice_code"]) or NV, "Company ID": cid or NV, "Company IDs": [str(x) for x in (p.get("_assoc") or {}).get("companies") or []],
            "Contacts": p.get("_contacts") or [], "Live Service": g("live_service"), "Sage Customer Code": g("sage_customer") or NV, "Sage Supplier Code": g("sage_supplier") or NV, "Actual Annual Contract Value (ACV)": g("acv"), "Actual MRR Agreed": g("mrr"), "Patient List Size": g("list_size"), "Contracted Patient List Size": g("contracted_size")})
    return finish_services(pd.DataFrame(rows))


def companies_from_snapshot(companies, labels, props):
    C = props["company"]
    opt = lambda prop, v: (labels.get("options", {}).get(prop) or {}).get(v, v)   # noqa: E731
    rows = [{"Company ID": cid, "Commercial Model": opt(C["commercial_model"], p.get(C["commercial_model"])) or NV, "Name": p.get(C["name"]) or NV,
             "GP ODS Code": p.get(C["practice_code"]) or NV, "Patient List Size": p.get(C["list_size"]) or NV,
             "Lifecycle": p.get(C["lifecycle"]) or NV} for cid, p in companies.items()]
    return pd.DataFrame(rows, columns=["Company ID", "Commercial Model", "Name", "GP ODS Code", "Patient List Size", "Lifecycle"])
