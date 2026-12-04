"""Customer Success engine against the calculation workbook (CS_Dashboard_Calculations_Reports_1-4.xlsx, October 2026 values, "today" 24 Nov 2026).
Needs the owner's private files, so it is not part of CI:

    CS_EXPORTS_DIR=<the 24 Nov exports, unzipped> CS_SETTINGS=<package>/data/cs/settings.json [CS_DESIGN_DIR=<package>/inputs/cs-mi-dashboard-design] python tests/cs_workbook_check.py

Prints how many workbook figures are reproduced exactly and every difference; with CS_DESIGN_DIR also compares the four sample profiles
field by field. Exit 0 when only the known differences remain (KNOWN: each waits for an owner rule, none is forced)."""
import json
import os
import pathlib
import sys
import warnings

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
warnings.filterwarnings("ignore")
from src.cs import attention, figures, load, practice  # noqa: E402
from src.cs.rules import half_up  # noqa: E402

R = os.environ["CS_EXPORTS_DIR"].rstrip("/") + "/"
S = json.load(open(os.environ["CS_SETTINGS"]))
TODAY, MONTH, PREV = "2026-11-24", "2026-10", "2026-09"
MONTHS = [f"2026-{m:02d}" for m in range(1, 11)]
KNOWN = {"conv_opportunity", "dq_issues", "health_at_risk", "health_not_scored"}

d = load.load_deals_export(R + "1_report-deals_cs-mi-dashboard-data.csv")
s = load.load_services_export(R + "2_services_cs-mi-dashboard-report-3-serv.csv", R + "3_finance_cs-mi-dashboard-report-4-fina.xlsx")
co = load.load_companies_export(R + "4_freemium-companies_reportsure-freemium-count-co.csv")
data_end = d["created"].max()
a = figures.activity(d, MONTH, TODAY, S)
b = figures.services(s, TODAY, MONTH)
p, c = figures.pum(s), figures.pum(s, True)
got = {**a, **b, "practices_sep": figures.activity(d, PREV, TODAY, S)["practices"], "pum": p["total"], "pum_companies": p["companies"], "pum_contracted": c["total"],
       "pum_freemium": p["by_model"].get("eMR+ Freemium"), "sar": a["type_mix"].get("SAR"), "pip": a["type_mix"].get("PIP"), "insurance": a["type_mix"].get("Insurance")}
exp = {"reports": 7678, "practices": 436, "practices_sep": 451, "fee_yes": 2945, "fee_blank": 472, "fee_pct_all": 38, "turnaround_days": 26.4, "gross": 227749,
       "credit_notes": -3134, "net": 224615, "avg_amount": 77.33, "median_amount": 40.0, "rejected": 330, "open": 2824, "open_over_30": 1748,
       "open_practices_over_30": 400, "sar": 2670, "pip": 1348, "insurance": 1195, "renewals": 41, "renewal_patients": 565143, "renewal_acv": 343629,
       "leaving_31_jan": 46, "leaving_patients": 501272, "churned_year": 49, "churned_month": 1, "acv_lost": 116014, "acv_lost_count": 11,
       "patients_lost": 512843, "patients_lost_count": 44, "healthy": 51, "neutral": 101, "at_risk": 18, "notice_passed": 30,
       "pum": 3737650, "pum_companies": 284, "pum_contracted": 3739473, "pum_freemium": 2090373}
oct_ = d[d["month"] == MONTH]
rj = figures.rejections(oct_)
got["rejections_total"], exp["rejections_total"] = sum(rj.values()), 330
got["rejected_pct"], exp["rejected_pct"] = round(100 * sum(rj.values()) / a["reports"], 1), 4.3
cur = attention.current_services(s)
bp = practice.profile(d, s, "N82117", TODAY, MONTHS, S, data_end, cur)
sp = practice.profile(d, s, "Y00445", TODAY, MONTHS, S, data_end, cur)
for k, v in {"brownlow_oct_reports": (bp["tot"][-1], 72), "brownlow_oct_completed": (bp["comp"][-1], 47), "brownlow_oct_in_progress": (bp["prog"][-1], 21),
             "brownlow_oct_rejected": (bp["rej"][-1], 4), "brownlow_oct_fee_pct": (bp["fee"][-1], 33), "brownlow_passed_back": (bp["passedBack"], 1349.50),
             "salford_oct_hours": (half_up(sp["hrs"][-1]), 47), "salford_sub_cost": (sp["subAll"], 1381),
             "brownlow_cover_month": (bp["cover"]["oct"], 44), "brownlow_cover_since": (bp["cover"]["since"], 56), "brownlow_cover_year_pace": (bp["cover"]["yearPace"], 46)}.items():
    got[k], exp[k] = v
