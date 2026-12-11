"""A live check of adopting a person HubSpot already holds, on throwaway records only (two "Atlas Test" companies and contacts on @example.com addresses, all deleted at the end). Every scenario runs on its own,
so one failure never hides the others. It prints PASS / FAIL per check with no real data. Run it from the "Adopt contacts live test" workflow."""
import os
import secrets
import sys
import time

from . import contact_adopt, marketing_optin, neverbounce
from .hubspot_sync import Hub

results = []
PROPS = "email,hs_additional_emails,createdate,um_source_detail_1,um_source_detail_2,hs_email_optout,firstname,lastname"


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f" ({detail})" if detail else ""))


def get(hub, cid):
    return hub.call("GET", f"/crm/v3/objects/contacts/{cid}", params={"properties": PROPS})["properties"]


def by_email(hub, email):
    r = hub.call("POST", "/crm/v3/objects/contacts/search", json={"limit": 5, "properties": ["email"], "filterGroups": [{"filters": [{"propertyName": "email", "operator": "EQ", "value": email}]}]})
    return [str(x["id"]) for x in r.get("results", [])]


def notes_on(hub, cid):
    return len(hub.call("GET", f"/crm/v4/objects/contacts/{cid}/associations/notes").get("results", []))


class Lab:
    def __init__(self, hub, tag):
        self.hub, self.tag, self.contacts, self.companies = hub, tag, [], []

    def company(self, label):
        cid = str(self.hub.call("POST", "/crm/v3/objects/companies", json={"properties": {"name": f"Atlas Test Surgery {label} {self.tag} (delete me)"}})["id"])
        self.companies.append(cid)
        return cid

    def contact(self, company, email, first, last, extra=None):
        props = {"firstname": first, "lastname": last, **({"email": email} if email else {})}
        cid = str(self.hub.call("POST", "/crm/v3/objects/contacts", json={"properties": props})["id"])
        self.contacts.append(cid)
        if extra:
            self.hub.call("PATCH", f"/crm/v3/objects/contacts/{cid}", json={"properties": extra})
        if company:
            self.hub.call("PUT", f"/crm/v4/objects/contacts/{cid}/associations/default/companies/{company}")
        return cid

    def addr(self, name):
        return f"atlas.{name}.{self.tag}@example.com"

    def push(self, company, email, first, last, source="oscar"):
        return neverbounce.hubspot_contact(self.hub, {"email": email, "first_name": first, "last_name": last, "job_title": "Practice Manager", "source": source}, company, "Valid")

    def cleanup(self):
        for cid in self.contacts:
            try:
                self.hub.call("DELETE", f"/crm/v3/objects/contacts/{cid}")
            except Exception as e:  # noqa: BLE001
                print("could not delete a test contact:", str(e)[:100])
        for cid in self.companies:
            try:
                self.hub.call("DELETE", f"/crm/v3/objects/companies/{cid}")
            except Exception as e:  # noqa: BLE001
                print("could not delete a test company:", str(e)[:100])


def scenario(fn):
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        check(fn.__name__ + ": ran without an error", False, str(e)[:160])


