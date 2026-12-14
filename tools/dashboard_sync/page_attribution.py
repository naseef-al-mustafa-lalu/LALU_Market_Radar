"""The Sales dashboard page's attribution switch-over (Sales Bible v2), applied to the stored copy of the page (its code is stored with the data, never in the repository):
  python3 page_attribution.py <_page.json in> <_page.json out>
Marketing:  'Campaigns and Events' (Campaign table, Events by type, Events breakdown) becomes one 'Activity performance' table from mkt_activity: Events, Webinars (a series opens to its
            sessions) and Campaigns, in the monday board's column order, with cost per lead, cost per deal and ROI worked out here; a row lists the leads whose Lead Source Detail 2 is its slug.
            The monday board's 'as of' date is shown above it.
            'MQL leads created': Attribution, Detail and Campaign are the lead's own (lead_attr), with no fallback to the contact.
Idempotent: each part is skipped when its marker is already in the page. Every old text it replaces must be found exactly once, or nothing is written."""
import json
import re
import sys

MARK_A = "/*ATTR-ACTIVITY*/"
MARK_B = "/*ATTR-MQLLEADS*/"

HTML_OLD_START = '<h2 id="sec-camp">Campaigns and Events'
HTML_OLD_END = "<h2>Contact Detail"
HTML_NEW = ('<h2 id="sec-camp">Activity performance <span class="lx-i" data-note="activity-performance"></span></h2>\n'
            '<div class="lx-grid">\n<div class="lx-card wide"><h3>Events, webinars and campaigns <span class="lx-i" data-note="activity-table"></span></h3>\n'
            '<div class="lx-ch" id="tbl-activity" data-draw="tbl_activity" data-source="mkt_activity lead_attr mql_leads_a mql_leads_b prosp_leads"></div></div>\n</div>\n')

NOTES = {
    "activity-performance": [["Shows", "every event, webinar series (with its sessions) and marketing campaign on the monday Primary Care Events & ROI Tracker board, with the board's own figures."],
                             ["Definitions", "Leads, MQLs, Deals, Won, Won PuM, Won value and Open pipeline come from HubSpot leads and deals whose Lead Source Detail 2 is the item's slug (leads created in the item's year, deals created in or after it). Registrations and Attended come from the HubSpot event. Cost is entered by Marketing on the board and exists only there. Cost per lead = Cost ÷ Leads, Cost per deal = Cost ÷ Deals, ROI = Won value ÷ Cost; a dash when Cost is blank or zero."],
                             ["Applies to", "the Period: an item shows when its start to end dates overlap it. Items with no dates show under All time only."]],
    "activity-table": [["Click", "a row to list the leads whose Lead Source Detail 2 is its slug; a webinar series to open its sessions; a heading to sort."],
                       ["Note", "the board is refreshed nightly, and its date is shown above the table."]],
}

