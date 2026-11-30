#!/usr/bin/env python3
"""Customer Success tasks for Atlas from HubSpot task exports or reports (ops portal).

    python tools/build_cs_tasks.py <tasks.csv> [<more tasks.csv> ...] [--out <folder>]

Files are merged by Record ID: the first file is the base, later files only fill fields the earlier ones left empty
(e.g. a task report with history and contact details first, then an export that adds priority and workflow).
Writes <folder>/tasks.json (default build/cs), published by tools/publish_dashboard.py under dashboard 'cs'. It holds contact
names, emails and phone numbers, so it is never committed. Practice, product, step and workflow are read from the titles
and notes the CS workflows write."""
import csv, html, json, pathlib, re, sys, datetime as dt

args = sys.argv[1:]; out = pathlib.Path(__file__).resolve().parent.parent / 'build' / 'cs'
if '--out' in args: i = args.index('--out'); out = pathlib.Path(args[i + 1]); del args[i:i + 2]
if not args: sys.exit(__doc__)
out.mkdir(parents=True, exist_ok=True)
FLOW = {'Customer Success - Inactive User Process Workflow': 'Inactive user process', 'UM | In Contract Success Flow': 'In-contract success flow'}
PRODUCT = re.compile(r'^(eMR\+?|ReportSure|Subscription|MS|All Reports|SAR Only|Freemium|PAYG|Pay as you go|Managed|Managed Service|IN CONTRACT|eMR\+? ?Subscription)\b', re.I)

def clean(s):
    s = html.unescape(s or '')
    s = re.sub(r'<br\s*/?>|</p>', '\n', s, flags=re.I); s = re.sub(r'<[^>]+>', '', s)
    return re.sub(r'[ \t]+', ' ', s).strip()
def field(notes, *names):
    for n in names:
        m = re.search(r'^\s*' + n + r'\s*:\s*(.*)$', notes, flags=re.I | re.M)
        if m and m.group(1).strip(): return m.group(1).strip()
    return ''
def iso(s): return (s.strip().replace(' ', 'T') + ':00') if s and s.strip() else None
LEAD_ACTIONS = ['Initial Onboarding Welcome Email']   # titles that start with the action rather than the practice
def tidy_title(t):
    t = re.sub(r'\s+', ' ', t).strip()
    return re.sub(r'\s*-\s*(?=(eMR\+?|ReportSure|Subscription|MS|All Reports|SAR Only)\b)', ' - ', re.sub(r'(?<=eMR\+)\s*-\s*', ' - ', t))
def parse_title(title):
    for a in LEAD_ACTIONS:
        if title.lower().startswith(a.lower()):
            practice, postcode, product, rest = parse_title(title[len(a):].strip(' -'))
            if rest and not PRODUCT.match(rest): practice, product = practice + ' - ' + rest if practice else rest, product
            elif rest: product = ' · '.join(dict.fromkeys([p for p in [product, rest] if p]))
            return practice, postcode, product, a[0] + a[1:].lower()
    m = re.match(r'^(.*?)\s*\(([A-Z0-9 ]{4,8})\)\s*-?\s*(.*)$', title)          # "Practice (POSTCODE) Step"
    if m: return m.group(1).strip(), m.group(2), '', m.group(3).strip(' -')
    segs = [s.strip() for s in re.split(r'\s*-\s+|\s+-\s*', title) if s.strip()]
    k = next((i for i, s in enumerate(segs) if i and PRODUCT.match(s)), None)
    if k is None: return segs[0], '', '', ' - '.join(segs[1:])
    step_at = len(segs) - 1 if len(segs) - 1 > k else None
    prod = [s for s in segs[k:step_at] if s.upper() != 'IN CONTRACT']
    return ' - '.join(segs[:k]), '', ' · '.join(dict.fromkeys(prod)), (segs[step_at] if step_at else '')
def infer_flow(step, title, created_by=''):
    s = (step + ' ' + title).lower()
    if 'onboarding' in s or "associate 'user'" in s: return 'Onboarding'
    if 'cease' in s or 'activity review' in s or 'inactive' in s: return 'Inactive user process'
    if 'call contact' in s: return 'Follow-up call'
    if 'check-in' in s or 'check in' in s or 'account review' in s or 'in contract' in s: return 'In-contract success flow'
    return 'Manual task' if created_by else 'Other'

FIELD_LINE = re.compile(r'^\s*(Name|Contact|Email|Practice|Practice Name|Service)\s*:', re.I)   # shown as fields, so left out of the notes
tasks = {}
for src in args:
    for r in csv.DictReader(open(src, encoding='utf-8-sig')):
        title = tidy_title(r.get('Task Title') or ''); notes = clean(r.get('Task Notes') or r.get('Notes (preview)'))
        practice, postcode, product, step = parse_title(title)
        step = re.sub(r'^Final task - ', 'Final task: ', step) or title
        status = r.get('Task Status') or re.sub(r'\s*\(.*\)$', '', r.get('Task stage') or '')
        t = {'id': r['Record ID'], 'title': title, 'practice': field(notes, 'Practice') or practice, 'postcode': postcode, 'product': product, 'step': step,
             'flow': FLOW.get(r.get('Record source detail 1') or '', r.get('Record source detail 1') or ''),
             'type': r.get('Task Type') or '', 'priority': r.get('Priority') or '', 'status': status, 'owner': r.get('Assigned to') or 'Unassigned',
             'due': iso(r.get('Due date')), 'created': iso(r.get('Created at')), 'completed': iso(r.get('Completed at')), 'modified': iso(r.get('Last modified at')),
             'created_by': r.get('Created by') or '', 'open': status != 'Completed' if status else (r.get('Task is open') or '').lower() == 'true',
             'contact': field(notes, 'Name'), 'email': r.get('Contact email') or field(notes, 'Contact', 'Email'), 'phone': r.get('Contact phone number') or '',
             'service': field(notes, 'Service'), 'notes': re.sub(r'\n{3,}', '\n\n', '\n'.join(l for l in notes.split('\n') if not FIELD_LINE.match(l)).strip())}
        have = tasks.get(t['id'])
        if not have: tasks[t['id']] = t
        else:
            for k, v in t.items():
                if v and not have.get(k): have[k] = v
NO_PRACTICE = re.compile(r'^(call contact|call |email |follow up|send )', re.I)
by_email = {}
for t in tasks.values():   # tasks whose title names no practice (e.g. "Call contact to follow up") take it from a task with the same contact
    if NO_PRACTICE.match(t['practice']): t['practice'] = ''
    if t['practice'] and t['email']: by_email.setdefault(t['email'].lower(), t['practice'])
for t in tasks.values():
    if not t['practice'] and t['email']: t['practice'] = by_email.get(t['email'].lower(), '')
    if not t['flow']: t['flow'] = infer_flow(t['step'], t['title'], t['created_by'])
    if not t['priority']: t['priority'] = 'None'
exported = max((re.search(r'(\d{4}-\d{2}-\d{2})', pathlib.Path(a).name) or [None, ''])[1] for a in args) or dt.date.today().isoformat()
rows = sorted(tasks.values(), key=lambda t: (not t['open'], t['due'] or ''))
(out / 'tasks.json').write_text(json.dumps({'exported': exported, 'tasks': rows}, ensure_ascii=False, separators=(',', ':')))
print(f'tasks -> {out / "tasks.json"}: {len(rows)} tasks ({sum(t["open"] for t in rows)} open), exported {exported}')
