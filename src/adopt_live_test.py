"""A live check of adopting a person HubSpot already holds, on throwaway records only (an "Atlas Test" company and contacts on @example.com addresses, all deleted at the end). It runs the full path
(neverbounce.hubspot_contact) and each step on its own, and prints PASS / FAIL per step with no real data. Run it from the "Adopt contacts live test" workflow."""
import os
import secrets
import sys
import time

from . import contact_adopt, marketing_optin, neverbounce
from .hubspot_sync import Hub

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f" ({detail})" if detail else ""))


def get(hub, cid):
    return hub.call("GET", f"/crm/v3/objects/contacts/{cid}", params={"properties": "email,hs_additional_emails,createdate,um_source_detail_1,um_source_detail_2,hs_email_optout,firstname,lastname"})["properties"]


def make_contact(hub, company, email, first, last):
    cid = str(hub.call("POST", "/crm/v3/objects/contacts", json={"properties": {"email": email, "firstname": first, "lastname": last, "um_source_detail_1": "Atlas Test"}})["id"])
    hub.call("PUT", f"/crm/v4/objects/contacts/{cid}/associations/default/companies/{company}")
    return cid


def by_email(hub, email):
    r = hub.call("POST", "/crm/v3/objects/contacts/search", json={"limit": 5, "properties": ["email"], "filterGroups": [{"filters": [{"propertyName": "email", "operator": "EQ", "value": email}]}]})
    return [str(x["id"]) for x in r.get("results", [])]


def main():
    token = os.environ.get("HUBSPOT_TOKEN")
    if not token:
        print("HUBSPOT_TOKEN is not set", file=sys.stderr)
        sys.exit(2)
    hub, tag = Hub(token), secrets.token_hex(4)
    os.environ["ADOPT_SECOND_EMAIL"] = "1"
    made_contacts, company = [], None
    try:
        company = str(hub.call("POST", "/crm/v3/objects/companies", json={"properties": {"name": f"Atlas Test Surgery {tag} (delete me)"}})["id"])
        # 1. the full path: a shared inbox on file, the person's own address from Atlas
        inbox, own = f"practice.manager.{tag}@example.com", f"atlas.test.{tag}@example.com"
        a = make_contact(hub, company, inbox, "Atlas", "Test")
        made_contacts.append(a)
        before = get(hub, a)
        cid, created = neverbounce.hubspot_contact(hub, {"email": own, "first_name": "Atlas", "last_name": "Test", "job_title": "Practice Manager", "source": "oscar"}, company, "Valid")
        after = get(hub, a)
        check("adopt: no new contact is created", (cid, created) == (a, False) and by_email(hub, own) == [a], f"found by new address: {len(by_email(hub, own))} record")
        check("adopt: the personal address becomes the main email", (after.get("email") or "").lower() == own, "")
        check("adopt: the shared inbox is kept as a second email", inbox in (after.get("hs_additional_emails") or "").lower(), "")
        check("adopt: First Touch and create date unchanged", all(after.get(k) == before.get(k) for k in ("createdate", "um_source_detail_1", "um_source_detail_2")), "")
        check("adopt: no Marketing Information opt-in was written", marketing_optin.held_explanation(hub, own) is None, "")
        # 2. unsubscribe propagation: the person has unsubscribed on the address on file
        inbox2, own2 = f"practice.manager.u{tag}@example.com", f"atlas.unsub.{tag}@example.com"
        b = make_contact(hub, company, inbox2, "Atlas", "Unsub")
        made_contacts.append(b)
        contact_adopt.unsubscribe_all(hub, inbox2)
        time.sleep(3)
        check("unsub: the address on file reads as unsubscribed", contact_adopt.unsubscribed(hub, inbox2), "")
        neverbounce.hubspot_contact(hub, {"email": own2, "first_name": "Atlas", "last_name": "Unsub", "source": "oscar"}, company, "Valid")
        time.sleep(3)
        check("unsub: the new address is unsubscribed too", contact_adopt.unsubscribed(hub, own2), "")
        # 3. a personal main email stays; a second address is added
        mine, alt = f"atlas.third.{tag}@example.com", f"atlas.third.alt{tag}@example.com"
        c3 = make_contact(hub, company, mine, "Atlas", "Third")
        made_contacts.append(c3)
        done = contact_adopt.adopt(hub, {"id": c3, **get(hub, c3)}, alt, "Atlas", "Third")
        g = get(hub, c3)
        check("second email: added, main email kept", done.get("second_email") and (g.get("email") or "").lower() == mine and alt in (g.get("hs_additional_emails") or "").lower(), "")
        # 4. an address that belongs to another contact is refused and nothing else changes
        d, other = make_contact(hub, company, f"atlas.clash.{tag}@example.com", "Atlas", "Clash"), make_contact(hub, company, f"atlas.other.{tag}@example.com", "Someone", "Else")
        made_contacts += [d, other]
        done = contact_adopt.adopt(hub, {"id": d, **get(hub, d)}, f"atlas.other.{tag}@example.com", "Atlas", "Clash")
        g = get(hub, d)
        check("clash: an address that belongs to another contact is refused", not done.get("second_email") and not (g.get("hs_additional_emails") or ""), str(done.get("stopped", ""))[:100])
        # 5. what HubSpot's status read returns (shape only)
        shape = hub.call("GET", f"/communication-preferences/v4/statuses/{own2}", params={"channel": "EMAIL"})
        print("status read keys:", sorted(shape.keys()), "| first result keys:", sorted((shape.get("results") or [{}])[0].keys()))
    finally:
        for cid in made_contacts:
            try:
                hub.call("DELETE", f"/crm/v3/objects/contacts/{cid}")
            except Exception as e:  # noqa: BLE001
                print("could not delete a test contact:", str(e)[:100])
        if company:
            try:
                hub.call("DELETE", f"/crm/v3/objects/companies/{company}")
            except Exception as e:  # noqa: BLE001
                print("could not delete the test company:", str(e)[:100])
    print(f"{sum(results)} of {len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)


if __name__ == "__main__":
    main()
