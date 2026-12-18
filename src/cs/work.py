"""Customer Success Tasks and Conversion pipeline: one builder each, fed either by HubSpot exports (tools/build_cs_tasks.py,
tools/build_cs_pipeline.py) or by the sync's snapshot (src/cs_sync.py through task_rows / conv_rows, which give the same columns as the exports).
The datasets hold practice staff names, emails and phone numbers (no patient data): never committed, read by the CS team only."""
import html
import re
from datetime import datetime
from zoneinfo import ZoneInfo

UK = ZoneInfo("Europe/London")
CONV_PIPELINE = "Conversion (CS) Pipeline"
CONV_STAGES = ("Awaiting Conversion Decision", "Contract Sent", "Closed Won", "Closed Lost")   # stages whose dates and times the page shows

# ---------------- Tasks ----------------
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


def build_tasks(sources):
    """[[row, ...], ...]: rows keyed by the export's column names; later sources only fill fields the earlier ones left empty.
    Returns the task list, open tasks first."""
    tasks, snap_ids = {}, set()
    for rows in sources:
        for r in rows:
            title = tidy_title(r.get('Task Title') or ''); notes = clean(r.get('Task Notes') or r.get('Notes (preview)'))
            snap = 'Routes' in r   # a task from the sync's snapshot: its practice comes from its HubSpot links (attach_practice_tasks), its contact from the linked contact; nothing is read from the text of its notes
            practice, postcode, product, step = parse_title(title)
            step = re.sub(r'^Final task - ', 'Final task: ', step) or title
            status = r.get('Task Status') or re.sub(r'\s*\(.*\)$', '', r.get('Task stage') or '')
            t = {'id': r['Record ID'], 'title': title, 'practice': '' if snap else field(notes, 'Practice') or practice, 'postcode': postcode, 'product': product, 'step': step,
                 'flow': FLOW.get(r.get('Record source detail 1') or '', r.get('Record source detail 1') or ''),
                 'type': r.get('Task Type') or '', 'priority': r.get('Priority') or '', 'status': status, 'owner': r.get('Assigned to') or 'Unassigned',
                 'due': iso(r.get('Due date')), 'created': iso(r.get('Created at')), 'completed': iso(r.get('Completed at')), 'modified': iso(r.get('Last modified at')),
                 'created_by': r.get('Created by') or '', 'open': status != 'Completed' if status else (r.get('Task is open') or '').lower() == 'true',
                 'contact': r.get('Contact name') or '' if snap else field(notes, 'Name'), 'email': r.get('Contact email') or '' if snap else r.get('Contact email') or field(notes, 'Contact', 'Email'), 'phone': r.get('Contact phone number') or '',
                 'routes': r.get('Routes') or {}, 'service': '' if snap else field(notes, 'Service'), 'notes': re.sub(r'\n{3,}', '\n\n', '\n'.join(l for l in notes.split('\n') if snap or not FIELD_LINE.match(l)).strip())}
            if snap:
                snap_ids.add(t['id'])
                t['notesPractice'] = field(notes, 'Practice')   # kept to flag a task whose notes name another practice than its links (Data quality) and to decide whether the notes' contact can be shown; never used as the practice
                t['notesContact'], t['notesEmail'] = field(notes, 'Name'), field(notes, 'Contact', 'Email')
                t['contactSrc'] = 'hubspot' if (t['contact'] or t['email']) else ''
            have = tasks.get(t['id'])
            if not have: tasks[t['id']] = t
            else:
                for k, v in t.items():
                    if v and not have.get(k): have[k] = v
    NO_PRACTICE = re.compile(r'^(call contact|call |email |follow up|send )', re.I)
    by_email = {}
    for t in tasks.values():
        if t['id'] in snap_ids:
            if not t['flow']: t['flow'] = infer_flow(t['step'], t['title'], t['created_by'])
            if not t['priority']: t['priority'] = 'None'
    for t in (x for x in tasks.values() if x['id'] not in snap_ids):   # tasks whose title names no practice (e.g. "Call contact to follow up") take it from a task with the same contact:
        if NO_PRACTICE.match(t['practice']): t['practice'] = ''   # the latest one created before it (else the first one), whatever order the rows come in
        if t['practice'] and t['email']: by_email.setdefault(t['email'].lower(), []).append((t['created'] or '', t['id'], t['practice']))
    for t in (x for x in tasks.values() if x['id'] not in snap_ids):
        if not t['practice'] and t['email'] and t['email'].lower() in by_email:
            cands = sorted(by_email[t['email'].lower()])
            before = [c for c in cands if c[0] <= (t['created'] or '')]
            t['practice'] = (before[-1] if before else cands[0])[2]
        if not t['flow']: t['flow'] = infer_flow(t['step'], t['title'], t['created_by'])
        if not t['priority']: t['priority'] = 'None'
    return sorted(tasks.values(), key=lambda t: (not t['open'], t['due'] or ''))


