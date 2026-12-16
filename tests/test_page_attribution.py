"""page_attribution.py: the Sales page's attribution switch-over, on a made-up minimal page that carries every text the patch looks for (the real page is stored with the data,
never in the repository). Also the field test."""
import pathlib
import json
import re
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
import page_attribution as PA  # noqa: E402

LTS_OPEN = "{ h: 'Latest touch source', f: (r) => (r.src === 'Event' && r.sd ? 'Event \\u00B7 ' + r.sd : r.src || '\\u2013'), pill: (r) => r.src === 'Event' }"
LTS_WON = "{ h: 'Latest touch source', f: t((r) => (r.src === 'Event' && r.sd ? 'Event \\u00B7 ' + r.sd : r.src || '\\u2013')), pill: (r) => r.src === 'Event' }"
S0 = ("L.dealOK = (r, skip) => { return (skip === 'dsrc' || skip === 'chart' || !p.dsrc || (p.dtouch === 'first' ? r.fsrc : r.src) === undefined || (p.dtouch === 'first' ? r.fsrc : r.src) === p.dsrc) && "
      "(skip === 'ddet' || skip === 'chart' || !p.ddet || (p.dtouch === 'first' ? r.fsd : r.sd) === undefined || (p.dtouch === 'first' ? r.fsd : r.sd) === p.ddet); };")
