#!/usr/bin/env python3
"""Build every Customer Success dataset from the saved HubSpot reports 1-4 (no HubSpot or Supabase needed), for the checks of a release:

    python tools/cs_datasets_from_exports.py <folder with the exports> <settings.json> <today YYYY-MM-DD> <output folder> [<sales portal id> <ops portal id>]

The exports and the output hold practice data: keep them private. Prints counts only."""
import json, os, pathlib, sys, warnings
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
warnings.filterwarnings("ignore")
from src.cs import datasets, load   # noqa: E402

if len(sys.argv) < 5:
    sys.exit(__doc__)
R, S, today, out = pathlib.Path(sys.argv[1]), json.loads(pathlib.Path(sys.argv[2]).read_text()), sys.argv[3], pathlib.Path(sys.argv[4])
portals = {"sales": sys.argv[5] if len(sys.argv) > 5 else "", "ops": sys.argv[6] if len(sys.argv) > 6 else ""}
d = load.load_deals_export(R / "1_report-deals_cs-mi-dashboard-data.csv", only_cs=bool(os.environ.get("CS_ONLY_PIPELINES")))
s = load.load_services_export(R / "2_services_cs-mi-dashboard-report-3-serv.csv", R / "3_finance_cs-mi-dashboard-report-4-fina.xlsx")
co = load.load_companies_export(R / "4_freemium-companies_reportsure-freemium-count-co.csv")
ds = datasets.build(d, s, co, today, S, portals)
out.mkdir(parents=True, exist_ok=True)
for k, v in ds.items():
    (out / f"{k}.json").write_text(json.dumps(v, ensure_ascii=False, separators=(",", ":"), default=str))
(out / "settings.json").write_text(json.dumps(S, ensure_ascii=False))
print(f"{len(ds)} datasets ({sum(1 for k in ds if k.startswith('p_'))} practices) written to {out}")
