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
PAGE = {"html": HTML, "scripts": [S0, 'const N = {"a-note":[["Shows","x"]]};', S2]}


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
    assert s2.count("rows('mkt_activity')") == 3 and "x.cost" in s2 and "x.name" in s2 and "monday ROI board as of" not in s2   # the cost lookup, and the as-of date shown above the table
    assert all("mkt_activity" in m for m in re.findall(r'data-source="([^"]*\bact_events\b[^"]*)"', h)) and "'act_events', 'mkt_activity', 'mkt_activity'" not in s2 and '"Webinars: the leads' not in s1 and "Calculated by Atlas from HubSpot" in s1
    from src.attribution_check import field_test
    assert field_test(out, "") == []
    assert ("page script 2", "a monday field other than cost") in field_test(dict(out, scripts=out["scripts"][:2] + [s2 + "\nconst bad = L.rows('mkt_activity').items.map((x) => x.leads);\n"]), "")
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