S2 = """
const L = window.LX;
const D = (name, ids, fn, chart) => dash.draw(name, fn);
const att = (r) => mkAttLabel(r.as) || r.lc || '\\u2013', det = (r) => r.ad || (r.as ? '' : r.ld || '');
L.table(el, [{ h: 'Lead', f: (r) => r.n }, { h: 'Attribution', f: att }, { h: 'Attribution detail', f: det }, { h: 'Contact', f: (r) => r.cn }], rows, {});
x = 'Attribution is the Marketing Lead Source on the lead where it is recorded, otherwise the contact\\u2019s latest touch.';
D('tbl_mkleads', ['mql_leads_a', 'mql_leads_b', 'mkt_mql'], mkLeadsTbl, true);
D('tbl_mkleads_l', ['mql_leads_a', 'mql_leads_b', 'mkt_mql'], mkLeadsTbl, true);
D('tbl_mql_rows', ['mql_rows_a', 'mql_rows_b', 'mql_leads_a', 'mql_leads_b', 'lead_reason', 'lead_labels'], (el) => {
{ h: 'Source', f: t(srcOf) }, { h: 'Campaign', f: t((r) => r.camp || '–') }, { h: 'Stage', f: t((r) => r.stage) }, healthCol,
const SB_ST = [], SBS = ['strat_leads'];
{ h: 'Source', f: t((r) => r.src) }, { h: 'Source detail', f: t((r) => r.sd || '\\u2013') }
D('tbl_won_rows', ['deals_won', 'svc_churn'], (el) => {
""" + LTS_WON + "\n" + LTS_OPEN + "\n" + LTS_OPEN + """
D('tbl_deals', ['deals_open', 'deals_lost', 'deals_won', 'deal_org'], dealsOrRenewals, true);
D('tbl_dealsl', ['deals_open', 'deals_lost', 'deals_won', 'deal_org'], dealsOrRenewals, true);
D('tbl_adeals', ['deal_stages_a', 'deal_stages_b', 'deal_stages_c', 'deal_stages_d', 'deal_stages_e', 'deals_open', 'deal_org'], (el) => {
{ h: 'Source', w: 130, f: tl(srcOf) }, { h: 'Campaign', w: 170, f: tl((r) => r.camp || '\\u2013') }]
const QD = ['mql_rows_a', 'mql_rows_b', 'mql_leads_a', 'mql_leads_b', 'lead_labels'];
const tsrc = () => dash.params().tsrc || 'last';
const srcOf = (r) => (tsrc() === 'last' ? r.lc : r.fc) || 'Not recorded';
const kd = tsrc() === 'last' ? 'ld' : 'fd', m = L.by(leadsNoSrc(L.base()), (r) => r[kd] || 'Not recorded', () => 1);
const SSD = ['mql_rows_a', 'mql_rows_b', 'mql_leads_a', 'mql_leads_b'];
mkLast = () => dash.params().mktouch === 'last';
const MKS = ['mkt_daily', 'mkt_mql', 'mql_action', 'mkt_mql_lt'];
const MKD = { mksrc: (r) => r.src || 'Other', mksd: (r) => unEnt(r.sd) || 'Not recorded', mklsrc: (r) => mkLT(r)[0] || 'Not recorded', mklsd: (r) => unEnt(mkLT(r)[1]) || 'Not recorded', mkx: 1,
mkattr: (r) => (r.ms ? 'Marketing sourced' : r.mi ? 'Marketing influenced' : 'Neither'),
const mkLeadRows = (ms) => { const pp = dash.params(), src = pp.mksrc || null, exIm = pp.mkximp === 'on' && !src, camp = pp.campaign || null; return [].concat(L.rows('mql_leads_a'), L.rows('mql_leads_b')).filter((r) => ms.includes(r.created.slice(0, 7)) && L.dayOK(ms, r.created) && (!camp || r.camp === camp) && (!src || r.fc === src) && (!exIm || r.fc !== 'Import')); };
{ h: mkLast() ? 'Latest-touch source' : 'First-touch source', f: (r) => (mkLast() ? MKD.mklsrc(r) : r.src || '–') }, { h: mkLast() ? 'Latest-touch detail' : 'First-touch detail', f: (r) => (mkLast() ? MKD.mklsd(r) : unEnt(r.sd) || '–') },
const dKey = (r, key) => (dtouch() === 'first' ? (key === 'src' ? r.fsrc : r.fsd) : r[key]);
const dtouch = () => (dash.params().dtouch === 'first' ? 'first' : 'last');
D('dtouch_lbl', ['deals_open'], (el) => { el.textContent = dtouch() === 'first' ? 'first touch' : 'last touch'; });
D('ch_dsrc', ['deals_open', 'deals_won', 'deals_lost'], (el) => dealBreak(el, 'src', 'Open deals by source category', true), true);
D('ch_ddet', ['deals_open', 'deals_won', 'deals_lost'], (el) => dealBreak(el, 'sd', 'Open deals by source detail'), true);
const topDet = () => { const l = tsrc() === 'last', kd = l ? 'ld' : 'fd', rows = leadsNoSrc(L.base()); return { n: rows.length, g, c }; };
x = okSrc(r.fc)).length; y = okSrc(r.src)).leng;
const unEnt = (v) => v, mkLT = (r) => (L.rows('mkt_mql_lt') || {})[r.id] || [], mkLast = () => 1;
const a = (!p.source || srcOf(r) === p.source) && (!pp.source || srcOf(r) === pp.source) && (!pp.source || srcOf(r) === pp.source) && (!p.source || srcOf(r) === p.source);
const mq = L.by(cr(L.cont('mql_src', { ms: B.cov })), (r) => B.K(r.date), (r) => r.count);
D('sb_k_add', SBS, (el) => { const a = sbIn(sbAll()); L.dual(el, ['leads', L.n(a.length)], ['PuM', 1]); });
D('sb_k_add_s', SBS, (el) => { el.textContent = 'created in the period'; });
D('sb_tiles_s', SBS, (el) => { const add = sbIn(sbAll()), open = sbOpen(), ages = 1; });
y = (L.rows('strat_leads') || []).filter((r) => inWin(r) && okSrc(srcOf(r))).length;
document.querySelectorAll('[data-seg=tsrc] button').forEach((b) => b.classList.toggle('on', (p.tsrc || 'last') === b.dataset.v));
"""
HTML = ("""<div class="lx-bar"><button class="chip" data-clear="mksrc" hidden>Lead source <b data-draw="chip_mksrc">—</b> ×</button><button type="button" class="lx-reset">Reset filters</button></div>
<div data-page="mql"><div data-v-ops><section class="lx-tiles six r4 big" aria-label="MQL cycle figures"></section></div></div>
<h2>Before</h2>
<div data-draw="tbl_mkleads" data-source="mql_leads_a mql_leads_b mkt_mql"></div>
<section class="lx-tiles" aria-label="Prospecting figures" data-draw="pr_tiles" data-source="mql_rows_a"></section><p>(sample *)</p>
<div class="lx-zone"><b>As of today</b><span class="lx-i" data-note="live-prospects"></span></div>
<h2 id="sec-mql">Where MQLs Come From</h2><div class="lx-grid"><div class="lx-card wide" id="mql-srcgroup-o"><h3>MQLs by source and source detail <span class="lx-i"></span></h3>
<div class="seg" data-seg="tsrc" role="group" aria-label="Source basis"><button data-v="first">First touch</button><button data-v="last">Last touch</button></div></div></div>
<div data-draw="tbl_mql_rows" data-source="mql_leads_a lead_labels"></div><div data-draw="tbl_sb_det" data-source="strat_leads"></div><div data-draw="tbl_sb_open" data-source="strat_leads"></div>
<div data-draw="tbl_sb_all" data-source="strat_leads"></div><div data-draw="tbl_won_rows" data-source="deals_won svc_churn"></div><div data-draw="tbl_deals" data-source="deals_open"></div>
<div data-draw="tbl_dealsl" data-source="deals_open"></div><div data-draw="tbl_adeals" data-source="deals_open deal_org"></div>
<h3>Marketing sourced or influenced <span class="lx-i" data-note="marketing-sourced-or-influenced"></span></h3><div class="lx-ch" id="ch-mkattr" data-draw="ch_mkattr" data-source="mkt_mql"></div>
<div class="lx-ch" id="ch-mkform" data-draw="ch_mkform" data-source="mkt_mql"></div>
<div class="seg" data-seg="mktouch"><button data-v="first">First touch</button></div><style>a{}</style><style>b{}</style>
<div data-draw="tbl_quall" data-source="mql_rows_a"></div><div data-draw="tbl_qualo" data-source="mql_rows_a"></div>
<h3>Open deals by source and source detail <span class="lx-i" data-note="open-deals-by-source-and-source-detail"></span></h3><div class="seg" data-seg="dtouch" role="group" aria-label="Source basis"><button data-v="first">First touch</button><button data-v="last">Last touch</button></div></div>
<h4 class="lx-sh">By source (<span data-draw="dtouch_lbl" data-source="deals_open">last touch</span>)</h4><div class="lx-ch" id="ch-dsrc" data-draw="ch_dsrc" data-source="deals_open"></div><h4 class="lx-sh">By source detail</h4><div class="lx-ch" id="ch-ddet" data-draw="ch_ddet" data-source="deals_open"></div>
<div class="lx-card wide" id="mk-srcgroup-l"><p>x</p></div><div class="lx-card wide" id="mk-srcgroup"><p>y</p></div><h2>What Turned Them into MQLs <span class="lx-i" data-note="what-turned-them-into-mqls"></span></h2>
<h3>Contacts by stage <span></span></h3><h3>Who is being reached, by job role <span></span></h3><h3>MQL contacts <span></span></h3>
<div class="lx-grid">
<div class="lx-card wide"><h3>Contracts won <span class="lx-i" data-note="contracts-won"></span></h3>x</div></div>
<div data-v-live>
<p class="note">Prospecting has no targets yet. See the Operational view.</p>
</div>
<dt>Filters</dt><dd>Everything follows Period. The marketing source filter only affects MQL, SQL, Opportunity and Customer counts (deals have no original source).</dd><dd>It follows the first-touch source and job role filters</dd>
<div><dt>First and latest touch</dt><dd>First touch is the source that first brought the contact in. Latest touch is the most recent source recorded on the contact today, not at the moment of MQL.</dd></div>
<dd>MQL tiles, source, job role and the MQL table count MQL pipeline leads by created date. y. Deal source is Latest Touch Source copied from the primary contact, not Latest Traffic Source, and updates when HubSpot refreshes it.</dd>""")
HTML += """
<div data-page="mkt">
<div data-v-live>
<h2>Marketing Performance</h2>
<p class="note" data-draw="mkl_ctx" data-source="mkt_daily"></p>
<section class="lx-tiles six r5" aria-label="Marketing scorecard" data-draw="mkl_tiles" data-source="mkt_daily mkt_cohort"></section>
<div class="lx-grid">
<div class="lx-card wide"><h3>MQLs against target <span class="lx-i" data-note="mqls-against-target"></span></h3><div class="lx-ch" id="ch-mkmqlt" data-draw="ch_mkmqlt" data-source="mkt_daily"></div></div>
</div>
<div class="lx-grid">
<div class="lx-card wide"><h3>MQL detail <span class="lx-i" data-note="mql-leads-created"></span></h3><div class="lx-ch" id="tbl-mkleads-l" data-draw="tbl_mkleads_l" data-source="mql_leads_a"></div></div>
</div>
<div class="lx-grid">
<div class="lx-card wide"><h3>Channel performance <span class="lx-i" data-note="channel-performance"></span></h3><div class="lx-ch" id="ch-mkchan" data-draw="ch_mkchan" data-source="mkt_chan"></div></div>
</div>
<h2>Stage Movement over Time <span class="lx-i" data-note="stage-movement-over-time"></span></h2>
<div class="lx-grid">
<div class="lx-card wide"><h3>Contacts entering each stage <span class="lx-i" data-note="contacts-entering-each-stage"></span></h3><div class="lx-ch" id="ch-mklife" data-draw="ch_mklife" data-source="mkt_daily"></div></div>
</div>
<div class="lx-grid two skew">
<div class="lx-card"><h3>Contacts needed to hit the MQL target <span class="lx-i" data-note="contacts-needed-to-hit-the-mql-target"></span></h3><div class="lx-ch" id="ch-mkcap" data-draw="ch_mkcap" data-source="mkt_daily"></div></div>
<div class="lx-card"><h3>Lead label of MQLs <span class="lx-i" data-note="lead-label-of-mqls"></span></h3><div class="lx-ch" id="ch-mklab" data-draw="ch_mklab" data-source="mkt_mql"></div></div>
</div>
<h2>Who Is Being Reached? <span class="lx-i" data-note="who-is-being-reached"></span></h2>
<div class="lx-grid">
<div class="lx-card wide"><h3>Who is being reached, by job role (contact-level) <span class="lx-i"></span></h3><div class="lx-ch" id="ch-mkrolecl" data-draw="ch_mkrolecl" data-source="mkt_role"></div></div>
</div>
</div>
<div data-v-ops>
<h2>Marketing Performance <span class="lx-i" data-note="marketing-funnel-and-stage-conversion-flow"></span></h2>
<section class="lx-tiles six r5 big" aria-label="Contact lifecycle figures" data-draw="mk_tiles" data-source="mkt_daily mkt_mql"></section>
<div class="lx-grid">
<div class="lx-card wide"><h3>Contacts by stage (contact-level) <span class="lx-i" data-note="contacts-by-stage"></span></h3><div class="lx-ch" id="tbl-mkstage" data-draw="tbl_mkstage" data-source="mkt_stage"></div></div> <div class="lx-card wide"><h3>Conversion funnel <span class="lx-i" data-note="conversion-funnel"></span></h3><div class="lx-ch" id="ch-mkstage" data-draw="ch_mkstage" data-source="mkt_daily"></div></div>
</div>
<div class="lx-grid two">
<div class="lx-card"><h3>Lead label of current MQLs <span class="lx-i" data-note="lead-label-of-current-mqls"></span></h3><div class="lx-ch" id="ch-mkllab" data-draw="ch_mkllab" data-source="mkt_mql"></div></div>
<div class="lx-card"><h3>Lead source group <span class="lx-i" data-note="lead-source-group"></span></h3><div class="lx-ch" id="ch-mkgroup" data-draw="ch_mkgroup" data-source="mql_leads_a"></div></div>
</div>
<div class="lx-grid two">
<div class="lx-card fillh"><h3>MQLs by converting activity <span class="lx-i" data-note="mqls-by-converting-activity"></span></h3><div class="lx-ch" id="ch-mkform" data-draw="ch_mkct" data-source="mql_leads_a"></div></div>
<div class="lx-card fillh"><h3>Who is being reached, by job role (contact-level) <span class="lx-i" data-note="who-is-being-reached-by-job-role"></span></h3><div class="lx-ch" id="ch-mkrolec" data-draw="ch_mkrolec" data-source="mkt_role"></div></div>
</div>
<h2 id="sec-camp">Campaigns and Events <span></span></h2><div id="tbl-camp" data-draw="tbl_camp"></div>
<h2>Contact Detail</h2> <div class="lx-grid"> <div class="lx-card wide"><h3>MQL leads created <span class="lx-i" data-note="mql-leads-created"></span></h3><div class="lx-ch" id="tbl-mkleads" data-draw="tbl_mkleads" data-source="mql_leads_a"></div></div> </div>
<div class="lx-grid">
<div class="lx-card wide"><h3>MQL contacts (contact-level) <span class="lx-i" data-note="mql-contacts"></span></h3><nav class="lx-tabs sub" data-seg="mkscope" role="tablist" aria-label="MQL contacts scope"><button type="button" data-v="period">Became MQL in the period</button></nav><div class="lx-ch" id="tbl-mkmql" data-draw="tbl_mkmql" data-source="mkt_mql"></div></div>
</div>
</div>
</div>
<div data-page="pipe"></div>
"""
S2 += r'''
const mkCapCalc = (B0) => null;
const mkCapChart = (el, k, none) => { const row = (k2, v, nd) => ({ key: k2, label: k2, v, pct: '', x: [nd === null ? '\u2013' : L.n(Math.ceil(nd)), nd ? L.pct(v / nd) : '\u2013'] }); L.hbars(el, [row('Engaged contacts', 1, 2)], { xcols: [{ h: 'Needed' }, { h: 'Cover' }] }); };
const mkChanChart = (el, B, o) => { const rows = [...n.keys()].map((k) => { return { key: k, label: k, v: n.get(k) || 0, x: [L.n(e.get(k) || 0), L.n(q.get(k) || 0), n.get(k) ? L.pct((q.get(k) || 0) / n.get(k)) : '\u2013', { t: a.join(' \u00B7 '), hwc: [['Hot', a[0]], ['Warm', a[1]], ['Cold', a[2]]] }] }; }).filter((r) => r.v || r.x[1] !== '0'); L.hbars(el, rows, { nameHead: 'Source', valHead: 'New and share', xcols: [{ h: 'Engaged' }, { h: 'MQL' }, { h: 'MQL \u00F7 New' }, { h: 'Hot \u00B7 warm \u00B7 cold' }] }); };
'''
S2 += "\nD('ch_mkstage', ['mkt_daily', 'mkt_cohort'], (el) => {});\nconst SERX = [['cumqt', MO ? 'Cumulative target' : 'Cumulative ' + QL + ' target', C[0], 'dash', 'k.mql.cumqt']];\n"
S2 += """
D('ch_mklife', MKS, (el) => { defs.forEach(([name, key, col]) => {
const m = new Map(), mAll = new Map(), mc = new Map(), src = key === 'mql' && F ? (L.rows('mkt_mql') || []).filter((r) => r.mql && mkPass(r)).map((r) => [r.mql.slice(0, 10), 1]) : (D0[key] || []);
hd.textContent = name + (key === 'mql' && F ? ' (filtered)' : '') + ' · ' + L.n(tot);
}); }, true);
D('ch_fun', ['mkt_daily'], (el) => { const scope = [exIm ? 'excluding imports' : null, srcSel ? 'first touch ' + srcSel : null, roleSel ? 'job role ' + roleSel : null].filter(Boolean).join(', ');
note.textContent = (scope ? scope.charAt(0).toUpperCase() + scope.slice(1) + ': ' : '') + L.n(N) + ' entered New in the Period'; }, true);
D('tbl_mkstage', ['mkt_stage'], (el) => {
if (filtered) { const scope = [exIm ? 'excluding imports' : null, srcSel ? 'first touch ' + srcSel : null, roleSel ? 'job role ' + roleSel : null].filter(Boolean).join(', '), note = document.createElement('div'); note.className = 'note'; note.textContent = scope.charAt(0).toUpperCase() + scope.slice(1) + '.' + (roleSel && exIm ? ' Entered the stage in the Period is not stored for New and Engaged with a job role and Exclude imports together.' : ''); el.insertBefore(note, el.firstChild); }
}, true);
"""
PAGE = {"html": HTML, "scripts": [S0, 'const N = {"a-note":[["Shows","x"]],"channel-performance":[["Shows","first-touch"],["Key","old"]],"actual-performance-and-pum-forecast":[["Shows","y"]]};', S2]}


