"""Compute the dashboard's contact tables from the contact snapshot (instead of copying HubSpot's grouped results by hand)."""
import datetime, collections
UTC = datetime.timezone.utc
STAGES = ['lead', '2207373534', 'marketingqualifiedlead', 'salesqualifiedlead', 'opportunity']
E = {'N': 'hs_v2_date_entered_lead', 'E': 'hs_v2_date_entered_2207373534', 'M': 'hs_v2_date_entered_marketingqualifiedlead', 'S': 'hs_v2_date_entered_salesqualifiedlead', 'O': 'hs_v2_date_entered_opportunity', 'C': 'hs_v2_date_entered_customer'}
def ms(v): return int(v) if v not in (None, '') else None
def dt(v, tz=UTC): return datetime.datetime.fromtimestamp(int(v) / 1000, tz)
def month(v, tz=UTC): return dt(v, tz).strftime('%Y-%m-01')
def day(v, tz=UTC): return dt(v, tz).strftime('%Y-%m-%d')
def deliverable(c): return bool(c.get('em')) and c.get('hs_email_optout') in (None, '', 'false') and c.get('hs_email_bounce') in (None, '', '0', 0)
def nonimport(c): return c.get('source_category') != 'Import'
def role(c): return c.get('job_role_standardised') or 'Unassigned'
SRC={'Direct Traffic':'Website (Direct Traffic)','Email Marketing':'Email Referral (Email Marketing)','Meeting Link':'Direct Meeting Link (Meeting Link)','Sales':'Sales/Customer Success (Sales)'}
def src(c): v=c.get('source_category') or ''; return SRC.get(v,v)
def compute(C, now_ms, tz=UTC):
    out = {}
    five = [c for c in C.values() if c.get('lifecyclestage') in STAGES]
    def stat(name, rows, keyf):
        cnt = collections.Counter(); tot = collections.defaultdict(float)
        for c in rows:
            k = keyf(c); cnt[k] += 1
            e = ms(c.get('hs_v2_date_entered_current_stage'))
            tot[k] += (now_ms - e) if e else 0
        out[name] = {k: (cnt[k], tot[k] / cnt[k]) for k in cnt}
    stat('c_stage_totals', five, lambda c: (c['lifecyclestage'],))
    stat('x_role_n', five, lambda c: (c['lifecyclestage'], role(c)))
    stat('x_src_n', five, lambda c: (c['lifecyclestage'], src(c)))
    stat('x_nir_n', [c for c in five if nonimport(c)], lambda c: (c['lifecyclestage'], role(c)))
    d = [c for c in five if deliverable(c)]
    out['c_stage_deliverable'] = {k: (v[0],) for k, v in {(s,): (sum(1 for c in d if c['lifecyclestage'] == s),) for s in STAGES}.items() if v[0]}
    def cnt(name, rows, keyf):
        r = collections.Counter(keyf(c) for c in rows); out[name] = {k: (v,) for k, v in r.items()}
    cnt('x_role_nd', d, lambda c: (c['lifecyclestage'], role(c)))
    cnt('x_src_nd', d, lambda c: (c['lifecyclestage'], src(c)))
    cnt('x_nir_nd', [c for c in d if nonimport(c)], lambda c: (c['lifecyclestage'], role(c)))
    A = list(C.values())
    def has(c, *ks): return all(c.get(E[k]) for k in ks)
    for nm, ks in (('k_N', 'N'), ('k_E', 'NE'), ('k_M', 'NM'), ('k_EM', 'NEM')):
        rows = [c for c in A if has(c, *ks) and dt(c[E['N']], tz) >= datetime.datetime(2025, 4, 1, tzinfo=tz)]
        cnt(nm, rows, lambda c: (month(c[E['N']], tz),)); cnt(nm + 'd', [c for c in rows if deliverable(c)], lambda c: (month(c[E['N']], tz),))
    cnt('k_Nd_daily', [c for c in A if c.get(E['N']) and dt(c[E['N']], tz) >= datetime.datetime(2026, 11, 2, tzinfo=tz) and deliverable(c)], lambda c: (day(c[E['N']], tz),))
    for nm, k in (('c_daily_new', 'N'), ('c_daily_engaged', 'E'), ('c_daily_mql', 'M')):
        cnt(nm, [c for c in A if c.get(E[k]) and dt(c[E[k]], tz) >= datetime.datetime(2026, 11, 2, tzinfo=tz)], lambda c, k=k: (day(c[E[k]], tz),))
    out['c_alltime'] = {('all',): tuple(sum(1 for c in A if c.get(E[k])) for k in 'NEMSO')}
    out['ctl_contact_ever'] = {('all',): tuple(sum(1 for c in A if c.get(E[k])) for k in 'MSO')}
    return out
