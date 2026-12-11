#!/usr/bin/env python3
"""LALU dashboard sync. Usage:
  python3 sync.py plan   [--today YYYY-MM-DD]      list every pull to run, in order, with its parameters filled in
  python3 sync.py status [--today ...]             which pulls are saved in pulls/<date>/
  python3 sync.py save  <name> [path]              copy a saved tool result (default: the newest) to pulls/<date>/<out>
  python3 sync.py paste <name>                     save TSV text read from stdin as pulls/<date>/<out>
  python3 sync.py build  [--today ...]             rebuild every dataset that has its pulls, into out/build_<date>/
  python3 sync.py verify [--today ...]             cross-checks and the controls from the control pulls
  python3 sync.py publish-list [--today ...]       datasets whose content differs from the published copy (the upload list)
  python3 sync.py apply  [--today ...]             copy the built datasets over the published copy (backup kept) so the page tests run on them
  python3 sync.py docs --blobs F --live DIR [--versions V]   dataset records and the write_db batch from the uploaded blob ids (V = {name: version} from the read_db list)
  python3 sync.py selftest                         replay the 19 Nov 2026 pulls and require the published datasets back (also: python3 tests_aggregates.py)
Everything is UK time. Rules live in dq.py, build_deals.py, apply_leads.py and in this file; queries live in queries.sql."""
import sys, os, re, json, glob, shutil, collections, datetime
from datetime import date, timedelta
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import settings as ST   # all paths come from settings.py (DS_WORKDIR)
import leads as L, dq as DQ, deals as D, build_deals as BD, apply_leads as AL
ASSETS = ST.ASSETS   # the published copy of every dataset (kept in step by publish)

# ---------------------------------------------------------------- queries and parameters
def parse_queries(path=os.path.join(HERE, 'queries.sql')):
    q = collections.OrderedDict(); cur = None
    for ln in open(path, encoding='utf-8').read().split('\n'):
        m = re.match(r'-- name: (\S+) \| kind: (\S+) \| order: (\d+) \| out: (\S+)(?: \| note: (.*))?$', ln)
        if m: cur = m.group(1); q[cur] = dict(name=cur, kind=m.group(2), order=int(m.group(3)), out=m.group(4), note=m.group(5) or '', sql=''); continue
        if cur and ln.strip() and not ln.startswith('--') : q[cur]['sql'] = (q[cur]['sql'] + ' ' + ln.strip()).strip()
    return q
def months_back(d, n):
    y, m = d.year, d.month - n
    while m < 1: m += 12; y -= 1
    return date(y, m, 1)
FY_START_MONTH = 10   # the financial year runs October to September
def last_fy(today):
    """{'fy_from', 'fy_to'}: the financial year before the current one (fy_to is the day the current one starts), worked out from the date."""
    y = today.year if today.month >= FY_START_MONTH else today.year - 1
    return {'fy_from': '%04d-%02d-01' % (y - 1, FY_START_MONTH), 'fy_to': '%04d-%02d-01' % (y, FY_START_MONTH)}
def params(today, last_sync=None):
    last = last_sync or today - timedelta(days=1)
    return {'today': today.isoformat(), 'watermark': (last - timedelta(days=1)).isoformat(), 'window': (today - timedelta(days=24)).isoformat(),
            'day_from': (today - timedelta(days=4)).isoformat(), 'month_from': months_back(today, 2).isoformat(), 'eng_from': months_back(today, 9).isoformat(),
            'month_start': today.replace(day=1).isoformat(), **last_fy(today)}
def fill(sql, p): return re.sub(r'\{\{(\w+)\}\}', lambda m: p.get(m.group(1), m.group(0)), sql)
def pdir(today): d = os.path.join(ST.PULLS, today.isoformat()); os.makedirs(d, exist_ok=True); return d
def last_sync_date():
    try:
        r = json.load(open(ASSETS + 'sync_runs.json')); return date.fromisoformat(r[-1]['at'][:10])
    except Exception: return None

# ---------------------------------------------------------------- readers
def read_tsv(path):
    """HubSpot dataset text -> list of rows (lists of strings), header dropped. Skips blank and 'Showing ...' lines."""
    out = []; lines = [l.rstrip('\n') for l in open(path, encoding='utf-8')]
    for ln in lines[1:]:
        if not ln.strip() or ln.startswith('Showing') or ln.startswith('Dataset TSV'): continue
        out.append(ln.split('\t'))
    return out
def code(s):
    m = re.search(r'\(([^()]*)\)\s*$', s or ''); return m.group(1) if m else (s or '')
def ms_to_days(s):
    m = re.search(r'\((\d+) ms\)', s or ''); return round(int(m.group(1)) / 86400000, 1) if m else None
def pull_start(path):      # first date a daily pull covers (zero days included)
    rows = [r[0][:10] for r in read_tsv(path) if len(r) >= 2 and re.match(r'\d{4}-\d\d-\d\d', r[0])]
    return min(rows) if rows else '9999-12-31'
def series(path):          # date -> count, non-zero days only
    return {r[0][:10]: int(r[1]) for r in read_tsv(path) if len(r) >= 2 and int(r[1])}
def monthly(path):         # 'YYYY-MM' -> count
    return {r[0][:7]: int(r[1]) for r in read_tsv(path) if len(r) >= 2}
def src_label(s):
    """The raw HubSpot value of a source as the tool prints it: 'Label (value)' -> value; a plain value stays (the tool prints the value alone when label and value are the same)."""
    m = re.search(r'\(([^()]*)\)\s*$', s or '')
    return m.group(1) if m else s
def role_label(s): return 'No job role' if s in ('Unassigned', '', None) else s
LIFE = {'lead': 'New', '2207373534': 'Engaged', 'marketingqualifiedlead': 'Marketing Qualified Lead', '5640141025': 'Prospecting', 'salesqualifiedlead': 'Sales Qualified Lead', 'opportunity': 'Opportunity', 'customer': 'Customer', '4726262995': 'Past Customer', 'other': 'Other', '4025181418': 'Client Services', 'evangelist': 'Evangelist'}

