"""page_attribution.py: the Sales page's attribution switch-over, on a made-up minimal page that carries every text the patch looks for (the real page is stored with the data,
never in the repository)."""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
import page_attribution as PA  # noqa: E402

LTS_OPEN = "{ h: 'Latest touch source', f: (r) => (r.src === 'Event' && r.sd ? 'Event \\u00B7 ' + r.sd : r.src || '\\u2013'), pill: (r) => r.src === 'Event' }"
LTS_WON = "{ h: 'Latest touch source', f: t((r) => (r.src === 'Event' && r.sd ? 'Event \\u00B7 ' + r.sd : r.src || '\\u2013')), pill: (r) => r.src === 'Event' }"
S2 = ("\nconst L = window.LX;\nconst D = (name, ids, fn, chart) => dash.draw(name, fn);\n"
      "const att = (r) => mkAttLabel(r.as) || r.lc || '\\u2013', det = (r) => r.ad || (r.as ? '' : r.ld || '');\n"
      "L.table(el, [{ h: 'Lead', f: (r) => r.n }, { h: 'Attribution', f: att }, { h: 'Attribution detail', f: det }, { h: 'Contact', f: (r) => r.cn }], rows, {});\n"
      "x = 'Attribution is the Marketing Lead Source on the lead where it is recorded, otherwise the contact\\u2019s latest touch.';\n"
      "D('tbl_mkleads', ['mql_leads_a', 'mql_leads_b', 'mkt_mql'], mkLeadsTbl, true);\nD('tbl_mkleads_l', ['mql_leads_a', 'mql_leads_b', 'mkt_mql'], mkLeadsTbl, true);\n"
      "D('tbl_mql_rows', ['mql_rows_a', 'mql_rows_b', 'mql_leads_a', 'mql_leads_b', 'lead_reason', 'lead_labels'], (el) => {\n"
      "{ h: 'Source', f: t(srcOf) }, { h: 'Campaign', f: t((r) => r.camp || '–') }, { h: 'Stage', f: t((r) => r.stage) }, healthCol,\n"
      "const SB_ST = [], SBS = ['strat_leads'];\n{ h: 'Source', f: t((r) => r.src) }, { h: 'Source detail', f: t((r) => r.sd || '\\u2013') }\n"
      "D('tbl_won_rows', ['deals_won', 'svc_churn'], (el) => {\n" + LTS_WON + "\n" + LTS_OPEN + "\n" + LTS_OPEN + "\n"
      "D('tbl_deals', ['deals_open', 'deals_lost', 'deals_won', 'deal_org'], dealsOrRenewals, true);\nD('tbl_dealsl', ['deals_open', 'deals_lost', 'deals_won', 'deal_org'], dealsOrRenewals, true);\n"
      "D('tbl_adeals', ['deal_stages_a', 'deal_stages_b', 'deal_stages_c', 'deal_stages_d', 'deal_stages_e', 'deals_open', 'deal_org'], (el) => {\n"
      "{ h: 'Source', w: 130, f: tl(srcOf) }, { h: 'Campaign', w: 170, f: tl((r) => r.camp || '\\u2013') }]\n"
      "const QD = ['mql_rows_a', 'mql_rows_b', 'mql_leads_a', 'mql_leads_b', 'lead_labels'];\n"
      "const srcOf = (r) => (tsrc() === 'last' ? r.lc : r.fc) || 'Not recorded';\n"
      "m = L.by(leadsNoSrc(L.base()), (r) => r[kd] || 'Not recorded', () => 1);\n"
      "const SSD = ['mql_rows_a', 'mql_rows_b', 'mql_leads_a', 'mql_leads_b'];\n"
      "mkLast = () => dash.params().mktouch === 'last';\n"
      "const MKS = ['mkt_daily', 'mkt_mql', 'mql_action', 'mkt_mql_lt'];\n"
      "const MKD = { mksrc: (r) => r.src || 'Other', mksd: (r) => unEnt(r.sd) || 'Not recorded', mklsrc: (r) => mkLT(r)[0] || 'Not recorded', mklsd: (r) => unEnt(mkLT(r)[1]) || 'Not recorded', mkx: 1,\n"
      "mkattr: (r) => (r.ms ? 'Marketing sourced' : r.mi ? 'Marketing influenced' : 'Neither'),\n"
      "const mkLeadRows = (ms) => { const pp = dash.params(), src = pp.mksrc || null, exIm = pp.mkximp === 'on' && !src, camp = pp.campaign || null; return [].concat(L.rows('mql_leads_a'), L.rows('mql_leads_b')).filter((r) => ms.includes(r.created.slice(0, 7)) && L.dayOK(ms, r.created) && (!camp || r.camp === camp) && (!src || r.fc === src) && (!exIm || r.fc !== 'Import')); };\n"
      "{ h: mkLast() ? 'Latest-touch source' : 'First-touch source', f: (r) => (mkLast() ? MKD.mklsrc(r) : r.src || '–') }, { h: mkLast() ? 'Latest-touch detail' : 'First-touch detail', f: (r) => (mkLast() ? MKD.mklsd(r) : unEnt(r.sd) || '–') },\n")