def test_the_whole_switch_over_applies_and_is_idempotent():
    out = PA.apply(PAGE)
    h, s0, s1, s2 = out["html"], out["scripts"][0], out["scripts"][1], out["scripts"][2]
    assert "tbl_camp" not in h and 'data-draw="tbl_act_events"' in h and 'data-draw="tbl_activity"' not in h
    assert '"activity-performance"' in s1 and '"lead-source-group"' in s1 and s1.count('"a-note"') == 1
    assert "D('tbl_act_events'" in s2 and "otherwise the contact" not in s2 and "campName(LA(r).d2)" in s2
    assert "(sample *)" not in h and 'data-draw="pr2_tiles"' in h and 'data-draw="tbl_prcamp"' in h and "As of today" in h and "tbl-prcamp-s" in h
    assert 'data-seg="tsrc"' not in h and 'data-seg="mktouch"' not in h and 'data-seg="dtouch"' not in h and 'data-draw="tbl_origgroup"' in h and 'data-draw="tbl_wongroup"' in h
    assert "mk-srcgroup" not in h and "What Turned Them into MQLs" not in h and "tbl_leadsrc" not in h
    assert "(contact-level)" in h and h.count("(contact-level)") >= 3 and "marketing source filter" not in h and "Lead and deal source" in h
    assert "Latest touch source" not in s2 and "'lead_attr', 'act_events', 'mkt_activity'];" in s2 and "SBS = ['strat_leads', 'lead_attr', 'act_events', 'mkt_activity']" in s2
    assert "window.__dealKeys" in s0 and "fsrc" not in s0 and "fsrc" not in s2 and "dtouch" not in s2 and "mkLT" not in s2 and "mkt_mql_lt" not in s2 and "okSrc(r.fc)" not in s2
    assert s2.count("srcPass(r, ") == 5 and "leadGroupTable" in s2 and "data-seg=tsrc" not in s2
    assert "lead_attr" in h.split('data-draw="tbl_sb_det"')[1].split(">")[0] and "deal_attr" in h.split('data-draw="tbl_adeals"')[1].split(">")[0] and "deal_attr" in h.split('data-draw="ch_dsrc"')[1].split(">")[0]
    assert "startedStrat" in s2 and "filter(startedStrat)" in s2 and "startedProsp(r))" in s2 and "mql_leads_a" in s2.split("const mq =")[1][:300] and "or are in it now" in h and "mql_src" not in s2
    assert "differ by design" not in h and "agree like the other checks" in h and h.count("agree like the other checks") == 1
    # Activity performance is calculated from HubSpot; monday gives Cost only, and no monday item name is used anywhere
    assert "/*ATTR-V7*/" in s2 and "const actRows" not in s2 and "const mkActRows" in s2 and "act_events" in h.split('data-draw="tbl_act_events"')[1].split(">")[0] and "mkt_activity" in h.split('data-draw="tbl_act_events"')[1].split(">")[0]
    assert not re.search(r"\bactSlugs\b|\bactItem\b|\bactAllSlugs\b", s2) and "const campName = (slug) => (slug ? codeName(slug)" in s2 and "const prCamp = (c) => (c ? codeName(c)" in s2
    assert s2.count("rows('mkt_activity')") >= 3 and "x.cost" in s2 and "x.name" in s2 and "monday ROI board as of" not in s2   # the cost lookup, and the as-of date shown above the table
    assert all("mkt_activity" in m for m in re.findall(r'data-source="([^"]*\bact_events\b[^"]*)"', h)) and "'act_events', 'mkt_activity', 'mkt_activity'" not in s2 and '"Webinars: the leads' not in s1 and "Calculated by Atlas from HubSpot" in s1
    from src.attribution_check import field_test
    assert field_test(out, "") == []
    assert ("page script 2", "a monday field other than cost") in field_test(dict(out, scripts=out["scripts"][:2] + [s2 + "\nconst bad = L.rows('mkt_activity').items.map((x) => x.leads);\n"]), "")
    # Marketing Summary: six questions, the page's own components, no As-of line, the lead list at the end
    mk = h[h.index('<div data-page="mkt">'):h.index('<div data-page="pipe">')]
    sv = mk[mk.index("<h2>Are we on target?</h2>"):mk.index('<div data-v-ops>')]
    assert re.findall(r"<h2>([^<]*)", sv) == ["Are we on target?", "How did we get here?", "Which activities delivered?", "How did leads progress?", "What do we need next?", "Which leads are behind these numbers?"]
    assert sv.index("ch-mkmqlt") < sv.index("ch-mkacts") < sv.index("ch-mkprog") < sv.index("ch-mkcap") < sv.index("tbl-mkleadsum") and sv.count("lx-tiles six r4w mid") == 2
    assert "mks_asof" not in h and "As of" not in mk and 'id="ch-mkcapx"' not in h and 'data-draw="mks_cap"' not in h and 'data-draw="mks_leads"' in sv
    assert all(x not in sv for x in ("tbl-mkleads-l", "ch-mkrolecl", 'id="ch-mkchan"', "ch-mklife", "ch-mklab", "Stage Movement"))
    # Operational: the agreed order; four cards; section c as on live v22 with the new Lead label; contact blocks as on live v22 (no wrapper, no expander)
    ov = mk[mk.index('<div data-v-ops>'):]
    assert re.findall(r"<h2[^>]*>([^<]*)", ov) == ["What came in, and what needs doing?", "Which activities worked? ", "Where did leads come from, and how good are they?", "Which leads are behind these numbers?", "How are contacts converting?", "Contact Detail"]
    assert ov.index("mko_row2") < ov.index("tbl-mkstage") < ov.index("tbl_act_events") < ov.index("tbl_act_webinars") < ov.index("tbl_act_campaigns") < ov.index("tbl_act_other") < ov.index("ch-mklab") < ov.index("ch-mkgroup") < ov.index("ch-mkform") < ov.index("ch-mkrolec") < ov.index("mko_leads") < ov.index("How are contacts converting?") < ov.index("ch-mkstage") < ov.index("ch-mklife") < ov.index("ch-mkchan") < ov.index("tbl-mkmql")
    stg = ov[ov.index("tbl-mkstage") - 200:ov.index("tbl-mkstage") + 200]
    assert 'class="lx-grid">\n<div class="lx-card wide"><h3>Contacts by stage' in ov and ov.count("Conversion funnel") == 1 and "ch-mkstage" not in ov[:ov.index("How are contacts converting?")] and stg.count('class="lx-card') == 1
    assert ov.count('id="ch-mklab"') == 1 and 'data-draw="mko_lab"' in ov and "Lead label of current MQLs" not in h and "ch-mkllab" not in h and "<details" not in ov and "mko-three" not in h and "mkr-pair" not in h and "Who are we reaching?" not in h
    assert "<h3>Contacts by stage (contact-level)" in ov and "<h3>Conversion funnel" in ov and "<h3>Contacts entering each stage" in ov and "<h3>Contacts by source" in ov and "<h3>Who is being reached, by job role (contact-level)" in ov and "<h3>MQL contacts (contact-level)" in ov
    assert ov.count("mk-fit") >= 7 and "mk-fit" in sv
    assert "{ h: 'Per month' }" in s2 and "Needed per month (rest of FY)" not in s2 and "{ h: 'Eng %' }" in s2 and "mkMonthsLeft" in s2
    assert sv.count('data-draw="mks_progtbl"') == 1 and 'Lead progression by stage <span class="lx-i" data-note="lead-progression-by-stage"' in sv and sv.index('ch-mkprog') < sv.index('tbl-mkprog') < sv.index('ch-mkcap') and '"lead-progression-by-stage"' in s1
    assert 'class="note">MQL leads created in the period: how many reached each stage' in sv
    assert "Expected pace" in s2 and "'Cumulative target' :" not in s2 and "/*ATTR-MKS3*/" in s2 and ".mk-fit .lx-scroll{max-height:none" in mk and h.count(".lx-grid:last-child{margin-bottom:0}") == 1 and '"activity-summary"' in s1 and '"lead-progression"' in s1 and '"ops-events"' in s1 and '"summary-leads"' in s1
    assert all('"tile:%s@mkt"' % k in s1 for k in PA.TILE_NOTES) and "#ch-mkchan .lx-hwc{flex-wrap:nowrap" in mk and ".mk-fit.mk-cap .lx-scroll{height:22rem" in mk and ".mk-fit.mk-fix .lx-scroll{height:22.5rem" in mk and "#tbl-act-events td:nth-child(3)" in mk and "td .lx-srcpill.mkch9" in mk and 'data-draw="mko_ct"' in ov and 'data-draw="ch_mkct"' not in ov and re.search(r'mk-fit mk-cap" id="ch-mkform"', ov) and re.search(r'mk-fit mk-cap" id="ch-mkgroup"', ov) and all(re.search(r'mk-fit mk-fix" id="tbl-act-%s"' % k, ov) for k in ("events", "webinars", "campaigns")) and re.search(r'mk-fit" id="tbl-act-other"', ov) and re.search(r'mk-fit mk-cap" id="ch-mkrolec"', ov) and ".mk-leads td:nth-child(3){white-space:nowrap" in mk
    assert 'id="ch-mkrolec"' in ov and re.search(r'class="lx-ch mk-fit mk-cap" id="ch-mkrolec"', ov)
    assert "first touch" not in s2.split("D('ch_mklife'")[1] and "(key !== 'mql' && mkNEpts(key, from)) ||" in s2 and "mkNEpts(key) ? ' (filtered)'" in s2 and "if (scope) el.insertBefore(note, el.firstChild); }" in s2
    assert h.count("/*ORIG-TILES*/") == 1 and '[data-page="mql"] [data-v-ops] section.lx-tiles.six.r4{grid-template-columns:repeat(4' in h
    top = h[:h.index('class="lx-reset"')]
    assert all('data-clear="%s" hidden>' % k in top for k in ("ldact", "ldst", "lddrop", "ldlst", "mkct", "mkch")) and 'data-draw="chip_ldact_k">Activity</span>' in top and "Reached stage" in top and "Channel" in top and "Converting activity" in top
    assert "(r.src || 'Other') === (dash.params().mksrc || (r.src || 'Other'))" in s2 and "mkPass(r, 'mksrc')" in s2.split("D('ch_mklife'")[1]
    assert "valHead: 'New', xcols: [{ h: 'Engaged' }, { h: 'Eng %' }, { h: 'MQL' }, { h: 'MQL %' }, { h: 'Label' }]" in s2 and "Engaged % of New" not in s2.split("const mkChanChart")[1][:900] and "Eng %: Engaged ÷ New" in s1 and "first-touch" not in s1
    assert "#ch-mkchan .lx-hb-head span{white-space:nowrap" in mk and "minmax(9.5rem,max-content)" in mk and "min-width:37.5rem" in mk and "#ch-mkchan .lx-hb-x{min-width:0;white-space:nowrap;text-align:right}" in mk
    assert "#ch-mkchan .lx-hb-head span:nth-child(3),[data-page=\"mkt\"] #ch-mkchan .lx-hb-head span:nth-child(8){text-align:center}" in mk and "#ch-mkchan .lx-hwc{flex-wrap:nowrap;justify-content:center" in mk
    assert PA.apply(out) == out


