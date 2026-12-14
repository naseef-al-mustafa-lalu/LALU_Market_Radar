"""Apply a changed-leads pull to the stored lead datasets (rules proven on 18 Nov and 19 Nov):
MQL pipeline leads: update stage, created, a/c/s/d/q dates and pum in mql_leads and stage, since, pum in lead_rows; a lead with no row is added.
Prospecting leads live in lead_rows only (pl = 'p'). Strategic leads live in strat_leads and lead_labels.
leads = lead_rows grouped by created month and stage (count, sum of pum); leads_nopum = rows with no pum; opp_src = MQL leads with a Qualified date, by month."""
import json, collections, re
def summaries(lead_rows, mql_rows, months_opp):
    c = collections.Counter(); p = collections.Counter(); n0 = collections.Counter()
    for r in lead_rows:
        k = (r['created'][:7], r['stage']); c[k] += 1; p[k] += r['pum']
        if not r['pum']: n0[k] += 1
    leads = [{'month': m, 'hs_pipeline_stage': s, 'count': c[(m, s)], 'patient_list_size': p[(m, s)]} for (m, s) in sorted(c)]
    nop = [{'month': m, 'hs_pipeline_stage': s, 'count': n0[(m, s)]} for (m, s) in sorted(n0)]
    q = collections.Counter(r['q'][:7] for r in mql_rows if r.get('q'))
    opp = [{'month': m, 'count': q.get(m, 0)} for m in months_opp]
    return leads, nop, opp

# ------------------------------------------------------------------ changed-only merge (used by sync.py)
import leads as L
LB = lambda v: {'HOT': 'H', 'WARM': 'W', 'COLD': 'C'}.get(v or '', 'U')
def parse_header_tsv(path):
    """HubSpot dataset text -> list of dicts keyed by the property name in [brackets] (a repeated name keeps its first column)."""
    import re
    lines = [l.rstrip('\n') for l in open(path, encoding='utf-8') if l.strip() and not l.startswith('Showing') and not l.startswith('Dataset TSV')]
    names = [re.search(r'\[([^\]]+)\]\s*$', h).group(1) if re.search(r'\[([^\]]+)\]\s*$', h) else h for h in lines[0].split('\t')]
    out = []
    for ln in lines[1:]:
        f = ln.split('\t'); d = {}
        for n, v in zip(names, f): d.setdefault(n, v)
        out.append(d)
    return out
def _clean(v): return '' if v in (None, '', 'Unassigned') else v
def _stage_name(v): return re.sub(r'\s*\([^()]*\)\s*$', '', v or '')
MQL_PIPE = 'lead-pipeline-id'