# ---------------------------------------------------------------- builders (each returns {dataset: content})
def keep_in_shards(stored, new):
    """Every deal stays in its stored shard and position; a deal HubSpot no longer has drops out; a deal not stored yet goes on the end of the last shard. stored: {shard letter: [stored rows]}; new: {deal id: row}.
    Returns {shard letter: rows}."""
    res, seen = {}, set()
    for c, old in stored.items():
        res[c] = [new[x['id']] for x in old if x['id'] in new]; seen |= {x['id'] for x in old}
    last = list(stored)[-1]
    res[last] = res[last] + [new[k] for k in new if k not in seen]
    return res
def build_deals(deals_rows):
    out = BD.assemble(deals_rows); res = {'deals_won': out['deals_won'], 'deals_open': out['deals_open'], 'deals_lost': out['deals_lost'], 'deal_rates': out['deal_rates']}
    new = {x['id']: x for x in out['stages']}
    stored = {c: json.load(open(ASSETS + 'deal_stages_%s.json' % c)) for c in 'abcde'}
    for c, rows in keep_in_shards(stored, new).items(): res['deal_stages_' + c] = rows
    return res
def build_deal_lastc(lastc_rows, deals_rows):
    pull = {r['hs_object_id']: r for r in deals_rows}
    def member(r):
        st = D.status(pull[r['hs_object_id']]) if r['hs_object_id'] in pull else 'open'; cd = L.uk(r.get('closedate'))
        return True if st == 'open' else bool(cd) and cd >= '2025-01-01'
    return {'deal_lastc': [{'id': r['hs_object_id'], 'c': L.uk(r['notes_last_contacted'])} for r in lastc_rows if L.uk(r.get('notes_last_contacted')) and member(r)]}
def build_mql_contacts(mql_rows, base):
    """mkt_mql, mql_rows_a/b and mql_stage from the MQL-ever contact rows. base = the stored datasets. Dates are UK dates."""
    cur = {r['hs_object_id']: r for r in mql_rows}
    mm = [dict(r) for r in base['mkt_mql'] if r['id'] in cur]           # a contact missing from HubSpot was merged away
    for r in mm:
        c = cur[r['id']]; r['st'] = LIFE.get(c['lifecyclestage'], c['lifecyclestage'])
        r['eng'] = L.uk(c.get('hs_v2_date_entered_2207373534')) or None; r['new'] = L.uk(c.get('hs_v2_date_entered_lead')) or r.get('new')
    res = {'mkt_mql': mm}
    for key in ('mql_rows_a', 'mql_rows_b'):
        rows = []
        for r in base[key]:
            if r['id'] not in cur: continue
            c = cur[r['id']]; r = dict(r); r['stage'] = LIFE.get(c['lifecyclestage'], c['lifecyclestage'])
            for k, p in (('mql', 'hs_v2_date_entered_marketingqualifiedlead'), ('sqlD', 'hs_v2_date_entered_salesqualifiedlead'), ('oppD', 'hs_v2_date_entered_opportunity'), ('custD', 'hs_v2_date_entered_customer')): r[k] = L.uk(c.get(p))
            rows.append(r)
        res[key] = rows
    cnt = collections.Counter((L.uk(r.get('hs_v2_date_entered_marketingqualifiedlead'))[:7], LIFE.get(r['lifecyclestage'], r['lifecyclestage'])) for r in mql_rows)
    res['mql_stage'] = [{'month': k[0], 'lifecyclestage': k[1], 'count': v} for k, v in sorted(cnt.items())]
    res['_merged_away'] = [r['id'] for r in base['mkt_mql'] if r['id'] not in cur]; res['_new_mql'] = [i for i in cur if i not in {r['id'] for r in base['mkt_mql']}]
    if res['_new_mql']:   # contacts that reached MQL since the last sync: rows from the contact snapshot (mql_new.py)
        import mql_new
        mk, rw = mql_new.build(res['_new_mql'], LIFE, src_label)
        res['mkt_mql'] = res['mkt_mql'] + mk; res['mql_rows_b'] = res['mql_rows_b'] + rw
    return res
def build_sqo(sqo_rows):
    out = []
    for r in sqo_rows:
        s = src_label(r.get('source_category') or 'Other'); ro = r.get('job_role_standardised') or ''; ro = '' if ro in ('Unassigned', '') else ro
        out.append({'id': r['hs_object_id'], 'new': L.uk(r.get('hs_v2_date_entered_lead')), 'sql': L.uk(r.get('hs_v2_date_entered_salesqualifiedlead')), 'opp': L.uk(r.get('hs_v2_date_entered_opportunity')), 'src': s, 'role': ro})
    return {'mkt_sqo': out}
def build_sqldrop(sqo_rows, dq_states, dq_rows, base_cohort):
    mqldq = {r['cid'] for r in dq_rows if r['pipe'] == 'M' and r['stage'] == 'D'}; states = {x['id']: x for x in dq_states}
    pop = [r for r in sqo_rows if r.get('hs_v2_date_entered_marketingqualifiedlead') and r.get('hs_v2_date_entered_salesqualifiedlead') and not r.get('hs_v2_date_entered_opportunity') and not r.get('hs_v2_date_entered_customer') and not r.get('num_associated_deals')]
    c = collections.defaultdict(lambda: [0, 0, 0])
    for r in pop:
        cid = r['hs_object_id']; s = states.get(cid); hasdq = cid in mqldq; atsql = (s['lc'] == 'SQL') if s else r['lifecyclestage'] == 'salesqualifiedlead'; m = L.uk(r.get('createdate'))[:7]
        if atsql and not hasdq: c[m][1] += 1
        else:
            c[m][0] += 1
            if hasdq: c[m][2] += 1
    out = dict(base_cohort); have = [m[0] for m in base_cohort['months']]
    new = sorted(k for k in c if k not in have and k > have[-1])   # a contact created in a month the published table does not have yet (the current month) is a new row, never dropped from the count
    out['months'] = [[m] + list(c.get(m, [0, 0, 0])) for m in have + new]
    return {'cohort_sqldrop': out, '_sqldrop_population': len(pop)}