ACTIVITY_JS = MARK_A + r"""
const ATA = () => L.rows('lead_attr') || {};
const atLbl = (f, v) => (v ? (((ATA().labels || {})[f] || {})[v] || v) : '');
const actOpen = new Set();
let actSel = null;
const actWin = () => { const B = L.base(), all = L.rangeKey() === 'all' && !dash.params().month; return { all, lo: B.days ? B.days[0] : B[0] + '-01', hi: B.days ? B.days[1] : B[B.length - 1] + '-31' }; };
const actIn = (it, w) => { if (w.all) return true; if (!it.start) return false; return it.start <= w.hi && (it.end || it.start) >= w.lo; };
const gbp0 = (v) => '£' + L.n(Math.round(v));
const gbp2 = (v) => '£' + L.n(Math.round(v * 100) / 100);
const actNum = (v) => (v === undefined || v === null ? '–' : L.n(v));
const actCols = (open) => {
const c = (h, k, f) => ({ h, num: 1, f: (r) => (r.foot && r[k] === undefined ? '' : (f || actNum)(r[k])), s: (r) => (r[k] === undefined || r[k] === null ? -1 : r[k]) });
const ratio = (h, f) => ({ h, num: 1, f: (r) => { const v = f(r); return v === null ? '–' : v.txt; }, s: (r) => { const v = f(r); return v === null ? -1 : v.n; } });
const per = (num, den) => (r) => (r[num] === undefined || r[num] === null || !r.cost || !r[den] ? null : { n: r.cost / r[den], txt: gbp2(r.cost / r[den]) });
return [{ h: 'Name', w: 260, min: 140, f: (r) => (r.sess ? '↳ ' + (r.date ? r.date + ' ' : '') + r.name : (r.hasSess ? (open.has(r.id) ? '▾ ' : '▸ ') : '') + r.name), s: (r) => r.name },
{ h: 'Dates', f: (r) => (r.foot ? '' : r.start ? r.start + (r.end && r.end !== r.start ? ' – ' + r.end : '') : r.date || '–'), s: (r) => r.start || r.date || '' },
c('Registrations', 'regs'), c('Attended', 'att'), c('Leads', 'leads'), c('MQLs', 'mqls'), c('MQL PuM', 'mql_pum'), c('Deals', 'deals'), c('Won', 'won'), c('Won PuM', 'won_pum'),
c('Won value', 'won_val', (v) => (v === undefined || v === null ? '–' : gbp0(v))), c('Open pipeline', 'open', (v) => (v === undefined || v === null ? '–' : gbp0(v))),
c('Cost', 'cost', (v) => (v ? gbp0(v) : '–')), ratio('Cost per lead', per('cost', 'leads')), ratio('Cost per deal', per('cost', 'deals')),
ratio('ROI', (r) => (r.won_val === undefined || r.won_val === null || !r.cost ? null : { n: r.won_val / r.cost, txt: (r.won_val / r.cost).toFixed(1) + '×' }))];
};
D('tbl_activity', ['mkt_activity', 'lead_attr', 'mql_leads_a', 'mql_leads_b', 'prosp_leads'], (el) => {
const A = L.rows('mkt_activity') || {}, w = actWin();
const draw = () => {
el.replaceChildren();
const nn = document.createElement('div'); nn.className = 'note';
nn.textContent = 'monday ROI board as of ' + (A.asof ? A.asof.slice(0, 10) + (A.asof.length > 10 ? ' ' + A.asof.slice(11, 16) + ' UTC' : '') : 'an unknown date') + '. Figures are the board’s own; cost exists only there.';
el.appendChild(nn);
const items = (A.items || []).filter((it) => actIn(it, w));
if (!items.length) { const p = document.createElement('p'); p.className = 'lx-empty'; p.textContent = (A.items || []).length ? 'Nothing on the board in this Period' : 'The monday board has not been read yet'; el.appendChild(p); return; }
(A.groups || ['Events', 'Webinars', 'Campaigns']).forEach((g) => {
const its = items.filter((it) => it.group === g);
if (!its.length) return;
const rows = [];
its.forEach((it) => { rows.push(Object.assign({ hasSess: !!(it.sessions && it.sessions.length) }, it)); if (actOpen.has(it.id)) (it.sessions || []).forEach((s) => rows.push(Object.assign({}, s, { sess: true, id: it.id + ':' + s.id }))); });
const sum = (k) => { const v = its.map((it) => it[k]).filter((x) => x !== undefined && x !== null); return v.length ? d3.sum(v) : undefined; };
const tot = { name: 'Total (' + L.n(its.length) + ')', foot: true, regs: sum('regs'), att: sum('att'), leads: sum('leads'), mqls: sum('mqls'), mql_pum: sum('mql_pum'), deals: sum('deals'), won: sum('won'), won_pum: sum('won_pum'), won_val: sum('won_val'), open: sum('open'), cost: sum('cost') };
const h = document.createElement('h4'); h.textContent = g; el.appendChild(h);
const box = document.createElement('div'); box.id = 'tbl-activity-' + g.toLowerCase(); el.appendChild(box);
L.table(box, actCols(actOpen), rows, { foot: tot, sel: (r) => !r.sess && r.slug && r.slug === actSel,
onRow: (r) => { if (r.foot) return; if (r.hasSess) { if (actOpen.has(r.id)) actOpen.delete(r.id); else actOpen.add(r.id); } actSel = r.sess ? null : (r.slug && r.slug !== actSel ? r.slug : null); draw(); } });
});
if (actSel) {
const it = (A.items || []).find((x) => x.slug === actSel), ids = Object.keys((ATA().leads) || {}).filter((i) => ATA().leads[i].d2 === actSel);
const nm = new Map([].concat(L.rows('mql_leads_a'), L.rows('mql_leads_b'), L.rows('prosp_leads')).map((r) => [String(r.id), r]));
const rows = ids.map((i) => Object.assign({ id: i }, nm.get(i) || {}, ATA().leads[i])).sort((a, b) => ((a.created || '') < (b.created || '') ? 1 : -1));
const h = document.createElement('h4'); h.textContent = 'Leads from ' + (it ? it.name : actSel) + ' (' + L.n(rows.length) + ')'; el.appendChild(h);
const box = document.createElement('div'); box.id = 'tbl-activity-leads'; el.appendChild(box);
L.table(box, [{ h: 'Lead', f: (r) => r.n || r.name || '–', link: (r) => L.hs('0-136', r.id) }, { h: 'Created', f: (r) => r.created || '–', s: (r) => r.created || '' }, { h: 'Source', f: (r) => atLbl('c', r.c) }, { h: 'Source detail', f: (r) => atLbl('d1', r.d1) },
{ h: 'Converting touch', f: (r) => atLbl('ct', r.ct) }, { h: 'Stage now', f: (r) => r.stage || '–' }], rows, {});
}
};
draw();
}, true);
"""

