"""page_attribution.py: the Sales page's attribution switch-over, on a made-up minimal page (the real page is stored with the data, never in the repository)."""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
import page_attribution as PA  # noqa: E402

ATT = "const att = (r) => mkAttLabel(r.as) || r.lc || '\\u2013', det = (r) => r.ad || (r.as ? '' : r.ld || '')"
S2 = ("const D = (name, ids, fn, chart) => dash.draw(name, fn);\n" + ATT + ";\n"
      "L.table(el, [{ h: 'Lead', f: (r) => r.n }, { h: 'Attribution', f: att }, { h: 'Attribution detail', f: det }, { h: 'Contact', f: (r) => r.cn }], rows, {});\n"
      "x = 'Attribution is the Marketing Lead Source on the lead where it is recorded, otherwise the contact\\u2019s latest touch.';\n"
      "D('tbl_mkleads', ['mql_leads_a', 'mql_leads_b', 'mkt_mql'], mkLeadsTbl, true);\nD('tbl_mkleads_l', ['mql_leads_a', 'mql_leads_b', 'mkt_mql'], mkLeadsTbl, true);\n")
HTML = ('<h2>Before</h2><h2 id="sec-camp">Campaigns and Events <span></span></h2><div id="tbl-camp" data-draw="tbl_camp"></div><h2>Contact Detail</h2>'
        '<div data-draw="tbl_mkleads" data-source="mql_leads_a mql_leads_b mkt_mql"></div>')
PAGE = {"html": HTML, "scripts": ["/*0*/", 'const N = {"a-note":[["Shows","x"]]};', S2]}


def test_the_campaign_cards_become_activity_performance_and_it_is_idempotent():
    out = PA.apply(PAGE)
    assert "tbl_camp" not in out["html"] and 'data-draw="tbl_activity"' in out["html"] and "<h2>Contact Detail" in out["html"]
    assert '"activity-performance"' in out["scripts"][1] and out["scripts"][1].count('"a-note"') == 1
    assert "D('tbl_activity'" in out["scripts"][2] and "lead_attr" in out["html"].split("tbl_mkleads")[1]
    assert "{ h: 'Campaign', f: camp }" in out["scripts"][2] and "otherwise the contact" not in out["scripts"][2]
    assert PA.apply(out) == out


def test_nothing_is_written_when_an_old_text_is_missing():
    with pytest.raises(SystemExit):
        PA.apply(dict(PAGE, scripts=["/*0*/", PAGE["scripts"][1], S2.replace("det = (r)", "dt = (r)")]))