PIPES = (('M', 'MQL pipeline'), ('R', 'Prospecting pipeline'))   # pipelines whose disqualified leads are shown; the MQL pipeline is the recorded definition
def _dq_summary(res, key):
    c = collections.Counter(x['state'] for x in res)
    counts = {k: c.get(k, 0) for k in ('dropped', 'waiting', 'due', 'overdue', 'held', 'active', 'protected', 'none')}; counts['total'] = len(res)
    order = {'overdue': 0, 'due': 1, 'held': 2, 'waiting': 2, 'active': 3}
    keep = [x for x in res if x['state'] in order]
    exc = [dict({k: x.get(k) for k in ('id', 'name', 'co', 'lc', 'state', 'dq', 'reason', 'due', 'late', 'dated')}, pipe=key) for x in keep]
    return counts, exc, order
def build_dq(dq_path, today):
    rows = DQ.load(dq_path); res = DQ.classify(rows, today)          # MQL pipeline: the headline definition
    cf = dq_path.replace('dq_pull', 'dq_cdate').replace('.tsv', '.json'); cmap = json.load(open(cf)) if os.path.exists(cf) else None   # contact-level latest disqualified lead date, the date the Breeze workflow reads
    counts, _, order = _dq_summary(res, 'M'); pipes = []; exc = []
    for key, name in PIPES:
        r = res if key == 'M' else DQ.classify(rows, today, {key}); c, e, _ = _dq_summary(r, key)
        pipes.append({'key': key, 'name': name, 'counts': c}); exc += e
    if cmap is not None:
        for x in exc: x['wf'] = 'open' if x['state'] == 'active' else ('yes' if cmap.get(x['id']) else 'nodate')   # can the workflow see this contact: needs a date on the contact record and no open lead
    exc.sort(key=lambda x: (order[x['state']], x['due'] if x['state'] != 'overdue' else '', -x['late'], x['pipe']))
    hist = json.load(open(ASSETS + 'dq_history.json')); hist = [h for h in hist if h['date'] != today.isoformat()] + [{'date': today.isoformat(), **{k: counts[k] for k in ('dropped', 'waiting', 'held', 'overdue', 'active', 'none', 'total')}}]
    return {'dq_dropoff': {'asof': today.isoformat(), 'wait': 56, 'counts': counts, 'pipes': pipes, 'exceptions': exc}, 'dq_history': hist, '_dq_states': res, '_dq_rows': rows}
def replace_window(rows, lo, hi, new):
    """rows = [[date, n], ...]; replace the lo..hi window with new {date: n}."""
    return sorted([x for x in rows if not lo <= x[0] <= hi] + [[a, b] for a, b in new.items()], key=lambda x: x[0])
def build_daily(base, p):
    d = json.loads(json.dumps(base)); w = p['window']; today = p['today']
    for key, name in (('new', 'c_daily_new'), ('engaged', 'c_daily_engaged'), ('mql', 'c_daily_mql')):
        f = os.path.join(p['_dir'], name + '.tsv')
        if os.path.exists(f): d[key] = replace_window(d[key], min(w, pull_start(f)), today, series(f))   # replace exactly the dates the pull covers, so a rebuild never adds a day twice
    return {'mkt_daily': d}
def build_stage(p):
    t = os.path.join(p['_dir'], 'c_stage_totals.tsv'); dl = os.path.join(p['_dir'], 'c_stage_deliverable.tsv')
    if not (os.path.exists(t) and os.path.exists(dl)): return {}
    names = {'lead': 'New', '2207373534': 'Engaged', 'marketingqualifiedlead': 'MQL', 'salesqualifiedlead': 'SQL', 'opportunity': 'Opportunity'}
    n = {code(r[0]): (int(r[1]), ms_to_days(r[2])) for r in read_tsv(t)}; d = {code(r[0]): int(r[1]) for r in read_tsv(dl)}
    return {'mkt_stage': [{'stage': names[k], 'n': n[k][0], 'nd': d[k], 'days': n[k][1]} for k in names if k in n]}

def grouped(path, keymap=lambda x: x, skip_zero=True):
    """'month or day, key, count' rows -> {period: {key: count}} (zero rows skipped)"""
    out = collections.defaultdict(dict)
    for r in read_tsv(path):
        if len(r) >= 3 and (int(r[2]) or not skip_zero): out[r[0][:7] if len(r[0].strip()) and r[0][4:5] == '-' and '|' not in r[0] else r[0]][keymap(r[1])] = int(r[2])
    return out
def grouped_days(path, keymap=lambda x: x):
    out = collections.defaultdict(dict)
    for r in read_tsv(path):
        if len(r) >= 3 and int(r[2]): out[r[0][:10]][keymap(r[1])] = int(r[2])
    return out
def grouped_months(path, keymap=lambda x: x):
    out = collections.defaultdict(dict)
    for r in read_tsv(path):
        if len(r) >= 3 and int(r[2]): out[r[0][:7]][keymap(r[1])] = int(r[2])
    return out
def swap_periods(rows, new, lo, n=7):
    """rows = [[period, key, count]]; replace every period >= lo (compared on its first n characters) by `new` {period: {key: count}}"""
    keep = [x for x in rows if x[0][:n] < lo[:n]]
    return keep + [[p, k, c] for p, d in sorted(new.items()) if p[:n] >= lo[:n] for k, c in d.items()]
def months_between(lo, hi):
    """'YYYY-MM' from lo to hi inclusive."""
    y, m = int(lo[:4]), int(lo[5:7]); out = []
    while '%04d-%02d' % (y, m) <= hi:
        out.append('%04d-%02d' % (y, m)); m += 1
        if m > 12: y, m = y + 1, 1
    return out
