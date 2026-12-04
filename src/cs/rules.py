"""Customer Success dashboard rules: how HubSpot values are read (stage mapping, report type groups) and the settings the team edits.

The rules here follow the calculation spec (CS_Dashboard_Calculations_Reports_1-4.xlsx, sheets Rules and Calculations). Rates, thresholds and
time-saved minutes are NOT written in this public repository: they are the team's settings, stored in Supabase (dashboard 'cs', dataset
'settings', edited in Atlas > Admin > Settings > Customer Success) and passed in as `settings`. `check_settings` refuses a run without them."""
import re

NV = "(No value)"
CREDIT = "ReportSure - Credit notes"
FINANCE = "ReportSure - Finance Pipeline"
TYPE_GROUPS = {
    "SAR": ["SAR"], "PIP": ["DWP- PIP"], "UC & ESA": ["DWP - UC-113"], "DWP – Health Assessment": ["DWP - Health Assessment Advisory Service"],
    "Insurance": ["Insurance - GPR", "Insurance - Targeted", "Insurance - Health Report", "Insurance - FME", "Insurance - PMI"],
    "MoD": ["MoD - PHCR", "MoD - CDRMs", "MoD - Other", "MoD - Veterans"],
    "Legal, Court & Police": ["Court Order - SAR", "Court Order - Legal Aid", "Police Report - SAR", "Police Report - targeted", "Legal Aid", "Firearms"],
    "Patient Reports": ["Patient Reports"], "Occupational Health": ["Occupational Health"],
    "Other": ["OMEG", "Other", "Public Service Requests", "Clinical Research", "Disability Student Allowance", "DVLA", "DWP - Disability Living Allowance", "Camp America"]}
TYPE_OF = {t: g for g, ts in TYPE_GROUPS.items() for t in ts}
REP = ("completed", "rejected", "in_progress")
BANDS = [("0–7", 0, 7), ("8–14", 7, 14), ("15–21", 14, 21), ("22–28", 21, 28), ("29–42", 28, 42), ("Over 42", 42, None)]
FREEMIUM_PIPE = "eMR+ Service (Freemium & PAYG)"
CONV_STAGES = ["Freemium utilising", "Freemium (Ex-gratia)", "Freemium Inactive", "In discussions to convert", "Converted to Subscription"]
PILOT = "Within 90 day Pilot"
NOTICE_STAGE = "Within 4 weeks of Cancellation Notice Date"
LEAVING = "Leaving on 31st Jan"
BREACH_SIG = "Significantly breaching contract"
BREACHING = [BREACH_SIG, "Slightly breaching contract"]
ENDED = ["Converted to Subscription", "Ceased Contract", "Churned", "Churn"]
NOT_LIVE = ["Ceased Contract", "Churned", "Churn"]
MODEL_RANK = ["eMR+ Subscription", "GP eMR", "eMR+ (Modality)", "eMR+ PAYG", "eMR+ SAR Only", "eMR+ Freemium"]   # Joins: a practice's current service
PLAN = {"eMR+ Subscription": "All reports", "GP eMR": "All reports", "eMR+ (Modality)": "All reports", "eMR+ SAR Only": "SAR only", "eMR+ Freemium": "Freemium", "eMR+ PAYG": "PAYG"}
PROFILE_KEY = {"All reports": "all", "SAR only": "sar", "Freemium": "free", "PAYG": "payg"}
SUB_MODELS = ["eMR+ Subscription", "eMR+ SAR Only", "GP eMR"]   # PuM contracted-size switch (owner rule)
# Credit-note stages, in the order of the Settings page's list (settings['cn'][i] = whether that stage counts against revenue)
CN_STAGES = ["completed", "completed - refunded", "new credit (4060)", "new credit (c - 4009)", "credit raised refunds required", "credit raised, urgent refund required",
             "incomplete information / query", "credit note request rejected"]

SETTING_KEYS = ("on", "a", "b", "cn", "mins", "workday", "minShare", "review", "rates", "minMonths")


