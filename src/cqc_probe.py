"""Read-only: why does CQC not show a practice under the operator it is known to belong to? For each ODS code: the CQC location Atlas holds (status, provider, ODS code on it, dates), every CQC location at the
practice's postcode (id, ODS code, status, provider), and for each named provider the locations CQC lists under it with their ODS codes. Codes and ids only; nothing is written.
  ODS: comma-separated ODS codes. PROVIDERS: comma-separated CQC provider ids (optional)."""
import os
import sys

from . import cqc
from .common import Rest


def line(d):
    return (f"{d.get('locationId')} ods={cqc.norm_ods(d.get('odsCode')) or '-'} {d.get('registrationStatus')} provider={d.get('providerId')} "
            f"registered={str(d.get('registrationDate') or '')[:10]} deregistered={str(d.get('deregistrationDate') or '')[:10]} type={d.get('type')} postcode={cqc.norm_postcode(d.get('postalCode'))}")


def main():
    codes = [c.strip().upper() for c in os.environ.get("ODS", "").split(",") if c.strip()]
    provs = [c.strip() for c in os.environ.get("PROVIDERS", "").split(",") if c.strip()]
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    getj = cqc.make_client(os.environ["CQC_API_KEY"])
    prac = {r["ods_code"]: r for r in rest.select_all("gp_practices", "ods_code,postcode,cqc_location_id,cqc_provider_id", order="ods_code")}
    allloc = list(cqc.paged(getj, "/locations", "locations"))
    for c in codes:
        p = prac.get(c) or {}
        print(f"== {c} Atlas location={p.get('cqc_location_id')} provider={p.get('cqc_provider_id')}")
        d = getj(f"/locations/{p['cqc_location_id']}") if p.get("cqc_location_id") else None
        print("   atlas location:", line(d) if d else "none / not found in CQC")
        pc = cqc.norm_postcode(p.get("postcode"))
        ids = sorted({x["locationId"] for x in allloc if cqc.norm_postcode(x.get("postalCode")) == pc})
        for i in ids:
            print("   at postcode:", line(getj(f"/locations/{i}") or {"locationId": i}))
    for pid in provs:
        pd = getj(f"/providers/{pid}") or {}
        ids = pd.get("locationIds") or []
        print(f"== provider {pid} status={pd.get('registrationStatus')} locations={len(ids)}")
        for i in ids:
            print("   ", line(getj(f"/locations/{i}") or {"locationId": i}))


if __name__ == "__main__":
    sys.exit(main())