def build_cohort(base, p):
    d = p['_dir']; f = lambda n: os.path.join(d, n); need = ['k_N', 'k_E', 'k_M', 'k_EM', 'k_Nd', 'k_Ed', 'k_Md', 'k_EMd']
    if not all(os.path.exists(f(n + '.tsv')) for n in need): return {}
    S = {n[2:]: monthly(f(n + '.tsv')) for n in need}; keys = ['N', 'E', 'M', 'EM', 'Nd', 'Ed', 'Md', 'EMd']
    coh = json.loads(json.dumps(base['mkt_cohort'])); months = sorted(set(S['N']) | {m[0] for m in coh['months']} | {p['today'][:7]})   # the current month always has a row, even before anyone has entered New in it
    coh['months'] = [[m] + [S[k].get(m, 0) for k in keys] for m in months]
    if os.path.exists(f('c_daily_new.tsv')) and os.path.exists(f('k_Nd_daily.tsv')):
        n, nd = series(f('c_daily_new.tsv')), series(f('k_Nd_daily.tsv')); old = {r[0]: r for r in coh['days']}
        for day in sorted(set(n) | set(nd)):
            r = old.get(day, [day, 0, 0, 0, 0, 0, 0, 0, 0]); r = list(r); r[1] = n.get(day, 0); r[5] = nd.get(day, 0); old[day] = r   # E, M and EM by day are kept: they are zero for a new day
        coh['days'] = [old[k] for k in sorted(old)]
    coh['asof'] = p['today']; return {'mkt_cohort': coh}
def build_deal_cohort(base, p):
    d = p['_dir']; f = lambda n: os.path.join(d, n)
    if not all(os.path.exists(f(n + '.tsv')) for n in ('dc_linked', 'dc_won', 'dc_lost', 'dc_dq')): return {}
    S = [monthly(f(n + '.tsv')) for n in ('dc_linked', 'dc_won', 'dc_lost', 'dc_dq')]; dc = json.loads(json.dumps(base['deal_cohort']))
    lo = p['month_from'][:7]; rows = {r[0]: r for r in dc['months']}
    for m in months_between(lo, p['today'][:7]): rows[m] = [m] + [S[i].get(m, 0) for i in range(4)]   # every month from the window start to this one has a row
    dc['months'] = [rows[k] for k in sorted(rows)]; dc['asof'] = p['today']; return {'deal_cohort': dc}
def build_breakdowns(base, p):
    d = p['_dir']; f = lambda n: os.path.join(d, n); out = {}; have = os.path.exists
    for ds, new_src, eng_src, new_d, eng_d, km in (('mkt_chan', 'b_new_src', 'b_eng_src', 'b_new_src_d', 'b_eng_src_d', src_label), ('mkt_role', 'b_new_role', 'b_eng_role', 'b_new_role_d', 'b_eng_role_d', role_label)):
        b = json.loads(json.dumps(base[ds])); changed = False
        if have(f(new_src + '.tsv')): b['new'] = swap_periods(b['new'], grouped_months(f(new_src + '.tsv'), km), p['month_from']); changed = True
        if have(f(eng_src + '.tsv')): b['engaged'] = swap_periods(b['engaged'], grouped_months(f(eng_src + '.tsv'), km), p['eng_from']); changed = True
        if changed: out[ds] = b
        dd = json.loads(json.dumps(base[ds + '_d'])); ch2 = False
        if have(f(new_d + '.tsv')): dd['new'] = swap_periods(dd['new'], grouped_days(f(new_d + '.tsv'), km), p['day_from'], 10); ch2 = True
        if have(f(eng_d + '.tsv')): dd['engaged'] = swap_periods(dd['engaged'], grouped_days(f(eng_d + '.tsv'), km), p['day_from'], 10); ch2 = True
        if ch2: dd['to'] = p['today']; out[ds + '_d'] = dd
    return out
def build_funnel(base, p):
    d = p['_dir']; f = lambda n: os.path.join(d, n); have = os.path.exists; out = {}
    m = json.loads(json.dumps(base['mkt_fnl'])); ch = False
    for key, name, km in (('es', 'f_es', src_label), ('er', 'f_er', role_label), ('nr', 'f_nr', role_label), ('er2', 'f_er2', role_label)):
        if have(f(name + '.tsv')): m[key] = swap_periods(m[key], grouped_months(f(name + '.tsv'), km), p['month_from']); ch = True
    if ch: out['mkt_fnl'] = m
    if have(f('f_nr_d.tsv')):
        dd = json.loads(json.dumps(base['mkt_fnl_d'])); dd['nr'] = swap_periods(dd['nr'], grouped_days(f('f_nr_d.tsv'), role_label), p['window'], 10); dd['to'] = p['today']; out['mkt_fnl_d'] = dd
    return out
def build_cust_src(base, p):
    f = os.path.join(p['_dir'], 's_cust_src.tsv')
    if not os.path.exists(f): return {}
    new = grouped_months(f, lambda s: re.sub(r'\s*\([^()]*\)\s*$', '', s)); lo = p['month_from'][:7]
    rows = [r for r in base['cust_src'] if r['month'] < lo] + [{'month': m, 'hs_analytics_source': k, 'count': c} for m, dd in sorted(new.items()) if m >= lo for k, c in dd.items()]
    return {'cust_src': rows}

# ---------------------------------------------------------------- commands
def cmd_plan(a):
    today = date.fromisoformat(a.get('today', date.today().isoformat())); p = params(today, last_sync_date()); q = parse_queries(); print('parameters:', json.dumps({k: v for k, v in p.items()}))
    for x in sorted(q.values(), key=lambda x: x['order']): print('\n[%d] %s  (%s -> pulls/%s/%s)%s\n%s' % (x['order'], x['name'], x['kind'], today, x['out'], ('  NOTE: ' + x['note']) if x['note'] else '', fill(x['sql'], p)))
def cmd_status(a):
    today = date.fromisoformat(a.get('today', date.today().isoformat())); q = parse_queries(); d = pdir(today)
    have = [x for x in q.values() if os.path.exists(os.path.join(d, x['out']))]; miss = [x for x in q.values() if x not in have]
    print('%d of %d pulls saved for %s' % (len(have), len(q), today)); print('missing:', ', '.join(x['name'] for x in sorted(miss, key=lambda x: x['order'])))