# MQL leads created: the lead's own attribution, with no fallback to the contact
MQLL_OLD_ATT = "const att = (r) => mkAttLabel(r.as) || r.lc || '\\u2013', det = (r) => r.ad || (r.as ? '' : r.ld || '')"
MQLL_NEW_ATT = MARK_B + " const LA = (r) => (((L.rows('lead_attr') || {}).leads || {})[r.id] || {}), att = (r) => atLbl('c', LA(r).c) || '\\u2013', det = (r) => atLbl('d1', LA(r).d1) || '\\u2013', camp = (r) => LA(r).d2 || '\\u2013'"
MQLL_OLD_COLS = "{ h: 'Attribution', f: att }, { h: 'Attribution detail', f: det }, "
MQLL_NEW_COLS = "{ h: 'Attribution', f: att }, { h: 'Attribution detail', f: det }, { h: 'Campaign', f: camp }, "
MQLL_OLD_NOTE = "Attribution is the Marketing Lead Source on the lead where it is recorded, otherwise the contact\\u2019s latest touch."
MQLL_NEW_NOTE = "Attribution, detail and campaign are the lead\\u2019s own, stamped when it was created."
MQLL_OLD_REG = "D('tbl_mkleads', ['mql_leads_a', 'mql_leads_b', 'mkt_mql'], mkLeadsTbl, true);\nD('tbl_mkleads_l', ['mql_leads_a', 'mql_leads_b', 'mkt_mql'], mkLeadsTbl, true);"
MQLL_NEW_REG = "D('tbl_mkleads', ['mql_leads_a', 'mql_leads_b', 'mkt_mql', 'lead_attr'], mkLeadsTbl, true);\nD('tbl_mkleads_l', ['mql_leads_a', 'mql_leads_b', 'mkt_mql', 'lead_attr'], mkLeadsTbl, true);"


def _once(text, old, new, what):
    if text.count(old) != 1:
        raise SystemExit("page_attribution: %s not found exactly once (%d)" % (what, text.count(old)))
    return text.replace(old, new)


def apply(page):
    """-> the page with the attribution parts applied (a new dict); raises SystemExit when an old text is not found exactly once."""
    html, scripts = page["html"], list(page["scripts"])
    n2 = next(i for i, s in enumerate(scripts) if "const D = (name, ids, fn, chart)" in s)
    n1 = next(i for i, s in enumerate(scripts) if "const N = {" in s)
    s2, s1 = scripts[n2], scripts[n1]
    if MARK_A not in s2:
        a, b = html.index(HTML_OLD_START), html.index(HTML_OLD_END)
        if not a < b or html.count(HTML_OLD_START) != 1 or html.count(HTML_OLD_END) != 1:
            raise SystemExit("page_attribution: the Campaigns and Events section was not found")
        html = html[:a] + HTML_NEW + html[b:]
        s2 = s2.rstrip("\n") + "\n" + ACTIVITY_JS
        s1 = _once(s1, "const N = {", "const N = " + json.dumps({k: v for k, v in NOTES.items()}, ensure_ascii=False)[:-1] + ",", "the notes list")
    if MARK_B not in s2:
        s2 = _once(s2, MQLL_OLD_ATT, MQLL_NEW_ATT, "the MQL leads attribution")
        s2 = _once(s2, MQLL_OLD_COLS, MQLL_NEW_COLS, "the MQL leads columns")
        s2 = _once(s2, MQLL_OLD_NOTE, MQLL_NEW_NOTE, "the MQL leads note")
        s2 = _once(s2, MQLL_OLD_REG, MQLL_NEW_REG, "the MQL leads draw registration")
        html = re.sub(r'(data-draw="tbl_mkleads(?:_l)?" data-source="[^"]*mkt_mql)"', r'\1 lead_attr"', html)
    scripts[n2], scripts[n1] = s2, s1
    return dict(page, html=html, scripts=scripts)


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    out = apply(json.load(open(src, encoding="utf-8")))
    json.dump(out, open(dst, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("page_attribution: written", dst)
