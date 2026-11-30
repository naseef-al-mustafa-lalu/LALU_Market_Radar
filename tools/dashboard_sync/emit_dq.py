"""SQL drop-off list (contact x lead rows) built from the contact, lead and contact-detail snapshots, in the raw layout dq_convert.py reads."""
import datetime, collections, re, sys, os, html
from zoneinfo import ZoneInfo
LON = ZoneInfo('Europe/London')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); 
U = 'Unassigned'
def date(v):
    return datetime.datetime.fromtimestamp(int(v) / 1000, LON).strftime('%Y-%m-%d') if v else U
def vocab(prev_raw):
    pipe, stage, reason = {}, {}, {}
    for ln in open(prev_raw).read().split('\n')[1:]:
        c = ln.split('\t')
        if len(c) != 13: continue
        for d, lab in ((pipe, c[5]), (stage, c[7]), (reason, c[8])):
            m = re.search(r'\(([^()]*)\)\s*$', lab)
            if m and lab != U: d[m.group(1)] = lab
    return pipe, stage, reason
def build(C, DET, LEADS, prev_raw):
    pipe, stage, reason = vocab(prev_raw)
    bycontact = collections.defaultdict(dict)
    for lid, l in LEADS.items():   # links: the lead's primary contact, plus the contact-lead links already saved (a lead can have several associated contacts)
        if l.get('hs_primary_contact_id'): bycontact[l['hs_primary_contact_id']][lid] = l
    for ln in open(prev_raw).read().split('\n')[1:]:
        c = ln.split('\t')
        if len(c) == 13 and c[6] in LEADS: bycontact[c[3]][c[6]] = LEADS[c[6]]
    bycontact = {k: list(v.items()) for k, v in bycontact.items()}
    pop = sorted((k for k, c in C.items() if c.get('hs_v2_date_entered_salesqualifiedlead') and not c.get('num_associated_deals')), key=int)
    rows = []; miss = []
    for cid in pop:
        c = C[cid]; d = DET.get(cid, {})
        if not d: miss.append(cid)
        lab = agg_label = None
        lc = {'lead': 'New (lead)', '2207373534': 'Engaged (2207373534)', 'marketingqualifiedlead': 'Marketing Qualified Lead (marketingqualifiedlead)', 'salesqualifiedlead': 'Sales Qualified Lead (salesqualifiedlead)', 'opportunity': 'Opportunity (opportunity)'}.get(c['lifecyclestage'], c['lifecyclestage'])
        cl = lambda x: html.unescape(x).strip() if x else U
        base = [cl(d.get('company')), cl(d.get('lastname')), cl(d.get('firstname')), cid, lc]
        ls = sorted(bycontact.get(cid, []), key=lambda x: int(x[0]))
        if not ls: rows.append(base + [U] * 3 + [U, U, date(c.get('hs_v2_date_entered_salesqualifiedlead')), U, U]); continue
        for lid, l in ls:
            st = l.get('hs_pipeline_stage'); rs = l.get('hs_lead_disqualification_reason')
            rows.append(base + [pipe.get(l.get('hs_pipeline'), l.get('hs_pipeline') or U), lid, stage.get(st, st or U), reason.get(rs, rs or U) if rs else U, date(l.get('hs_v2_date_entered_current_stage')), date(c.get('hs_v2_date_entered_salesqualifiedlead')), date(l.get('disqualified_lead_reengagement_date')), date(l.get('hs_v2_date_entered_unqualified_stage_id_1675714327'))])
    return rows, miss
