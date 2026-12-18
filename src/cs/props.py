"""The ONLY HubSpot properties the Customer Success sync reads (no patient data: no report content, attachments, notes, descriptions,
names of patients, dates of birth or NHS numbers; report deal names are not read either). GuardedHub refuses any request outside this list.

Two portals:
- the sales portal (HUBSPOT_TOKEN, the one the Sales dashboard reads): services (object 0-162) and their companies; the CS team's tasks
  (owned by members of the HubSpot team "Customer Success") and the Conversion (CS) pipeline deals, with the name, email and phone of their linked contacts
  (practice staff) and the names of the deals' companies, for the Tasks and Conversion pipeline pages;
- the ops portal (OPS_HUBSPOT_TOKEN): report deals and their companies (the practices that send them).
Sales-portal names were read from its property list (1 Dec 2026). Ops-portal properties are given by their LABEL (as in the saved reports)
and resolved to internal names at the start of each run: a label that matches no property, or more than one, stops the run."""

SALES = {
    "service": {   # role -> internal name
        "name": "hs_name", "company": "company", "pipeline": "hs_pipeline", "stage": "hs_pipeline_stage", "owner": "hubspot_owner_id",
        "csm_sentiment": "csm_sentiment", "engagement": "customer_engagement", "health_score": "customer_health_score", "health_status": "customer_health_score_status",
        "group_pilot": "group_pilot", "pcn_pilot": "pilot_status", "pilot_end": "pilot_end_date", "pilot_entered": "hs_v2_date_entered_2551571663",
        "freemium_usage": "emr__freemium_usage", "commercial_model": "current_subscription", "gp_system": "gp_operating_system", "contract_renewal": "contract_renewal",
        "contract_start": "contract_start_date", "renewal_date": "contract_end_date", "notice_date": "hs_target_end_date", "date_churned": "date_churned",
        "churn_reason": "churn_reason", "churn_detail": "churn_reason_other", "acv": "actual_annual_contract_value__acv_", "mrr": "actual_mrr_agreed",
        "list_size": "patient_list_size_sync", "contracted_size": "contracted_patient_list_size", "dd_status": "dd_status", "live_service": "live_service", "sage_customer": "sage_customer_code", "sage_supplier": "sage_supplier_code", "modified": "hs_lastmodifieddate"},   # live_service: Live Service? (true / false), the source of truth for a live service
    "task": {"title": "hs_task_subject", "notes": "hs_task_body", "status": "hs_task_status", "type": "hs_task_type", "priority": "hs_task_priority",
             "owner": "hubspot_owner_id", "due": "hs_timestamp", "created": "hs_createdate", "completed": "hs_task_completion_date",
             "created_by": "hs_created_by_user_id", "source": "hs_object_source_detail_1", "modified": "hs_lastmodifieddate"},
    "conv_deal": {"name": "dealname", "stage": "dealstage", "pipeline": "pipeline", "owner": "hubspot_owner_id", "commercial_model": "commercial_model",
                  "type": "dealtype", "amount": "amount", "created": "createdate", "close": "closedate", "signed": "contract_signed_date",
                  "contracted_size": "contracted_patient_list_size", "term": "term_length_years", "days_to_close": "days_to_close",
                  "open": "hs_is_open_count", "probability": "hs_deal_stage_probability", "modified": "hs_lastmodifieddate"},
    "contact": {"first": "firstname", "last": "lastname", "email": "email", "phone": "phone", "company": "company"},   # company: the free-text Company name on the contact (it can disagree with the company the contact is linked to)
    "company": {"name": "name", "practice_code": "partner_organisation_code", "commercial_model": "current_subscription", "list_size": "patient_list_size", "lifecycle": "lifecyclestage", "modified": "hs_lastmodifieddate"},
}
MERGED_CLOSED = "6366279924"   # the sales portal company lifecyclestage option "Merged/Closed"
SALES_PILOT_STAGE_LABEL = 'Date entered "Within 90 day Pilot (eMR+ Service (Subscription))"'   # checked against the label of hs_v2_date_entered_2551571663 each run

# The report pipelines of Lalu Care Customer Success: fixed. A new pipeline is added here (a release of Atlas), never picked up by itself. Everything else in the ops portal
# (Lalu Hub, Access, Bupa, OMEG, Medi2cert, Client Services, Primary Care Services, eMR+ and so on) is not Customer Success and is neither read nor stored.
CS_PIPELINES = {"28557963": "ReportSure - Fulfilment Pipeline", "28525712": "ReportSure - Commencement Pipeline", "28551239": "ReportSure - Finance Pipeline",
                "92726319": "ReportSure - High Priority Pipeline", "28527533": "ReportSure - Clinical Pipeline", "17257209": "ReportSure - Credit notes"}

OPS_LABELS = {
    "deal": {"create_date": ("createdate", None), "stage": ("dealstage", None), "pipeline": ("pipeline", None), "amount": ("amount", None), "modified": ("hs_lastmodifieddate", None), "merged": ("hs_merged_object_ids", None),   # the deals merged into this one: a merge is seen on the surviving deal
             "report_type": (None, "Report Type"), "turnaround": (None, "Turnaround time"), "rejection_reason": (None, "Rejection reason"), "fee_paying": (None, "Fee Paying Deal?")},
    "company": {"name": ("name", None), "modified": ("hs_lastmodifieddate", None), "practice_code": (None, "GP Practice Code"), "ods_code": (None, "ODS code")},
}
ASSOCIATIONS = {("ops", "deals"): ["companies"], ("sales", "0-162"): ["companies", "contacts"],   # services: their contacts too (Data quality compares the contact's free-text company name with the linked practice); report deals: no contacts, notes, emails or files
                ("sales", "tasks"): ["contacts", "companies", "0-162", "deals"], ("sales", "contacts"): ["companies"], ("ops", "companies"): ["deals"], ("sales", "deals"): ["contacts", "companies"]}