def cmd_save(a, paste=False):
    today = date.fromisoformat(a.get('today', date.today().isoformat())); q = parse_queries(); name = a['_args'][0]; x = q[name]; dst = os.path.join(pdir(today), x['out'])
    if paste: open(dst, 'w', encoding='utf-8').write(sys.stdin.read())
    else:
        src = a['_args'][1] if len(a['_args']) > 1 else sorted(glob.glob(ST.TOOL_RESULTS + '*query_crm_data*.json'), key=os.path.getmtime)[-1]; shutil.copy(src, dst)
    print('saved', dst)

def table(path):
    """HubSpot dataset text -> (headers, rows) with the currency-code columns dropped."""
    lines = [l.rstrip('\n') for l in open(path, encoding='utf-8') if l.strip() and not l.startswith('Showing') and not l.startswith('Dataset TSV')]
    h = lines[0].split('\t'); keep = [i for i, x in enumerate(h) if 'currency_code' not in x]
    return [h[i] for i in keep], [[r.split('\t')[i] for i in keep] for r in lines[1:]]
def cnt(path):
    t = open(path, encoding='utf-8').read(); m = re.search(r'total count is (\d+)', t)
    return int(m.group(1)) if m else int(table(path)[1][0][0])
def val(path, key, nth=0):
    """the value in the column whose header contains `key`, from row nth"""
    h, rows = table(path)
    for i, x in enumerate(h):
        if key in x: return float(rows[nth][i])
    raise KeyError(key)
PIPE_KEY = {'default': 'sales', '2298660077': 'conv', '3784347852': 'renew'}
STRAT_CLOSED = ('5777377501', '5772015818', '5777377500')   # Strategic stages that are not open: Re-engage, Lost, Progressed to Sales (the last was missing: a lead there was counted open)
def controls_from_pulls(d):
    """HubSpot's own totals, taken from the saved control pulls. Returns {control key: value} for the pulls that exist."""
    f = lambda n: os.path.join(d, n); have = os.path.exists; c = {}
    if have(f('ctl_sql_nodeal.tsv')): c['sql_nodeal'] = cnt(f('ctl_sql_nodeal.tsv'))
    if have(f('ctl_won_by_pipeline.tsv')):
        h, rows = table(f('ctl_won_by_pipeline.tsv')); c['deals_won'] = sum(int(r[1]) for r in rows); c['won_value_all'] = round(sum(float(r[2]) for r in rows), 2)
        for r in rows: c['won_pum_' + PIPE_KEY[code(r[0])]] = int(float(r[3]))
        c['won_pum_all'] = sum(int(float(r[3])) for r in rows)
    if have(f('ctl_won_sums.tsv')):
        p = f('ctl_won_sums.tsv'); c['won_aacv'] = round(val(p, '[hs_acv]'), 2); c['won_smrr'] = round(val(p, '[standard_mrr]'), 2); c['won_amrr'] = round(val(p, '[actual_mrr_agreed_new]'), 2)
    if have(f('ctl_open_by_pipeline.tsv')):
        h, rows = table(f('ctl_open_by_pipeline.tsv')); c['deals_open'] = sum(int(r[1]) for r in rows)
        for r in rows:
            k = PIPE_KEY[code(r[0])]
            if k == 'sales': c['deals_open_sales'] = int(r[1]); c['open_value_sales'] = round(float(r[2]), 2)
            if k == 'renew': c['open_value_renew'] = round(float(r[2]), 2)
    if have(f('ctl_open_pum.tsv')):
        for r in table(f('ctl_open_pum.tsv'))[1]: c['open_pum_' + PIPE_KEY[code(r[0])]] = int(float(r[2]))
    if have(f('ctl_lost_by_stage.tsv')): c['deals_lost'] = sum(int(r[2]) for r in table(f('ctl_lost_by_stage.tsv'))[1])
    if have(f('ctl_fy.tsv')):
        p = f('ctl_fy.tsv'); n = val(p, '[count]'); w = val(p, 'then 1 else 0 [SUM|total_of_if_hs_is_closed_won___true_then_1'); l = val(p, 'hs_is_closed_won___false_then_1'); pum = val(p, 'then_contracted_patient_list_size')
        c.update({'fy_opps': int(n), 'fy_won': int(w), 'fy_rate': w / (w + l), 'fy_avg': pum / w})
    if have(f('ctl_lead_stages.tsv')):
        key = {'new-stage-id': 'lead_new', 'attempting-stage-id': 'lead_attempting', 'connected-stage-id': 'lead_connected', '2218634480': 'lead_dcs', '4992794873': 'lead_dcc', 'qualified-stage-id': 'lead_qualified', 'unqualified-stage-id': 'lead_disq'}
        rows = table(f('ctl_lead_stages.tsv'))[1]
        for r in rows:
            k = key.get(code(r[0]))
            c[k or 'lead_unknown_' + code(r[0])] = int(r[1])   # a stage not listed above is kept under its own key, never dropped
        c['lead_total'] = sum(int(r[1]) for r in rows)
    if have(f('ctl_lead_qual_month.tsv')): c['lead_qual_nov'] = cnt(f('ctl_lead_qual_month.tsv'))
    if have(f('ctl_strat_stages.tsv')):
        rows = table(f('ctl_strat_stages.tsv'))[1]; c['strat_total'] = sum(int(r[1]) for r in rows); c['strat_open'] = sum(int(r[1]) for r in rows if code(r[0]) not in STRAT_CLOSED)
    if have(f('c_stage_totals.tsv')) and have(f('c_stage_deliverable.tsv')):
        nm = {'lead': 'new', '2207373534': 'eng', 'marketingqualifiedlead': 'mql', 'salesqualifiedlead': 'sql', 'opportunity': 'opp'}
        for r in table(f('c_stage_totals.tsv'))[1]:
            k = nm[code(r[0])]; c['stage_' + k] = int(r[1])
            if k in ('new', 'eng', 'mql'): c['contacts_' + k] = int(r[1])
            if k == 'mql': c['contacts_mql_table'] = int(r[1])
        for r in table(f('c_stage_deliverable.tsv'))[1]: c['stage_%s_d' % nm[code(r[0])]] = int(r[1])
    if have(f('ctl_contact_ever.tsv')):
        p = f('ctl_contact_ever.tsv'); c['contacts_mql_ever'] = int(val(p, 'marketingqualifiedlead')); c['sqo_sql'] = int(val(p, 'salesqualifiedlead')); c['sqo_opp'] = int(val(p, 'opportunity'))
    if have(f('ctl_sqldrop_pop.tsv')): c['coh_sqlnodeal'] = cnt(f('ctl_sqldrop_pop.tsv'))
    if have(f('ctl_sqldrop_dq.tsv')): c['coh_sqldq'] = cnt(f('ctl_sqldrop_dq.tsv'))
    for n, k in (('ctl_f_e', ['fnl_e_src', 'fnl_e_role']), ('ctl_f_ni_n', ['fnl_ni_n']), ('ctl_f_ni_e', ['fnl_ni_e'])):
        if have(f(n + '.tsv')):
            for kk in k: c[kk] = cnt(f(n + '.tsv'))
    if have(f('ctl_pum_by_stage.tsv')):
        c.update(pum_controls_from_pull(f('ctl_pum_by_stage.tsv'), json.load(open(ASSETS + 'pum_models.json'))))   # worked out in code from the unfiltered pull
    return c
