"""Steps the build does not do, all from the saved pulls: the older funnel months (the Engaged reset adds Engaged contacts to old New months), the stage totals in the daily file,
the Contacts by stage filter data, PuM by product (n and pum from the pull, contracted size kept because the won deals did not change), and the checks that sit outside the controls function.
Run after `sync.py apply`: python3 post_build.py <pulls dir> <build dir>. Then `sync.py verify`, then `post_build.py controls <pulls dir>`."""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import sync as S, build_stage_x as BX
import settings as ST
A = ST.ASSETS
def run(P, B):
    fnl = json.load(open(A + 'mkt_fnl.json'))
    for key, name, km in (('es', 'f_es_w', S.src_label), ('er', 'f_er_w', S.role_label), ('er2', 'f_er2_w', S.role_label), ('nr', 'f_nr_w', S.role_label)):
        fnl[key] = S.swap_periods(fnl[key], S.grouped_months(P + name + '.tsv', km), '2025-04-01')
    n = {S.code(r[0]): int(r[1]) for r in S.read_tsv(P + 'c_stage_totals.tsv')}; now = {'new': n['lead'], 'engaged': n['2207373534'], 'mql': n['marketingqualifiedlead']}
    dd = json.load(open(A + 'mkt_daily.json')); dd['now'] = now
    sx = BX.build(P, None)
    old = json.load(open(A + 'pum_models.json')); got = {}
    for l in open(P + 's_pum_models.tsv').read().split('\n')[1:]:
        f = l.split('\t')
        if len(f) == 3: got[f[0]] = (int(f[1]), int(float(f[2])))
    pm = []
    for o in old:
        r = dict(o); r['n'], r['pum'] = got[o['model']]
        if o['cn'] == 0: r['cpum'] = r['pum']
        pm.append(r)
    for d in (A, B):
        for nm, v in (('mkt_fnl', fnl), ('mkt_daily', dd), ('mkt_stage_x', sx), ('pum_models', pm)): json.dump(v, open(d + nm + '.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print('post-build done: funnel from Apr 2025, daily now', now, '| stage filter rows', len(sx), '| PuM by product companies', sum(m['n'] for m in pm), 'PuM', sum(m['pum'] for m in pm))
def controls(P):
    r = json.load(open(A + 'recon.json')); sums = {}
    for f in ('x_src_n', 'x_role_n'): sums[f] = sum(int(x[2]) for x in S.read_tsv(P + f + '.tsv'))
    for f in ('x_src_nd', 'x_role_nd'): sums[f] = sum(int(x[2]) for x in S.read_tsv(P + f + '.tsv'))
    new = {'coh_new_nov': S.monthly(P + 'k_N.tsv')['2026-11'], 'coh_disq_oct': S.monthly(P + 'dc_dq.tsv')['2026-10']}
    ch = 0
    for c in r['checks']:
        if c[0] in new and c[3] != new[c[0]]: print(' ', c[0], c[3], '->', new[c[0]]); c[3] = new[c[0]]; ch += 1
        elif c[2] == 'Contacts' and c[1].startswith('Contacts at the five stages'):
            k = 'x_src_n' if 'source' in c[1] and 'deliverable' not in c[1] else 'x_role_n' if 'job role' in c[1] and 'deliverable' not in c[1] else None
            if k and c[3] != sums[k]: print(' ', c[1], c[3], '->', sums[k]); c[3] = sums[k]; ch += 1
    json.dump(r, open(A + 'recon.json', 'w'), ensure_ascii=False, separators=(',', ':')); print('controls refreshed:', ch)
if __name__ == '__main__':
    if sys.argv[1] == 'controls': controls(sys.argv[2])
    else: run(sys.argv[1], sys.argv[2])
