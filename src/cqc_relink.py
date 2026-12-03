"""Point named practices at their current CQC registration, then rebuild the organisation graph so the groups follow. For a practice whose Atlas record still holds an old,
Deregistered CQC location (the contract moved to another operator and CQC registered a new location under the same ODS code), the daily CQC update never finds the new one:
its first search by postcode is done, and the changes feed only reports locations that change. This reads every CQC location at the practices' postcodes, keeps those whose ODS
code is one of the named practices and that are Registered, and applies them through the same code the daily update uses (provider, group and previous operator included).
  ODS: comma-separated ODS codes. APPLY=1 writes (gp_practices, then refresh_org_graph); otherwise a dry run. Prints codes and ids only."""
import os
import sys
from datetime import datetime, timezone

from . import cqc
from .common import Rest

COLUMNS = ("ods_code,practice_name,status,postcode,address,town,county,cqc_location_id,cqc_provider_id,cqc_status,cqc_rating,cqc_last_inspection,cqc_manager_absent_date,"
           "cqc_registered_date,cqc_brand_name,group_name,group_size,cqc_provider_name,cqc_prev_provider_name,cqc_checked_at")


def registered_only(found):
    """Only a Registered location may replace what Atlas holds: a Deregistered one would not improve it."""
    return {ods: s for ods, s in found.items() if s.get("cqc_status") == "Registered"}


def codes_from(text):
    out = [c.strip().upper() for c in str(text or "").split(",") if c.strip()]
    if not out or any(not c.isalnum() for c in out):
        raise SystemExit("ODS must be a comma-separated list of ODS codes")
    return out


def main():
    codes = codes_from(os.environ.get("ODS"))
    apply = os.environ.get("APPLY") == "1"
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    getj = cqc.make_client(os.environ["CQC_API_KEY"])
    practices = {r["ods_code"]: r for r in rest.select_all("gp_practices", COLUMNS, order="ods_code")}
    missing = [c for c in codes if c not in practices]
    if missing:
        raise SystemExit(f"not in Atlas: {', '.join(missing)}")
    postcodes = {cqc.norm_postcode(practices[c].get("postcode")) for c in codes}
    ids = cqc.candidate_ids(getj, postcodes)
    found = registered_only(cqc.match(cqc.fetch_details(getj, ids), set(codes)))
    print(f"CQC locations at {len(postcodes)} postcode(s): {len(ids)}; registered match for: {sorted(found) or 'none'}; no registered location for: {sorted(set(codes) - set(found)) or 'none'}")
    rows, stats = cqc.build_rows(rest, practices, found, getj, datetime.now(timezone.utc), {})
    for r in rows:
        old = practices[r["ods_code"]]
        print(f"{r['ods_code']}: location {old.get('cqc_location_id')} ({old.get('cqc_status')}, provider {old.get('cqc_provider_id')}, group {old.get('group_name')}) -> "
              f"{r.get('cqc_location_id')} ({r.get('cqc_status')}, provider {r.get('cqc_provider_id')}, group {r.get('group_name')})")
    print(f"{len(rows)} practice row(s) change")
    if not apply or not rows:
        print("dry run: nothing written (set APPLY=1)" if rows else "nothing to change")
        return
    rest.upsert("gp_practices", rows, "ods_code")
    print("organisation graph:", rest.rpc("refresh_org_graph"))


if __name__ == "__main__":
    sys.exit(main())
