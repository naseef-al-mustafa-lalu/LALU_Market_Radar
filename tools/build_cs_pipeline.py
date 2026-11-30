#!/usr/bin/env python3
"""Customer Success › Conversion › Conversion pipeline, from a HubSpot deal report of the Conversion (CS) pipeline.

    python tools/build_cs_pipeline.py <deal report .csv> [<output folder>]

Writes <output>/pipeline.json (default build/cs), published by tools/publish_dashboard.py under dashboard 'cs'.
It names practice contacts, so it is never committed."""
import csv, json, pathlib, re, sys, datetime as dt

src = pathlib.Path(sys.argv[1]); out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else pathlib.Path(__file__).resolve().parent.parent / 'build' / 'cs'
out.mkdir(parents=True, exist_ok=True)
num = lambda v: float(v) if v not in (None, '') else None
day = lambda v: (v or '')[:10] or None
def hours(v):   # HubSpot "hhh:mm:ss" durations
    m = re.match(r'^(\d+):(\d+):(\d+)$', v or ''); return round(int(m.group(1)) + int(m.group(2)) / 60, 1) if m else None
STAGE = lambda s: re.sub(r'\s*\(Conversion \(CS\) Pipeline\)\s*$', '', s or '')
deals = []
for r in csv.DictReader(open(src, encoding='utf-8-sig')):
    st = STAGE(r.get('Deal Stage'))
    won_at = day(r.get('Contract Signed Date')) or day(r.get('Date entered "Closed Won (Conversion (CS) Pipeline)"')) if st == 'Closed Won' else None
    lost_at = day(r.get('Date entered "Closed Lost (Conversion (CS) Pipeline)"')) or day(r.get('Close Date')) if st == 'Closed Lost' else None
    model = (r.get('Commercial Model') or '').replace('ReportSure - MS - All Reports', 'Managed service · All reports').replace('ReportSure - Self Service', 'Self service')
    deals.append({
        'id': r['Record ID'], 'name': (r.get('Deal Name') or '').strip(), 'company': (r.get('Associated Companies') or '').strip(), 'stage': st,
        'owner': r.get('Deal owner') or 'Unassigned', 'model': model or 'Not recorded', 'type': r.get('Deal Type') or '',
        'amount': num(r.get('Amount')), 'pum': num(r.get('Contracted Patient List Size')), 'term': num(r.get('Term Length (Years)')),
        'created': day(r.get('Create Date')), 'close': day(r.get('Close Date')), 'won': won_at, 'lost': lost_at,
        'days': num(r.get('Days to Close')), 'open': r.get('Is Open (numeric)') == '1', 'prob': num(r.get('Deal probability')),
        'contacts': r.get('Associated Contacts') or '', 'hConfirmed': hours(r.get('Cumulative time in "Confirmed Conversion (Conversion (CS) Pipeline)"')),
        'hContract': hours(r.get('Cumulative time in "Contract Sent (Conversion (CS) Pipeline)"')),
        'sentAt': day(r.get('Date entered "Contract Sent (Conversion (CS) Pipeline)"')),
    })
exported = (re.search(r'(\d{4}-\d{2}-\d{2})', src.name) or [None, dt.date.today().isoformat()])[1]
(out / 'pipeline.json').write_text(json.dumps({'exported': exported, 'deals': deals}, ensure_ascii=False, separators=(',', ':')))
print(f'pipeline -> {out / "pipeline.json"}: {len(deals)} deals, exported {exported}')
