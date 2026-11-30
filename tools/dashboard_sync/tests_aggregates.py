"""Round-trip tests for the aggregate builders: write fixtures in HubSpot's raw format from the published 19 Nov datasets, rebuild from the
pre-sync datasets, and require the published datasets back (inside the re-read window)."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sync
from datetime import date
P = sync.ASSETS; BK = os.path.join(sync.ST.OUT, 'backup_pre_full19') + os.sep; today = date(2026, 11, 19)
d = os.path.join(sync.ST.PULLS, 'selftest_agg_2026-11-19'); os.makedirs(d, exist_ok=True)
p = sync.params(today, date(2026, 11, 18)); p['_dir'] = d; base = sync.load_base(BK)
pub = lambda n: json.load(open(P + n + '.json'))
RSRC = {'Sales': 'Sales/Customer Success (Sales)', 'Direct Traffic': 'Website (Direct Traffic)', 'Email Marketing': 'Email Referral (Email Marketing)', 'Meeting Link': 'Direct Meeting Link (Meeting Link)'}
rsrc = lambda s: RSRC.get(s, s); rrole = lambda s: 'Unassigned' if s == 'No job role' else s
def w(name, lines): open(os.path.join(d, name + '.tsv'), 'w').write('header\n' + '\n'.join('\t'.join(str(x) for x in l) for l in lines) + '\n\nShowing %d of %d total results.\n' % (len(lines), len(lines)))
fails = 0
def chk(label, new, old):
    global fails; ok = sync.same(new, old); fails += (not ok); print('  %-34s %s' % (label, 'identical to the published copy' if ok else 'DIFFERENT'))
# daily series
md = pub('mkt_daily'); lo = p['window']
for key, name in (('new', 'c_daily_new'), ('engaged', 'c_daily_engaged'), ('mql', 'c_daily_mql')): w(name, [[a, b] for a, b in md[key] if a >= lo])
r = sync.build_daily(base['mkt_daily'], p)['mkt_daily']
for key in ('new', 'engaged', 'mql'): chk('mkt_daily.%s (window)' % key, [x for x in r[key] if x[0] >= lo], [x for x in md[key] if x[0] >= lo])
# cohort months and days
co = pub('mkt_cohort'); keys = ['N', 'E', 'M', 'EM', 'Nd', 'Ed', 'Md', 'EMd']
for i, k in enumerate(keys): w('k_' + k, [[m[0] + '-01', m[i + 1]] for m in co['months']])
dd = {r_[0]: r_ for r_ in co['days']}; w('k_Nd_daily', [[r_[0], r_[5]] for r_ in co['days'] if r_[0] >= lo])
rc = sync.build_cohort(base, p)['mkt_cohort']; chk('mkt_cohort months', rc['months'], co['months']); chk('mkt_cohort days (window)', [x for x in rc['days'] if x[0] >= lo], [x for x in co['days'] if x[0] >= lo])
# deal cohort
dc = pub('deal_cohort')
for i, n in enumerate(('dc_linked', 'dc_won', 'dc_lost', 'dc_dq')): w(n, [[r_[0] + '-01', r_[i + 1]] for r_ in dc['months'] if r_[0] >= p['month_from'][:7]])
chk('deal_cohort', sync.build_deal_cohort(base, p)['deal_cohort']['months'], dc['months'])
# source and role breakdowns
chn, rol = pub('mkt_chan'), pub('mkt_role'); chd, rod = pub('mkt_chan_d'), pub('mkt_role_d'); mf, ef, df = p['month_from'][:7], p['eng_from'][:7], p['day_from']
w('b_new_src', [[m + '-01', rsrc(k), n] for m, k, n in chn['new'] if m >= mf]); w('b_eng_src', [[m + '-01', rsrc(k), n] for m, k, n in chn['engaged'] if m >= ef])
w('b_new_role', [[m + '-01', rrole(k), n] for m, k, n in rol['new'] if m >= mf]); w('b_eng_role', [[m + '-01', rrole(k), n] for m, k, n in rol['engaged'] if m >= ef])
w('b_new_src_d', [[a, rsrc(k), n] for a, k, n in chd['new'] if a >= df]); w('b_eng_src_d', [[a, rsrc(k), n] for a, k, n in chd['engaged'] if a >= df])
w('b_new_role_d', [[a, rrole(k), n] for a, k, n in rod['new'] if a >= df]); w('b_eng_role_d', [[a, rrole(k), n] for a, k, n in rod['engaged'] if a >= df])
bd = sync.build_breakdowns(base, p)
srt = lambda rows: sorted(rows, key=lambda x: (x[0], x[1], x[2]))
chk('mkt_chan.new (window)', srt([x for x in bd['mkt_chan']['new'] if x[0] >= mf]), srt([x for x in chn['new'] if x[0] >= mf])); chk('mkt_chan.engaged (window)', srt([x for x in bd['mkt_chan']['engaged'] if x[0] >= ef]), srt([x for x in chn['engaged'] if x[0] >= ef]))
chk('mkt_role.new (window)', srt([x for x in bd['mkt_role']['new'] if x[0] >= mf]), srt([x for x in rol['new'] if x[0] >= mf])); chk('mkt_role.engaged (window)', srt([x for x in bd['mkt_role']['engaged'] if x[0] >= ef]), srt([x for x in rol['engaged'] if x[0] >= ef]))
chk('mkt_chan_d (window)', [srt([x for x in bd['mkt_chan_d'][k] if x[0] >= df]) for k in ('new', 'engaged')], [srt([x for x in chd[k] if x[0] >= df]) for k in ('new', 'engaged')])
chk('mkt_role_d (window)', [srt([x for x in bd['mkt_role_d'][k] if x[0] >= df]) for k in ('new', 'engaged')], [srt([x for x in rod[k] if x[0] >= df]) for k in ('new', 'engaged')])
# funnel data and customers by source
fn, fd = pub('mkt_fnl'), pub('mkt_fnl_d')
for key, name, fx in (('es', 'f_es', rsrc), ('er', 'f_er', rrole), ('nr', 'f_nr', rrole), ('er2', 'f_er2', rrole)): w(name, [[m + '-01', fx(k), n] for m, k, n in fn[key] if m >= mf])
w('f_nr_d', [[a, rrole(k), n] for a, k, n in fd['nr'] if a >= lo]); fb = sync.build_funnel(base, p)
for key in ('es', 'er', 'nr', 'er2'): chk('mkt_fnl.%s (window)' % key, srt([x for x in fb['mkt_fnl'][key] if x[0] >= mf]), srt([x for x in fn[key] if x[0] >= mf]))
chk('mkt_fnl_d.nr (window)', srt([x for x in fb['mkt_fnl_d']['nr'] if x[0] >= lo]), srt([x for x in fd['nr'] if x[0] >= lo]))
cs = pub('cust_src'); RC = {'Direct Traffic': 'Direct Traffic (DIRECT_TRAFFIC)', 'Offline Sources': 'Offline Sources (OFFLINE)', 'Organic Search': 'Organic Search (ORGANIC_SEARCH)', 'Other Campaigns': 'Other Campaigns (OTHER_CAMPAIGNS)'}
w('s_cust_src', [[r_['month'] + '-01', RC.get(r_['hs_analytics_source'], r_['hs_analytics_source']), r_['count']] for r_ in cs if r_['month'] >= mf])
chk('cust_src', sync.build_cust_src(base, p)['cust_src'], cs)
print('%d failures' % fails); sys.exit(1 if fails else 0)
