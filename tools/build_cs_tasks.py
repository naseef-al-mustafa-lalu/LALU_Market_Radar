#!/usr/bin/env python3
"""Customer Success tasks for Atlas from HubSpot task exports or reports (ops portal).

    python tools/build_cs_tasks.py <tasks.csv> [<more tasks.csv> ...] [--out <folder>]

Files are merged by Record ID: the first file is the base, later files only fill fields the earlier ones left empty
(e.g. a task report with history and contact details first, then an export that adds priority and workflow).
Writes <folder>/tasks.json (default build/cs), published by tools/publish_dashboard.py under dashboard 'cs'. It holds contact
names, emails and phone numbers, so it is never committed. Practice, product, step and workflow are read from the titles
and notes the CS workflows write.
The Customer Success sync builds the same dataset from HubSpot every run; this tool is for checks and for a manual rebuild."""
import csv, json, pathlib, re, sys, datetime as dt
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from src.cs.work import build_tasks   # noqa: E402  the same builder as the Customer Success sync

args = sys.argv[1:]; out = pathlib.Path(__file__).resolve().parent.parent / 'build' / 'cs'
if '--out' in args: i = args.index('--out'); out = pathlib.Path(args[i + 1]); del args[i:i + 2]
if not args: sys.exit(__doc__)
out.mkdir(parents=True, exist_ok=True)
rows = build_tasks([list(csv.DictReader(open(src, encoding='utf-8-sig'))) for src in args])
exported = max((re.search(r'(\d{4}-\d{2}-\d{2})', pathlib.Path(a).name) or [None, ''])[1] for a in args) or dt.date.today().isoformat()
(out / 'tasks.json').write_text(json.dumps({'exported': exported, 'tasks': rows}, ensure_ascii=False, separators=(',', ':')))
print(f'tasks -> {out / "tasks.json"}: {len(rows)} tasks ({sum(t["open"] for t in rows)} open), exported {exported}')