def test_the_field_test_fails_the_old_page_and_passes_the_new_one():
    from src.attribution_check import field_test
    out = PA.apply(PAGE)
    builders = "def lead_attr(snap):\n    return rec.get('lead_source_category')\n"
    assert field_test(out, builders) == []
    assert ("page html", "dtouch") in field_test(PAGE, builders)
    assert any(w == "builders" for w, _ in field_test(out, "def lead_attr(snap):\n    return rec.get('lt_source_category')\n"))
    exempt = dict(out, scripts=out["scripts"] + ["x = L.rows('event_deals'); event_contacts: () => 1;"])
    assert field_test(exempt, builders) == []
    assert ("page script 3", "event_deals") in field_test(dict(out, scripts=out["scripts"] + ["y = L.rows('event_deals');"]), builders)


def test_nothing_is_written_when_an_old_text_is_missing():
    with pytest.raises(SystemExit):
        PA.apply(dict(PAGE, scripts=[S0, PAGE["scripts"][1], S2.replace("det = (r)", "dt = (r)")]))


NODE_MKS = r"""
const data = %DATA%;
class El {
  constructor(tag) { this.tag = tag; this.children = []; this._t = ''; this.style = {}; this.className = ''; this.id = ''; this.title = ''; this.handlers = {}; this.dataset = {}; }
  set textContent(v) { this._t = String(v); this.children = []; }
  get textContent() { return this._t + this.children.map((c) => c.textContent).join(''); }
  set innerHTML(v) { this.children = (String(v).match(/<(span|b)\b/g) || []).map(() => new El('span')); }
  appendChild(c) { this.children.push(c); return c; }
  prepend(...ns) { if (this._t) { const tn = new El('#text'); tn._t = this._t; this._t = ''; this.children.push(tn); } this.children.unshift(...ns); }
  replaceChildren() { this.children = []; this._t = ''; }
  addEventListener(n, f) { this.handlers[n] = f; }
  createTHead() { const h = new El('thead'); this.head = h; this.children.push(h); return h; }
  createTBody() { const b = new El('tbody'); this.children.push(b); return b; }
  createTFoot() { const b = new El('tfoot'); this.children.push(b); return b; }
  insertRow() { const r = new El('tr'); this.children.push(r); return r; }
  insertCell() { const c = new El('td'); this.children.push(c); return c; }
}
const document = { createElement: (t) => new El(t), createTextNode: (t) => { const e = new El('#text'); e.textContent = t; return e; } };
const window = {};
const draws = {}, D = (name, ids, fn) => { draws[name] = fn; };
const params = { chan: null };
const chipDraws = {}; const chipsNow = () => Object.keys(chipDraws).filter((k) => !/_k$/.test(k)).map((k) => { const e = new El('b'); chipDraws[k](e); return e.textContent; }).filter((v) => v !== '\u2014').join(' | '); const dash = { params: () => params, setParams: (o) => Object.assign(params, o), draw: (n, f) => { chipDraws[n] = f; } };
const d3 = { sum: (a, f) => a.reduce((s, x) => s + (f ? f(x) : x), 0), max: (a, f) => a.reduce((m, x) => Math.max(m, f ? f(x) : x), -Infinity), utcFormat: () => (d) => d.toISOString().slice(0, 10) };
const L = { dual: (el, ...items) => { el.replaceChildren(); const w = new El('span'); w.className = 'lx-dual'; items.forEach(([cap, v, cls]) => { const k = new El('span'), n = new El('span'), c = new El('span'); n.textContent = v; n.className = 'n' + (cls ? ' ' + cls : ''); c.textContent = cap; k.appendChild(n); k.appendChild(c); w.appendChild(k); }); el.appendChild(w); }, rows: (n) => data[n], n: (x) => Number(x).toLocaleString('en-GB', { maximumFractionDigits: 12 }), pct: (x) => Math.round(x * 100) + '%', shift: (m, k) => { const t = +m.slice(0, 4) * 12 + +m.slice(5, 7) - 1 + k; return String(Math.floor(t / 12)) + '-' + String(t % 12 + 1).padStart(2, '0'); } };
const ATA = () => data.lead_attr, actKey = (c) => String(c || '').trim().toLowerCase(), ukd = () => '2026-12-15', codeName = (c) => { const e = ((data.act_events || {}).events || []).find((x) => x.slug === c); return e ? e.name : c; };
const mkWin = () => ({ from0: '2026-10-01', upto: '2026-12-15', got0: 'g0', got: 'g', full: 'f', to: '2027-09-30' });
const mkSum = (k, ms) => (ms === 'g0' ? ({ new: 4012, engaged: 752, mql: 150 })[k] : ({ new: 3000, engaged: 30, mql: 20 })[k]);
const mkRates = () => ({ rEM: 0.2, rNE: 0.5 }), mkCapChart = () => {}, mkCapCalc = () => null;
L.mqlTarget = () => 100;
const mkTgt = (ms) => (ms === 'f' ? 1984 : 316), mkAddM = (d, n) => (+d.slice(0, 4) + Math.round(n / 12)) + d.slice(4);

const actEv = () => ((data.act_events || {}).events || []), optLbl = () => '';
%WEB%
const actOpen = new Set(); let actSel = null;
const atLbl = (f, v) => (v ? 'L:' + v : '');
const drawFunnel = (el, cols, o) => { el.funnel = { cols: cols.map((c) => [c.label, c.n, c.sub, c.conv]), o }; };
const lt = {}; L.table = (box, cols, rows, o) => { (lt[box.id || 'x'] = lt[box.id || 'x'] || []).push({ cols, rows, o }); box.tbl = { cols, rows, o }; };
const mkCoh = () => ({}); document.getElementById = () => null;
const LAT = (id) => (((ATA().leads) || {})[String(id)] || {}), ctTxt = (a) => (a && a.ct ? atLbl('ct', a.ct) + (a.ctd ? ' \u00B7 ' + atLbl('ctd', a.ctd) : '') : '\u2013');
const fdays = (x) => Math.round(x) + ' days'; d3.mean = (a) => a.reduce((s, x) => s + x, 0) / a.length;
L.hbars = (box, rows, o) => { box.hb = { rows, o }; }; L.donut = (box, rows, o) => { box.dn = { rows, o }; };
%JS%
const tiles = (name) => { const el = new El('section'); draws[name](el); return el.children.map((t) => [t.children[0].textContent, t.children[1].children.length ? t.children[1].children[0].children.map((k) => k.children[0].textContent + ' ' + k.children[1].textContent).join(' | ') : t.children[1].textContent, t.children[2].textContent, t.title]); };
const cell = (c, r) => c.f(r) + (c.f2 && c.f2(r) ? ' / ' + c.f2(r) : '');
const dump = (t) => ({ heads: t.cols.map((c) => c.h), rows: t.rows.map((r) => t.cols.map((c) => cell(c, r))), foot: t.o.foot ? t.cols.map((c) => cell(c, t.o.foot)) : null });
const leads = () => { const el = new El('div'); draws['mks_leads'](el); const tb = el.children.filter((c) => c.tbl)[0]; return { chips: chipsNow(), note: el.children[0].textContent, rows: tb ? tb.tbl.rows.map((r) => [r.id, r.nm, r.cn, r.group, r.actName, r.owner, r.st, r.pum, r.deal, r.wonAmt]) : [], heads: tb ? tb.tbl.cols.map((c) => c.h) : [] }; };
const lab = new El('div'); draws['mko_lab'](lab);
const out = { lab: lab.dn.rows.map((r) => [r.label, r.v]), vol: tiles('mks_row1'), money: tiles('mks_row2'), ops1: tiles('mko_row1'), ops2: tiles('mko_row2') };
const box = new El('div'); draws['mks_acts'](box);
out.top = box.children[0].textContent; out.outside = box.children[box.children.length - 1].textContent; out.summary = dump(box.children[1].tbl); out.openLink = box.children[1].tbl.cols[0].f2(box.children[1].tbl.rows[0]);
const sumRows = box.children[1].tbl.rows;
out.l0 = leads();
params.ldact = null; box.children[1].tbl.o.onRow(sumRows[0]); out.l_events = leads(); out.chip_events = params.ldact;
const box2 = new El('div'); draws['mks_acts'](box2); box2.children[1].tbl.o.onRow(sumRows[0]); out.cleared = params.ldact;   /* redrawn with the filter set: the same click clears it */
const box3 = new El('div'); draws['mks_acts'](box3); box3.children[1].tbl.o.onRow(sumRows[3]); out.l_other = leads(); params.ldact = null;
const pg = new El('div'); draws['mks_prog'](pg); out.fun = pg.funnel.cols; out.funOpts = Object.keys(pg.funnel.o); const ptb = new El('div'); draws['mks_progtbl'](ptb); const stT = ptb; out.stageTbl = dump(stT.tbl); out.nTextLines = pg.children.filter((c) => c.textContent).length; out.stageSort = stT.tbl.cols.map((c) => !!c.s); stT.tbl.o.onRow(stT.tbl.rows[1]); out.l_stagerow = leads(); params.ldst = null;
pg.funnel.o.onClick(1); out.l_sql = leads(); params.ldst = null;
params.lddrop = 'MQL:lost'; out.l_lost = leads(); params.lddrop = null;
params.ldact = 'Events'; params.ldst = 'SQL'; out.l_both = leads(); params.ldact = null; params.ldst = null;
params.ldlst = 'open'; out.l_open = leads(); params.ldlst = 'noowner'; out.l_noowner = leads(); params.ldlst = null;
out.ops = {}; ['events', 'webinars', 'campaigns', 'other'].forEach((k) => { const c = new El('div'); draws['tbl_act_' + k](c); out.ops[k] = c.tbl ? dump(c.tbl) : null; });
const wc = new El('div'); draws['tbl_act_webinars'](wc); const wb = wc.tbl.rows.length; params.ldact = null; wc.tbl.o.onRow(wc.tbl.rows[0]); out.webToggle = { before: wb, after: wc.tbl.rows.length, act: params.ldact }; wc.tbl.o.onRow(wc.tbl.rows[0]); out.webToggle.closed = wc.tbl.rows.length;
out.opsLeads = (() => { const el = new El('div'); draws['mko_leads'](el); return el.children[0].textContent; })();
const ctb = new El('div'); draws['mko_ct'](ctb); out.ct = dump(ctb.tbl); out.ctPill = ctb.tbl.rows.map((r) => ctb.tbl.cols[1].pill(r)); out.ctCls = ctb.tbl.rows.map((r) => ctb.tbl.cols[1].pillCls(r)); out.ctColor = ['Event', 'Email', 'Email Marketing', 'Webinar', 'Website', 'Sales/Customer Success', 'Direct Meeting Link', 'Referrals', 'Paid Media', 'Import', 'Other', 'Direct Traffic'].map((n) => [n, ctb.tbl.cols[1].pillCls({ ch: n })]);
const runF = (o) => { Object.assign(params, o); const r = leads(); Object.keys(o).forEach((k) => { params[k] = null; }); return { note: r.note, ids: r.rows.map((x) => x[0]).sort(), chips: r.chips }; };
out.f = { role: runF({ mkrole: 'Practice Manager' }), grp: runF({ mkattr: 'Marketing sourced' }), src: runF({ mksrc: 'L:Event' }), ct: runF({ mkct: 'L:Event \u00B7 L:Best Practice' }), ch: runF({ mkch: 'L:Event' }), lab: runF({ mklab: 'Hot' }), open: runF({ ldlst: 'open' }), open30: runF({ ldlst: 'open30' }), noowner: runF({ ldlst: 'noowner' }),
  combo: runF({ mkattr: 'Marketing sourced', mklab: 'Hot' }), combo2: runF({ mkrole: 'Practice Manager', mklab: 'Hot' }), openRole: runF({ ldlst: 'open', mkrole: 'No job role' }) };
const t2 = new El('section'); draws['mko_row2'](t2); out.openItem = t2.children[0].children.length;
const cp = new El('div'); out.rows = mkActRows('2026-10-01', '2026-12-15').acts.map((r) => [r.id, r.group, r.detail, r.leads]);
console.log(JSON.stringify(out));
"""