def main():
    token = os.environ.get("HUBSPOT_TOKEN")
    if not token:
        print("HUBSPOT_TOKEN is not set", file=sys.stderr)
        sys.exit(2)
    hub, tag = Hub(token), secrets.token_hex(4)
    os.environ["ADOPT_SECOND_EMAIL"] = "1"
    lab = Lab(hub, tag)
    try:
        co, co2 = lab.company("A"), lab.company("B")

        def shared_inbox_swap():
            inbox, own = f"practice.manager.{tag}@example.com", lab.addr("test")
            a = lab.contact(co, inbox, "Atlas", "Test", {"hs_additional_emails": f"earlier.{tag}@example.com"})
            before = get(hub, a)
            cid, created = lab.push(co, own, "Atlas", "Test")
            after = get(hub, a)
            check("swap: no new contact is created", (cid, created) == (a, False) and by_email(hub, own) == [a])
            check("swap: the personal address becomes the main email", (after.get("email") or "").lower() == own)
            extras = (after.get("hs_additional_emails") or "").lower()
            check("swap: the shared inbox and the earlier second email are both kept", inbox in extras and f"earlier.{tag}@example.com" in extras, "")
            check("swap: First Touch and create date unchanged", all(after.get(k) == before.get(k) for k in ("createdate", "um_source_detail_1", "um_source_detail_2")))
            check("swap: no Marketing Information opt-in was written", marketing_optin.held_explanation(hub, own) is None)
            check("swap: a note was left on the contact", notes_on(hub, a) >= 1)
            again = lab.push(co, own, "Atlas", "Test")
            g = get(hub, a)
            same_extras = sorted((g.get("hs_additional_emails") or "").lower().split(";")) == sorted((after.get("hs_additional_emails") or "").lower().split(";"))
            check("swap: pushing the same address again changes nothing", again == (a, False) and same_extras and (g.get("email") or "").lower() == own,
                  f"same contact and not created: {again == (a, False)}, same second emails: {same_extras}, same main: {(g.get('email') or '').lower() == own}, second emails before/after: {len((after.get('hs_additional_emails') or '').split(';'))}/{len((g.get('hs_additional_emails') or '').split(';'))}")
        scenario(shared_inbox_swap)

        def unsubscribed_on_file():
            inbox, own = f"practice.manager.u{tag}@example.com", lab.addr("unsub")
            b = lab.contact(co, inbox, "Atlas", "Unsub")
            contact_adopt.unsubscribe_all(hub, inbox)
            time.sleep(3)
            check("unsub: the address on file reads as unsubscribed", contact_adopt.unsubscribed(hub, inbox))
            lab.push(co, own, "Atlas", "Unsub")
            time.sleep(3)
            check("unsub: the new main address is unsubscribed too", contact_adopt.unsubscribed(hub, own))
            check("unsub: the old inbox is still unsubscribed", contact_adopt.unsubscribed(hub, inbox))
            check("unsub: the contact is the same one", by_email(hub, own) == [b])
            time.sleep(8)
            print("info: contact opt-out flag after the swap:", get(hub, b).get("hs_email_optout"))
        scenario(unsubscribed_on_file)

        def unsubscribed_on_a_second_address():
            main, second, own = lab.addr("third"), lab.addr("thirdold"), lab.addr("thirdnew")
            c3 = lab.contact(co, main, "Atlas", "Third", {"hs_additional_emails": second})
            contact_adopt.unsubscribe_all(hub, second)
            time.sleep(3)
            lab.push(co, own, "Atlas", "Third")
            time.sleep(3)
            check("unsub on a second address: the new address is unsubscribed", contact_adopt.unsubscribed(hub, own))
            check("unsub on a second address: a personal main email is kept and the new one is a second email", (get(hub, c3).get("email") or "").lower() == main and own in (get(hub, c3).get("hs_additional_emails") or "").lower())
        scenario(unsubscribed_on_a_second_address)

        def never_unsubscribed():
            main, own = lab.addr("fourth"), lab.addr("fourthnew")
            lab.contact(co, main, "Atlas", "Fourth")
            lab.push(co, own, "Atlas", "Fourth")
            time.sleep(2)
            check("not unsubscribed: the new address is not unsubscribed", not contact_adopt.unsubscribed(hub, own))
        scenario(never_unsubscribed)

        def clash():
            d = lab.contact(co, lab.addr("clash"), "Atlas", "Clash")
            o = lab.contact(co, lab.addr("other"), "Someone", "Else", {"hs_additional_emails": f"hidden.{tag}@example.com"})
            r1 = contact_adopt.adopt(hub, {"id": d, **get(hub, d)}, lab.addr("other"), "Atlas", "Clash")
            check("clash: another contact's main email is refused and nothing changes", not r1.get("second_email") and not (get(hub, d).get("hs_additional_emails") or ""), str(r1.get("stopped", ""))[:80])
            r2 = contact_adopt.adopt(hub, {"id": d, **get(hub, d)}, f"hidden.{tag}@example.com", "Atlas", "Clash")
            check("clash: another contact's second email is refused and nothing changes", not r2.get("second_email") and not (get(hub, d).get("hs_additional_emails") or ""), str(r2.get("stopped", r2))[:80])
            check("clash: the other contact is untouched", (get(hub, o).get("hs_additional_emails") or "") == f"hidden.{tag}@example.com")
        scenario(clash)

        def no_address():
            nurse, own = lab.contact(co, None, "Atlas", "Nurse"), lab.addr("nurse")
            cid, created = lab.push(co, own, "Atlas", "Nurse")
            check("no address held: the new one becomes the main address, no new contact", (cid, created) == (nurse, False) and (get(hub, nurse).get("email") or "").lower() == own)
        scenario(no_address)

        def two_same_name():
            lab.contact(co, lab.addr("twinone"), "Atlas", "Twin")
            lab.contact(co, lab.addr("twintwo"), "Atlas", "Twin")
            new = lab.addr("twinnew")
            try:
                lab.push(co, new, "Atlas", "Twin")
                check("two same-name contacts: sent to review", False, "no PossibleDuplicate")
            except contact_adopt.PossibleDuplicate as e:
                check("two same-name contacts: sent to review, nothing created", len(e.candidates) == 2 and by_email(hub, new) == [])
        scenario(two_same_name)

        def short_form():
            lab.contact(co, lab.addr("christopher"), "Christopher", "Atlaswilliams")
            new = lab.addr("chris")
            try:
                lab.push(co, new, "Chris", "Atlaswilliams")
                check("short form (Chris / Christopher): sent to review", False, "no PossibleDuplicate")
            except contact_adopt.PossibleDuplicate:
                check("short form (Chris / Christopher): sent to review, nothing created", by_email(hub, new) == [])
        scenario(short_form)

        def other_practice():
            lab.contact(co, lab.addr("elsewhere"), "Atlas", "Elsewhere")
            new = lab.addr("elsewherenew")
            cid, created = lab.push(co2, new, "Atlas", "Elsewhere")
            lab.contacts.append(cid)
            check("same name at another practice: a new contact is created", created and cid != "" and by_email(hub, new) == [cid])
            time.sleep(3)
            check("same name at another practice: the created contact is opted in to Marketing Information (as before)", marketing_optin.held_explanation(hub, new) is not None)
        scenario(other_practice)

        def not_primary_company():
            other = lab.company("C")
            c = lab.contact(other, lab.addr("secondary"), "Atlas", "Secondary")
            hub.call("PUT", f"/crm/v4/objects/contacts/{c}/associations/companies/{co}", json=[{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 279}])
            new = lab.addr("secondarynew")
            cid, created = lab.push(co, new, "Atlas", "Secondary")
            check("a contact whose primary company is another: still matched on this practice", (cid, created) == (c, False))
        scenario(not_primary_company)

        def accents_and_hyphens():
            c = lab.contact(co, lab.addr("jose"), "José", "Atlas-Smith")
            cid, created = lab.push(co, lab.addr("josenew"), "Jose", "AtlasSmith")
            check("accents, case and hyphens are ignored in names", (cid, created) == (c, False))
        scenario(accents_and_hyphens)

        def status_shape():
            shape = hub.call("GET", f"/communication-preferences/v4/statuses/{lab.addr('unsub')}", params={"channel": "EMAIL"})
            print("info: status read keys:", sorted(shape.keys()), "| first result keys:", sorted((shape.get("results") or [{}])[0].keys()))
        scenario(status_shape)
    finally:
        lab.cleanup()
    print(f"{sum(results)} of {len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)


if __name__ == "__main__":
    main()
