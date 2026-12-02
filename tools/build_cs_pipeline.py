#!/usr/bin/env python3
"""Customer Success › Conversion › Conversion pipeline, from a HubSpot deal report of the Conversion (CS) pipeline.

    python tools/build_cs_pipeline.py <deal report .csv> [<output folder>]

Writes <output>/pipeline.json (default build/cs), published by tools/publish_dashboard.py under dashboard 'cs'.
It names practice contacts, so it is never committed. The Customer Success sync builds the same dataset from HubSpot every run;
this tool is for checks and for a manual rebuild."""
import csv, json, pathlib, re, sys, datetime as dt
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from src.cs.work import build_pipeline   # noqa: E402  the same builder as the Customer Success sync

src = pathlib.Path(sys.argv[1]); out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else pathlib.Path(__file__).resolve().parent.parent / 'build' / 'cs'
out.mkdir(parents=True, exist_ok=True)
deals = build_pipeline(csv.DictReader(open(src, encoding='utf-8-sig')))
exported = (re.search(r'(\d{4}-\d{2}-\d{2})', src.name) or [None, dt.date.today().isoformat()])[1]
(out / 'pipeline.json').write_text(json.dumps({'exported': exported, 'deals': deals}, ensure_ascii=False, separators=(',', ':')))
print(f'pipeline -> {out / "pipeline.json"}: {len(deals)} deals, exported {exported}')