def _run_mks(data):
    import json
    import re as _re
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    web = _re.search(r"const webBase.*?return \{ ser, slugs, baseOf \};\n\};", PA.ACTIVITY_V7_JS, flags=_re.S).group(0)
    src = NODE_MKS.replace("%DATA%", json.dumps(data)).replace("%WEB%", web).replace("%JS%", PA.MKT_SUMMARY_JS)
    r = subprocess.run(["node", "-e", src], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout)


M, P, S = "lead-pipeline-id", "1654501563", "3996662008"


def _mks_data():
    lead = lambda c, cr, **k: dict({"c": c, "cr": cr, "op": M, "cu": M}, **k)  # noqa: E731
    leads = {"1": lead("Event", "2026-10-10", mq=1, sq="2026-11-01", pl=100, co="A", d2="code-x"), "2": lead("Event", "2026-10-11", mq=1, pl=200, co="B", d2="code-x"), "3": lead("Event", "2026-10-12", op=P, cu=P, d2="code-x"),
             "4": lead("Email Marketing", "2026-11-05", mq=1, pl=50, co="C", d2="camp-y"), "5": lead("Paid Media", "2026-11-06", op=P, cu=P, d2="camp-z"), "6": lead("Paid Media", "2026-11-07", op=P, cu=P, d2="camp-z"),
             "7": lead("Event", "2025-10-10", mq=1, pl=10, co="Z", d2="code-x"), "8": lead("Event", "2026-10-20", op=S, cu=S, d2="code-x"),            # last year; Strategic (counted: every pipeline)
             "9": lead("Webinar", "2026-11-09", mq=1, pl=10, co="W", d2="web-1-aaaaaaaa"), "10": lead("Direct Traffic", "2026-11-10", mq=1, pl=5, co="V"), "11": lead("Direct Traffic", "2026-11-11"),
             "12": lead("Direct Traffic", "2026-11-12", op=S, cu=S)}   # 10, 11, 12: no code: Other sources (12 is a Strategic lead: every pipeline counts)
    nb = lambda **k: dict({"pp": "default"}, **k)  # noqa: E731
    deals = {"d1": nb(pl="1", st="won", am=1000, cp=400, co="X"), "d2": nb(pl="1", st="open", am=300, co="Q"), "d3": nb(pl="2", st="won", am=500, cp=900, co="X"), "d4": nb(pl="3", st="won", am=200, cp=100, co="R"),
             "d5": nb(st="won", am=700, cd="2026-11-20"), "d6": {"pl": "1", "st": "open", "am": 9999, "co": "T", "pp": "2298660077"}, "d7": nb(pl="2", st="lost", am=5, co="U"), "d8": nb(pl="10", st="open", am=40, co="V")}
    for k, v in {"1": dict(nm="Lead One", cn="Co A", st="Connected", ow="o1"), "2": dict(nm="Lead Two", cn="Co B", st="Attempting", ow="o1"), "3": dict(nm="Lead Three", st="Attempting"), "4": dict(nm="Lead Four", st="Disqualified"),
                 "5": dict(nm="Lead Five", st="Attempting"), "6": dict(nm="Lead Six", st="Attempting"), "7": dict(st="Qualified"), "8": dict(nm="Lead Eight", st="Prospecting"), "9": dict(nm="Lead Nine", st="Attempting"),
                 "10": dict(nm="Lead Ten", st="Connected"), "11": dict(nm="Lead Eleven", st="Re-engage"), "12": dict(nm="Lead Twelve", st="Awaiting Outreach")}.items():
        leads[k].update(v)
    for k, v in {"1": ("Event", "Best Practice"), "2": ("Event", "Operational Burden"), "4": ("Email", "Form"), "9": ("Webinar", "Form"), "10": ("Website", "Form")}.items():
        leads[k].update(ct=v[0], ctd=v[1])
    mq = lambda i, jr, cr: {"id": i, "created": cr, "jr": jr, "cid": "c" + i}  # noqa: E731
    return {"lead_attr": {"labels": {"ow": {"o1": "Pat Owner"}, "group": {"Event": "Marketing sourced", "Email Marketing": "Marketing sourced", "Paid Media": "Marketing sourced", "Webinar": "Marketing sourced", "Direct Traffic": "Other"}}, "leads": leads}, "deal_lead": {"deals": deals},
            "mql_leads_a": [mq("1", "Practice Manager", "2026-10-10"), mq("2", "Practice Manager", "2026-10-11"), mq("4", "Owner", "2026-11-05")], "mql_leads_b": [mq("9", "Practice Manager", "2026-11-09"), mq("10", "Owner", "2026-11-10")],
            "lead_labels": {"1": "H", "2": "H", "4": "C", "9": "W"},
            "mkt_mql": [{"st": "Marketing Qualified Lead", "mql": "2026-10-01"}, {"st": "Marketing Qualified Lead", "mql": "2026-12-10"}, {"st": "Other", "mql": "2026-12-10"}]
            + [{"id": "c" + i, "st": "Sales Qualified Lead", "mql": "2026-09-01", "role": r} for i, r in (("1", "Practice Manager"), ("2", "Practice Manager"), ("4", "Owner"), ("9", "Practice Manager"))],     # lead 10's contact is not in the contact list
            "act_events": {"events": [{"slug": "code-x", "name": "Event | Industry Event | Expo", "start": "2026-10-07", "end": "2026-10-08"}, {"slug": "future-1", "name": "Event | Industry Event | The Future Show", "start": "2027-05-04", "end": "2027-05-05"},
                                      {"slug": "web-1-aaaaaaaa", "name": "Series W", "series": "Series W", "start": "2026-11-08", "end": "2026-11-08", "regs": 11, "att": 5, "web": 1}]},
            "mkt_activity": {"items": [{"code": "code-x", "cost": 300, "date": "2026-10-07"}, {"code": "camp-y", "cost": 50, "date": "2026-11-01"}, {"code": "camp-z", "cost": 40, "date": "2026-11-02"},
                                       {"code": "nodate", "cost": 9}, {"code": "old", "cost": 11, "date": "2025-01-01"}, {"code": "future-1", "cost": 77, "date": "2027-05-04"}]}}


