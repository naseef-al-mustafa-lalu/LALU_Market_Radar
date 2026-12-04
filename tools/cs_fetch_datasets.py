#!/usr/bin/env python3
"""Download one dashboard's datasets from Supabase into a folder (one <name>.json each), e.g. to check the CS sync's shadow copy in a browser:

    SUPABASE_URL=... SUPABASE_SERVICE_ROLE_KEY=... python tools/cs_fetch_datasets.py cs_shadow <folder>

The files hold practice data: keep the folder private and delete it afterwards. Prints counts only."""
import json, os, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from src.common import Rest, need_env   # noqa: E402

if len(sys.argv) != 3:
    sys.exit(__doc__)
need_env("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY")
dash, out = sys.argv[1], pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
rows = rest.select_all("dashboard_datasets", "name,payload", order="name", params={"dashboard": f"eq.{dash}"}, page=50)
for r in rows:
    (out / (r["name"] + ".json")).write_text(json.dumps(r["payload"], ensure_ascii=False))
print(f"{dash}: {len(rows)} datasets written to {out}")