def apply_changed(rows, base, strat_rows=None, enrich=None, months_opp=None, deleted=None):
    """rows: changed leads (leads.load). base: the stored datasets {mql_leads_a, mql_leads_b, lead_rows_a, lead_rows_b, lead_labels, strat_leads, opp_src}.
    enrich: {lead id: {camp, lc, ld, fc, fd, jr, cid}} for a NEW MQL lead (its contact's source fields). Returns datasets plus a report of what changed."""
    pipe = lambda r: L.PIPE.get(str(r.get('hs_pipeline')), r.get('hs_pipeline'))
    # an MQL lead is a lead that STARTED in the MQL pipeline (original_lead_pipeline), wherever it is now; a lead with no original pipeline counts by its current one
    is_mql = lambda r: (str(r.get('original_lead_pipeline') or '') == MQL_PIPE) if r.get('original_lead_pipeline') else pipe(r) == 'M'
    drop_mql, drop_rows = set(), set()
    mla, mlb = json.loads(json.dumps(base['mql_leads_a'])), json.loads(json.dumps(base['mql_leads_b']))
    lra, lrb = json.loads(json.dumps(base['lead_rows_a'])), json.loads(json.dumps(base['lead_rows_b'])); lab = dict(base['lead_labels']); enrich = enrich or {}
    mi = {r['id']: r for r in mla + mlb}; ri = {r['id']: r for r in lra + lrb}; rep = {'stage moves': [], 'new MQL': [], 'new Prospecting': [], 'new Strategic': [], 'needs contact fields': []}
    for r in rows:
        i = str(r['hs_object_id']); p = pipe(r)
        if not is_mql(r):
            if i in mi: drop_mql.add(i)   # it started elsewhere (Prospecting, Strategic) and has since moved into MQL: not an MQL lead
        if is_mql(r):
            f = L.mql_fields(r)
            if i in mi:
                for k, v in f.items():
                    if mi[i].get(k) != v:
                        if k == 'stage': rep['stage moves'].append((mi[i].get('n'), mi[i]['stage'], v))
                        mi[i][k] = v
            else:
                e = enrich.get(i)
                new = {'id': i, **f, 'camp': (e or {}).get('camp', 'No campaign recorded'), 'n': (r.get('hs_lead_name') or '').strip(), 'lc': (e or {}).get('lc', ''), 'ld': (e or {}).get('ld', ''), 'fc': (e or {}).get('fc', ''), 'fd': (e or {}).get('fd', ''), 'jr': (e or {}).get('jr', 'Not recorded'), 'cid': (e or {}).get('cid', str(r.get('hs_primary_contact_id') or ''))}
                mlb.append(new); mi[i] = new; rep['new MQL'].append(new['n'])
                if not e and r.get('hs_primary_contact_id'): rep['needs contact fields'].append(i)
        if p == 'M':
            rf = L.row_fields(r)
            if i in ri: ri[i].update(rf); ri[i].pop('pl', None)   # a lead in the MQL pipeline carries no pipeline flag, whatever it was before
            else: new = {'id': i, 'name': 'Lead …' + i[-4:], **rf}; lrb.append(new); ri[i] = new
        elif p == 'S' and i in ri: drop_rows.add(i)   # moved to Strategic: no longer a live MQL-pipeline lead (its MQL row stays, with its stage now)
        if p == 'R':
            rf = L.row_fields(r)
            if i in ri: ri[i].update(rf); ri[i]['pl'] = 'p'   # every Prospecting lead is flagged, at any stage
            else: new = {'id': i, 'name': 'Lead …' + i[-4:], **rf, 'pl': 'p'}; lrb.append(new); ri[i] = new; rep['new Prospecting'].append(i)
        if i not in lab: lab[i] = LB(r.get('hs_lead_label'))
        elif p != 'S' and lab[i] != LB(r.get('hs_lead_label')) and not (lab[i] == 'U' and not r.get('hs_lead_label')): lab[i] = LB(r.get('hs_lead_label'))
    if drop_mql or drop_rows:
        mla = [x for x in mla if x['id'] not in drop_mql]; mlb = [x for x in mlb if x['id'] not in drop_mql]
        lra = [x for x in lra if x['id'] not in drop_rows]; lrb = [x for x in lrb if x['id'] not in drop_rows]
        rep['not an MQL lead (started elsewhere)'] = len(drop_mql); rep['left the MQL pipeline'] = len(drop_rows)
    if deleted:   # leads that no longer exist in HubSpot (found by comparing HubSpot's lead ids with the stored ones): drop them everywhere
        dl = set(str(x) for x in deleted); rep['deleted'] = sorted(r.get('n') or r.get('name') or r['id'] for r in mla + mlb + lra + lrb if r['id'] in dl and (r.get('n') or r.get('name')))
        mla = [r for r in mla if r['id'] not in dl]; mlb = [r for r in mlb if r['id'] not in dl]; lra = [r for r in lra if r['id'] not in dl]; lrb = [r for r in lrb if r['id'] not in dl]
        lab = {k: v for k, v in lab.items() if k not in dl}
    res = {'mql_leads_a': mla, 'mql_leads_b': mlb, 'lead_rows_a': lra, 'lead_rows_b': lrb, 'lead_labels': lab}
    sl = json.loads(json.dumps(base['strat_leads']))
    if strat_rows is not None:
        sd = {r['id']: r for r in sl}; seen = set()
        for r in strat_rows:
            i = r['hs_object_id']
            if i in seen: continue
            seen.add(i); lb = {'Cold': 'C', 'Warm': 'W', 'Hot': 'H'}.get(re.sub(r'\s*\(.*', '', r.get('hs_lead_label', '')), '')
            pls = r.get('patient_list_size', ''); pum = int(float(pls)) if pls not in ('', 'Unassigned') else None
            new = {'stage': _stage_name(r['hs_pipeline_stage']), 'since': r['hs_v2_date_entered_current_stage'], 'lbl': lb, 'pum': pum, 'mod': r['hs_lastmodifieddate'][:10],
                   'eng': _clean(r.get('hs_last_activity_date')), 'out': int(float(r['hs_lead_outreach_activity_count'])) if _clean(r.get('hs_lead_outreach_activity_count')) else 0, 'first': _clean(r.get('hs_lead_first_outreach_date'))}
            if i in sd: sd[i].update(new)
            else:
                who = (' '.join(x for x in (_clean(r.get('firstname')).strip(), _clean(r.get('lastname')).strip()) if x)) or ''
                sl.append({'id': i, 'name': r['hs_lead_name'].strip(), 'who': who, 'co': who.lower(), 'pum': pum, 'stage': new['stage'], 'created': r['hs_createdate'][:10], 'since': new['since'], 'owner': re.sub(r'\s*\(.*', '', r.get('hubspot_owner_id', '')),
                           'src': src_map(_clean(r.get('source_category'))), 'sd': _clean(r.get('um_source_detail_1')), 'lbl': lb, 'role': _clean(r.get('job_role_standardised')), 'eng': new['eng'], 'out': new['out'], 'first': new['first'], 'mod': new['mod']})
                rep['new Strategic'].append(r['hs_lead_name']); lab.setdefault(i, LB(None) if not lb else {'C': 'COLD', 'W': 'WARM', 'H': 'HOT'}[lb])
        gone = [r for r in sl if r['id'] not in seen]   # the pull is the full Strategic pipeline: a lead missing from it was deleted in HubSpot
        if gone:
            rep['strategic removed'] = sorted(r['name'] for r in gone); sl = [r for r in sl if r['id'] in seen]
            for r in gone: lab.pop(r['id'], None)
        for r in sl:
            if r['lbl'] == 'U': r['lbl'] = ''
    res['strat_leads'] = sl
    opp0 = months_opp or [x['month'] for x in base['opp_src']]
    leads, nop, opp = summaries(lra + lrb, mla + mlb, opp0); res.update({'leads': leads, 'leads_nopum': nop, 'opp_src': opp})
    return res, rep
def src_map(s): return {'Sales/Customer Success (Sales)': 'Sales', 'Website (Direct Traffic)': 'Direct Traffic', 'Email Referral (Email Marketing)': 'Email Marketing', 'Direct Meeting Link (Meeting Link)': 'Meeting Link'}.get(s, s)