def test_marketing_summary_and_operational_draws_agree_on_synthetic_data():
    out = _run_mks(_mks_data())
    # Summary tiles
    vol = {t[0]: t for t in out["vol"]}
    assert [t[0] for t in out["vol"]] == ["New contacts", "Engaged contacts", "MQLs vs target", "SQLs"] and vol["SQLs"][1] == "3 SQLs | 60% of MQLs" and vol["SQLs"][2] == "Leads"
    money = {t[0]: t for t in out["money"]}
    assert [t[0] for t in out["money"]] == ["Open pipeline", "Won to date", "Spend vs return", "Best channel"]
    assert money["Spend vs return"][1] == "£390 Spent | £1,700 Won | 336% ROI" and money["Spend vs return"][2] == "Channels with a cost only"      # ROI % = (Won − Spent) ÷ Spent on the costed activities
    assert money["Best channel"][1] == "Events Activity type | £1,700 Won | 2 MQLs" and money["Best channel"][2] == "" and "by value won" in money["Best channel"][3]   # no small line: the rule is in the tooltip
    assert money["Open pipeline"][1] == "£340" and money["Won to date"][1].startswith("£1,700 Won")
    # Activity summary
    S_ = out["summary"]
    assert S_["heads"] == ["Activity type", "Activities", "Leads", "MQLs", "Deals", "Won", "Won value", "Open pipeline", "Cost", "Cost per lead", "Cost per deal", "ROI"] and out["openLink"] == "Open in Operational →"
    rows = {r[0].split(" /")[0]: r for r in S_["rows"]}
    assert rows["Events"][1:] == ["1", "4", "2 / 300 PuM", "5", "3", "£1,700 / 1,000 PuM", "£300", "£300", "£75", "£60", "5.7×"]
    assert rows["Other sources (no cost)"][1:4] == ["–", "3", "1 / 5 PuM"] and rows["Other sources (no cost)"][8:] == ["–", "–", "–", "–"]
    assert S_["foot"][0] == "Total" and S_["foot"][2] == "11" and S_["foot"][3] == "5 / 365 PuM" and S_["foot"][4] == "6" and S_["foot"][5] == "3" and S_["foot"][8:] == ["£390", "£55.71", "£78", "4.4×"]
    assert out["top"] == "Top activity: Expo · 2 MQLs · £1,700 won" and out["outside"].startswith("Unattributed won deals closed in period (no primary lead): 1 · £700")
    # the four Operational cards equal the Summary
    ops = out["ops"]
    assert ops["events"]["heads"] == ["Name", "Start date", "End date", "Leads", "MQLs", "Deals", "Won", "Won value", "Open pipeline", "Cost", "Cost per lead", "Cost per deal", "ROI"] and ops["events"]["rows"][0][:4] == ["Expo", "2026-10-07", "2026-10-08", "4"]
    assert ops["webinars"]["heads"][1] == "Attended" and ops["webinars"]["rows"][0][0].startswith("▸ Series W") and ops["webinars"]["rows"][0][1] == "5 of 11 (45%)"
    assert ops["campaigns"]["heads"][1] == "Type" and [r[1] for r in ops["campaigns"]["rows"]] == ["L:Paid Media", "L:Email Marketing"] and ops["campaigns"]["foot"][0] == "Total (2)"
    assert ops["other"]["heads"][1] == "Lead source" and ops["other"]["rows"][0][0] == "▸ Other sources (no campaign recorded)" and len(ops["other"]["rows"]) == 1   # collapsed to one row
    num = lambda k, i: int(ops[k]["foot"][i + len(ops[k]["heads"]) - 12].split(" ")[0].replace(",", "").replace("£", "").replace("–", "0"))  # noqa: E731
    assert sum(num(k, 2) for k in ops) == 11 and sum(num(k, 3) for k in ops) == 5 and sum(num(k, 5) for k in ops) == 3 and sum(num(k, 8) for k in ops) == 390
    assert "Future Show" not in str(out["rows"]) and all("Detail" not in h for k in ops for h in ops[k]["heads"])
    # Lead progression: stages with counts, conversion between them, drop-offs split, the same definitions as the list
    assert [c[:2] for c in out["fun"]] == [["MQL 5", 5], ["SQL 3", 3], ["Opportunity 3", 3], ["Won 2", 2]] and out["fun"][0][3] == 0.6 and "onClick" in out["funOpts"]
    st = out["stageTbl"]
    assert st["heads"] == ["Stage", "Reached", "Moved on", "Still in stage", "Lost / disqualified", "Avg days in stage", "Over 30 days"] and out["nTextLines"] == 0 and all(out["stageSort"])
    assert [r[0] for r in st["rows"]] == ["MQL", "SQL", "Opportunity", "Won"] and st["rows"][0][1:] == ["5 / 100%", "3 / 60%", "1", "1", st["rows"][0][5], st["rows"][0][6]]
    assert st["rows"][1][2] == "2 / 67%" or st["rows"][2][2].startswith("2 / 67%")
    assert st["rows"][3][2:5] == ["", "", ""] and st["rows"][3][1] == "2 / 40%" and out["l_stagerow"]["note"] == "3 leads · reached SQL"
    assert sum(v for _, v in out["lab"]) == 5   # every MQL lead created in the period, including No label
    # MQLs by converting activity: Channel pill, activity, MQL leads, share, Total; a fixed colour per channel
    ctd = out["ct"]
    assert ctd["heads"] == ["Converting activity", "Channel", "MQL leads", "Share"] and sorted(r[1] for r in ctd["rows"]) == ["L:Email", "L:Event", "L:Event", "L:Webinar", "L:Website"] and ctd["foot"][0] == "Total (5 activities)" and ctd["foot"][2] == "5"
    col = dict(out["ctColor"])
    assert all(out["ctPill"]) and col["Event"] == "mkch0" and col["Email"] == col["Email Marketing"] == "mkch1" and col["Webinar"] == "mkch2" and col["Website"] == "mkch3" and col["Sales/Customer Success"] == "mkch4" and col["Direct Meeting Link"] == "mkch5"
    assert col["Referrals"] == "mkch6" and col["Paid Media"] == "mkch7" and col["Import"] == "mkch8" and col["Other"] == col["Direct Traffic"] == "mkch9" and len(set(col.values())) == 10      # a fixed, distinct colour per channel / type
    # cross-filters: every block's click filters the lead list; the count line names every filter; filters combine
    F = out["f"]
    assert F["role"]["ids"] == ["1", "2", "9"] and F["role"]["note"] == "3 leads · Practice Manager" and F["grp"]["ids"] == ["1", "2", "4", "9"] and F["src"]["ids"] == ["1", "2"] and F["ct"]["ids"] == ["1"] and F["ch"]["ids"] == ["1", "2"]
    assert F["lab"]["ids"] == ["1", "2"] and F["lab"]["note"] == "2 leads · Hot" and F["open"]["ids"] == ["1", "10", "2", "9"] and F["open30"]["ids"] == ["1", "10", "2", "9"] and F["open30"]["note"] == "4 leads · Open MQL leads over 30 days" and F["noowner"]["ids"] == ["10", "9"]
    assert F["combo"]["ids"] == ["1", "2"] and F["combo"]["note"] == "2 leads · Marketing sourced · Hot" and F["combo2"]["note"] == "2 leads · Practice Manager · Hot" and F["openRole"]["ids"] == ["10"] and F["combo"]["chips"] == ""
    assert out["webToggle"]["after"] > out["webToggle"]["before"] and out["webToggle"]["act"] is None and out["webToggle"]["closed"] == out["webToggle"]["before"]      # a webinar series row opens / closes, no filter
    # the lead list and its filters
    H = ["Lead", "Company", "Created", "Activity type", "Activity", "Owner", "Stage now", "PuM", "Deal", "Won value"]
    assert out["l0"]["heads"] == H and out["l0"]["chips"] == "" and out["l0"]["note"] == "5 MQL leads created in the period" and [r[0] for r in out["l0"]["rows"]] == ["10", "9", "4", "2", "1"]
    assert out["l0"]["rows"][4] == ["1", "Lead One", "Co A", "Events", "Expo", "Pat Owner", "Connected", 100, "2 (1 won)", 1000] and out["l0"]["rows"][0][5] == "No owner" and out["l0"]["rows"][0][4] == "No campaign recorded"
    assert out["l_events"]["note"] == "4 leads · Events" and sorted(r[0] for r in out["l_events"]["rows"]) == ["1", "2", "3", "8"] and out["chip_events"] == "Events" and out["cleared"] is None      # all pipelines; a second click clears
    assert out["l_other"]["note"] == "3 leads · Other sources" and sorted(r[0] for r in out["l_other"]["rows"]) == ["10", "11", "12"]
    assert out["l_sql"]["note"] == "3 leads · reached SQL" and out["l_lost"]["note"] == "1 lead · stopped at MQL: lost / disqualified" and [r[0] for r in out["l_lost"]["rows"]] == ["4"]
    assert out["l_both"]["note"] == "2 leads · Events · reached SQL" and sorted(r[0] for r in out["l_both"]["rows"]) == ["1", "2"] and out["l_both"]["chips"] == "Events | SQL"
    assert out["l_open"]["note"] == "4 leads · Open MQL leads" and sorted(r[0] for r in out["l_open"]["rows"]) == ["1", "10", "2", "9"] and out["l_noowner"]["note"] == "2 leads · Open MQL leads with no owner" and out["opsLeads"] == "5 MQL leads created in the period"
    # Operational tiles
    o1 = {t[0].replace("Today", "").replace("Period", "").replace("\u00a0", " "): t for t in out["ops1"]}
    assert o1["Leads created"][1] == "6 MQL | 3 Prospecting | 2 Strategic" and o1["Engaged contacts"][1] == "752 Engaged | – vs last FY" and o1["Contacts entered MQL"][1] == "150 Entered MQL | 20% of Engaged" and o1["Contacts in MQL"][1] == "2 In MQL | 1 over 30 days"
    o2 = {t[0].replace("Today", "").replace("Period", ""): t for t in out["ops2"]}
    assert o2["Open MQL leads"][1] == "4 open | 4 over 30 days" and o2["No owner"][1] == "2" and o2["No owner"][2] == "Open MQL leads with no owner" and o2["Activities run"][1] == "1 Events | 1 Webinars | 2 Campaigns" and o2["Spend vs return"][1] == money["Spend vs return"][1]