def cmd_apply(a):
    """copy the built datasets over the published copy (a backup is kept) so the page tests run on them"""
    today = date.fromisoformat(a.get('today', date.today().isoformat())); od = os.path.join(ST.OUT, 'build_' + today.isoformat()); bk = os.path.join(ST.OUT, 'backup_apply_' + today.isoformat()); os.makedirs(bk, exist_ok=True)
    for f in glob.glob(od + '/*.json'):
        n = os.path.basename(f)
        if n.startswith('_'): continue
        if os.path.exists(ASSETS + n): shutil.copy(ASSETS + n, os.path.join(bk, n))
        shutil.copy(f, ASSETS + n); os.makedirs(ST.STAGING, exist_ok=True); shutil.copy(f, ST.STAGING + n)
    print('applied to the published copy; backup in', bk)
def cmd_verify(a):
    import subprocess
    today = date.fromisoformat(a.get('today', date.today().isoformat())); d = pdir(today); ctl = controls_from_pulls(d); rc = json.load(open(ASSETS + 'recon.json')); ch = []
    for row in rc['checks']:
        if row[0] in ctl and ctl[row[0]] != row[3] and not (isinstance(ctl[row[0]], float) and abs(ctl[row[0]] - row[3]) < 1e-6): ch.append((row[0], row[3], ctl[row[0]])); row[3] = ctl[row[0]]
    rc['asof'] = today.isoformat()   # the Reconciliation page prints this date as the pull date
    json.dump(rc, open(ASSETS + 'recon.json', 'w'), ensure_ascii=False, separators=(',', ':')); os.makedirs(ST.STAGING, exist_ok=True); shutil.copy(ASSETS + 'recon.json', ST.STAGING + 'recon.json')
    print('%d controls taken from the pulls, %d changed:' % (len(ctl), len(ch))); [print('  %-18s %s -> %s' % x) for x in ch]
    js = "const run=require('./harness.js'); const r=run({tab:'recon'},'recon'); console.log(r.text('#tbl-hsrecon').slice(0,110)); r.close();"
    if not ST.PAGE_TEST_DIR: print('page test skipped (set DS_PAGE_TEST_DIR to the folder with harness.js)'); return
    out = subprocess.run(['node', '-e', js], cwd=ST.PAGE_TEST_DIR, capture_output=True, text=True); print(out.stdout.strip().splitlines()[-1] if out.stdout.strip() else out.stderr[-300:])
def cmd_docs(a):
    """build the dataset records and the write_db batch from the uploaded blob ids.
    --blobs out/blobs_<date>.json is {dataset: blob id} (copy each id from the upload result); --live is the folder of the newest `read_db list` of datasets (for versions and titles)."""
    today = a.get('today', date.today().isoformat()); blobs = json.load(open(a['blobs'])); live = a['live']; versions = json.load(open(a['versions'])) if a.get('versions') else {}; dbdir = os.path.join(ST.WORKDIR, 'db') + os.sep; now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'); w = []
    for n, b in blobs.items():
        src = os.path.join(live, n + '.json'); isnew = not os.path.exists(src)
        doc = json.load(open(src)) if not isnew else {'description': n, 'fixed': True, 'title': n, 'source': {'format': 'json', 'kind': 'file', 'name': n + '.json', 'url': ''}}
        doc = doc.get('data', doc); ver = versions.get(n)
        doc['source']['url'] = '/_blob/' + b; doc['edit'] = {'via': 'claude', 'at': now}; doc['updated'] = {'at': now, 'by': 'Claude (sync)'}
        if doc.get('description'): doc['description'] = re.sub(r'\b\d{1,2} (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) 20\d\d', '%d %s %s' % (int(today[8:10]), ('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec').split()[int(today[5:7]) - 1], today[:4]), doc['description'])   # the date in a description follows the run date
        json.dump(doc, open(dbdir + 'ds_' + n + '.json', 'w'), ensure_ascii=False, separators=(',', ':'))
        e = {'collection': 'datasets', 'doc_id': n, 'file_path': dbdir + 'ds_' + n + '.json', 'op': 'set'}
        if ver: e['if_version'] = ver
        elif not isnew: print('WARNING: no version for', n, '- give --versions {name: version} from the read_db list so a concurrent edit is not overwritten')
        w.append(e)
    out = os.path.join(ST.OUT, 'batch_%s.json' % today); json.dump(w, open(out, 'w')); print('%d records built; batch list in %s' % (len(w), out)); print(json.dumps(w))
