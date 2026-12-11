"""A person HubSpot already holds on the practice, under another address: never create a second contact. Find them by name on the practice's company, and (when ADOPT_SECOND_EMAIL=1) take the new address into the
existing contact. The order matters, because an unsubscribe belongs to an email address, not to the person:
  1. read whether the person has unsubscribed on any address they hold; if so, unsubscribe the new address from all email before anything else is written;
  2. add the new address as a second email (hs_additional_emails), never replacing the main one and never touching First Touch;
  3. if the main address is a shared practice inbox and the new one is the person's own, make the new one the main address and keep the inbox as a second email.
No Marketing Information opt-in is ever written for an adopted contact (only for one Atlas creates). A person matching more than one contact, or only partly (a nickname, a married or double-barrelled name), is never
adopted and never created: PossibleDuplicate carries the candidate ids for the review list."""
import os
import re
import unicodedata
from urllib.parse import quote

from .contact_quality import email_quality
from .hubspot_sync import add_notes, chunks, note_text

PROPS = ["firstname", "lastname", "email", "hs_additional_emails", "hs_email_optout"]
PERSONAL = ("direct", "likely_direct")


class PossibleDuplicate(RuntimeError):
    """More than one contact, or a partial name match, on the practice: a person decides (the review list)."""

    def __init__(self, candidates):
        super().__init__("possible duplicate: " + ", ".join(c["id"] for c in candidates))
        self.candidates = candidates


def enabled():
    return os.environ.get("ADOPT_SECOND_EMAIL") == "1"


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
    return (l1 == l2 and len(short) >= 3 and (f1.startswith(short) and f2.startswith(short))) or (f1 == f2 and len(min(l1, l2, key=len)) >= 3 and (l1 in l2 or l2 in l1))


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
            exact.append(x)
        elif partial(f, l, xf, xl):
            near.append(x)
    if len(exact) == 1 and not near:
        return "one", exact[0]
    if exact or near:
        return "review", exact + near
    return "none", None


def unsubscribed(hub, email):
    """True when the address has unsubscribed from any email subscription, False when not (or HubSpot has no record of it); raises when HubSpot cannot be read."""
    try:
        d = hub.call("GET", f"/communication-preferences/v4/statuses/{quote(email, safe='')}", params={"channel": "EMAIL"})
    except RuntimeError as e:
        if " 404" in str(e):
            return False
        raise
    rows = d.get("results") or d.get("subscriptionStatuses") or []
    return any(str(r.get("status")).upper() == "UNSUBSCRIBED" for r in rows)


def unsubscribe_all(hub, email):
    hub.call("POST", f"/communication-preferences/v4/statuses/{quote(email, safe='')}/unsubscribe-all", params={"channel": "EMAIL"})


def adopt(hub, existing, new_email, first="", last=""):
    """Take `new_email` into the existing contact (see the module note). Returns what was done; nothing here raises for a HubSpot refusal, the contact simply stays linked as it was."""
    new = new_email.strip().lower()
    main, extra = _emails(existing)
    done = {"unsubscribed_new": False, "second_email": False, "main_swapped": False}
    try:
        if str(existing.get("hs_email_optout")).lower() == "true" or any(unsubscribed(hub, a) for a in [main] + extra if a):   # 1. unsubscribe first
            unsubscribe_all(hub, new)
            done["unsubscribed_new"] = True
    except RuntimeError as e:
        return {**done, "stopped": "subscription status unreadable: " + str(e)[:120]}
    if new == main or new in extra:
        return {**done, "already_held": True}
    try:   # 2. the second email
        extra_new = extra + [new]
        hub.call("PATCH", f"/crm/v3/objects/contacts/{existing['id']}", json={"properties": {"hs_additional_emails": ";".join(extra_new)}})
        done["second_email"] = True
    except RuntimeError as e:
        return {**done, "stopped": "second email refused (it may belong to another contact): " + str(e)[:120]}
    if main and email_quality(main, first, last)[0] == "shared" and email_quality(new, first, last)[0] in PERSONAL:   # 3. the shared inbox becomes the second email
        try:
            hub.call("PATCH", f"/crm/v3/objects/contacts/{existing['id']}", json={"properties": {"email": new, "hs_additional_emails": ";".join([main] + extra)}})
            done["main_swapped"] = True
        except RuntimeError as e:
            done["swap_error"] = str(e)[:120]
    lines = [f"Second email added: {new}"] + ([f"Main email changed: {main} → {new} (the shared inbox is kept as a second email)"] if done["main_swapped"] else []) + (["The new address was unsubscribed from all email because the person had already unsubscribed"] if done["unsubscribed_new"] else [])
    add_notes(hub, "contacts", [(existing["id"], note_text("second email address added by Atlas (the person was already on this practice)", lines))])
    return done