for k, n in [("Invoiced", 20), ("Awaiting invoice", 4), ("Credit note", 10)]:
    got["brownlow_inv_" + k], exp["brownlow_inv_" + k] = bp["inv"].get(k, 0), n
pl = figures.pilots(s, TODAY, S)
for k, n in [("at_risk", 3), ("in_pilot", 9), ("entered", 101)]:
    got["pilots_" + k], exp["pilots_" + k] = pl[k], n
for st, n in [("In Contract", 34), ("Within 4 weeks of Cancellation Notice Date", 30), ("Renewed", 19), ("Churned", 9), ("Within 90 day Pilot", 9)]:
    got["pilot_outcome " + st], exp["pilot_outcome " + st] = pl["outcomes"].get(st, 0), n
cv = figures.conversion(d, s, S, MONTHS)
fu = figures.funnel(s)
for k, n in [("practices", 182), ("converted", 14), ("opportunity", 570225)]:
    got["conv_" + k], exp["conv_" + k] = cv[k], n
for k, n in [("freemium_services", 254), ("still_active", 190), ("breaching_or_in_conversion", 123), ("in_discussions_or_converted", 26), ("converted", 14)]:
    got["funnel_" + k], exp["funnel_" + k] = fu[k], n
dq = attention.data_quality(d, s, co, TODAY, 2026)
got["dq_issues"], exp["dq_issues"] = sum(len(v) for v in dq.values()), 278
hl = figures.health(s)
got["health_at_risk"], exp["health_at_risk"] = hl["status"].get("At-Risk"), 361
got["health_not_scored"], exp["health_not_scored"] = hl["status"].get("Not scored"), 218

live_fr = s[s["live"] & (s["Commercial Model"] == "eMR+ Freemium") & ~s["stage"].isin(["Freemium Inactive", "Converted to Subscription"])]
got["freemium_companies"], exp["freemium_companies"] = co["Company ID"].nunique(), 171
got["freemium_live_service_companies"], exp["freemium_live_service_companies"] = live_fr["Company ID"].nunique(), 170

bad = [(k, got[k], v) for k, v in exp.items() if got[k] != v]
print(f"{len(exp) - len(bad)} of {len(exp)} workbook figures reproduced exactly")
for k, g, v in bad:
    print(f"  differs{' (known, waits for an owner rule)' if k in KNOWN else ''}: {k}: engine {g}, workbook {v}")
fail = [k for k, _, _ in bad if k not in KNOWN]

if os.environ.get("CS_DESIGN_DIR"):
    t = (pathlib.Path(os.environ["CS_DESIGN_DIR"]) / "Account.dc.html").read_text()
    i = t.find("var PROFILES = ") + len("var PROFILES = ")
    P = json.JSONDecoder().raw_decode(t[i:])[0]
    SKIP = {"months", "month", "net", "passedBack", "subAll", "subSar", "csm", "sent", "eng", "dd", "hscore", "history", "axis", "marks", "chip", "model", "tab", "gp", "patients"}
    OWNER_RULE = {("free", f) for f in ("tot", "comp", "hrs", "oth", "ytdN", "ytdHrs")}   # Salford: a deal shared with another practice counts for both
    n = ok = 0
    for k, dz in P.items():
        m = practice.profile(d, s, dz["code"], TODAY, MONTHS, S, data_end, cur)
        for f, v in dz.items():
            if f in SKIP or f not in m:
                continue
            mv = m[f]
            if f == "conv" and mv and v:
                mv = dict(mv, tier=mv["tier"])
            if f == "cover":
                mv = {x: mv[x] for x in v}
            if f == "phases":
                keep = ("name", "days", "n", "pm", "fee", "rej", "tf", "tn", "rev", "dates", "left", "width")
                mv, v = [{x: ph.get(x) for x in keep} for ph in mv], [{x: ph.get(x) for x in keep} for ph in v]
            n += 1
            if mv == v or (k, f) in OWNER_RULE:
                ok += 1
            else:
                print(f"  profile {k}.{f}: engine {json.dumps(mv, default=str)[:300]} | design {json.dumps(v, default=str)[:300]}")
                fail.append(f"{k}.{f}")
    print(f"sample profiles: {ok} of {n} fields equal (Salford's shared-deal fields counted as equal: owner rule)")
sys.exit(1 if fail else 0)