def load_base(src=ASSETS):
    names = ['mkt_cohort', 'deal_cohort', 'mkt_chan', 'mkt_role', 'mkt_chan_d', 'mkt_role_d', 'mkt_fnl', 'mkt_fnl_d', 'cust_src', 'mkt_mql', 'mql_rows_a', 'mql_rows_b', 'mql_leads_a', 'mql_leads_b', 'lead_rows_a', 'lead_rows_b', 'lead_labels', 'strat_leads', 'opp_src', 'cohort_sqldrop', 'mkt_daily']
    return {n: json.load(open(os.path.join(src, n + '.json'))) for n in names}
def run_build(today, base=None, d=None, only=None):
    """Rebuild every dataset whose pulls are saved. Returns (datasets, notes)."""
    p = params(today, last_sync_date()); d = d or pdir(today); p['_dir'] = d; base = base or load_base(); out = {}; notes = []
    f = lambda n: os.path.join(d, n); have = os.path.exists
    if have(f('dq_full.tsv')):
        r = build_dq(f('dq_full.tsv'), today); st, rows = r.pop('_dq_states'), r.pop('_dq_rows'); out.update(r)
    else: st = rows = None; notes.append('dq_full.tsv not saved: drop-off not rebuilt')
    deals_rows = None
    if have(f('deals_full.json')):
        deals_rows = L.load(f('deals_full.json')) if not f('deals_full.json').endswith('.pull.json') else None
        out.update(build_deals(deals_rows))
    else: notes.append('deals_full.json not saved: deals not rebuilt')
    if deals_rows and have(f('deal_lastc.json')): out.update(build_deal_lastc(L.load(f('deal_lastc.json')), deals_rows))
    if have(f('leads_changed.json')):
        strat = AL.parse_header_tsv(f('strat_pull.tsv')) if have(f('strat_pull.tsv')) else None
        enrich = json.load(open(f('lead_enrich.json'))) if have(f('lead_enrich.json')) else None
        dele = json.load(open(f('lead_deleted.json'))) if have(f('lead_deleted.json')) else None
        res, rep = AL.apply_changed(L.load(f('leads_changed.json')), base, strat, enrich, months_opp=sorted({x['month'] for x in base['opp_src']} | {p['today'][:7]}), deleted=dele); out.update(res); notes.append('leads: ' + json.dumps({k: (len(v) if isinstance(v, (list, dict, set, tuple)) else v) for k, v in rep.items() if v}, ensure_ascii=False))   # counts only: names and ids stay out of the log
    else: notes.append('leads_changed.json not saved: leads not rebuilt')
    if have(f('c_mql_p1.json')) and have(f('c_mql_p2.json')):
        res = build_mql_contacts(L.load(f('c_mql_p1.json')) + L.load(f('c_mql_p2.json')), base); notes.append('MQL contacts: merged away %d, new %d' % (len(res.pop('_merged_away')), len(res.pop('_new_mql')))); out.update(res)
    if have(f('c_sqo.json')):
        sq = L.load(f('c_sqo.json')); out.update(build_sqo(sq))
        if st is not None:
            r = build_sqldrop(sq, st, rows, base['cohort_sqldrop']); notes.append('SQL cohort population %d' % r.pop('_sqldrop_population')); out.update(r)
    if any(have(f(n)) for n in ('c_daily_new.tsv', 'c_daily_engaged.tsv', 'c_daily_mql.tsv')): out.update(build_daily(base['mkt_daily'], p))
    out.update(build_stage(p)); out.update(build_cohort(base, p)); out.update(build_deal_cohort(base, p)); out.update(build_breakdowns(base, p)); out.update(build_funnel(base, p)); out.update(build_cust_src(base, p))
    return out, notes