def test_cost_ratios_use_costed_activities_only():
    data = _mks_data()
    data["mkt_activity"] = {"items": [{"code": "wessex-webinar", "cost": 275, "date": "2026-11-15"}]}      # a cost on an activity with no leads in the period
    out = _run_mks(data)
    rows = {r[0].split(" /")[0]: r for r in out["summary"]["rows"]}
    assert out["summary"]["foot"][8:] == ["£275", "no leads", "no deals", "–"]           # not £275 divided by every lead, deal and £ won
    assert rows["Campaigns"][8:] == ["£275", "no leads", "no deals", "–"] and rows["Events"][8:] == ["–", "–", "–", "–"]
    money = {t[0]: t for t in out["money"]}
    assert money["Spend vs return"][1] == "£275 Spent | £0 Won | – ROI"              # (the page prints a true minus sign) the return is the won value of the costed activities; ROI % = (Won − Spent) ÷ Spent


def test_prune_backups_keeps_last_five_one_per_day_and_every_protected_row():
    day = lambda d, h: "page_backup_sales_202612%02dT%02d0000Z" % (d, h)  # noqa: E731
    keys = [day(d, h) for d in range(1, 21) for h in (9, 15)] + ["page_backup_sales_20261215T172500Z_before_rollback", "page_backup_sales_shadow_20261201T000000Z", "other"]
    rows = [{"key": k, "protected": k in (day(1, 9), day(3, 15))} for k in keys]
    gone = PA.backups_to_delete(rows, "sales")
    kept = set(k for k in keys if k.startswith("page_backup_sales_2")) - set(gone)
    assert day(1, 9) not in gone and day(3, 15) not in gone                                   # protected rows are never listed
    assert {day(20, 15), day(20, 9), day(19, 15), day(19, 9), day(18, 15)} <= kept            # the last five
    assert all(day(d, 15) in kept for d in range(14, 21))                                     # the newest of each of the last 7 days
    assert day(5, 15) in gone and day(10, 9) in gone and day(14, 9) in gone                   # older, unprotected, not the day's newest
    assert "page_backup_sales_20261215T172500Z_before_rollback" not in gone and not any("shadow" in k or k == "other" for k in gone)
    assert PA.backups_to_delete(rows, "sales_shadow") == []

    class Rest:
        def __init__(self):
            self.deleted, self.logged = [], []

        def select_all(self, table, columns="*", order="id", params=None, page=1000):
            return rows

        def upsert(self, table, rs, on_conflict, batch=500):
            assert not self.deleted                                                            # the plan is logged before anything is deleted
            self.logged += [r["key"] for r in rs]

        def delete_in(self, table, column, values, **kw):
            self.deleted += list(values)
    r = Rest()
    assert PA.prune_backups(r, "sales") == len(gone) and r.deleted == gone and r.logged == gone