# ---------------- Conversion pipeline ----------------
num = lambda v: float(v) if v not in (None, '') else None
day = lambda v: (v or '')[:10] or None
def hours(v):   # HubSpot "hhh:mm:ss" durations
    m = re.match(r'^(\d+):(\d+):(\d+)$', v or ''); return round(int(m.group(1)) + int(m.group(2)) / 60, 1) if m else None
STAGE = lambda s: re.sub(r'\s*\(Conversion \(CS\) Pipeline\)\s*$', '', s or '')


def build_pipeline(rows):
    """Rows of the Conversion (CS) pipeline deal report (or conv_rows) -> deal list."""
    deals = []
    for r in rows:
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
            'contacts': r.get('Associated Contacts') or '', 'hConfirmed': hours(r.get('Cumulative time in "Awaiting Conversion Decision (Conversion (CS) Pipeline)"')),
            'hContract': hours(r.get('Cumulative time in "Contract Sent (Conversion (CS) Pipeline)"')),
            'sentAt': day(r.get('Date entered "Contract Sent (Conversion (CS) Pipeline)"')),
        })
    return deals


# ---------------- from the sync's snapshot (same columns as the exports) ----------------
def _uk(v):
    """HubSpot ISO time -> 'YYYY-MM-DD HH:MM' in UK time, as the exports show it."""
    if not v:
        return ''
    try:
        return datetime.fromisoformat(str(v).replace('Z', '+00:00')).astimezone(UK).strftime('%Y-%m-%d %H:%M')
    except ValueError:
        return str(v)[:16].replace('T', ' ')