SALES_OBJECTS = {"0-162": "service", "companies": "company", "tasks": "task", "deals": "conv_deal", "contacts": "contact"}
TASK_ENUMS = ["hs_task_status", "hs_task_type", "hs_task_priority", "hs_created_by_user_id"]
CONV_ENUMS = ["commercial_model", "dealtype"]
STAGE_PROP = __import__("re").compile(r"^hs_v2_(date_entered|cumulative_time_in)_\d+$")   # Conversion (CS) stage dates and times, resolved each run
ENUM_ROLES = {"deal": ["report_type", "rejection_reason", "fee_paying"], "service": ["csm_sentiment", "engagement", "health_status", "pcn_pilot", "freemium_usage", "commercial_model",
                                                                                    "gp_system", "churn_reason", "dd_status", "contract_renewal"], "company": ["commercial_model"]}


def resolve_ops(prop_list):
    """{'deal': {role: name}, 'company': {role: name}} from the ops portal's property lists ({object: [{'name','label'}]}). Raises when a label is missing or ambiguous."""
    out = {}
    for obj, roles in OPS_LABELS.items():
        defs = prop_list["deals" if obj == "deal" else "companies"]
        out[obj] = {}
        for role, (name, label) in roles.items():
            if name:
                out[obj][role] = name
                continue
            hits = [p["name"] for p in defs if str(p.get("label", "")).strip() == label.strip()]
            if len(hits) != 1:
                raise RuntimeError(f"ops portal: the {obj} property labelled {label!r} matched {len(hits)} properties; it must match exactly one")
            out[obj][role] = hits[0]
    return out


def allowed(portal, obj, props_map):
    """The property names one object may request."""
    if portal == "sales":
        return set(SALES[SALES_OBJECTS[obj]].values())
    return set(props_map["deal" if obj == "deals" else "company"].values())


def is_read(method, path):
    """True only for a read: GET, or a POST to a search or a batch read (HubSpot's way of asking a question). Anything else would change HubSpot."""
    p = str(path or "")
    if not p.startswith("/") or ".." in p or "://" in p:
        return False
    p = p.split("?")[0]
    return method == "GET" or (method == "POST" and (p.endswith("/search") or p.endswith("/batch/read")))


class ReadOnlyHub:
    """Under every CS client, the ops portal's included: whatever the code above asks, only reads leave this process, so neither portal can be written
    (the allowlists in GuardedHub decide *what* may be read; this decides that nothing may be changed)."""

    def __init__(self, hub):
        self.hub = hub

    @property
    def calls(self):
        return getattr(self.hub, "calls", 0)

    def call(self, method, path, **kw):
        if not is_read(method, path):
            raise PermissionError(f"CS sync: {method} {path} is not a read; the HubSpot portals are read only")
        return self.hub.call(method, path, **kw)


class GuardedHub:
    """A HubSpot client that only lets the allowlisted reads through (test C2). Writes are refused outright."""
    READ_PATHS = ("/crm/v3/objects/", "/crm/v4/associations/", "/crm/v3/pipelines/", "/crm/v3/properties/", "/crm/v3/owners", "/account-info/v3/details")

    def __init__(self, hub, portal, props_map=None):
        self.hub, self.portal, self.props_map = hub, portal, props_map
        self.extra = {}

    def allow_stage_props(self, names):
        """Conversion (CS) pipeline stage dates and times (their names hold the stage ids, read at the start of each run)."""
        bad = [n for n in names if not STAGE_PROP.match(n)]
        if bad:
            raise PermissionError(f"CS sync: {bad} are not stage date or time properties")
        self.extra.setdefault("deals", set()).update(names)

    @property
    def calls(self):
        return getattr(self.hub, "calls", 0)

    def call(self, method, path, **kw):
        if not path.startswith(self.READ_PATHS):
            raise PermissionError(f"CS sync: {method} {path} is not an allowed read")
        if not is_read(method, path):
            raise PermissionError(f"CS sync: {method} {path} would change HubSpot")
        if path.startswith("/crm/v3/objects/"):
            obj = path.split("/")[4]
            if (self.portal, obj) not in {("ops", "deals"), ("ops", "companies")} | {("sales", o) for o in SALES_OBJECTS}:
                raise PermissionError(f"CS sync: object {obj} is not read from the {self.portal} portal")
            asked = set((kw.get("json") or {}).get("properties") or []) | set(filter(None, str((kw.get("params") or {}).get("properties", "")).split(",")))
            extra = asked - allowed(self.portal, obj, self.props_map) - self.extra.get(obj, set()) - {"hs_object_id"}
            if extra:
                raise PermissionError(f"CS sync: {sorted(extra)} are not on the allowlist for {obj}")
            assoc = set(filter(None, str((kw.get("params") or {}).get("associations", "")).split(",")))
            if assoc - set(ASSOCIATIONS.get((self.portal, obj), [])):
                raise PermissionError(f"CS sync: associations {sorted(assoc)} are not allowed for {obj}")
        if path.startswith("/crm/v4/associations/"):
            frm, to = path.split("/")[4], path.split("/")[5]
            if to not in ASSOCIATIONS.get((self.portal, frm), []):
                raise PermissionError(f"CS sync: association {frm} -> {to} is not allowed")
        return self.hub.call(method, path, **kw)
