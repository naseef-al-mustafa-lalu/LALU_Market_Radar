"""Write the contact pulls the toolkit reads (same text layout as HubSpot's grouped results) from the contact snapshot."""
import re, os, sys, datetime, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import agg
from agg import E, dt, month, day, deliverable, nonimport, role, STAGES
UTC = datetime.timezone.utc
STL = {'lead': 'New (lead)', '2207373534': 'Engaged (2207373534)', 'marketingqualifiedlead': 'Marketing Qualified Lead (marketingqualifiedlead)', 'salesqualifiedlead': 'Sales Qualified Lead (salesqualifiedlead)', 'opportunity': 'Opportunity (opportunity)'}
def d0(y, m, d=1): return datetime.datetime(y, m, d, tzinfo=UTC)
def series(C, labels):
    A = list(C.values()); out = {}
    def put(name, rows, keyf):
        c = collections.Counter(keyf(r) for r in rows); out[name] = dict(c)
    has = lambda c, k: bool(c.get(E[k]))
    ge = lambda c, k, t: has(c, k) and dt(c[E[k]]) >= t
    mo = lambda k: (lambda c: (month(c[E[k]]),)); dy = lambda k: (lambda c: (day(c[E[k]]),))
    for nm, ks in (('k_N', 'N'), ('k_E', 'NE'), ('k_M', 'NM'), ('k_EM', 'NEM')):
        rows = [c for c in A if all(has(c, k) for k in ks) and ge(c, 'N', d0(2025, 4))]
        put(nm, rows, mo('N')); put(nm[:3] + 'd' if len(nm) == 3 else nm + 'd', [c for c in rows if deliverable(c)], mo('N'))
    out['k_EMd'] = out.pop('k_EMd', out.get('k_EMd', {}))
    put('k_Nd_daily', [c for c in A if ge(c, 'N', d0(2026, 11, 2)) and deliverable(c)], dy('N'))
    for nm, k in (('c_daily_new', 'N'), ('c_daily_engaged', 'E'), ('c_daily_mql', 'M')): put(nm, [c for c in A if ge(c, k, d0(2026, 11, 2))], dy(k))
    S = lambda c: labels['src'](c); R = lambda c: role(c)
    put('b_new_src', [c for c in A if ge(c, 'N', d0(2026, 9))], lambda c: (month(c[E['N']]), S(c)))
    put('b_new_role', [c for c in A if ge(c, 'N', d0(2026, 9))], lambda c: (month(c[E['N']]), R(c)))
    put('b_eng_src', [c for c in A if ge(c, 'E', d0(2026, 2))], lambda c: (month(c[E['E']]), S(c)))
    put('b_eng_role', [c for c in A if ge(c, 'E', d0(2026, 2))], lambda c: (month(c[E['E']]), R(c)))
    put('b_new_src_d', [c for c in A if ge(c, 'N', d0(2026, 11, 22))], lambda c: (day(c[E['N']]), S(c)))
    put('b_new_role_d', [c for c in A if ge(c, 'N', d0(2026, 11, 22))], lambda c: (day(c[E['N']]), R(c)))
    put('b_eng_src_d', [c for c in A if ge(c, 'E', d0(2026, 11, 22))], lambda c: (day(c[E['E']]), S(c)))
    put('b_eng_role_d', [c for c in A if ge(c, 'E', d0(2026, 11, 22))], lambda c: (day(c[E['E']]), R(c)))
    for suf, t0 in (('', d0(2026, 9)), ('_w', d0(2025, 4))):
        put('f_es' + suf, [c for c in A if ge(c, 'N', t0) and has(c, 'E')], lambda c: (month(c[E['N']]), S(c)))
        put('f_er' + suf, [c for c in A if ge(c, 'N', t0) and has(c, 'E')], lambda c: (month(c[E['N']]), R(c)))
        put('f_er2' + suf, [c for c in A if ge(c, 'N', t0) and has(c, 'E') and nonimport(c)], lambda c: (month(c[E['N']]), R(c)))
    put('f_nr', [c for c in A if ge(c, 'N', d0(2026, 9)) and nonimport(c)], lambda c: (month(c[E['N']]), R(c)))
    put('f_nr_d', [c for c in A if ge(c, 'N', d0(2026, 11, 2)) and nonimport(c)], lambda c: (day(c[E['N']]), R(c)))
    ha = lambda c: labels['has'](c)
    put('s_cust_src', [c for c in A if ge(c, 'C', d0(2026, 9))], lambda c: (month(c[E['C']]), ha(c)))
    put('s_mql_src', [c for c in A if ge(c, 'M', d0(2025, 4))], lambda c: (month(c[E['M']]), ha(c)))
    five = [c for c in A if c.get('lifecyclestage') in STAGES]; dl = [c for c in five if deliverable(c)]
    put('x_role_nd', dl, lambda c: (STL[c['lifecyclestage']], R(c))); put('x_src_nd', dl, lambda c: (STL[c['lifecyclestage']], S(c)))
    put('x_nir_nd', [c for c in dl if nonimport(c)], lambda c: (STL[c['lifecyclestage']], R(c)))
    put('c_stage_deliverable', dl, lambda c: (STL[c['lifecyclestage']],))
    return out
def read_tpl(path):
    L = open(path).read().split('\n'); hdr = L[0]; rows = []; foot = []
    for l in L[1:]:
        if '\t' in l: rows.append(l.split('\t'))
        elif l.strip(): foot.append(l)
    return hdr, rows, foot
def labels_from(Pdir):
    m = {}
    for r in read_tpl(Pdir + 's_cust_src.tsv')[1]:
        mm = re.search(r'\(([A-Z_]+)\)$', r[1]); 
        if mm: m[mm.group(1)] = r[1]
    return {'src': agg.src, 'has': lambda c: m.get(c.get('hs_analytics_source') or '', c.get('hs_analytics_source') or ''), 'map': m}
def emit(C, tplDir, outDir, today):
    labels = labels_from(tplDir); S = series(C, labels); wrote = {}
    for name, cnt in S.items():
        tp = tplDir + name + '.tsv'
        if not os.path.exists(tp): continue
        hdr, rows, foot = read_tpl(tp); keys = [tuple(r[:-1]) for r in rows]; zero = any(r[-1] == '0' for r in rows)
        order = {}; 
        for k in keys: order.setdefault(k[1] if len(k) > 1 else '', len(order))
        cats = list(order) if len(keys[0]) > 1 else ['']
        daily = bool(keys) and re.fullmatch(r'\d{4}-\d\d-\d\d', keys[0][0]) and name.endswith(('_d', '_daily')) or name.startswith('c_daily')
        allk = list(dict.fromkeys(keys + [k for k in cnt if cnt[k] > 0 and k not in keys]))
        if zero and daily:
            last = max(k[0] for k in keys); d = datetime.date.fromisoformat(last)
            while d < today:
                d += datetime.timedelta(days=1)
                for cat in cats:
                    k = (d.isoformat(),) + ((cat,) if cat else ()); 
                    if k not in allk: allk.append(k)
        for k in cnt:
            if k not in allk and (cnt[k] > 0 or zero): allk.append(k)
        allk.sort(key=lambda k: (k[0], order.get(k[1], 99) if len(k) > 1 else 0))
        txt = hdr + '\n' + '\n'.join('\t'.join(k + (str(cnt.get(k, 0)),)) for k in allk) + '\n' + ('\n' + '\n'.join(foot) + '\n' if foot else '')
        open(outDir + name + '.tsv', 'w').write(txt); wrote[name] = (len(rows), len(allk))
    return wrote, S
