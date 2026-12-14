"""A person HubSpot already holds on the practice, under another address: never create a second contact. Find them by name on the practice's company. One exact match: the Atlas contact is linked to that
HubSpot contact (the new address is not written to HubSpot). More than one contact, or only a partial name match (a nickname, a married or double-barrelled name): PossibleDuplicate carries the candidates
for Settings > Contact audit, where a person decides. Nothing here writes to HubSpot."""
import re
import unicodedata

from .hubspot_sync import chunks

PROPS = ["firstname", "lastname", "email", "hs_additional_emails", "hs_email_optout"]


class PossibleDuplicate(RuntimeError):
    """More than one contact, or a partial name match, on the practice: a person decides (the review list)."""

    def __init__(self, candidates):
        super().__init__("possible duplicate: " + ", ".join(c["id"] for c in candidates))
        self.candidates = candidates


def norm(s):
    """A name without case, accents, spaces, hyphens or punctuation."""
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower())


def _emails(props):
    extra = [x.strip().lower() for x in str(props.get("hs_additional_emails") or "").split(";") if x.strip()]
    return (props.get("email") or "").strip().lower(), extra


def company_contacts(hub, company_id):
    """Every contact associated with the company (primary company or not), read in pages and batches."""
    ids, after = [], None
    while True:
        d = hub.call("GET", f"/crm/v4/objects/companies/{company_id}/associations/contacts", params={"limit": 500, **({"after": after} if after else {})})
        ids += [str(x["toObjectId"]) for x in d.get("results", [])]
        after = ((d.get("paging") or {}).get("next") or {}).get("after")
        if not after:
            break
    out = []
    for ch in chunks(ids, 100):
        out += [{"id": str(r["id"]), **(r.get("properties") or {})} for r in hub.call("POST", "/crm/v3/objects/contacts/batch/read", json={"properties": PROPS, "inputs": [{"id": i} for i in ch]}).get("results", [])]
    return out


def partial(f1, l1, f2, l2):
    """Not the same name, but plausibly the same person: the same surname with a first name that is a short form of the other (Chris / Christopher), or the same first name with a surname that contains the other's."""
    if not (f1 and l1 and f2 and l2):
        return False
    short = min(f1, f2, key=len)
    return (l1 == l2 and len(short) >= 2 and (f1.startswith(short) and f2.startswith(short))) or (f1 == f2 and len(min(l1, l2, key=len)) >= 3 and (l1 in l2 or l2 in l1))


def match(hub, c, company_id):
    """('none', None) | ('one', contact) | ('review', [contacts]) for the person (first and last name) among the contacts on the company."""
    if not company_id:
        return "none", None
    f, l = norm(c.get("first_name")), norm(c.get("last_name"))
    if not (f and l):
        return "none", None
    exact, near = [], []
    for x in company_contacts(hub, company_id):
        xf, xl = norm(x.get("firstname")), norm(x.get("lastname"))
        if xf == f and xl == l:
            x["how"] = "same name"
            exact.append(x)
        elif partial(f, l, xf, xl):
            x["how"] = "similar name"
            near.append(x)
    if len(exact) == 1 and not near:
        return "one", exact[0]
    if exact or near:
        return "review", exact + near
    return "none", None
