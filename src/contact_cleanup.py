"""Apply the HubSpot duplicate-contact clean-up queued in public.contact_cleanup_actions (ids only; loaded by hand, not from the repo).
Per contact, in step order: merge other_id into contact_id, set/add/remove a company link, clear a junk job title.
Dry run unless APPLY=1. LIMIT=N runs the first N contacts. A finished contact is never repeated, so a stopped run can be re-run.
Merges cannot be undone in HubSpot. Logs show counts only."""
import os
import sys
import time
from collections import Counter, OrderedDict

import requests

from .common import Rest, need_env

API = "https://api.hubapi.com"
PRIMARY_TYPE = 1      # HubSpot-defined: contact -> company, Primary
DEFAULT_TYPE = 279    # HubSpot-defined: contact -> company, unlabelled
TABLE = "contact_cleanup_actions"


class Hub:
    def __init__(self, token):
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}", "Content-Type": "application/json"})

    def call(self, method, path, **kw):
        r = None
        for attempt in range(6):
            r = self.s.request(method, API + path, timeout=30, **kw)
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(float(r.headers.get("Retry-After") or 2 ** attempt))
                continue
            time.sleep(0.12)   # well under 100 requests per 10 seconds
            return r
        return r

    def lookup(self, oid, kind="contacts"):
        """(found, the id HubSpot returns): a merged-away contact comes back as its survivor."""
        r = self.call("GET", f"/crm/v3/objects/{kind}/{oid}")
        return (True, str(r.json().get("id"))) if r.status_code == 200 else (False, None)


def apply_one(hub, row, keep, live):
    """Do one action. Returns (result, detail, keep): keep is the contact's id after the action (a merge can change it)."""
    act, other, comp = row["action"], row.get("other_id") or "", row.get("company_id") or ""
    if act == "merge":
        found, got = hub.lookup(other)
        if not found:
            return "skipped - contact to merge not found", "", keep
        if got != other:
            return "skipped - already merged", f"returned {got}", keep
        if not live:
            return "dry run - would merge", "", keep
        r = hub.call("POST", "/crm/v3/objects/contacts/merge", json={"primaryObjectId": keep, "objectIdToMerge": other})
        if r.status_code == 200:
            new = str(r.json().get("id", keep))
            return "ok", f"resulting id {new}", new
        return f"error {r.status_code}", r.text[:200], keep
    if act in ("set_primary_company", "add_company"):
        if not live:
            return "dry run - would link" if hub.lookup(comp, "companies")[0] else "dry run - company not found", "", keep
        types = [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": DEFAULT_TYPE}]
        if act == "set_primary_company":
            types.append({"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": PRIMARY_TYPE})
        r = hub.call("PUT", f"/crm/v4/objects/contacts/{keep}/associations/companies/{comp}", json=types)
        return ("ok" if r.status_code in (200, 201) else f"error {r.status_code}"), "" if r.ok else r.text[:200], keep
    if act == "remove_company":
        if not live:
            return "dry run - would unlink", "", keep
        r = hub.call("DELETE", f"/crm/v4/objects/contacts/{keep}/associations/companies/{comp}")
        return ("ok" if r.status_code in (200, 204) else f"error {r.status_code}"), "" if r.ok else r.text[:200], keep
    if act == "clear_jobtitle":
        if not live:
            return "dry run - would clear", "", keep
        r = hub.call("PATCH", f"/crm/v3/objects/contacts/{keep}", json={"properties": {"jobtitle": ""}})
        return ("ok" if r.status_code == 200 else f"error {r.status_code}"), "" if r.ok else r.text[:200], keep
    return f"error unknown action {act}", "", keep


def run(rest, hub, live, limit):
    rows = rest.select_all(TABLE, "*", order="id")
    groups = OrderedDict()
    for r in rows:
        groups.setdefault(r["row_group"], []).append(r)
    todo = [g for g, rs in groups.items() if any(r["result"] is None for r in rs)]
    if limit:
        todo = todo[:limit]
    print(f"{'LIVE' if live else 'DRY RUN'}: {len(todo)} contacts to do, {len(groups) - len(todo)} done or not in this batch")
    tally = Counter()
    for g in todo:
        rs = sorted(groups[g], key=lambda r: r["step"])
        keep = rs[0]["contact_id"]
        found, got = hub.lookup(keep)
        if not found or got != keep:
            why = "skipped - keep contact not found" if not found else "skipped - keep contact was merged elsewhere"
            tally[why] += 1
            if live:
                for r in rs:
                    _save(rest, r, why, "")
            continue
        failed = False
        for r in rs:
            if r["result"] is not None:
                continue
            res, detail, keep = apply_one(hub, r, keep, live)
            tally[f"{r['action']}: {res}"] += 1
            if live:
                _save(rest, r, res, detail)
            if res.startswith("error"):
                failed = True
                break
        tally["contacts with errors" if failed else "contacts complete"] += 1
    for k, v in sorted(tally.items()):
        print(f"  {k}: {v}")
    print("Finished." + ("" if live else " Nothing was changed (dry run). Set APPLY=1 to apply."))
    return not any(k.startswith("contacts with errors") or ": error" in k for k in tally)


def _save(rest, row, result, detail):
    r = rest.s.patch(f"{rest.base}/{TABLE}", params={"id": f"eq.{row['id']}"},
                     json={"result": result, "detail": detail, "done_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, timeout=30)
    rest._ok(r)


def main():
    need_env("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "HUBSPOT_TOKEN")
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    ok = run(rest, Hub(os.environ["HUBSPOT_TOKEN"]), os.environ.get("APPLY") == "1", int(os.environ.get("LIMIT") or 0))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