def check_settings(s):
    """The settings every calculation needs; raises with the missing keys (the job then publishes nothing)."""
    miss = [k for k in SETTING_KEYS if k not in (s or {})]
    if miss:
        raise ValueError("Customer Success settings are missing: " + ", ".join(miss))
    r = s["rates"]
    for k in ("all", "sar", "discounts"):
        if k not in r:
            raise ValueError("Customer Success settings: rates." + k + " is missing")
    return s


def pipeline(stage):
    """The pipeline name: the text in brackets at the end of a 'Stage (Pipeline)' label (pipelines may hold brackets themselves)."""
    m = re.search(r"\(([^()]*(?:\([^()]*\)[^()]*)*)\)\s*$", stage)
    return m.group(1).strip() if m else ""


def stage_name(stage, pipe):
    return stage[:len(stage) - len(pipe) - 2].strip() if pipe else stage.strip()


def bucket(stage, pipe):
    """Rules sheet, stage mapping: completed, rejected, in progress, left out ('out'), credit note ('credit') or Lalu Hub ('hub')."""
    name = stage_name(stage, pipe)
    if pipe == CREDIT:
        return "credit"
    if pipe.startswith("Lalu Hub"):
        return "hub"
    if name.startswith(("Cancelled", "Archived", "Old Process")) and pipe != FINANCE:   # "Old Process - Archived" is a closed stage of the old Commencement process
        return "out"
    if "High Priority" in pipe and name in ("Handed back", "To be handed back"):
        return "out"
    if name.startswith("Completed") or name.startswith("SAR Completed") or pipe == FINANCE or name == "PIP Awaiting Invoicing":
        return "completed"
    if name.startswith("Rejected") or name == "Duplicates" or name == "Patient Approval Rejected":
        return "rejected"
    return "in_progress"


def credit_stage_counts(stage, settings):
    """Whether a credit-note stage counts against revenue (Settings › Revenue rules; by default every stage but 'Credit note request rejected')."""
    name = re.sub(r"\s+", " ", stage_name(stage, pipeline(stage))).strip().lower().replace("–", "-")
    cn = settings["cn"]
    for i, s in enumerate(CN_STAGES):
        if name == s:
            return bool(cn[i]) if i < len(cn) else True
    return True   # a stage added in HubSpot later counts until the team says otherwise


def invoice_status(stage, pipe):
    """Finance status of a report (kept apart from its report status)."""
    name = stage_name(stage, pipe)
    if name == "PIP Awaiting Invoicing":
        return "Awaiting invoice"
    if pipe != FINANCE:
        return None
    if name == "Invoiced":
        return "Invoiced"
    if name.startswith(("Awaiting Invoicing", "Sage Invoice Creation")):
        return "Awaiting invoice"
    if name.startswith(("Credit note", "Sage Credit Note")):
        return "Credit note"
    if name in ("Invoicing Issues", "Rejected"):
        return "Invoice issue"
    if name == "Cancelled":
        return "Invoice cancelled"
    return "Other finance stage"


def half_up(x):
    import math
    return int(math.floor(x + 0.5))


def pct(n, dn):
    return half_up(100 * n / dn) if dn else None


def money(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    v = str(v).replace("£", "").replace(",", "").strip()
    if v in ("", NV):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def size_discount(n, settings):
    for lo, disc in sorted(settings["rates"]["discounts"], key=lambda x: -x[0]):
        if n >= lo:
            return disc
    return 0.0


def sub_cost(list_size, settings, plan="All reports", exact=False):
    """Indicative subscription per month: list size x rate, less the size discount (Rules sheet). None without a list size."""
    if list_size is None or list_size != list_size or list_size <= 0:
        return None
    rate = settings["rates"]["sar" if plan == "SAR only" else "all"]
    v = list_size * rate * (1 - size_discount(list_size, settings))
    return v if exact else half_up(v)
