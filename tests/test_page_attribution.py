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
HTML = ("""<h2>Before</h2><h2 id="sec-camp">Campaigns and Events <span></span></h2><div id="tbl-camp" data-draw="tbl_camp"></div><h2>Contact Detail</h2>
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
<div data-v-ops>x</div></div>
"""
S2 += "\nD('ch_mkstage', ['mkt_daily', 'mkt_cohort'], (el) => {});\nconst SERX = [['cumqt', MO ? 'Cumulative target' : 'Cumulative ' + QL + ' target', C[0], 'dash', 'k.mql.cumqt']];\n"
PAGE = {"html": HTML, "scripts": [S0, 'const N = {"a-note":[["Shows","x"]],"actual-performance-and-pum-forecast":[["Shows","y"]]};', S2]}


def test_the_whole_switch_over_applies_and_is_idempotent():
    out = PA.apply(PAGE)
    h, s0, s1, s2 = out["html"], out["scripts"][0], out["scripts"][1], out["scripts"][2]
    assert "tbl_camp" not in h and 'data-draw="tbl_activity"' in h and "<h2>Contact Detail" in h
    assert '"activity-performance"' in s1 and '"lead-source-group"' in s1 and s1.count('"a-note"') == 1
    assert "D('tbl_activity'" in s2 and "otherwise the contact" not in s2 and "campName(LA(r).d2)" in s2
    assert "(sample *)" not in h and 'data-draw="pr2_tiles"' in h and 'data-draw="tbl_prcamp"' in h and "As of today" in h and "tbl-prcamp-s" in h
    assert 'data-seg="tsrc"' not in h and 'data-seg="mktouch"' not in h and 'data-seg="dtouch"' not in h and 'data-draw="tbl_origgroup"' in h and 'data-draw="tbl_wongroup"' in h
    assert "mk-srcgroup" not in h and "What Turned Them into MQLs" not in h and "tbl_leadsrc" not in h
    assert "(contact-level)" in h and h.count("(contact-level)") == 3 and "marketing source filter" not in h and "Lead and deal source" in h
    assert "Latest touch source" not in s2 and "'lead_attr', 'act_events', 'mkt_activity'];" in s2 and "SBS = ['strat_leads', 'lead_attr', 'act_events', 'mkt_activity']" in s2
    assert "window.__dealKeys" in s0 and "fsrc" not in s0 and "fsrc" not in s2 and "dtouch" not in s2 and "mkLT" not in s2 and "mkt_mql_lt" not in s2 and "okSrc(r.fc)" not in s2
    assert s2.count("srcPass(r, ") == 5 and "leadGroupTable" in s2 and "data-seg=tsrc" not in s2
    assert "lead_attr" in h.split('data-draw="tbl_sb_det"')[1].split(">")[0] and "deal_attr" in h.split('data-draw="tbl_adeals"')[1].split(">")[0] and "deal_attr" in h.split('data-draw="ch_dsrc"')[1].split(">")[0]
    assert "startedStrat" in s2 and "filter(startedStrat)" in s2 and "startedProsp(r))" in s2 and "mql_leads_a" in s2.split("const mq =")[1][:300] and "or are in it now" in h and "mql_src" not in s2
    assert "differ by design" not in h and "agree like the other checks" in h and h.count("agree like the other checks") == 1
    # Activity performance is calculated from HubSpot; monday gives Cost only, and no monday item name is used anywhere
    assert "/*ATTR-V7*/" in s2 and "const actRows" in s2 and "act_events" in h.split('data-draw="tbl_activity"')[1].split(">")[0] and "mkt_activity" in h.split('data-draw="tbl_activity"')[1].split(">")[0]
    assert not re.search(r"\bactSlugs\b|\bactItem\b|\bactAllSlugs\b", s2) and "const campName = (slug) => (slug ? codeName(slug)" in s2 and "const prCamp = (c) => (c ? codeName(c)" in s2
    assert s2.count("rows('mkt_activity')") == 4 and "x.cost" in s2 and "x.name" in s2 and "monday ROI board as of" not in s2   # the cost lookup, and the as-of date shown above the table
    assert all("mkt_activity" in m for m in re.findall(r'data-source="([^"]*\bact_events\b[^"]*)"', h)) and "'act_events', 'mkt_activity', 'mkt_activity'" not in s2 and '"Webinars: the leads' not in s1 and "Calculated by Atlas from HubSpot" in s1
    from src.attribution_check import field_test
    assert field_test(out, "") == []
    assert ("page script 2", "a monday field other than cost") in field_test(dict(out, scripts=out["scripts"][:2] + [s2 + "\nconst bad = L.rows('mkt_activity').items.map((x) => x.leads);\n"]), "")
    # Marketing Summary (brief): five questions, the page's own components, contact-level cards moved to Operational
    sv = h[h.index("<h2>Are we on target?</h2>"):h.index('<div data-v-ops>')]
    assert re.findall(r"<h2>([^<]*)", sv) == ["Are we on target?", "How did we get here?", "Which channels delivered?", "How did leads progress?", "What do we need next?"]
    assert sv.index("ch-mkmqlt") < sv.index("ch-mkchanl") < sv.index("ch-mkprog") < sv.index("ch-mkcap") and sv.count("lx-tiles six r4w mid") == 2 and 'data-draw="mks_asof"' in h
    assert all(x not in sv for x in ("tbl-mkleads-l", "ch-mkrolecl", 'id="ch-mkchan"', "ch-mklife", "ch-mklab", "Stage Movement")) and 'id="ch-mkcapx"' in sv and 'data-draw="mks_cap"' in sv
    assert all(x in h for x in ('id="ch-mkchan"', 'id="ch-mklife"', 'id="ch-mklab"', "Channel performance (contacts)", "Lead label: MQL leads created in period")) and h.index('id="ch-mkchan"') < h.index("<h2>Contact Detail</h2>")
    assert "Expected pace" in s2 and "'Cumulative target' :" not in s2 and "/*ATTR-MKS1*/" in s2 and "#ch-mkchanl .lx-scroll{max-height:none}" in h and "#ch-mkcapx{min-height:0}" in h and '"channel-performance-leads"' in s1 and '"lead-progression"' in s1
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


NODE_MKS = r"""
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
const ATA = () => data.lead_attr, actKey = (c) => String(c || '').trim().toLowerCase(), ukd = () => '2026-12-15', codeName = (c) => 'Event | Industry Event | ' + c;
const mkWin = () => ({ from0: '2026-10-01', upto: '2026-12-15', got0: 'g0', got: 'g', full: 'f', to: '2027-09-30' });
const mkSum = (k, ms) => (ms === 'g0' ? ({ new: 4012, engaged: 752 })[k] : ({ new: 3000, engaged: 30 })[k]);
const mkRates = () => ({ rEM: 0.2, rNE: 0.5 }), mkCapChart = () => {}, mkCapCalc = () => null;
L.mqlTarget = () => 100;
const mkTgt = (ms) => (ms === 'f' ? 1984 : 316), mkAddM = (d, n) => (+d.slice(0, 4) + Math.round(n / 12)) + d.slice(4);

const drawFunnel = (el, cols, o) => { el.funnel = { cols: cols.map((c) => [c.label, c.n, c.sub, c.conv]), o }; };
const lt = {}; L.table = (box, cols, rows, o) => { lt.cols = cols; lt.rows = rows; lt.o = o; };
const mkCoh = () => ({});
%JS%
const tiles = (name) => { const el = new El('section'); draws[name](el); return el.children.map((t) => [t.children[0].textContent, t.children[1].children.length ? t.children[1].children[0].children.map((k) => k.children[0].textContent + ' ' + k.children[1].textContent).join(' | ') : t.children[1].textContent, t.children[2].textContent, t.title]); };
const out = { vol: tiles('mks_row1'), money: tiles('mks_row2') };
params.chan = 'Events'; out.pills = tiles('mks_row1').concat(tiles('mks_row2')).filter((t) => /filter/.test(t[0])).map((t) => t[0]); params.chan = null;
const box = new El('div'); draws['mks_chan'](box);
out.top = box.children[0].textContent; out.outside = box.children[box.children.length - 1].textContent;
const sum = (r) => ({ name: r.name, leads: lt.cols[1].f(r), mqls: lt.cols[2].f(r), pum: lt.cols[2].f2(r), l2m: lt.cols[3].f(r), m2s: lt.cols[4].f(r), deals: lt.cols[5].f(r), won: lt.cols[6].f(r), wonPum: lt.cols[6].f2(r), pipe: lt.cols[7].f(r), cost: lt.cols[8].f(r), per: lt.cols[9].f(r), roi: lt.cols[10].f(r) });
out.heads = lt.cols.map((c) => c.h); out.rows = lt.rows.map(sum); out.foot = sum(lt.o.foot);
const pg = new El('div'); draws['mks_prog'](pg); out.fun = pg.funnel.cols; out.nonmql = pg.children[pg.children.length - 1].textContent;
const cp = new El('div'); draws['mks_cap'](cp); out.cap = [cp.children[0].children.map((k) => k.children[0].textContent + ' / ' + k.children[1].textContent), cp.title];
const as = new El('p'); draws['mks_asof'](as); out.asof = as.textContent;
console.log(JSON.stringify(out));
"""


def test_marketing_summary_tiles_channel_table_progression_and_cost_from_synthetic_data():
    import json
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    M, P, S = "lead-pipeline-id", "1654501563", "3996662008"
    lead = lambda c, cr, **k: dict({"c": c, "cr": cr, "op": M, "cu": M}, **k)  # noqa: E731
    leads = {"1": lead("Event", "2026-10-10", mq=1, sq="2026-11-01", pl=100, co="A", d2="code1"), "2": lead("Event", "2026-10-11", mq=1, pl=200, co="B", d2="code1"), "3": lead("Event", "2026-10-12", op=P, cu=P, d2="code1"),
             "4": lead("Email Marketing", "2026-11-05", mq=1, pl=50, co="C", d2="code2"), "5": lead("Paid Media", "2026-11-06", op=P, cu=P, d2="code5"), "6": lead("Paid Media", "2026-11-07", op=P, cu=P, d2="code5"),
             "7": lead("Event", "2025-10-10", mq=1, pl=10, co="Z", d2="code1"), "8": lead("Event", "2026-10-20", op=S, cu=S)}
    nb = lambda **k: dict({"pp": "default"}, **k)  # noqa: E731
    deals = {"d1": nb(pl="1", st="won", am=1000, cp=400, co="X"), "d2": nb(pl="1", st="open", am=300, co="Q"), "d3": nb(pl="2", st="won", am=500, cp=900, co="X"), "d4": nb(pl="3", st="won", am=200, cp=100, co="R"),   # d4: a Prospecting lead, not an MQL
             "d5": nb(st="won", am=700, cd="2026-11-20"), "d6": {"pl": "1", "st": "open", "am": 9999, "co": "T", "pp": "2298660077"},       # d5 unattributed; d6 is in another pipeline: in no figure
             "d7": nb(pl="2", st="lost", am=5, co="U")}
    data = {"lead_attr": {"leads": leads}, "deal_lead": {"deals": deals}, "act_events": {"events": []},
            "mkt_activity": {"items": [{"code": "code1", "cost": 300, "date": "2026-10-07"}, {"code": "code2", "cost": 50, "date": "2026-11-01"}, {"code": "code5", "cost": 40, "date": "2026-11-02"},
                                       {"code": "code6", "cost": 9}, {"code": "code7", "cost": 11, "date": "2025-01-01"}]}}
    src = NODE_MKS.replace("%DATA%", json.dumps(data)).replace("%JS%", PA.MKT_SUMMARY_JS)
    r = subprocess.run(["node", "-e", src], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-800:]
    out = json.loads(r.stdout)
    rows = {x["name"]: x for x in out["rows"]}
    e = rows["Events"]
    assert (e["leads"], e["mqls"], e["pum"], e["deals"], e["won"], e["won"], e["pipe"], e["cost"]) == ("3", "2", "300 PuM", "5 (3)", "£1,700", "£1,700", "£300", "£300")   # Sales Pipeline deals only: d6 is left out; each deal once
    assert rows["Paid media (incl. Cardiff leaflet)"]["m2s"] == "no MQLs" and rows["Paid media (incl. Cardiff leaflet)"]["roi"] == "0×" and rows["Webinars"]["per"] == "–"
    assert out["foot"]["name"] == "Total" and out["foot"]["leads"] == "6" and out["foot"]["mqls"] == "3" and out["foot"]["deals"] == "5 (3)" and out["foot"]["cost"] == "£390"   # code6 (no Start Date) and code7 (last year) are outside
    assert out["heads"] == ["Channel", "Leads", "MQLs", "Lead → MQL", "MQL → SQL", "Deals (won)", "Won to date", "Pipeline", "Cost", "£/MQL", "ROI"]
    assert out["outside"].startswith("Unattributed won deals closed in period (no primary lead): 1 · £700")
    assert out["top"].startswith("Top activity: code1 · 2 MQLs · £1,700 won")   # the event name only, without its HubSpot category prefix
    assert not any("filter" in t[0] for t in out["vol"] + out["money"]) and all("Ignores a channel filter" in t[3] for t in out["vol"] if t[0] in ("New contacts", "Engaged contacts", "MQLs vs target")) and out["pills"] == ["New contacts⊘ filter", "Engaged contacts⊘ filter", "MQLs vs target⊘ filter", "Best channel⊘ filter"]
    assert out["fun"][0][:2] == ["MQL", 3] and out["fun"][1][:2] == ["SQL", 2] and out["fun"][2][:2] == ["Opportunity", 2] and out["fun"][3][:2] == ["Won", 2] and out["nonmql"] == "Tiles and table also include 1 deal (1 won) from non-MQL leads."
    vol = {t[0].replace("⊘ filter", ""): t for t in out["vol"]}
    assert [t[0].replace("⊘ filter", "") for t in out["vol"]] == ["New contacts", "Engaged contacts", "MQLs vs target", "MQL → SQL"] and vol["MQLs vs target"][2].startswith("– · Behind by 313 (316 due by today)") and "PuM" in vol["MQLs vs target"][3]
    money = {t[0].replace("⊘ filter", ""): t for t in out["money"]}
    assert money["Open pipeline"][1] == "£300" and money["Open pipeline"][2] == "1 open deals" and "Sales Pipeline deals only (excludes Freemium conversions and renewals)" in money["Open pipeline"][3] and "Sales Pipeline deals only (excludes Freemium conversions and renewals)" in money["Won to date"][3]
    assert money["Spend vs return"][1] == "£390 Spent | £1,700 Won" and out["asof"].startswith("As of ") and out["cap"][0][0].endswith("MQLs still needed this FY") and out["cap"][0][1].endswith("Contacts needed per month (rest of FY)") and "Engaged → MQL" in out["cap"][1]