def test_a_live_release_protects_the_backup_it_takes_and_the_prune_never_lists_it():
    rows = [{"key": "page_backup_sales_202612%02dT100000Z" % d, "protected": d in (2, 5)} for d in range(1, 15)]
    gone = PA.backups_to_delete(rows, "sales")
    assert "page_backup_sales_20261202T100000Z" not in gone and "page_backup_sales_20261205T100000Z" not in gone      # protected (taken before a live release)
    assert all(k in set(r["key"] for r in rows) - set(gone) for k in ("page_backup_sales_20261214T100000Z", "page_backup_sales_20261210T100000Z"))   # the last five and the one-per-day for 7 days stay


def test_new_and_engaged_follow_a_source_or_role_filter():
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    m = re.search(r"const mkNEpts = .*?\n};\n", PA.MKT_SUMMARY_JS, flags=re.S)
    data = {"mkt_chan": {"new": [["2026-09", "Event", 7], ["2026-09", "Web", 3], ["2026-10", "Event", 40], ["2026-10", "Web", 5]], "engaged": []}, "mkt_chan_d": {"from": "2026-10-26", "new": [["2026-10-27", "Event", 4], ["2026-10-27", "Web", 5]], "engaged": [["2026-10-28", "Event", 2]]},
            "mkt_role": {"new": [["2026-09", "PM", 6]], "engaged": []}, "mkt_role_d": {"from": "2026-10-01", "new": [["2026-10-02", "PM", 1]], "engaged": []}}
    src = "const data = %s; let params = {}; const dash = { params: () => params }; const L = { rows: (n) => data[n] };\n%s\nconst o = {}; o.none = mkNEpts('new'); params = { mksrc: 'Event' }; o.src = [mkNEpts('new', '2026-10-01'), mkNEpts('engaged', '2026-10-01')]; o.srcDaily = mkNEpts('new', '2026-11-01'); params = { mkrole: 'PM' }; o.role = mkNEpts('new', '2026-10-01');\nparams = { mksrc: 'Event', mkrole: 'PM' }; o.both = mkNEpts('new'); params = { mkximp: 'on' }; o.exim = mkNEpts('new', '2026-10-01'); console.log(JSON.stringify(o));" % (json.dumps(data), m.group(0))
    r = subprocess.run(["node", "-e", src], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-400:]
    o = json.loads(r.stdout)
    assert o["none"] is None and sorted(o["src"][0]) == [["2026-09-01", 7], ["2026-10-01", 40]] and o["src"][1] == []      # a period that starts before the daily series: the monthly rows, as the Contacts by stage card does
    assert sorted(o["srcDaily"]) == [["2026-10-27", 4]] and sorted(o["role"]) == [["2026-10-02", 1]]       # from the day the daily series starts: the daily rows
    assert o["both"] == [] and sorted(o["exim"]) == [["2026-09-01", 3], ["2026-09-01", 7], ["2026-10-01", 5], ["2026-10-01", 40]]