HTML = ('<h2>Before</h2><h2 id="sec-camp">Campaigns and Events <span></span></h2><div id="tbl-camp" data-draw="tbl_camp"></div><h2>Contact Detail</h2>'
        '<div data-draw="tbl_mkleads" data-source="mql_leads_a mql_leads_b mkt_mql"></div>'
        '<section class="lx-tiles" aria-label="Prospecting figures" data-draw="pr_tiles" data-source="mql_rows_a"></section><p>(sample *)</p>'
        '<div class="lx-zone"><b>As of today</b><span class="lx-i" data-note="live-prospects"></span></div>'
        '<h2 id="sec-mql">Where MQLs Come From</h2><div class="lx-grid"><div class="lx-card wide" id="mql-srcgroup-o"><h3>MQLs by source and source detail <span class="lx-i"></span></h3>'
        '<div class="seg" data-seg="tsrc" role="group" aria-label="Source basis"><button data-v="first">First touch</button><button data-v="last">Last touch</button></div></div></div>'
        '<div data-draw="tbl_mql_rows" data-source="mql_leads_a lead_labels"></div><div data-draw="tbl_sb_det" data-source="strat_leads"></div><div data-draw="tbl_sb_open" data-source="strat_leads"></div>'
        '<div data-draw="tbl_sb_all" data-source="strat_leads"></div><div data-draw="tbl_won_rows" data-source="deals_won svc_churn"></div><div data-draw="tbl_deals" data-source="deals_open"></div>'
        '<div data-draw="tbl_dealsl" data-source="deals_open"></div><div data-draw="tbl_adeals" data-source="deals_open deal_org"></div>'
        '<h3>Marketing sourced or influenced <span class="lx-i" data-note="marketing-sourced-or-influenced"></span></h3><div class="lx-ch" id="ch-mkattr" data-draw="ch_mkattr" data-source="mkt_mql"></div>'
        '<div class="lx-ch" id="ch-mkform" data-draw="ch_mkform" data-source="mkt_mql"></div>'
        '<div class="seg" data-seg="mktouch"><button data-v="first">First touch</button></div><style>a{}</style><style>b{}</style>'
        '<div data-draw="tbl_quall" data-source="mql_rows_a"></div><div data-draw="tbl_qualo" data-source="mql_rows_a"></div>')
PAGE = {"html": HTML, "scripts": ["/*0*/", 'const N = {"a-note":[["Shows","x"]]};', S2]}


def test_the_whole_switch_over_applies_and_is_idempotent():
    out = PA.apply(PAGE)
    h, s1, s2 = out["html"], out["scripts"][1], out["scripts"][2]
    assert "tbl_camp" not in h and 'data-draw="tbl_activity"' in h and "<h2>Contact Detail" in h
    assert '"activity-performance"' in s1 and '"lead-source-group"' in s1 and s1.count('"a-note"') == 1
    assert "D('tbl_activity'" in s2 and "{ h: 'Campaign', f: camp }" in s2 and "otherwise the contact" not in s2
    assert "(sample *)" not in h and 'data-draw="pr2_tiles"' in h and 'data-draw="tbl_prcamp"' in h and "As of today" in h
    assert "data-seg=\"tsrc\"" not in h and 'data-draw="tbl_leadsrc"' in h and 'data-draw="ch_mkgroup"' in h and 'data-draw="ch_mkct"' in h
    assert "Latest touch source" not in s2 and s2.count("dealOrigin") >= 4 and "'lead_attr', 'mkt_activity'], (el) => {" in s2
    assert "SBS = ['strat_leads', 'lead_attr', 'mkt_activity']" in s2 and "Lead source" in s2
    assert "lead_attr" in h.split('data-draw="tbl_sb_det"')[1].split(">")[0] and "deal_attr" in h.split('data-draw="tbl_adeals"')[1].split(">")[0]
    assert 'data-seg="mktouch"' not in h and "tbl_quall" in h and "lead_attr" in h.split('data-draw="tbl_quall"')[1].split(">")[0]
    assert "#tbl-activity table th:first-child" in h and "/*ATTR-V2*/" in s2
    assert "mkLast = () => false" in s2 and "mkLA(r)" in s2 and "'lead_attr', 'mkt_activity'];" in s2 and "Not recorded' : 'n/a'" in s2
    assert PA.apply(out) == out


def test_nothing_is_written_when_an_old_text_is_missing():
    with pytest.raises(SystemExit):
        PA.apply(dict(PAGE, scripts=["/*0*/", PAGE["scripts"][1], S2.replace("det = (r)", "dt = (r)")]))
