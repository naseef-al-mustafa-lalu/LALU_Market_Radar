"""Compare Atlas's practices that look closed or merged with CQC's live register, and store what CQC says (table cqc_audit) for the Mergers review page.
Read-only against CQC. For each Active practice that CQC shows as Deregistered, or that has no list size (not a Y-code service), look at every CQC location at its postcode:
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
    return [r for r in rows if r.get("status") == "Active" and r.get("postcode") and r.get("country") in ("England", "Wales", "Scotland")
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


def main():
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    getj = cqc.make_client(os.environ["CQC_API_KEY"])
    rows = targets(rest.select_all("gp_practices", COLS, order="ods_code"))
    postcodes = {cqc.norm_postcode(r["postcode"]) for r in rows}
    ids = cqc.candidate_ids(getj, postcodes)
    details = cqc.fetch_details(getj, ids)
    res = classify(rows, details)
    print(f"practices checked: {len(rows)}; CQC locations at their postcodes: {len(ids)}; " + ", ".join(f"{k}: {v}" for k, v in sorted(Counter(r['category'] for r in res).items())))
    if os.environ.get("APPLY") != "1":
        print("dry run: nothing written (set APPLY=1)")
        return
    for i in range(0, len(res), 500):
        rest.upsert("cqc_audit", res[i:i + 500], "ods_code")
    print(f"written: {len(res)}")


if __name__ == "__main__":
    sys.exit(main())