def same(a, b): return json.loads(json.dumps(a)) == json.loads(json.dumps(b))   # compare values, so 0 and 0.0 are equal
def cmd_build(a):
    today = date.fromisoformat(a.get('today', date.today().isoformat())); out, notes = run_build(today); od = os.path.join(ST.OUT, 'build_' + today.isoformat()); os.makedirs(od, exist_ok=True)
    for n, v in out.items(): json.dump(v, open(os.path.join(od, n + '.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    print('built %d datasets into %s' % (len(out), od)); [print(' -', x) for x in notes]
def cmd_publish_list(a):
    today = date.fromisoformat(a.get('today', date.today().isoformat())); od = os.path.join(ST.OUT, 'build_' + today.isoformat()); ch = []
    for f in sorted(glob.glob(od + '/*.json')):
        n = os.path.basename(f)[:-5]; pub = os.path.join(ASSETS, n + '.json')
        if not os.path.exists(pub) or not same(json.load(open(f)), json.load(open(pub))): ch.append(n)
    print('%d datasets differ from the published copy (upload these):' % len(ch), ', '.join(ch)); json.dump(ch, open(os.path.join(od, '_upload_list.json'), 'w'))
def selftest():
    """Replay the 19 Nov 2026 pulls against the pre-sync datasets and require the published datasets back."""
    today = date(2026, 11, 19); d = os.path.join(ST.PULLS, 'selftest_2026-11-19'); BK = os.path.join(ST.OUT, 'backup_pre_full19'); base = load_base(BK)
    out = {}; fails = 0
    def chk(name, new, old=None, restrict=None):
        nonlocal fails; old = old if old is not None else json.load(open(ASSETS + name + '.json'))
        if restrict: new, old = restrict(new), restrict(old)
        ok = same(new, old); fails += (not ok); print('  %-16s %s' % (name, 'identical to the published copy' if ok else 'DIFFERENT')); return ok
    print('dq, deals, leads, contacts replay from the saved pulls:')
    r = build_dq(os.path.join(ST.DATA, 'dq_pull_2026-11-19.tsv'), today); r.pop('_dq_states'); r.pop('_dq_rows')
    for n in ('dq_dropoff', 'dq_history'): chk(n, r[n])
    deals_rows = json.load(open(os.path.join(ST.DATA, 'deals_pull_2026-11-19.json'))); res = build_deals(deals_rows)
    # the stored shards are the published ones, so rebuild against the pre-sync shards
    global ASSETS; keep = ASSETS; ASSETS = BK + '/'; res = build_deals(deals_rows); ASSETS = keep
    for n in ('deals_won', 'deals_open', 'deals_lost', 'deal_rates', 'deal_stages_a', 'deal_stages_b', 'deal_stages_c', 'deal_stages_d', 'deal_stages_e'): chk(n, res[n])
    lc = json.load(open(os.path.join(ST.DATA, 'deal_lastc_2026-11-19.json'))); chk('deal_lastc', build_deal_lastc(lc, deals_rows)['deal_lastc'])
    enrich = {'1453956744412': {'camp': 'No campaign recorded', 'lc': 'Import', 'ld': 'Oscar Data', 'fc': 'Import', 'fd': 'Oscar Data', 'jr': 'Practice / business manager', 'cid': '267159699679'}}
    strat = AL.parse_header_tsv(os.path.join(ST.DATA, 'strat_pull_2026-11-19.tsv')) if os.path.exists(os.path.join(ST.DATA, 'strat_pull_2026-11-19.tsv')) else None
    lr, rep = AL.apply_changed(json.load(open(os.path.join(ST.DATA, 'leads_changed_2026-11-19.json'))), base, strat, enrich)
    for n in ('mql_leads_a', 'mql_leads_b', 'lead_rows_a', 'lead_rows_b', 'lead_labels', 'leads', 'leads_nopum', 'opp_src') + (('strat_leads',) if strat else ()): chk(n, lr[n])
    if not strat: print('  strat_leads      skipped (data/strat_pull_2026-11-19.tsv not saved)')
    mq = build_mql_contacts(json.load(open(os.path.join(ST.DATA, 'mql_ever_2026-11-19.json'))), base)
    for n in ('mkt_mql', 'mql_rows_a', 'mql_rows_b', 'mql_stage'): chk(n, mq[n])
    sq = json.load(open(os.path.join(ST.DATA, 'sqo_2026-11-19.json'))); chk('mkt_sqo', build_sqo(sq)['mkt_sqo'])
    dr = DQ.load(os.path.join(ST.DATA, 'dq_pull_2026-11-19.tsv')); stt = DQ.classify(dr, today); chk('cohort_sqldrop', build_sqldrop(sq, stt, dr, base['cohort_sqldrop'])['cohort_sqldrop'], restrict=lambda x: x['months'])

    print('controls read from saved control pulls:')
    fx = os.path.join(ST.PULLS, 'selftest_2026-11-19'); ctl = controls_from_pulls(fx); rc = {r[0]: r[3] for r in json.load(open(ASSETS + 'recon.json'))['checks']}
    bad = {k: (v, rc.get(k)) for k, v in ctl.items() if k in rc and not (v == rc[k] or (isinstance(v, float) and abs(v - rc[k]) < 1e-6))}
    print('  %d controls parsed from the fixtures; differences from the published controls: %s' % (len(ctl), bad or 'none')); fails += len(bad)
    print('%d failures' % fails); return fails
def main():
    argv = sys.argv[1:]
    if not argv: print(__doc__); return
    cmd = argv[0]; a = {'_args': []}; i = 1
    while i < len(argv):
        if argv[i].startswith('--'): a[argv[i][2:]] = argv[i + 1]; i += 2
        else: a['_args'].append(argv[i]); i += 1
    {'plan': cmd_plan, 'status': cmd_status, 'save': cmd_save, 'paste': lambda a: cmd_save(a, True), 'build': cmd_build, 'publish-list': cmd_publish_list, 'apply': cmd_apply, 'verify': cmd_verify, 'docs': cmd_docs}.get(cmd, lambda a: (selftest() if cmd == 'selftest' else print(__doc__)))(a)


# ---- PuM by product: built from the saved pull, never typed in -------------------------------------------
PUM_RULE_EXCLUDED = ('Opportunity', 'Past Customer')   # lifecycle stages that are not counted as customers
def _tsv(path):
    rows = [l.rstrip('\n').split('\t') for l in open(path, encoding='utf-8') if l.strip()]
    return rows[0], rows[1:]
def build_pum_models(pull_path, old):
    """pum_models from the saved s_pum_models pull (one row per Commercial Model, already filtered by the query).
    n and pum come straight from the pull. cpum (contracted size, from closed-won deals) and cn are kept from the stored
    record only where the pull still agrees on the model; a model that changed needs its contracted size re-read, so say so."""
    head, rows = _tsv(pull_path); got = {r[0]: (int(r[1]), int(float(r[2]))) for r in rows}; out = []
    for o in old:
        if o['model'] not in got: raise SystemExit('model missing from the pull: ' + o['model'])
        n, pum = got[o['model']]; r = dict(o); r['n'] = n; r['pum'] = pum
        if o['cn'] == 0: r['cpum'] = pum            # no won deals on the model, so the contracted size is the patient list size
        elif (n, pum) != (o['n'], o['pum']): raise SystemExit('contracted size needs re-reading for ' + o['m'])
        out.append(r)
    extra = set(got) - {o['model'] for o in old}
    if extra: raise SystemExit('new Commercial Model in the pull: %s' % sorted(extra))
    return out
def pum_controls_from_pull(ctl_path, models):
    """independent control: the unfiltered model x lifecycle pull, with the rule applied here in code"""
    head, rows = _tsv(ctl_path); tot = {}
    for model, stage, n, pum in rows:
        if re.sub(r'\s*\(.*\)$', '', stage) in PUM_RULE_EXCLUDED: continue
        a = tot.setdefault(model, [0, 0]); a[0] += int(n); a[1] += int(float(pum))
    key = {m['model']: m['m'] for m in models}; names = {'All reports': 'all', 'Freemium': 'free', 'PAYG': 'payg', 'GP eMR': 'gp', 'SAR Only': 'sar'}; c = {}
    for model, (n, pum) in tot.items():
        k = names[key[model]]; c['pm_%s_n' % k] = n; c['pm_%s_pum' % k] = pum
    c['pm_total_n'] = sum(v[0] for v in tot.values()); c['pm_total_pum'] = sum(v[1] for v in tot.values())
    return c

if __name__ == '__main__': main()
