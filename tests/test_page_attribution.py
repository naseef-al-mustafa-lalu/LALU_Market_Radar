"""page_attribution.py: the Sales page's attribution switch-over, on a made-up minimal page that carries every text the patch looks for (the real page is stored with the data,
never in the repository). Also the field test."""
import pathlib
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
HTML = ("""<h2>Before</h2>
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
<div data-page="mkt"><div data-v-live>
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
"""
S2 += "\nD('ch_mkstage', ['mkt_daily', 'mkt_cohort'], (el) => {});\nconst leadBase = () => [{ h: 'Campaign / event', w: 190, f: tl((r) => campName(LAT(r.id).d2)) }];\nconst SERX = [['cumqt', MO ? 'Cumulative target' : 'Cumulative ' + QL + ' target', C[0], 'dash', 'k.mql.cumqt']];\n"
PAGE = {"html": HTML, "scripts": [S0, 'const N = {"a-note":[["Shows","x"]],"actual-performance-and-pum-forecast":[["Shows","y"]]};', S2]}


def test_the_whole_switch_over_applies_and_is_idempotent():
    out = PA.apply(PAGE)
    h, s0, s1, s2 = out["html"], out["scripts"][0], out["scripts"][1], out["scripts"][2]
    assert "tbl_camp" not in h and 'data-draw="mko_act"' in h and 'data-draw="tbl_activity"' not in h and "<h2>Contact Detail" not in h
    assert '"activity-performance"' in s1 and '"lead-source-group"' in s1 and s1.count('"a-note"') == 1
    assert "D('tbl_activity'" in s2 and "otherwise the contact" not in s2 and "campName(LA(r).d2)" in s2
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
    assert "/*ATTR-V7*/" in s2 and "const actRows" in s2 and "act_events" in h.split('data-draw="mko_act"')[1].split(">")[0] and "mkt_activity" in h.split('data-draw="mko_act"')[1].split(">")[0]
    assert not re.search(r"\bactSlugs\b|\bactItem\b|\bactAllSlugs\b", s2) and "const campName = (slug) => (slug ? codeName(slug)" in s2 and "const prCamp = (c) => (c ? codeName(c)" in s2
    assert s2.count("rows('mkt_activity')") == 5 and "x.cost" in s2 and "x.name" in s2 and "monday ROI board as of" not in s2   # the cost lookup, and the as-of date shown above the table
    assert all("mkt_activity" in m for m in re.findall(r'data-source="([^"]*\bact_events\b[^"]*)"', h)) and "'act_events', 'mkt_activity', 'mkt_activity'" not in s2 and '"Webinars: the leads' not in s1 and "Calculated by Atlas from HubSpot" in s1
    from src.attribution_check import field_test
    assert field_test(out, "") == []
    assert ("page script 2", "a monday field other than cost") in field_test(dict(out, scripts=out["scripts"][:2] + [s2 + "\nconst bad = L.rows('mkt_activity').items.map((x) => x.leads);\n"]), "")
    # Marketing Summary (brief v1, PR 2): Volume and Money tiles, the As-of stamp and the lead-based channel table; the old contact-level channel card keeps its content under its own name
    assert 'data-draw="mks_row1"' in h and 'data-draw="mks_row2"' in h and 'data-draw="mks_chan"' in h and 'data-draw="mks_prog"' in h and 'data-draw="mkl_tiles"' not in h and 'data-draw="mks_asof"' not in h and 'data-draw="mkl_ctx"' not in h   # eight tiles; the header texts are gone
    sv = h[h.index("<h2>Are we on target?</h2>"):h.index('<div data-v-ops>')]
    heads = re.findall(r"<h2>([^<]*)", sv)
    assert heads == ["Are we on target?", "How did we get here?", "Which channels delivered?", "How did leads progress?", "What do we need next?"]                       # the five sections, in order
    assert sv.index("ch-mkmqlt") < sv.index("ch-mkmonth") < sv.index("ch-mkchanl") < sv.index("ch-mkprog") < sv.index("ch-mkcap") and 'class="mks-trend"' in sv and ".mks-trend{" in h   # tiles, trend side by side, channels, progression, contacts needed
    assert "MQL detail" not in sv and "by job role" not in sv and "ch-mkchan\"" not in sv and "⊘ filter</span> <span" in sv and 'data-draw="mks_cap"' in sv and 'data-draw="mks_month"' in sv      # removed from Summary; the badge on Contacts needed; the new month chart and capacity panel
    assert "Lead label: MQL leads created in period" in h and "Lead label: MQL leads created in period" not in sv and 'id="ch-mklife"' in h and 'id="ch-mklife"' not in sv and h.index('id="ch-mklab"') < h.index("<details")   # the donut (renamed) and New / Engaged by month moved to Operational
    assert h.count('lx-tiles six r4w mid') == 3 and ".lx-badge{margin-left:6px" not in h and "/*ATTR-V11*/" in s2   # four to a row as on Sales; the page's own badge style
    assert "Expected pace" in s2 and "'Cumulative target' :" not in s2 and '"mqls-by-month-channel"' in s1
    assert h.index('id="ch-mkchan"') > h.index("<details") and "Channel performance (contacts)" in h and "channel-performance-leads" in s1 and '"lead-progression"' in s1 and "/*ATTR-V10*/" in s2
    # Marketing Operational (brief v1, PR 4)
    ov = h[h.rindex('<div data-v-ops>'):]
    assert re.findall(r"<h2[^>]*>([^<]*)", ov) == ["Marketing Performance ", "How many leads and contacts are in the funnel?", "What did each activity deliver? ", "Where else did leads come from?"]
    assert ov.index("mko-banner") < ov.index('data-draw="mko_tiles"') < ov.index('data-draw="mko_act"') < ov.index('data-draw="mko_leads"') < ov.index("mko-three") < ov.index("<details")
    assert 'data-draw="mk_tiles"' not in h and "tbl-mkleads" not in h and "ch-mkllab" not in h and "Lead label of current MQLs" not in h and "Conversion funnel" not in h and "Contact funnel (contacts)" in h
    three = ov[ov.index("mko-three"):ov.index("<details")]
    assert [x in three for x in ("ch-mkgroup", "ch-mkform", "ch-mklab")] == [True, True, True] and three.count('class="lx-card"') == 3
    fold = ov[ov.index("<details"):]
    assert 'class="lx-card wide lx-cfold"' in fold and " open" not in fold.split(">")[0] and all(x in fold for x in ("tbl-mkstage", "ch-mkstage", "ch-mklife", "ch-mkchan", "ch-mkrolec", "tbl-mkmql", "mkscope", 'data-draw="mko_ctiles"'))
    assert "mkoOwner(r.id)" in s2 and "/*ATTR-OPS1*/" in s2 and "/*ATTR-OPS1-END*/" in s2 and '"operational-activity"' in s1 and ".mko-three{" in h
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


NODE_HARNESS = r"""
const data = %DATA%;
const L = { rows: (n) => data[n], base: () => ['2026-10', '2026-11'], rangeKey: () => 'fy', n: (x) => x };
const dash = { params: () => ({}) };
const D = () => {};
const ATA = () => data.lead_attr;
const atLbl = (f, v) => (v ? (((data.lead_attr.labels || {})[f] || {})[v] || v) : '');
%JS%
const w = actWin();
const rowsOut = actRows(w);
const listOf = (sel) => actLeadIds(sel, rowsOut, w).sort();
console.log(JSON.stringify({ lists: { ev: listOf('ev-1'), series: listOf('series:Series A'), nocode: listOf('~Import'), all: actLeadIds('ev-1', rowsOut, Object.assign({}, w, { all: true })).sort() }, w, rows: rowsOut, kids: [...rowsOut.kids].map(([k, v]) => [k, v.map((r) => r.code)]), all: actRows(Object.assign({}, w, { all: true })).map((r) => r.code), nameOf: codeName('nope'), oldName: codeName('old-camp') }));
"""


def _run_activity(data):
    import json
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    s2 = PA.apply(PAGE)["scripts"][2]   # the table as the live page gets it: the seventh pass and the eighth on top
    js = s2[s2.index("/*ATTR-V7*/"):s2.index("/*ATTR-PROSP*/")]
    src = NODE_HARNESS.replace("%DATA%", json.dumps(data)).replace("%JS%", js)
    r = subprocess.run(["node", "-e", src], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-400:]
    return json.loads(r.stdout)


def test_activity_table_is_worked_out_from_hubspot_with_cost_only_from_monday():
    data = {
        "lead_attr": {"labels": {"pc": {"leaflet_x": "Leaflet X 2026"}, "rc": {"ICP | Nov26-Jan27 | C04 | Compliance": "ICP Nov26 C04 Compliance"}, "c": {"Import": "Import"}}, "leads": {
            "1": {"c": "Event", "d2": "ev-1", "cr": "2026-10-10", "mq": 1, "pl": 1000}, "2": {"c": "Event", "d2": "ev-1", "cr": "2026-10-11", "mq": 1, "pl": 500},
            "3": {"c": "Event", "d2": "ev-1", "cr": "2026-10-12"}, "4": {"c": "Event", "d2": "ev-1", "cr": "2025-10-12", "mq": 1, "pl": 99},   # last year: outside the Period
            "5": {"c": "Webinar", "d2": "web-1", "cr": "2026-11-02"}, "6": {"c": "Import", "d2": "leaflet_x", "cr": "2026-11-03"}, "7": {"c": "Import", "d2": "old-camp", "cr": "2025-01-01"}, "8": {"c": "Import", "cr": "2026-11-05"}, "9": {"c": "Import", "cr": "2026-11-06", "mq": 1, "pl": 10},
            "10": {"c": "Email Marketing", "d2": "ICP | Nov26-Jan27 | C04 | Compliance", "cr": "2026-11-07"}, "11": {"c": "Email Marketing", "d2": "icp | nov26-jan27 | c04 | compliance", "cr": "2026-11-08"}}},
        "deal_attr": {"labels": {}, "deals": {"20": {"d2": "ev-1", "cr": "2026-10-20", "st": "won", "am": 1000.4, "cp": 8000}, "21": {"d2": "ev-1", "cr": "2026-10-21", "st": "open", "am": 2000}, "22": {"d2": "ev-1", "cr": "2026-10-22", "st": "lost", "am": 7},
                                                "23": {"d2": "ev-1", "cr": "2025-10-22", "st": "won", "am": 9, "cp": 9}}},
        "act_events": {"events": [{"slug": "ev-1", "name": "The Event", "series": "S", "start": "2026-10-07", "end": "2026-10-07", "regs": 60},
                                  {"slug": "ev-2", "name": "Not yet", "series": "S", "start": "2027-04-01", "end": "2027-04-01", "regs": 0},
                                  {"slug": "ev-3", "name": "Overlap only", "series": "S", "start": "2026-10-30", "end": "2026-11-02"}]},
        "mkt_activity": {"asof": "2026-12-15", "items": [{"code": " EV-1 ", "cost": 3000, "ref": {"leads": 999}}, {"code": "leaflet_x", "name": "Never used: HubSpot names it"}, {"code": "ICP | Nov26-Jan27 | C04 | Compliance", "cost": 400, "name": "ICP board name"}, {"code": " Old-Camp ", "name": "Old Camp (board name)"}]},
    }
    out = _run_activity(data)
    rows = {r["code"]: r for r in out["rows"]}
    e = rows["ev-1"]
    assert (e["group"], e["name"], e["regs"], e["leads"], e["mqls"], e["mql_pum"], e["deals"], e["won"], e["won_pum"], e["open"], e["cost"]) == ("Events", "The Event", 60, 3, 2, 1500, 3, 1, 8000, 2000, 3000)
    assert round(e["won_val"]) == 1000 and "att" not in e
    assert rows["web-1"]["group"] == "Webinars" and rows["web-1"]["regs"] == 0 and rows["web-1"]["att"] == 0 and rows["web-1"]["name"] == "web-1"   # a webinar shows numbers, never a dash
    assert rows["leaflet_x"]["group"] == "Campaigns" and rows["leaflet_x"]["name"] == "Leaflet X 2026" and "cost" not in rows["leaflet_x"]
    assert "ev-3" in rows and rows["ev-3"]["leads"] == 0 and "ev-2" not in rows and "old-camp" not in rows   # an event overlapping the Period shows with no leads; outside it, and codes with nothing in the Period, do not
    nc = rows["~Import"]   # no code: one row for the lead source category, no Cost; its leads are counted with the rest
    assert (nc["name"], nc["group"], nc["leads"], nc["mqls"], nc["mql_pum"]) == ("No campaign recorded · Import", "Campaigns", 2, 1, 10) and "cost" not in nc
    em, em2 = rows["ICP | Nov26-Jan27 | C04 | Compliance"], rows["icp | nov26-jan27 | c04 | compliance"]   # exact keys: two codes differing only by case are two rows, both matched to the board's slug
    assert em["leads"] == 1 and em2["leads"] == 1 and em["name"] == "ICP Nov26 C04 Compliance" and em2["name"] == "ICP board name" and em["cost"] == 400 and em2["cost"] == 400
    assert set(out["all"]) == {"ev-1", "ev-2", "ev-3", "web-1", "leaflet_x", "old-camp", "~Import", "ICP | Nov26-Jan27 | C04 | Compliance", "icp | nov26-jan27 | c04 | compliance"} and out["nameOf"] == "nope" and out["oldName"] == "Old Camp (board name)"   # the board's item name, matched trimmed and ignoring case, only when HubSpot has no name
    assert sum(r["leads"] for r in out["rows"]) == 3 + 1 + 1 + 2 + 2   # every lead created in the Period is on a row
    assert out["lists"]["ev"] == ["1", "2", "3"] and out["lists"]["all"] == ["1", "2", "3", "4"] and out["lists"]["nocode"] == ["8", "9"]   # a row's list is its Period's leads (lead 4 is from last year): as many as the row's Leads


def test_webinar_series_group_their_sessions_and_the_older_codes_without_a_suffix():
    la = lambda c, d2, cr, **k: dict({"c": c, "d2": d2, "cr": cr}, **k)  # noqa: E731
    leads = {"1": la("Webinar", "web-a-1a104459", "2026-10-11"), "2": la("Webinar", "web-a-1a104459", "2026-10-12", mq=1, pl=100), "3": la("Webinar", "web-a-6b66406d", "2026-10-18"),
             "4": la("Webinar", "web-a", "2026-10-02"), "5": la("Webinar", "web-a", "2026-10-03"),     # older codes without the suffix: the series', not a session's
             "6": la("Webinar", "web-b", "2026-10-21"), "7": la("Webinar", "web-z", "2026-10-22")}
    data = {"lead_attr": {"labels": {}, "leads": leads}, "deal_attr": {"labels": {}, "deals": {"20": {"d2": "web-a-6b66406d", "cr": "2026-10-19", "st": "won", "am": 100, "cp": 7}, "21": {"d2": "web-a", "cr": "2026-10-04", "st": "open", "am": 50}}},
            "act_events": {"events": [{"slug": "web-a-1a104459", "name": "Series A", "series": "Series A", "start": "2026-10-10", "end": "2026-10-10", "regs": 2, "att": 1, "web": 1},
                                      {"slug": "web-a-6b66406d", "name": "Series A", "series": "Series A", "start": "2026-10-17", "end": "2026-10-17", "regs": 3, "att": 2, "web": 1},
                                      {"slug": "web-b", "name": "Series B", "series": "Series B", "start": "2026-10-20", "end": "2026-10-20", "regs": 5, "web": 1},
                                      {"slug": "web-old", "name": "Series A", "series": "Series A", "start": "2025-01-01", "end": "2025-01-01", "regs": 9, "att": 9, "web": 1}]},   # last year: its registrations are not in this Period's series total
            "mkt_activity": {"items": [{"code": "web-b", "cost": 50}]}}
    out = _run_activity(data)
    rows = {r["code"]: r for r in out["rows"]}
    a = rows["series:Series A"]
    assert (a["group"], a["leads"], a["mqls"], a["mql_pum"], a["deals"], a["won"], a["won_pum"], a["open"], a["regs"], a["att"], a["series"]) == ("Webinars", 5, 1, 100, 2, 1, 7, 50, 5, 3, True)   # sessions and the older code, added up
    assert "web-a-1a104459" not in rows and "web-a" not in rows and "web-a-6b66406d" not in rows       # folded into the series, not listed twice
    assert sorted(dict(out["kids"])["series:Series A"]) == ["web-a", "web-a-1a104459", "web-a-6b66406d"]  # open it to see them (the session from last year is outside the Period)
    b, z = rows["series:Series B"], rows["web-z"]
    assert (b["leads"], b["regs"], b["cost"], b["att"]) == (1, 5, 50, 0) and (z["group"], z["leads"], z["regs"], z["att"]) == ("Webinars", 1, 0, 0)   # no dash: numbers


NODE_SUMMARY = r"""
const data = %DATA%;
class El {
  constructor(tag) { this.tag = tag; this.children = []; this._t = ''; this.style = {}; this.className = ''; this.id = ''; this.title = ''; this.handlers = {}; }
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
const dash = { params: () => params, setParams: (o) => Object.assign(params, o) };
const d3 = { sum: (a, f) => a.reduce((s, x) => s + (f ? f(x) : x), 0), max: (a, f) => a.reduce((m, x) => Math.max(m, f ? f(x) : x), -Infinity), utcFormat: () => (d) => d.toISOString().slice(0, 10) };
const L = { dual: (el, ...items) => { el.replaceChildren(); const w = new El('span'); w.className = 'lx-dual'; items.forEach(([cap, v, cls]) => { const k = new El('span'), n = new El('span'), c = new El('span'); n.textContent = v; n.className = 'n' + (cls ? ' ' + cls : ''); c.textContent = cap; k.appendChild(n); k.appendChild(c); w.appendChild(k); }); el.appendChild(w); }, rows: (n) => data[n], n: (x) => Number(x).toLocaleString('en-GB', { maximumFractionDigits: 12 }), pct: (x) => Math.round(x * 100) + '%', shift: (m, k) => { const t = +m.slice(0, 4) * 12 + +m.slice(5, 7) - 1 + k; return String(Math.floor(t / 12)) + '-' + String(t % 12 + 1).padStart(2, '0'); } };
const ATA = () => data.lead_attr, actKey = (c) => String(c || '').trim().toLowerCase(), ukd = () => '2026-12-15', codeName = (c) => c;
const mkWin = () => ({ from0: '2026-10-01', upto: '2026-12-15', got0: 'g0', got: 'g', full: 'f', to: '2027-09-30' });
const mkSum = (k, ms) => (ms === 'g0' ? ({ new: 4012, engaged: 752 })[k] : ({ new: 3000, engaged: 30 })[k]);
const mkRates = () => ({ rEM: 0.2, rNE: 0.5 }), mkCapChart = () => {}, mkCapCalc = () => null;
L.mqlTarget = () => 100;
const mkTgt = (ms) => (ms === 'f' ? 1984 : 316), mkAddM = (d, n) => (+d.slice(0, 4) + Math.round(n / 12)) + d.slice(4);
%JS%
const tiles = (name) => { const el = new El('section'); draws[name](el); return el.children.map((t) => [t.children[0].textContent, t.children[1].children.length ? t.children[1].children[0].children.map((k) => k.children[0].textContent + ' ' + k.children[1].textContent + (/cv-/.test(k.children[0].className) ? ' [' + k.children[0].className.replace('n ', '') + ']' : '')).join(' | ') : t.children[1].textContent, t.children[2].textContent, t.title, t.children[0].children.map((b) => b.className)]); };
const cur = mkCohort('2026-10-01', '2026-12-15');
const slim = (r) => ({ name: r.name, leads: r.leads, mqls: r.mqls, sql: r.sql, pumM: mkOrgSum(r.pumM), deals: r.deals, won: r.won, wonAmt: r.wonAmt, pumW: mkOrgSum(r.pumW), openN: r.openN, pipe: r.pipe, cost: r.cost, perMql: mkPerMql(r), roi: mkRoi(r), sqlPct: mkSqlPct(r) });
const out = { rows: cur.rows.map(slim), tot: slim(cur.tot), un: cur.un, undated: cur.undated, outsideCost: cur.outside, perMql: cur.perMql, roi: cur.roi, vol: tiles('mks_row1'), money: tiles('mks_row2') };
const box = new El('div'); draws['mks_chan'](box);
out.top = box.children[0].textContent; out.outside = box.children[box.children.length - 1].textContent;
out.groups = box.children[1].children[0].children[0].children[0].children.map((th) => th.textContent + ':' + (th.colSpan || 1)); out.table = box.children[1].children[0].children[0].children[1].children.map((th) => th.textContent);
params.chan = 'Events'; out.eventsOnly = tiles('mks_row2'); params.chan = null;
const walk = (e, f) => { f(e); e.children.forEach((c) => walk(c, f)); };
const mo = new El('div'); draws['mks_month'](mo); out.segs = []; walk(mo, (e) => { if (e.title) out.segs.push(e.title); });
walk(mo, (e) => { if (e.title && e.title.startsWith('Events:') && e.handlers.click && params.chan === null) e.handlers.click(); }); out.chanAfterClick = params.chan; params.chan = null;
const cp = new El('div'); draws['mks_cap'](cp); out.cap = [cp.children[0].children[0].children.map((k) => k.children[0].textContent + ' / ' + k.children[1].textContent), cp.children[1].children[0].textContent];
const pg = new El('div'); draws['mks_prog'](pg); out.prog = pg.children.map((r) => (r.children.length ? r.children.map((c) => c.textContent).join(' | ') : r.textContent));
console.log(JSON.stringify(out));
"""


def _run_summary(data):
    import json
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    src = NODE_SUMMARY.replace("%DATA%", json.dumps(data)).replace("%JS%", PA.MKT_SUMMARY_JS)
    r = subprocess.run(["node", "-e", src], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-600:]
    return json.loads(r.stdout)


def test_marketing_summary_cohort_figures_tiles_and_channel_table_from_synthetic_data():
    M, P, S = "lead-pipeline-id", "1654501563", "3996662008"
    lead = lambda c, cr, **k: dict({"c": c, "cr": cr, "op": M, "cu": M}, **k)  # noqa: E731
    leads = {"1": lead("Event", "2026-10-10", mq=1, sq="2026-11-01", pl=100, co="A", d2="code1"), "2": lead("Event", "2026-10-11", mq=1, pl=200, co="B", d2="code1"), "3": lead("Event", "2026-10-12", op=P, cu=P, d2="code1"),
             "4": lead("Email Marketing", "2026-11-05", mq=1, pl=50, co="C", d2="code2"), "5": lead("Paid Media", "2026-11-06", op=P, cu=P, d2="code5"), "6": lead("Paid Media", "2026-11-07", op=P, cu=P, d2="code5"),
             "7": lead("Event", "2025-10-10", mq=1, pl=10, co="Z", d2="code1"), "8": lead("Event", "2026-10-20", op=S, cu=S),            # last year; Strategic (not in the cohort)
             "9": lead("Event", "2025-10-15", mq=1, pl=10, co="Y"), "10": lead("Event", "2025-11-15", pl=10, co="W"), "11": lead("Webinar", "2026-11-09", op=P, cu=P, d2="code3")}
    deals = {"d1": {"pl": "1", "st": "won", "am": 1000, "cp": 400, "co": "X"}, "d2": {"pl": "1", "st": "open", "am": 300, "co": "Q"}, "d3": {"pl": "2", "st": "won", "am": 500, "cp": 900, "co": "X"},   # d1 and d3 are one organisation: its PuM once
             "d4": {"pl": "3", "st": "won", "am": 200, "cp": 100, "co": "R"}, "d5": {"st": "won", "am": 700, "cd": "2026-11-20"}, "d6": {"pl": "7", "st": "won", "am": 99, "co": "S"},             # d5: unattributed; d6: its lead is last year's
             "d7": {"pl": "1", "st": "lost", "am": 5, "co": "T"}}
    data = {"lead_attr": {"leads": leads}, "deal_lead": {"deals": deals}, "act_events": {"events": [{"slug": "Code1", "start": "2026-10-07"}, {"slug": "code4", "start": "2025-01-01"}]},
            "mkt_activity": {"items": [{"code": " CODE1 ", "cost": 300}, {"code": "code2", "cost": 50}, {"code": "code3", "cost": 80}, {"code": "code4", "cost": 20}, {"code": "code5", "cost": 40}, {"code": "code6", "cost": 9}, {"code": "code7", "cost": 11, "date": "2026-11-30"}, {"code": "code8", "cost": 6, "date": "2027-02-01"}]}, "recon": {"asof": "2026-12-15"}}
    del data["mkt_activity"]["items"][2]["cost"]   # code3 has no cost: only its leads count
    out = _run_summary(data)
    rows = {r["name"]: r for r in out["rows"]}
    e = rows["Events"]
    assert (e["leads"], e["mqls"], e["sql"], e["pumM"], e["deals"], e["won"], e["wonAmt"], e["pumW"], e["openN"], e["pipe"], e["cost"]) == (3, 2, 1, 300, 5, 3, 1700, 1000, 1, 300, 300)   # 5 deals (a lost one too), each once; PuM once per organisation (X: 900)
    assert rows["Email"]["mqls"] == 1 and rows["Email"]["cost"] == 50 and rows["Webinars"]["leads"] == 1 and rows["Strategic"]["leads"] if "Strategic" in rows else True
    p = rows["Paid media (incl. Cardiff leaflet)"]
    assert (p["leads"], p["mqls"], p["cost"], p["perMql"], p["sqlPct"], p["roi"]) == (2, 0, 40, "no MQLs", "no MQLs", "0×")                  # cost but no MQLs; cost and nothing won
    assert rows["Webinars"]["perMql"] == "–" and rows["Webinars"]["roi"] == "–" and rows["Website"]["cost"] == 0                              # a dash is only ever "no cost recorded"
    assert out["tot"]["leads"] == 7 and out["tot"]["mqls"] == 3 and out["tot"]["deals"] == 5 and out["tot"]["wonAmt"] == 1700 and out["tot"]["cost"] == 401     # the Strategic lead is not in the cohort; d6/d7 aside
    assert out["un"] == {"n": 1, "amt": 700} and out["undated"] == 9                                                                           # unattributed won deals sit outside the totals
    assert round(out["perMql"], 2) == round(401 / 3, 2) and round(out["roi"], 3) == round(1700 / 401, 3)                                        # the total uses the costed channels (all MQLs here are on costed channels)
    vol = {t[0].replace("⊘ filter", ""): t for t in out["vol"]}; badges = [t[0] for t in out["vol"] if "⊘ filter" in t[0]]
    assert [t[0].replace("⊘ filter", "") for t in out["vol"]] == ["New contacts", "Engaged contacts", "MQLs vs target", "MQL → SQL"] and [t[0] for t in out["money"]] == ["Open pipeline", "Won to date", "Spend vs return", "Best channel⊘ filter"]   # eight tiles, four to a row
    assert vol["New contacts"][1] == "4,012" and vol["New contacts"][2] == "▲ 34% · Contacts" and vol["Engaged contacts"][1] == "752" and vol["Engaged contacts"][2] == "– · Contacts"   # the arrow comes first, as on the other pages; last year's engaged was under 50: a dash
    assert badges == ["New contacts⊘ filter", "Engaged contacts⊘ filter", "MQLs vs target⊘ filter"] and all(t[4] == ["lx-at pill-fixed"] for t in out["vol"] if "⊘ filter" in t[0])   # the tiles that ignore filters say so, with the page's own pill
    assert vol["MQLs vs target"][1] == "3 MQLs | 0% Of FY [cv-low cv-bad]" and vol["MQLs vs target"][2] == "– · Leads · Behind by 313 (316 due by today) · 350 PuM"   # two values as the page's multi-value tiles do; 2 MQLs a year ago: under 50, so a dash
    assert vol["MQL → SQL"][1] == "33%"
    money = {t[0].replace("⊘ filter", ""): t for t in out["money"]}
    assert money["Open pipeline"][1] == "£300" and money["Won to date"][1] == "£1,700 Won | 1,000 PuM" and money["Won to date"][2] == "3 deals"
    assert money["Spend vs return"][1] == "£401 Spent | £1,700 Won" and money["Spend vs return"][2] == "£4.24 back per £1 · channels with a cost only"      # a cost dated by monday and with no leads yet counts; only costed channels
    assert money["Best channel"][1] == "Events" and money["Best channel"][2] == "£1,700 won · 2 MQLs · by value won"
    nl = rows["Cost with no leads yet"]
    assert nl["cost"] == 11 and nl["leads"] == 0 and out["outsideCost"] == 26 and out["undated"] == 9     # monday's date was the last fallback; costs dated outside the period (an event last year, monday’s date next year); one with no date anywhere
    assert out["top"] == "Top activity: code1 (2 MQLs, £1,700 won to date) | Cheapest MQLs: Email at £50" and "Top channel" not in out["top"]
    assert out["groups"] == [":1", "Volume:2", "Conversion:3", "Value:2", "Return:3"] and out["table"][0] == "Channel" and "MQLs ▼" in out["table"] and out["outside"].startswith("Unattributed won deals closed in period (no primary lead): 1 · £700") and "Undated cost (all periods): £9" in out["outside"]
    assert out["prog"][0].startswith("MQL · 3") and out["prog"][1].startswith("SQL · 2 · 67% of MQL") and out["prog"][2].startswith("Opportunity · 2 · 100% of SQL") and out["prog"][3].startswith("Won · 2 · 100% of Opportunity")
    assert "1 still in stage · median 22 d in stage" in out["prog"][0] and out["prog"][-1].startswith("Leads from this period are on average ")
    assert out["segs"] == ["Events: 2 MQLs in 2026-10", "Email: 1 MQLs in 2026-11"] and out["chanAfterClick"] == "Events"      # stacked by channel; a click on a segment filters to that channel
    assert out["cap"][0] == ["1,197 / MQLs still needed this FY", "11,970 / Contacts needed", "1,197 / Contacts needed per month (10 left)"] and out["cap"][1] == "Detail"   # a slim strip of three figures; the detail expands below
    only = {t[0].replace("⊘ filter", ""): t for t in out["eventsOnly"]}
    assert only["Spend vs return"][1] == "£300 Spent | £1,700 Won" and only["Open pipeline"][1] == "£300" and only["Best channel"][1] == "Events"   # a channel chip filters the tiles that follow it; Best channel ignores it



NODE_OPS_TAIL = r"""
const actEv = () => ((data.act_events || {}).events || []);
%WEB%
const actOpen = new Set(), LAT = (id) => data.lead_attr.leads[id] || {}, atLbl = (f, v) => (v ? 'L:' + v : ''), liveLeadRows = () => data.live, ageDays = (d) => Math.round((Date.parse('2026-12-15') - Date.parse(d)) / 864e5);
const campName = (s) => s, srcTxt = (a) => a.c || '–', ctTxt = (a) => a.ct || '–';
L.table = (box, cols, rows) => { box.cols = cols.map((c) => c.h); box.rows = rows; };
L.hs = () => '';
%JS%
%OPS%
const walk = (e, f) => { f(e); e.children.forEach((c) => walk(c, f)); };
const tiles = (name) => { const el = new El('section'); draws[name](el); return el.children.map((t) => [t.children[0].textContent, t.children[1].textContent, t.children[2].textContent]); };
const out = { tiles: tiles('mko_tiles'), ctiles: tiles('mko_ctiles') };
const bn = new El('div'); draws['mko_banner'](bn); out.banner = bn.textContent; bn.children[2].handlers.click({}); out.nav = Object.assign({}, params);
const act = new El('div'); draws['mko_act'](act);
const tab = () => { const t = act.children[0].children[0]; const rows = []; t.children[1].children.forEach((tr) => rows.push(tr.children.map((c) => c.children.length ? c._t : c.textContent))); return rows; };
out.heads = act.children[0].children[0].head.children[0].children.map((c) => c.textContent);
out.table = tab();
const ld = new El('div'); draws['mko_leads'](ld); out.all = [ld.children[0].textContent, ld.children[1].rows.map((r) => r.id).sort()];
params.act = 'code-x'; const ld2 = new El('div'); draws['mko_leads'](ld2); out.sel = [ld2.children[0].textContent, ld2.children[1].rows.map((r) => r.id).sort()];
params.act = '~Paid Media'; const ld3 = new El('div'); draws['mko_leads'](ld3); out.nc = ld3.children[0].textContent;
console.log(JSON.stringify(out));
"""


def test_marketing_operational_tiles_banner_aligned_table_and_one_list_from_synthetic_data():
    import json
    import re as _re
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    M, P, S = "lead-pipeline-id", "1654501563", "3996662008"
    lead = lambda c, cr, **k: dict({"c": c, "cr": cr, "op": M, "cu": M}, **k)  # noqa: E731
    leads = {"1": lead("Event", "2026-10-10", mq=1, sq="2026-11-01", pl=100, co="A", d2="code-x", ow="9"), "2": lead("Event", "2026-10-11", mq=1, pl=200, co="B", d2="code-x"), "3": lead("Event", "2026-10-12", op=P, cu=P, d2="code-x"),
             "4": lead("Paid Media", "2026-11-06", op=P, cu=P), "5": lead("Paid Media", "2026-11-07", op=P, cu=P), "6": lead("Event", "2026-10-20", op=S, cu=S), "7": lead("Webinar", "2026-11-09", mq=1, d2="web-1-aaaaaaaa", pl=10, co="W")}
    data = {"lead_attr": {"labels": {"ow": {"9": "Pat Owner"}}, "leads": leads}, "deal_lead": {"deals": {"d1": {"pl": "1", "st": "won", "am": 1000, "cp": 400, "co": "X"}}},
            "act_events": {"events": [{"slug": "code-x", "name": "Expo", "start": "2026-10-07", "end": "2026-10-08"},
                                      {"slug": "web-1-aaaaaaaa", "name": "Series W", "series": "Series W", "start": "2026-11-08", "end": "2026-11-08", "regs": 11, "att": 5, "web": 1}]},
            "mkt_activity": {"items": [{"code": "code-x", "cost": 300}]}, "mkt_mql": [{"st": "Marketing Qualified Lead", "mql": "2026-10-01"}, {"st": "Marketing Qualified Lead", "mql": "2026-12-10"}, {"st": "Other", "mql": "2026-12-10"}],
            "live": [{"id": "1", "created": "2026-10-10"}, {"id": "2", "created": "2026-10-11"}, {"id": "9", "created": "2026-12-01", "pl": 1}], "mql_leads_a": [{"id": "1", "name": "Lead One"}], "mql_leads_b": [], "prosp_leads": [], "strat_leads": []}
    web = _re.search(r"const webBase.*?return \{ ser, slugs, baseOf \};\n\};", PA.ACTIVITY_V7_JS, flags=_re.S).group(0)
    src = NODE_SUMMARY.split("%JS%")[0].replace("%DATA%", json.dumps(data)) + NODE_OPS_TAIL.replace("%WEB%", web).replace("%JS%", PA.MKT_SUMMARY_JS).replace("%OPS%", PA.MKT_OPERATIONAL_JS)
    r = subprocess.run(["node", "-e", src], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-800:]
    out = json.loads(r.stdout)
    t = {x[0].replace("Today", ""): x for x in out["tiles"]}
    assert [x[0] for x in out["tiles"]] == ["MQL leads", "Prospecting leads", "Strategic leads", "Contacts entered MQL", "Contacts in MQL todayToday"]
    assert (t["MQL leads"][1], t["Prospecting leads"][1], t["Strategic leads"][1]) == ("3", "3", "1") and t["Contacts in MQL today"][1] == "2" and t["Contacts in MQL today"][2] == "1 over 30 days"
    assert [x[0] for x in out["ctiles"]] == ["New contacts", "Engaged contacts"]
    assert out["banner"].startswith("Open MQLs2 open MQLs · oldest 66 days · 1 with no owner") and out["nav"]["tab"] == "mql" and out["nav"]["vmql"] == "live"
    assert out["heads"] == ["Name", "Detail", "Leads", "MQLs", "MQL → SQL", "Deals (won)", "Won to date", "Pipeline", "Cost", "ROI"]
    names = [r[0] for r in out["table"]]
    assert names[0] == "Events" and "code-x" in names and names.index("Webinars") > names.index("code-x") and names[-1].startswith("▸ No campaign recorded") and "Campaigns" in names
    expo = next(r for r in out["table"] if r[0] == "code-x")
    assert expo[1] == "2026-10-07 – 2026-10-08" and expo[2] == "3" and expo[3] == "2" and expo[4] == "50%" and expo[5] == "1 (1)" and expo[6] == "£1,000" and expo[8] == "£300" and expo[9] == "3.3×"
    web_row = next(r for r in out["table"] if r[0].startswith("▸ Series W"))
    assert web_row[1] == "5 of 11 (45%)" and web_row[2] == "1" and web_row[3] == "1"
    assert out["all"][0].startswith("MQL leads created in the period (3)") and out["all"][1] == ["1", "2", "7"]
    assert out["sel"][0].startswith("Leads from code-x (3)") and out["sel"][1] == ["1", "2", "3"]        # every lead of the row, the non-MQL one too
    assert out["nc"].startswith("Leads from")
