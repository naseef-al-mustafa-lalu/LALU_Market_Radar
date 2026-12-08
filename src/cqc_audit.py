"""Compare Atlas's practices that look closed or merged with CQC's live register, and store what CQC says (table cqc_audit) for the Mergers review page.
Read-only against CQC. For each England practice that CQC shows as Deregistered, or that has no list size (not a Y-code service), look at every CQC location at its postcode:
  replacement_registered        a Registered location carries the same ODS code: the practice carries on and Atlas holds an old registration (an operator change; fix with the relink)
  same_site_other_registration  no Registered location with its ODS code, but another practice's ODS code is Registered at the same address (a likely merger or new ODS code)
  none_registered               nothing is Registered at the address: CQC treats it as closed
Writes the result with the service key; prints counts only. APPLY=0 prints counts without writing."""
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

from . import cqc
from .common import Rest, norm_ods

COLS = "ods_code,postcode,cqc_status,cqc_location_id,total_patients,status,country"


def targets(rows):
    return [r for r in rows if r.get("status") == "Active" and r.get("postcode") and r.get("country") == "England"
            and (r.get("cqc_status") == "Deregistered" or (not (r.get("total_patients") or 0) and not str(r["ods_code"]).startswith("Y")))]


def classify(rows, details):
    by_ods, reg_by_pc = defaultdict(list), defaultdict(list)
    for d in details:
        ods = norm_ods(d.get("odsCode"))
        if not ods:
            continue
        by_ods[ods].append(d)
        if d.get("registrationStatus") == "Registered":
            reg_by_pc[cqc.norm_postcode(d.get("postalCode"))].append(d)
    out, now = [], datetime.now(timezone.utc).isoformat()
    for r in rows:
        ods, pc = r["ods_code"], cqc.norm_postcode(r["postcode"])
        mine = by_ods.get(ods, [])
        reg = [d for d in mine if d.get("registrationStatus") == "Registered"]
        dereg = sorted((str(d.get("deregistrationDate") or "")[:10] for d in mine if d.get("deregistrationDate")), reverse=True)
        row = {"ods_code": ods, "checked_at": now, "dereg_date": dereg[0] if dereg else None}
        if reg:
            row.update(category="replacement_registered", cqc_location_id=reg[0].get("locationId"))
        else:
            others = [d for d in reg_by_pc.get(pc, []) if norm_ods(d.get("odsCode")) != ods]
            if others:
                o = others[0]
                row.update(category="same_site_other_registration", other_ods=norm_ods(o.get("odsCode")), other_name=o.get("name"), other_provider=o.get("providerId"))
            else:
                row.update(category="none_registered")
        out.append(row)
    return out


def relationship_links(details, loc_ods):
    """Practice-to-practice links CQC records between locations: [{old_ods, new_ods, old_location_id, new_location_id, reason}].
    `details` are CQC location records; `loc_ods` maps a location id to the ODS code Atlas holds for it. A location lists its predecessors in `relationships`
    (type "HSCA Predecessor", with a reason such as a merger or a transfer); a "Successor" entry is the same link read the other way. Links inside one ODS code are not links."""
    out = {}
    for d in details:
        here = d.get("locationId")
        here_ods = norm_ods(d.get("odsCode")) or loc_ods.get(here)
        for rel in d.get("relationships") or []:
            kind = str(rel.get("type") or "").lower()
            other = rel.get("relatedLocationId")
            other_ods = loc_ods.get(other)
            if not (here and other and here_ods and other_ods) or here_ods == other_ods or not ("predecessor" in kind or "successor" in kind):
                continue
            if "predecessor" in kind:
                old_id, new_id, old_ods, new_ods = other, here, other_ods, here_ods
            else:
                old_id, new_id, old_ods, new_ods = here, other, here_ods, other_ods
            out[(old_id, new_id)] = {"old_location_id": old_id, "new_location_id": new_id, "old_ods": old_ods, "new_ods": new_ods, "reason": str(rel.get("reason") or "")[:120] or None}
    return list(out.values())


def main():
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    getj = cqc.make_client(os.environ["CQC_API_KEY"])
    rows = targets(rest.select_all("gp_practices", COLS, order="ods_code"))
    postcodes = {cqc.norm_postcode(r["postcode"]) for r in rows}
    ids = cqc.candidate_ids(getj, postcodes)
    details = cqc.fetch_details(getj, ids)
    res = classify(rows, details)
    print(f"practices checked: {len(rows)}; CQC locations at their postcodes: {len(ids)}; " + ", ".join(f"{k}: {v}" for k, v in sorted(Counter(r['category'] for r in res).items())))
    england = [r for r in rest.select_all("gp_practices", COLS, order="ods_code") if r.get("country") == "England" and r.get("cqc_location_id")]
    loc_ods = {r["cqc_location_id"]: r["ods_code"] for r in england}
    detail_ids = sorted({i for i in loc_ods if i})
    details = cqc.fetch_details(getj, detail_ids)
    missing = sorted({r.get("relatedLocationId") for d in details for r in (d.get("relationships") or []) if r.get("relatedLocationId") and r.get("relatedLocationId") not in loc_ods})
    for d in cqc.fetch_details(getj, missing):   # the old location of a practice Atlas has since re-linked is no longer held: read its ODS code from CQC
        if norm_ods(d.get("odsCode")):
            loc_ods[d["locationId"]] = norm_ods(d["odsCode"])
    links = relationship_links(details, loc_ods)
    print(f"related locations not held in Atlas, read from CQC: {len(missing)}")
    reasons = Counter(l["reason"] or "none given" for l in links)
    print(f"CQC locations read for relationships: {len(detail_ids)}; practice-to-practice links: {len(links)}; reasons: " + ", ".join(f"{k}: {v}" for k, v in reasons.most_common(6)))
    if os.environ.get("APPLY") != "1":
        print("dry run: nothing written (set APPLY=1)")
        return
    for i in range(0, len(res), 500):
        rest.upsert("cqc_audit", res[i:i + 500], "ods_code")
    now = datetime.now(timezone.utc).isoformat()
    for i in range(0, len(links), 500):
        rest.upsert("cqc_links", [dict(l, checked_at=now) for l in links[i:i + 500]], "old_location_id,new_location_id")
    print(f"written: {len(res)} audit rows, {len(links)} links")


if __name__ == "__main__":
    sys.exit(main())