def _hms(ms):
    """Milliseconds -> 'hh:mm:ss' (HubSpot reports' duration format)."""
    if ms in (None, ''):
        return ''
    s = int(float(ms) // 1000)
    return f'{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}'


def _label(opts, prop, value):
    return '' if value in (None, '') else (opts.get(prop) or {}).get(str(value), str(value))


def task_rows(snap, lab):
    """Snapshot tasks ({id: props}, contacts embedded under _contacts) -> rows with the task export's columns."""
    opts, owners = lab.get('task_options') or {}, lab.get('owners') or {}
    rows = []
    for i, p in snap.items():
        c = (p.get('_contacts') or [{}])[0]
        rows.append({'Record ID': str(i), 'Task Title': p.get('hs_task_subject', ''), 'Task Notes': p.get('hs_task_body', ''),
                     'Record source detail 1': p.get('hs_object_source_detail_1', ''), 'Task Type': _label(opts, 'hs_task_type', p.get('hs_task_type')),
                     'Priority': _label(opts, 'hs_task_priority', p.get('hs_task_priority')), 'Task Status': _label(opts, 'hs_task_status', p.get('hs_task_status')),
                     'Assigned to': owners.get(str(p.get('hubspot_owner_id') or ''), ''), 'Due date': _uk(p.get('hs_timestamp')),
                     'Created at': _uk(p.get('hs_createdate')), 'Completed at': _uk(p.get('hs_task_completion_date')),
                     'Last modified at': _uk(p.get('hs_lastmodifieddate')), 'Created by': _label(opts, 'hs_created_by_user_id', p.get('hs_created_by_user_id')),
                     'Contact email': c.get('email', ''), 'Contact phone number': c.get('phone', ''), 'Contact name': c.get('name', ''), 'Routes': p.get('_routes') or {}})
    return rows


def conv_rows(snap, lab):
    """Snapshot Conversion (CS) pipeline deals (contacts and company names embedded) -> rows with the deal report's columns."""
    opts, owners, stages, ids = lab.get('conv_options') or {}, lab.get('owners') or {}, lab.get('conv_stages') or {}, lab.get('conv_stage_ids') or {}
    rows = []
    for i, p in snap.items():
        r = {'Record ID': str(i), 'Deal Name': p.get('dealname', ''), 'Deal Stage': stages.get(str(p.get('dealstage') or ''), ''),
             'Deal owner': owners.get(str(p.get('hubspot_owner_id') or ''), ''), 'Commercial Model': _label(opts, 'commercial_model', p.get('commercial_model')),
             'Deal Type': _label(opts, 'dealtype', p.get('dealtype')), 'Amount': p.get('amount', ''), 'Create Date': _uk(p.get('createdate')),
             'Close Date': _uk(p.get('closedate')), 'Contract Signed Date': (p.get('contract_signed_date') or '')[:10],
             'Contracted Patient List Size': p.get('contracted_patient_list_size', ''), 'Term Length (Years)': p.get('term_length_years', ''),
             'Days to Close': p.get('days_to_close', ''), 'Is Open (numeric)': p.get('hs_is_open_count', ''), 'Deal probability': p.get('hs_deal_stage_probability', ''),
             'Associated Contacts': '; '.join(c.get('name', '') for c in p.get('_contacts') or [] if c.get('name')),
             'Associated Companies': '; '.join(p.get('_companies') or [])}
        for label, sid in ids.items():
            r[f'Cumulative time in "{label} ({CONV_PIPELINE})"'] = _hms(p.get(f'hs_v2_cumulative_time_in_{sid}'))
            r[f'Date entered "{label} ({CONV_PIPELINE})"'] = _uk(p.get(f'hs_v2_date_entered_{sid}'))
        rows.append(r)
    return rows


def _norm_practice(n):
    """A practice name as the tasks name it, for matching: lower case, letters and digits only, 'the' and a trailing postcode dropped."""
    n = re.sub(r"\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b", "", str(n or ""), flags=re.I)
    n = re.sub(r"^the\s+", "", n.strip(), flags=re.I)
    return re.sub(r"[^a-z0-9]+", "", n.lower())


ROUTES = ("company", "service", "deal", "contact")


def task_url(portals, task_id):
    """The HubSpot record of a CS task (sales portal, task object), as the Data quality rows build theirs; '' when the portal id is not known."""
    sales = (portals or {}).get("sales")
    return f"https://app.hubspot.com/contacts/{sales}/record/0-27/{task_id}" if sales and task_id else ""


NAME_STOP = {"medical", "centre", "center", "surgery", "surgeries", "practice", "group", "health", "healthcare", "the", "partnership", "modality", "general", "family", "road", "street"}


def _name_tokens(n):
    return {w for w in re.sub(r"[^a-z0-9 ]", " ", html.unescape(n or "").lower()).split() if len(w) >= 4 and w not in NAME_STOP}


def notes_name_differs(notes_name, practice):
    """True when a task's notes name a practice that shares no significant word with the practice its HubSpot links give (a typo or a different practice; abbreviations of the same name do not count)."""
    if not notes_name or not practice:
        return False
    a, b = re.sub(r"[^a-z0-9]", "", html.unescape(notes_name).lower()), re.sub(r"[^a-z0-9]", "", html.unescape(practice).lower())
    return not (a in b or b in a or _name_tokens(notes_name) & _name_tokens(practice))


def attach_practice_tasks(out, tasks, cap=40, portals=None):
    """Each practice profile (out['p_<code>']) gets the CS tasks linked to it: open first (soonest due), then completed (latest first).
    A task reaches a practice through its HubSpot associations, in this order, the first that gives a practice: its company, its service's company, its deal's company,
    its contact's primary company (each company's practice code, branch codes rolled up). No name is ever matched.
    Returns {"matched", "total", "routes": {route: tasks}, "unlinked": [the tasks with no route]}."""
    from .codes import resolve
    have = {k[2:] for k, v in out.items() if k.startswith("p_") and isinstance(v, dict)}
    mine, used = {}, {}
    for t in tasks:
        for r in ROUTES:
            codes = {resolve(c) for c in (t.get("routes") or {}).get(r, [])} & have
            if codes:
                used[t["id"]] = r
                for c in codes:
                    mine.setdefault(c, []).append(t)
                first = sorted(codes)[0]
                t["practice"], t["code"] = out["p_" + first].get("name") or first, first   # the Tasks page names the practice the profile rule gives: company, else service's company, else deal's, else contact's
                break
    for t in tasks:   # the contact: the linked HubSpot contact first; else the notes' contact, only when the notes' Practice line matches the practice from the links (a service's contact is copied into the notes, and can belong to another practice)
        if t.get("contactSrc") == "hubspot" or not t.get("practice") or not (t.get("notesContact") or t.get("notesEmail")):
            continue
        if t.get("notesPractice") and not notes_name_differs(t["notesPractice"], t["practice"]):
            t["contact"], t["email"], t["contactSrc"] = t["notesContact"], t["notesEmail"], "notes"
    for name, prof in out.items():
        if not name.startswith("p_") or not isinstance(prof, dict):
            continue
        ts = mine.get(name[2:], [])
        op = sorted((t for t in ts if t["open"]), key=lambda t: t["due"] or "9999")
        done = sorted((t for t in ts if not t["open"]), key=lambda t: t["completed"] or t["due"] or "", reverse=True)
        prof["tasks"] = [{"t": t["step"] or t["title"], "d": (t["due"] or "")[:10], "o": t["owner"], "s": t["status"] or ("Open" if t["open"] else "Completed"), "x": bool(t["open"]), "p": t["priority"], "f": t["flow"], "i": t["id"], "u": task_url(portals, t["id"]), "c": t.get("contact") or "", "cs": t.get("contactSrc") or ""}
                         for t in (op + done)[:cap]]
    return {"matched": len(used), "total": len(tasks), "routes": {r: sum(1 for v in used.values() if v == r) for r in ROUTES}, "unlinked": [t for t in tasks if t["id"] not in used]}
