"""The Sales dashboard page's attribution switch-over (Sales Bible v2), applied to the stored copy of the page (its code is stored with the data, never in the repository):
  python3 page_attribution.py <_page.json in> <_page.json out>
  python3 page_attribution.py --live [apply]     (the live page, from the 'Attribution page' workflow: a dry run unless 'apply')
Marketing:  'Campaigns and Events' (Campaign table, Events by type, Events breakdown) becomes one 'Activity performance' table from mkt_activity: Events, Webinars (a series opens to its
            sessions) and Campaigns, in the monday board's column order, with cost per lead, cost per deal and ROI worked out here; a row lists the leads whose Lead Source Detail 2 is its slug.
            The monday board's 'as of' date is shown above it.
            'MQL leads created': Attribution, Detail and Campaign are the lead's own (lead_attr), with no fallback to the contact.
Origination:  the MQL leads table, the Strategic lead tables and a new Prospecting leads table show Lead source, Campaign / event and Converting touch from lead_attr; a Lead source
            chart (lead_attr, source then detail) sits above the contact-level charts; the first / last touch toggle on the Origination charts goes (they stay, labelled contact-level).
            The Prospecting tab's sample sections go: tiles, Leads by stage, Campaigns (a campaign's monday name where the board has its slug) and the leads, all from prosp_leads.
Sales:        the won, open and all-deals tables show Lead source and Origin from deal_attr ('n/a' where a deal has none: only New Business deals carry one).
Marketing:    'Marketing sourced or influenced' becomes 'Lead source group' and 'MQLs by converting activity' reads the lead's converting touch, both from lead_attr.
Idempotent: each part is skipped when its marker is already in the page. Every old text it replaces must be found exactly once, or nothing is written."""
import json
import os
import re
import sys

MARK_A = "/*ATTR-ACTIVITY*/"
MARK_B = "/*ATTR-MQLLEADS*/"

NOTE_GROUP = [["Shows", "MQL leads created in the Period, grouped by the lead's own Lead Source Category (stamped when the lead was created), then each category."],
              ["Key", "Marketing sourced = Event, Webinar, Email, Paid Media, Website and Organic; Outbound and sales-led = Import (including Atlas), Oscar API, Sales/Customer Success and Direct Meeting Link; Other = Referrals, Other, Workflow. Unknown is shown on its own and should be 0."]]
PROSP_HTML = ('<section class="lx-tiles" aria-label="Prospecting figures" data-draw="pr2_tiles" data-source="prosp_leads"></section>\n'
              '<div class="lx-grid">\n<div class="lx-card wide"><h3>Leads by stage</h3><div class="lx-ch" id="tbl-prstage" data-draw="tbl_prstage" data-source="prosp_leads"></div></div>\n</div>\n'
              '<div class="lx-grid">\n<div class="lx-card wide"><h3>Campaigns</h3><div class="lx-ch" id="tbl-prcamp" data-draw="tbl_prcamp" data-source="prosp_leads lead_attr mkt_activity"></div></div>\n</div>\n'
              '<div class="lx-grid">\n<div class="lx-card wide"><h3>Prospecting leads</h3><div class="lx-ch" id="tbl-prleads" data-draw="tbl_prleads" data-source="prosp_leads lead_attr mkt_activity"></div></div>\n</div>\n')
LEADSRC_HTML = ('<div class="lx-card wide" id="mql-leadsrc"><h3>MQL leads by lead source and detail</h3>'
                '<div class="lx-ch" id="tbl-leadsrc" data-draw="tbl_leadsrc" data-source="mql_leads_a mql_leads_b lead_attr"></div></div>\n')
TSRC_TOGGLE = '<div class="seg" data-seg="tsrc" role="group" aria-label="Source basis"><button data-v="first">First touch</button><button data-v="last">Last touch</button></div>'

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

HELPERS_JS = r"""
/*ATTR-HELPERS*/
const ATA = () => L.rows('lead_attr') || {};
const atLbl = (f, v) => (v ? (((ATA().labels || {})[f] || {})[v] || v) : '');
const LAT = (id) => (((ATA().leads) || {})[String(id)] || {});
const DAT = (id) => ((((L.rows('deal_attr') || {}).deals) || {})[String(id)]);
const actSlugs = (it) => String((it && it.slug) || '').split(',').map((x) => x.trim()).filter(Boolean);   /* a board item can list several slugs, comma separated */
const actItem = (slug) => ((L.rows('mkt_activity') || {}).items || []).find((x) => actSlugs(x).includes(slug));
const campName = (slug) => { if (!slug) return '–'; const it = actItem(slug); return it ? it.name : slug; };
const srcTxt = (a) => (a && a.c ? atLbl('c', a.c) + (a.d1 ? ' · ' + atLbl('d1', a.d1) : '') : '–');
const ctTxt = (a) => (a && a.ct ? atLbl('ct', a.ct) + (a.ctd ? ' · ' + atLbl('ctd', a.ctd) : '') : '–');
const dealSrc = (r) => { const a = DAT(r.id); return a ? srcTxt(a) : 'n/a'; };
const dealOrigin = (r) => { const a = DAT(r.id); return a ? (a.op ? (((L.rows('deal_attr') || {}).labels || {}).op || {})[a.op] || atLbl('op', a.op) || a.op : '–') : 'n/a'; };
"""

ACTIVITY_JS = MARK_A + r"""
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
L.table(box, actCols(actOpen), rows, { foot: tot, sel: (r) => !r.sess && r.id === actSel,
onRow: (r) => { if (r.foot) return; if (r.hasSess) { if (actOpen.has(r.id)) actOpen.delete(r.id); else actOpen.add(r.id); } actSel = r.sess ? null : (r.slug && r.id !== actSel ? r.id : null); draw(); } });
});
if (actSel) {
const it = (A.items || []).find((x) => x.id === actSel), sl = actSlugs(it), ids = Object.keys((ATA().leads) || {}).filter((i) => sl.includes(ATA().leads[i].d2));
const nm = new Map([].concat(L.rows('mql_leads_a'), L.rows('mql_leads_b'), L.rows('prosp_leads')).map((r) => [String(r.id), r]));
const rows = ids.map((i) => Object.assign({ id: i }, nm.get(i) || {}, ATA().leads[i])).sort((a, b) => ((a.created || '') < (b.created || '') ? 1 : -1));
const h = document.createElement('h4'); h.textContent = 'Leads from ' + (it ? it.name : '') + ' (' + L.n(rows.length) + ')'; el.appendChild(h);
const box = document.createElement('div'); box.id = 'tbl-activity-leads'; el.appendChild(box);
L.table(box, [{ h: 'Lead', f: (r) => r.n || r.name || '–', link: (r) => L.hs('0-136', r.id) }, { h: 'Created', f: (r) => r.created || '–', s: (r) => r.created || '' }, { h: 'Source', f: (r) => atLbl('c', r.c) }, { h: 'Source detail', f: (r) => atLbl('d1', r.d1) },
{ h: 'Converting touch', f: (r) => atLbl('ct', r.ct) }, { h: 'Stage now', f: (r) => r.stage || '–' }], rows, {});
}
};
draw();
}, true);
"""

MORE_JS = r"""
/*ATTR-PROSP*/
const prAll = () => L.rows('prosp_leads') || [];
const prIn = () => { const ms = L.base(); return prAll().filter((r) => r.created && ms.includes(r.created.slice(0, 7)) && L.dayOK(ms, r.created)); };
const prCamp = (c) => (c ? (actItem(c) ? actItem(c).name : atLbl('pc', c) || c) : 'No campaign recorded');
const prPum = (rows) => d3.sum(rows, (r) => r.pum || 0);
D('pr2_tiles', ['prosp_leads'], (el) => { const a = prIn(), q = a.filter((r) => r.stage === 'Qualified'), open = prAll().filter((r) => r.open);
sampleTile(el, [['Leads added', L.n(a.length), 'created in the period'], ['Open now', L.n(open.length), 'in the Prospecting pipeline today'], ['Qualified', L.n(q.length), a.length ? L.pct(q.length / a.length) + ' of leads added' : 'none added'], ['PuM', L.n(Math.round(prPum(a))), 'on leads added']]); });
D('tbl_prstage', ['prosp_leads'], (el) => { const a = prIn(), m = d3.rollup(a, (v) => ({ n: v.length, pum: prPum(v) }), (r) => r.stage || 'No stage'), rows = [...m].map(([k, v]) => ({ k, n: v.n, pum: v.pum })).sort((x, y) => y.n - x.n);
if (!rows.length) { el.replaceChildren(); const p = document.createElement('p'); p.className = 'lx-empty'; p.textContent = 'No Prospecting leads were added in this Period'; el.appendChild(p); return; }
L.table(el, [{ h: 'Stage now', f: (r) => r.k }, { h: 'Leads', num: 1, f: (r) => L.n(r.n), s: (r) => r.n }, { h: 'Share', num: 1, f: (r) => (a.length ? L.pct(r.n / a.length) : '–'), s: (r) => r.n }, { h: 'PuM', num: 1, f: (r) => L.n(Math.round(r.pum)), s: (r) => r.pum }], rows, { foot: { k: 'Total', n: a.length, pum: prPum(a) } }); }, true);
D('tbl_prcamp', ['prosp_leads', 'lead_attr', 'mkt_activity'], (el) => { const a = prIn(), m = d3.rollup(a, (v) => ({ n: v.length, open: v.filter((r) => r.open).length, q: v.filter((r) => r.stage === 'Qualified').length, pum: prPum(v) }), (r) => r.camp || ''),
rows = [...m].map(([k, v]) => Object.assign({ k, name: prCamp(k) }, v)).sort((x, y) => y.n - x.n);
if (!rows.length) { el.replaceChildren(); const p = document.createElement('p'); p.className = 'lx-empty'; p.textContent = 'No Prospecting leads were added in this Period'; el.appendChild(p); return; }
L.table(el, [{ h: 'Campaign', w: 280, min: 140, f: (r) => r.name }, { h: 'Leads', num: 1, f: (r) => L.n(r.n), s: (r) => r.n }, { h: 'Open', num: 1, f: (r) => L.n(r.open), s: (r) => r.open }, { h: 'Qualified', num: 1, f: (r) => L.n(r.q), s: (r) => r.q }, { h: 'PuM', num: 1, f: (r) => L.n(Math.round(r.pum)), s: (r) => r.pum }], rows,
{ foot: { name: 'Total (' + L.n(rows.length) + ' campaigns)', n: a.length, open: d3.sum(rows, (r) => r.open), q: d3.sum(rows, (r) => r.q), pum: prPum(a) } }); }, true);
D('tbl_prleads', ['prosp_leads', 'lead_attr', 'mkt_activity'], (el) => { const rows = prIn().slice().sort((x, y) => (x.created < y.created ? 1 : -1));
L.table(el, [{ h: 'Lead', w: 240, f: (r) => r.name || '–', link: (r) => L.hs('0-136', r.id) }, { h: 'Created', f: (r) => r.created, s: (r) => r.created }, { h: 'Lead source', f: (r) => srcTxt(LAT(r.id)) }, { h: 'Campaign / event', f: (r) => (r.d2 ? campName(r.d2) : prCamp(r.camp)) },
{ h: 'Owner', f: (r) => r.owner || '–' }, { h: 'Initial SDR', f: (r) => atLbl('sdr', r.sdr) || '–' }, { h: 'Stage now', f: (r) => r.stage || '–' }, { h: 'PuM', num: 1, f: (r) => (r.pum ? L.n(r.pum) : '–'), s: (r) => r.pum || 0 }], rows, {}); }, true);

/*ATTR-LEADSRC*/
const lsRows = () => { const ms = L.base(); return [].concat(L.rows('mql_leads_a'), L.rows('mql_leads_b')).filter((r) => r.created && ms.includes(r.created.slice(0, 7)) && L.dayOK(ms, r.created)); };
D('tbl_leadsrc', ['mql_leads_a', 'mql_leads_b', 'lead_attr'], (el) => { const rows = lsRows(), tot = rows.length, byC = d3.rollup(rows, (v) => d3.rollup(v, (w) => w.length, (r) => LAT(r.id).d1 || ''), (r) => LAT(r.id).c || '');
const out = []; [...byC].map(([c, m]) => ({ c, n: d3.sum([...m.values()]), m })).sort((x, y) => y.n - x.n).forEach((g) => { out.push({ k: g.c ? atLbl('c', g.c) : 'No source recorded', n: g.n, top: true }); [...g.m].sort((x, y) => y[1] - x[1]).forEach(([d, n]) => { if (d && g.m.size > 0) out.push({ k: atLbl('d1', d), n, top: false }); }); });
if (!out.length) { el.replaceChildren(); const p = document.createElement('p'); p.className = 'lx-empty'; p.textContent = 'No MQL leads in this selection'; el.appendChild(p); return; }
L.table(el, [{ h: 'Lead source and detail', w: 300, f: (r) => (r.top ? r.k : '   ↳ ' + r.k) }, { h: 'MQL leads', num: 1, f: (r) => L.n(r.n), s: (r) => r.n }, { h: 'Share', num: 1, f: (r) => (tot ? L.pct(r.n / tot) : '–'), s: (r) => r.n }], out, { foot: { k: 'Total', n: tot, top: true } }); }, true);

/*ATTR-MARKETING*/
D('ch_mkgroup', ['mql_leads_a', 'mql_leads_b', 'lead_attr'], (el) => { const rows = lsRows(), tot = rows.length, G = (ATA().labels || {}).group || {}, ord = ['Marketing sourced', 'Outbound and sales-led', 'Other', 'Unknown'];
const by = d3.rollup(rows, (v) => d3.rollup(v, (w) => w.length, (r) => LAT(r.id).c || ''), (r) => (LAT(r.id).c ? (G[LAT(r.id).c] || 'Other') : 'Unknown'));
const out = []; ord.forEach((g) => { const m = by.get(g); if (!m && g !== 'Unknown') return; const n = m ? d3.sum([...m.values()]) : 0; if (g === 'Unknown' && !n) { out.push({ k: 'Unknown (should be 0)', n: 0, top: true }); return; } out.push({ k: g, n, top: true }); [...m].sort((x, y) => y[1] - x[1]).forEach(([c, k]) => out.push({ k: c ? atLbl('c', c) : 'No source recorded', n: k, top: false })); });
L.table(el, [{ h: 'Lead source group', w: 260, f: (r) => (r.top ? r.k : '   ↳ ' + r.k) }, { h: 'MQL leads', num: 1, f: (r) => L.n(r.n), s: (r) => r.n }, { h: 'Share', num: 1, f: (r) => (tot ? L.pct(r.n / tot) : '–'), s: (r) => r.n }], out, { foot: { k: 'Total', n: tot, top: true } }); }, true);
D('ch_mkct', ['mql_leads_a', 'mql_leads_b', 'lead_attr'], (el) => { const rows = lsRows(), tot = rows.length, m = [...d3.rollup(rows, (v) => v.length, (r) => ctTxt(LAT(r.id)))].map(([k, v]) => ({ k, v })).sort((a, b) => b.v - a.v);
if (!m.length) { el.replaceChildren(); const p = document.createElement('p'); p.className = 'lx-empty'; p.textContent = 'Nothing for this selection'; el.appendChild(p); return; }
L.table(el, [{ h: 'Converting activity', f: (r) => r.k, s: (r) => r.k }, { h: 'MQL leads', num: 1, f: (r) => L.n(r.v) }, { h: 'Share', num: 1, f: (r) => (tot ? L.pct(r.v / tot) : '–') }], m, { foot: { k: 'Total (' + m.length + ' activities)', v: tot } }); }, true);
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



# ---- second pass (after the first browser check of the live page): drill-downs by session, slugs of sessions, names, column order, the Qualified tables, the touch toggles, the lead-based
# source filters, Not recorded on New Business deals. Applied on top of the first pass; a page that has the first pass has its blocks replaced.
MARK_V2 = "/*ATTR-V2*/"

HELPERS2_JS = MARK_V2 + r"""
/*ATTR-HELPERS*/
const ATA = () => L.rows('lead_attr') || {};
const atLbl = (f, v) => (v ? (((ATA().labels || {})[f] || {})[v] || v) : '');
const LAT = (id) => (((ATA().leads) || {})[String(id)] || {});
const DAT = (id) => ((((L.rows('deal_attr') || {}).deals) || {})[String(id)]);
const actSlugs = (it) => String((it && it.slug) || '').split(',').map((x) => x.trim()).filter(Boolean);   /* a board item can list several slugs, comma separated */
const actItem = (slug) => { for (const x of ((L.rows('mkt_activity') || {}).items || [])) { if (actSlugs(x).includes(slug)) return x; for (const q of (x.sessions || [])) if (actSlugs(q).includes(slug)) return q; } return null; };
const campName = (slug) => { if (!slug) return '–'; const it = actItem(slug); return it ? it.name : slug; };
const srcTxt = (a) => (a && a.c ? atLbl('c', a.c) + (a.d1 ? ' · ' + atLbl('d1', a.d1) : '') : '–');
const ctTxt = (a) => (a && a.ct ? atLbl('ct', a.ct) + (a.ctd ? ' · ' + atLbl('ctd', a.ctd) : '') : '–');
let _dtKey = null, _dtMap = null;
const dtMap = () => { const a = L.rows('deals_open'); if (_dtKey !== a) { _dtKey = a; _dtMap = new Map((Array.isArray(a) ? a : []).map((x) => [String(x.id), x.dtype || ''])); } return _dtMap; };
const isNB = (r) => /new business/i.test(r.dtype || dtMap().get(String(r.id)) || '');
const dealSrc = (r) => { const a = DAT(r.id); return a ? srcTxt(a) : (isNB(r) ? 'Not recorded' : 'n/a'); };
const dealOrigin = (r) => { const a = DAT(r.id); return a ? (a.op ? (((L.rows('deal_attr') || {}).labels || {}).op || {})[a.op] || atLbl('op', a.op) || a.op : '–') : (isNB(r) ? 'Not recorded' : 'n/a'); };
let _cidKey = null, _cidMap = null;
const cidLead = () => { const a = L.rows('mql_leads_a'), b = L.rows('mql_leads_b'); if (_cidKey !== a) { _cidKey = a; _cidMap = new Map(); [].concat(a || [], b || []).forEach((l) => { if (l.cid && !_cidMap.has(String(l.cid))) _cidMap.set(String(l.cid), l.id); }); } return _cidMap; };
const mkLA = (r) => LAT(cidLead().get(String(r.id)) || '');
"""

ACTIVITY2_JS = MARK_A + r"""
const actOpen = new Set();
let actSel = null;
const actWin = () => { const B = L.base(), all = L.rangeKey() === 'all' && !dash.params().month; return { all, lo: B.days ? B.days[0] : B[0] + '-01', hi: B.days ? B.days[1] : B[B.length - 1] + '-31' }; };
const actIn = (it, w) => { if (w.all) return true; if (!it.start) return false; return it.start <= w.hi && (it.end || it.start) >= w.lo; };
const gbp0 = (v) => '£' + L.n(Math.round(v));
const gbp2 = (v) => '£' + L.n(Math.round(v * 100) / 100);
const actNum = (v) => (v === undefined || v === null ? '–' : L.n(v));
const actAllSlugs = (it) => actSlugs(it).concat((it.sessions || []).reduce((a, q) => a.concat(actSlugs(q)), []));
const actCols = (open) => {
const c = (h, k, f) => ({ h, num: 1, f: (r) => (r.foot && r[k] === undefined ? '' : (f || actNum)(r[k])), s: (r) => (r[k] === undefined || r[k] === null ? -1 : r[k]) });
const ratio = (h, f) => ({ h, num: 1, f: (r) => { const v = f(r); return v === null ? '–' : v.txt; }, s: (r) => { const v = f(r); return v === null ? -1 : v.n; } });
const per = (num, den) => (r) => (r[num] === undefined || r[num] === null || !r.cost || !r[den] ? null : { n: r.cost / r[den], txt: gbp2(r.cost / r[den]) });
return [{ h: 'Name', w: 260, min: 140, f: (r) => (r.sess ? '↳ ' + r.name : (r.hasSess ? (open.has(r.id) ? '▾ ' : '▸ ') : '') + r.name), s: (r) => r.name },
{ h: 'Dates', f: (r) => (r.foot ? '' : r.start ? r.start + (r.end && r.end !== r.start ? ' – ' + r.end : '') : r.date || '–'), s: (r) => r.start || r.date || '' },
c('Registrations', 'regs'), c('Attended', 'att'), c('Leads', 'leads'), c('MQLs', 'mqls'), c('MQL PuM', 'mql_pum'), c('Deals', 'deals'), c('Won', 'won'), c('Won PuM', 'won_pum'),
c('Won value', 'won_val', (v) => (v === undefined || v === null ? '–' : gbp0(v))),
c('Cost', 'cost', (v) => (v ? gbp0(v) : '–')), ratio('Cost per lead', per('cost', 'leads')), ratio('Cost per deal', per('cost', 'deals')),
ratio('ROI', (r) => (r.won_val === undefined || r.won_val === null || !r.cost ? null : { n: r.won_val / r.cost, txt: (r.won_val / r.cost).toFixed(1) + '×' })),
c('Open pipeline', 'open', (v) => (v === undefined || v === null ? '–' : gbp0(v)))];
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
its.forEach((it) => { rows.push(Object.assign({ hasSess: !!(it.sessions && it.sessions.length) }, it)); if (actOpen.has(it.id)) (it.sessions || []).forEach((q) => rows.push(Object.assign({}, q, { sess: true, id: it.id + ':' + q.id }))); });
const sum = (k) => { const v = its.map((it) => it[k]).filter((x) => x !== undefined && x !== null); return v.length ? d3.sum(v) : undefined; };
const tot = { name: 'Total (' + L.n(its.length) + ')', foot: true, regs: sum('regs'), att: sum('att'), leads: sum('leads'), mqls: sum('mqls'), mql_pum: sum('mql_pum'), deals: sum('deals'), won: sum('won'), won_pum: sum('won_pum'), won_val: sum('won_val'), open: sum('open'), cost: sum('cost') };
const h = document.createElement('h4'); h.textContent = g; el.appendChild(h);
const box = document.createElement('div'); box.id = 'tbl-activity-' + g.toLowerCase(); el.appendChild(box);
L.table(box, actCols(actOpen), rows, { foot: tot, sel: (r) => !r.foot && r.id === actSel,
onRow: (r) => { if (r.foot) return; if (r.hasSess) { if (actOpen.has(r.id)) actOpen.delete(r.id); else actOpen.add(r.id); } actSel = r.id !== actSel && (r.sess ? actSlugs(r).length : actAllSlugs(r).length) ? r.id : null; draw(); } });
});
if (actSel) {
const parts = String(actSel).split(':'), it = (A.items || []).find((x) => x.id === parts[0]), q = parts[1] && it ? (it.sessions || []).find((y) => y.id === parts[1]) : null, sl = q ? actSlugs(q) : it ? actAllSlugs(it) : [];
const ids = Object.keys((ATA().leads) || {}).filter((i) => sl.includes(ATA().leads[i].d2));
const nm = new Map([].concat(L.rows('mql_leads_a'), L.rows('mql_leads_b'), L.rows('prosp_leads')).map((r) => [String(r.id), r]));
const rows = ids.map((i) => Object.assign({ id: i }, nm.get(i) || {}, ATA().leads[i])).sort((a, b) => ((a.created || '') < (b.created || '') ? 1 : -1));
const h = document.createElement('h4'); h.textContent = 'Leads from ' + (q ? q.name : it ? it.name : '') + ' (' + L.n(rows.length) + ')'; el.appendChild(h);
const box = document.createElement('div'); box.id = 'tbl-activity-leads'; el.appendChild(box);
L.table(box, [{ h: 'Lead', f: (r) => r.n || r.name || '–', link: (r) => L.hs('0-136', r.id) }, { h: 'Created', f: (r) => r.created || '–', s: (r) => r.created || '' }, { h: 'Source', f: (r) => atLbl('c', r.c) }, { h: 'Source detail', f: (r) => atLbl('d1', r.d1) },
{ h: 'Converting touch', f: (r) => atLbl('ct', r.ct) }, { h: 'Stage now', f: (r) => r.stage || '–' }], rows, {});
}
};
draw();
}, true);
"""

STICKY_CSS = "#tbl-activity table th:first-child,#tbl-activity table td:first-child{position:sticky;left:0;z-index:2;background:var(--color-bg)}"


def apply_v2(page):
    """The second pass on a page that has the first (see above). Idempotent through MARK_V2."""
    html, scripts = page["html"], list(page["scripts"])
    n2 = next(i for i, s in enumerate(scripts) if "const D = (name, ids, fn, chart)" in s)
    s2 = scripts[n2]
    if MARK_V2 in s2:
        return page
    # 1. the first pass's helper and activity blocks are replaced by the second pass's
    s2, k = re.subn(r"/\*ATTR-HELPERS\*/.*?const dealOrigin = [^\n]*\n", lambda m: HELPERS2_JS.lstrip("\n"), s2, count=1, flags=re.S)
    if k != 1:
        raise SystemExit("page_attribution: the first pass's helpers were not found")
    a, b = s2.index(MARK_A), s2.index("/*ATTR-PROSP*/")
    s2 = s2[:a] + ACTIVITY2_JS.lstrip("\n") + s2[b:]
    # 2. Lead source group rows filter the Marketing charts (the group of the contact's lead)
    s2 = _once(s2, "}], out, { foot: { k: 'Total', n: tot, top: true } }); }, true);\nD('ch_mkct'",
               "}], out, { sel: (r) => r.top && r.k === dash.params().mkattr, onRow: (r) => { if (r.top && !/^Unknown/.test(r.k)) mkPick('mkattr')(r.k); }, foot: { k: 'Total', n: tot, top: true } }); }, true);\nD('ch_mkct'", "the Lead source group table")
    # 3. the Qualified leads tables (and every table built on leadBase): the lead's own source and campaign
    s2 = _once(s2, "{ h: 'Source', w: 130, f: tl(srcOf) }, { h: 'Campaign', w: 170, f: tl((r) => r.camp || '\\u2013') }]",
               "{ h: 'Lead source', w: 150, f: tl((r) => srcTxt(LAT(r.id))) }, { h: 'Campaign / event', w: 190, f: tl((r) => campName(LAT(r.id).d2)) }]", "the Qualified tables' columns")
    s2 = _once(s2, "const QD = ['mql_rows_a', 'mql_rows_b', 'mql_leads_a', 'mql_leads_b', 'lead_labels'];", "const QD = ['mql_rows_a', 'mql_rows_b', 'mql_leads_a', 'mql_leads_b', 'lead_labels', 'lead_attr', 'mkt_activity'];", "the Qualified tables' dataset list")
    for d in ("tbl_quall", "tbl_qualo"):
        html = _add_sources(html, d, "lead_attr mkt_activity")
    # 4. the Origination charts and every filter by source use the lead's own source (the contact's touch only when a lead has none); the touch toggle on the Marketing charts goes
    s2 = _once(s2, "const srcOf = (r) => (tsrc() === 'last' ? r.lc : r.fc) || 'Not recorded';", "const srcOf = (r) => { const a = LAT(r.id); return a.c ? atLbl('c', a.c) : ((tsrc() === 'last' ? r.lc : r.fc) || 'Not recorded'); };", "the source of a lead")
    s2 = _once(s2, "m = L.by(leadsNoSrc(L.base()), (r) => r[kd] || 'Not recorded', () => 1);", "m = L.by(leadsNoSrc(L.base()), (r) => (LAT(r.id).d1 ? atLbl('d1', LAT(r.id).d1) : (r[kd] || 'Not recorded')), () => 1);", "the source detail chart")
    s2 = _once(s2, "const SSD = ['mql_rows_a', 'mql_rows_b', 'mql_leads_a', 'mql_leads_b'];", "const SSD = ['mql_rows_a', 'mql_rows_b', 'mql_leads_a', 'mql_leads_b', 'lead_attr'];", "the source chart dataset list")
    s2 = _once(s2, "mkLast = () => dash.params().mktouch === 'last';", "mkLast = () => false;", "the Marketing touch switch")
    s2 = _once(s2, "const MKS = ['mkt_daily', 'mkt_mql', 'mql_action', 'mkt_mql_lt'];", "const MKS = ['mkt_daily', 'mkt_mql', 'mql_action', 'mkt_mql_lt', 'lead_attr', 'mql_leads_a', 'mql_leads_b'];", "the Marketing dataset list")
    s2 = _once(s2, "const MKD = { mksrc: (r) => r.src || 'Other', mksd: (r) => unEnt(r.sd) || 'Not recorded', mklsrc: (r) => mkLT(r)[0] || 'Not recorded', mklsd: (r) => unEnt(mkLT(r)[1]) || 'Not recorded',",
               "const MKD = { mksrc: (r) => { const a = mkLA(r); return a.c ? atLbl('c', a.c) : (r.src || 'Other'); }, mksd: (r) => { const a = mkLA(r); return a.d1 ? atLbl('d1', a.d1) : (unEnt(r.sd) || 'Not recorded'); }, mklsrc: (r) => MKD.mksrc(r), mklsd: (r) => MKD.mksd(r),", "the Marketing filters")
    s2 = _once(s2, "mkattr: (r) => (r.ms ? 'Marketing sourced' : r.mi ? 'Marketing influenced' : 'Neither'),", "mkattr: (r) => { const a = mkLA(r); return a.c ? (((ATA().labels || {}).group || {})[a.c] || 'Other') : 'Unknown'; },", "the sourced or influenced filter")
    s2 = _once(s2, "const mkLeadRows = (ms) => { const pp = dash.params(), src = pp.mksrc || null, exIm = pp.mkximp === 'on' && !src, camp = pp.campaign || null; return [].concat(L.rows('mql_leads_a'), L.rows('mql_leads_b')).filter((r) => ms.includes(r.created.slice(0, 7)) && L.dayOK(ms, r.created) && (!camp || r.camp === camp) && (!src || r.fc === src) && (!exIm || r.fc !== 'Import')); };",
               "const mkLeadRows = (ms) => { const pp = dash.params(), src = pp.mksrc || null, exIm = pp.mkximp === 'on' && !src, camp = pp.campaign || null; return [].concat(L.rows('mql_leads_a'), L.rows('mql_leads_b')).filter((r) => ms.includes(r.created.slice(0, 7)) && L.dayOK(ms, r.created) && (!camp || r.camp === camp) && (!src || srcOf(r) === src) && (!exIm || LAT(r.id).c !== 'Import')); };", "the MQL leads filter")
    s2 = _once(s2, "{ h: mkLast() ? 'Latest-touch source' : 'First-touch source', f: (r) => (mkLast() ? MKD.mklsrc(r) : r.src || '–') }, { h: mkLast() ? 'Latest-touch detail' : 'First-touch detail', f: (r) => (mkLast() ? MKD.mklsd(r) : unEnt(r.sd) || '–') },",
               "{ h: 'Lead source', f: (r) => MKD.mksrc(r) }, { h: 'Lead source detail', f: (r) => MKD.mksd(r) },", "the MQL contacts table source columns")
    html = re.sub(r'<div class="seg" data-seg="mktouch"[^>]*>.*?</div>', "", html, flags=re.S)
    html = html.replace('First touch <b data-draw="chip_mksrc">', 'Lead source <b data-draw="chip_mksrc">').replace('Latest touch <b data-draw="chip_mklsrc">', 'Lead source <b data-draw="chip_mklsrc">')
    html = re.sub(r'(data-source=")([^"]*\b(?:mql_leads_a|mql_rows_a|mkt_mql)\b[^"]*)(")', lambda m: m.group(1) + " ".join(m.group(2).split() + [x for x in ("lead_attr",) if x not in m.group(2).split()]) + m.group(3), html)
    html = re.sub(r'(data-source=")([^"]*\bmkt_mql\b[^"]*)(")', lambda m: m.group(1) + " ".join(m.group(2).split() + [x for x in ("mql_leads_a", "mql_leads_b") if x not in m.group(2).split()]) + m.group(3), html)
    if "#tbl-activity table th:first-child" not in html:
        html = html.replace("</style>", STICKY_CSS + "</style>", 1)
    scripts[n2] = s2.replace("/*ATTR-ACTIVITY*/", "/*ATTR-ACTIVITY*/", 1) + ("\n" if not s2.endswith("\n") else "") + MARK_V2 + "\n"
    return dict(page, html=html, scripts=scripts)


# ---- third pass (re-audit of version 10): the deal-source donuts and filters from deal_attr, one Lead source group table on Origination and Marketing (click to filter), the Marketing
# 'Where MQLs came from' cards gone, the deal type decides n/a, Contracts won by lead source group, contact-level labels, Prospecting Summary, the measured-numbers text, and the contact's old
# touch fields no longer read anywhere on the page.
MARK_V3 = "/*ATTR-V3*/"

HELPERS3_JS = MARK_V3 + r"""
const dtMap = () => { const out = new Map(); ['deals_open', 'deals_won', 'deals_lost'].forEach((n) => { const a = L.rows(n); (Array.isArray(a) ? a : []).forEach((x) => { if (!out.has(String(x.id))) out.set(String(x.id), x.dtype || ''); }); }); return out; };
let _dtKey = null, _dtVal = null;
const dtypeOf = (r) => { if (r.dtype) return r.dtype; const k = L.rows('deals_open'); if (_dtKey !== k) { _dtKey = k; _dtVal = dtMap(); } return _dtVal.get(String(r.id)) || ''; };
const isNB = (r) => /^new business/i.test(dtypeOf(r));
const NNB = 'Not New Business';
const grpLbl = (c) => (((ATA().labels || {}).group || {})[c] || 'Other');
const dealGrp = (r) => { if (!isNB(r)) return NNB; const a = DAT(r.id); return a && a.c ? grpLbl(a.c) : 'Not recorded'; };
const dealCat = (r) => { if (!isNB(r)) return NNB; const a = DAT(r.id); return a && a.c ? atLbl('c', a.c) : 'Not recorded'; };
window.__dealKeys = { grp: (r) => dealGrp(r), cat: (r) => dealCat(r) };
const dealSrc = (r) => { if (!isNB(r)) return 'n/a'; const a = DAT(r.id); return a && a.c ? srcTxt(a) : 'Not recorded'; };
const dealOrigin = (r) => { if (!isNB(r)) return 'n/a'; const a = DAT(r.id); return a && a.op ? (((L.rows('deal_attr') || {}).labels || {}).op || {})[a.op] || atLbl('op', a.op) || a.op : 'Not recorded'; };
const leadGrp = (r) => { const a = LAT(r.id); return a.c ? grpLbl(a.c) : 'Unknown'; };
const srcPass = (r, v) => (v.indexOf('Group: ') === 0 ? leadGrp(r) === v.slice(7) : srcOf(r) === v);
"""

GROUPTABLE_JS = r"""/*ATTR-GROUPTABLE*/
const GORD = ['Marketing sourced', 'Outbound and sales-led', 'Other', 'Unknown'];
const leadGroupTable = (el, rows0, o) => {
const rows = rows0, tot = rows.length, by = d3.rollup(rows, (v) => d3.rollup(v, (w) => w.length, (r) => LAT(r.id).c || ''), (r) => leadGrp(r)), out = [];
GORD.forEach((g) => { const m = by.get(g), n = m ? d3.sum([...m.values()]) : 0; if (!m && g !== 'Unknown') return; out.push({ k: n || g !== 'Unknown' ? g : 'Unknown (should be 0)', g, n, top: true }); if (m) [...m].sort((x, y) => y[1] - x[1]).forEach(([c, k]) => out.push({ k: c ? atLbl('c', c) : 'No source recorded', cat: c ? atLbl('c', c) : null, n: k, top: false })); });
L.table(el, [{ h: 'Lead source group', w: 260, f: (r) => (r.top ? r.k : '   ↳ ' + r.k) }, { h: 'MQL leads', num: 1, f: (r) => L.n(r.n), s: (r) => r.n }, { h: 'Share', num: 1, f: (r) => (tot ? L.pct(r.n / tot) : '–'), s: (r) => r.n }], out,
{ sel: (r) => !r.foot && (r.top ? o.selGroup(r.g) : !!r.cat && o.selSource() === r.cat), onRow: (r) => { if (r.foot) return; if (r.top) { if (r.g !== 'Unknown') o.pickGroup(r.g); } else if (r.cat) o.pickSource(r.cat); }, foot: { k: 'Total', n: tot, top: true } });
};
D('ch_mkgroup', ['mql_leads_a', 'mql_leads_b', 'lead_attr'], (el) => leadGroupTable(el, lsRows(), { selGroup: (g) => dash.params().mkattr === g, selSource: () => dash.params().mksrc, pickGroup: (g) => mkPick('mkattr')(g), pickSource: (c) => mkPick('mksrc')(c) }), true);
D('tbl_origgroup', ['mql_leads_a', 'mql_leads_b', 'lead_attr'], (el) => leadGroupTable(el, leadsNoSrc(L.base()), { selGroup: (g) => dash.params().source === 'Group: ' + g, selSource: () => dash.params().source, pickGroup: (g) => L.pick('source', 'Group: ' + g), pickSource: (c) => L.pick('source', c) }), true);
D('tbl_wongroup', ['deals_won', 'svc_churn', 'deal_attr'], (el) => {
const won = L.won(), by = d3.rollup(won, (v) => d3.rollup(v, (w) => ({ n: w.length, pum: d3.sum(w, (x) => x.pum || 0), acv: d3.sum(w, (x) => x.aacv || 0) }), (r) => dealCat(r)), (r) => dealGrp(r)), out = [];
const add = (a, b) => ({ n: a.n + b.n, pum: a.pum + b.pum, acv: a.acv + b.acv });
GORD.concat(['Not recorded', NNB]).forEach((g) => { const m = by.get(g); if (!m) return; const t = [...m.values()].reduce(add, { n: 0, pum: 0, acv: 0 }); out.push(Object.assign({ k: g, g, top: true }, t)); [...m].sort((x, y) => y[1].n - x[1].n).forEach(([c, v]) => { if (c !== g) out.push(Object.assign({ k: c, cat: c, top: false }, v)); }); });
const tot = [...by.values()].reduce((a, m) => [...m.values()].reduce(add, a), { n: 0, pum: 0, acv: 0 });
L.table(el, [{ h: 'Lead source group', w: 260, f: (r) => (r.top ? r.k : '   ↳ ' + r.k) }, { h: 'Deals', num: 1, f: (r) => L.n(r.n), s: (r) => r.n }, { h: 'PuM', num: 1, f: (r) => L.n(Math.round(r.pum)), s: (r) => r.pum }, { h: 'Actual ACV (£)', num: 1, f: (r) => L.n(Math.round(r.acv)), s: (r) => r.acv }], out,
{ sel: (r) => !r.foot && (r.top ? dash.params().dsrc === r.g : dash.params().ddet === r.cat), onRow: (r) => { if (r.foot) return; if (r.top) L.pick('dsrc', r.g); else L.pick('ddet', r.cat); }, foot: Object.assign({ k: 'Total', top: true }, tot) });
}, true);
"""

CONTRACTS_HTML = ('<div class="lx-grid">\n<div class="lx-card wide"><h3>Won deals by lead source group</h3>'
                  '<div class="lx-ch" id="tbl-wongroup" data-draw="tbl_wongroup" data-source="deals_won svc_churn deal_attr"></div></div>\n</div>\n')
PROSP_SUMMARY_HTML = ('<div data-v-live>\n<div class="lx-zone"><b>Period selected</b><span class="lx-ctxp" data-draw="zone_ctx" data-source="deals_won"></span></div>\n'
                      '<section class="lx-tiles" aria-label="Prospecting figures" data-draw="pr2_tiles" data-source="prosp_leads"></section>\n'
                      '<div class="lx-grid">\n<div class="lx-card wide"><h3>Campaigns</h3><div class="lx-ch" id="tbl-prcamp-s" data-draw="tbl_prcamp" data-source="prosp_leads lead_attr mkt_activity"></div></div>\n</div>\n'
                      '<p class="note">Prospecting has no targets yet.</p>\n</div>')


def _remove_div(html, marker):
    """The element that starts with `marker` (a div's opening tag) is removed, with its balanced closing tag and the line break after it."""
    i = html.index(marker)
    depth, k = 0, i
    for m in re.finditer(r"<div\b|</div>", html[i:]):
        depth += 1 if m.group(0) != "</div>" else -1
        if depth == 0:
            k = i + m.end()
            break
    else:
        raise SystemExit("page_attribution: an element was not closed: " + marker[:60])
    if html.count(marker) != 1:
        raise SystemExit("page_attribution: %s found %d times, expected 1" % (marker[:60], html.count(marker)))
    return html[:i] + html[k:].lstrip("\n")


def apply_v3(page):
    """The third pass, on a page that has the second. Idempotent through MARK_V3."""
    html, scripts = page["html"], list(page["scripts"])
    n2 = next(i for i, x in enumerate(scripts) if "const D = (name, ids, fn, chart)" in x)
    n0 = next(i for i, x in enumerate(scripts) if "L.dealOK = (r, skip) =>" in x)
    s2, s0 = scripts[n2], scripts[n0]
    if MARK_V3 in s2:
        return page
    # helpers: the deal type decides n/a, and the donuts and filters use the deal's own source
    s2, k = re.subn(r"let _dtKey = null, _dtMap = null;\n.*?const dealOrigin = [^\n]*\n", lambda m: HELPERS3_JS.lstrip("\n"), s2, count=1, flags=re.S)
    if k != 1:
        raise SystemExit("page_attribution: the second pass's deal helpers were not found")
    s0 = _once(s0, "(skip === 'dsrc' || skip === 'chart' || !p.dsrc || (p.dtouch === 'first' ? r.fsrc : r.src) === undefined || (p.dtouch === 'first' ? r.fsrc : r.src) === p.dsrc) && (skip === 'ddet' || skip === 'chart' || !p.ddet || (p.dtouch === 'first' ? r.fsd : r.sd) === undefined || (p.dtouch === 'first' ? r.fsd : r.sd) === p.ddet)",
               "(skip === 'dsrc' || skip === 'chart' || !p.dsrc || !window.__dealKeys || window.__dealKeys.grp(r) === p.dsrc) && (skip === 'ddet' || skip === 'chart' || !p.ddet || !window.__dealKeys || window.__dealKeys.cat(r) === p.ddet)", "the deal source filters")
    s2 = _once(s2, "const dKey = (r, key) => (dtouch() === 'first' ? (key === 'src' ? r.fsrc : r.fsd) : r[key]);", "const dKey = (r, key) => (key === 'src' ? dealGrp(r) : dealCat(r));", "the deal source key")
    s2 = _once(s2, "const dtouch = () => (dash.params().dtouch === 'first' ? 'first' : 'last');\n", "", "the deal touch switch")
    s2 = _once(s2, "D('dtouch_lbl', ['deals_open'], (el) => { el.textContent = dtouch() === 'first' ? 'first touch' : 'last touch'; });\n", "", "the deal touch label")
    s2 = _once(s2, "D('ch_dsrc', ['deals_open', 'deals_won', 'deals_lost'], (el) => dealBreak(el, 'src', 'Open deals by source category', true), true);",
               "D('ch_dsrc', ['deals_open', 'deals_won', 'deals_lost', 'deal_attr'], (el) => dealBreak(el, 'src', 'Open deals by lead source group', true), true);", "the deal source group chart")
    s2 = _once(s2, "D('ch_ddet', ['deals_open', 'deals_won', 'deals_lost'], (el) => dealBreak(el, 'sd', 'Open deals by source detail'), true);",
               "D('ch_ddet', ['deals_open', 'deals_won', 'deals_lost', 'deal_attr'], (el) => dealBreak(el, 'sd', 'Open deals by lead source'), true);", "the deal source chart")
    html = _once(html, '<h3>Open deals by source and source detail <span class="lx-i" data-note="open-deals-by-source-and-source-detail"></span></h3><div class="seg" data-seg="dtouch" role="group" aria-label="Source basis"><button data-v="first">First touch</button><button data-v="last">Last touch</button></div></div>',
                 '<h3>Open deals by lead source group and lead source <span class="lx-i" data-note="open-deals-by-source-and-source-detail"></span></h3></div>', "the open deals by source heading")
    html = _once(html, '<h4 class="lx-sh">By source (<span data-draw="dtouch_lbl" data-source="deals_open">last touch</span>)</h4>', '<h4 class="lx-sh">By lead source group</h4>', "the left donut heading")
    html = _once(html, '<h4 class="lx-sh">By source detail</h4><div class="lx-ch" id="ch-ddet"', '<h4 class="lx-sh">By lead source</h4><div class="lx-ch" id="ch-ddet"', "the right donut heading")
    html = _add_sources(html, "ch_dsrc", "deal_attr")
    html = _add_sources(html, "ch_ddet", "deal_attr")
    # the contact's old touch fields are no longer read: a lead with no attribution is Not recorded
    s2 = _once(s2, "return a.c ? atLbl('c', a.c) : ((tsrc() === 'last' ? r.lc : r.fc) || 'Not recorded'); };", "return a.c ? atLbl('c', a.c) : 'Not recorded'; };", "the source of a lead")
    s2 = _once(s2, "const kd = tsrc() === 'last' ? 'ld' : 'fd', m = L.by(leadsNoSrc(L.base()), (r) => (LAT(r.id).d1 ? atLbl('d1', LAT(r.id).d1) : (r[kd] || 'Not recorded')), () => 1);",
               "const m = L.by(leadsNoSrc(L.base()), (r) => (LAT(r.id).d1 ? atLbl('d1', LAT(r.id).d1) : 'Not recorded'), () => 1);", "the source detail chart")
    s2, k = re.subn(r"const topDet = \(\) => \{.*?return \{ n: rows\.length, g, c \}; \};", lambda m: "const topDet = () => { const rows = leadsNoSrc(L.base()), dl = (r) => (LAT(r.id).d1 ? atLbl('d1', LAT(r.id).d1) : ''), g = [...L.by(rows.filter((r) => dl(r)), dl, () => 1)].sort((a, b) => b[1] - a[1]), c = g.length ? srcOf(rows.find((r) => dl(r) === g[0][0])) : ''; return { n: rows.length, g, c }; };", s2, count=1, flags=re.S)
    if k != 1:
        raise SystemExit("page_attribution: the top source detail tile was not found")
    s2 = _once(s2, "okSrc(r.fc)).length", "okSrc(srcOf(r))).length", "the MQL leads made source test")
    s2 = _once(s2, "okSrc(r.src)).leng", "okSrc(srcOf(r))).leng", "the strategic leads made source test")
    s2 = _once(s2, "return a.c ? atLbl('c', a.c) : (r.src || 'Other'); }", "return a.c ? atLbl('c', a.c) : 'Not recorded'; }", "the contact's source (Marketing filter)")
    s2 = _once(s2, "return a.d1 ? atLbl('d1', a.d1) : (unEnt(r.sd) || 'Not recorded'); }", "return a.d1 ? atLbl('d1', a.d1) : 'Not recorded'; }", "the contact's source detail (Marketing filter)")
    s2 = _once(s2, "mkLT = (r) => (L.rows('mkt_mql_lt') || {})[r.id] || [], ", "", "the latest touch lookup")
    s2 = s2.replace(", 'mkt_mql_lt'", "")
    html = re.sub(r'(data-source="[^"]*?)\s*\bmkt_mql_lt\b([^"]*")', lambda m: m.group(1) + m.group(2), html)
    # the filters by source take a lead source group as well as a source
    s2, k = re.subn(r"srcOf\(r\) === (p\.source|pp\.source|src)\b", r"srcPass(r, \1)", s2)
    if k != 5:
        raise SystemExit("page_attribution: expected 5 source filters, found %d" % k)
    # MQL leads created: the event's name, not its code
    s2, k = re.subn(r"camp = \(r\) => LA\(r\)\.d2 \|\| '[^']*'", "camp = (r) => campName(LA(r).d2)", s2, count=1)
    if k != 1:
        raise SystemExit("page_attribution: the MQL leads created campaign column was not found")
    # one Lead source group table, on Origination and Marketing; click a group or a source to filter
    a, b = s2.index("D('ch_mkgroup'"), s2.index("D('ch_mkct'")
    s2 = s2[:a] + GROUPTABLE_JS + s2[b:]
    html = _once(html, '<div class="lx-card wide" id="mql-leadsrc"><h3>MQL leads by lead source and detail</h3><div class="lx-ch" id="tbl-leadsrc" data-draw="tbl_leadsrc" data-source="mql_leads_a mql_leads_b lead_attr"></div></div>\n',
                 '<div class="lx-card wide" id="mql-leadsrc"><h3>Lead source group <span class="lx-i" data-note="lead-source-group"></span></h3><div class="lx-ch" id="tbl-origgroup" data-draw="tbl_origgroup" data-source="mql_leads_a mql_leads_b lead_attr"></div></div>\n', "the Origination lead source card")
    html = _remove_div(html, '<div class="lx-card wide" id="mql-srcgroup-o">')
    # Marketing: 'Where MQLs came from' goes (it counts contacts); contact-level sections say so
    for mk in ('<div class="lx-card wide" id="mk-srcgroup-l">', '<div class="lx-card wide" id="mk-srcgroup">'):
        html = _remove_div(html, mk)
    html = re.sub(r'<div class="lx-grid">\s*</div>\s*', "", html)
    html = re.sub(r'<h2>What Turned Them into MQLs <span class="lx-i" data-note="what-turned-them-into-mqls"></span></h2>\s*', "", html)
    for t in ("<h3>Contacts by stage", "<h3>Who is being reached, by job role", "<h3>MQL contacts"):
        if html.count(t) < 1:
            raise SystemExit("page_attribution: %s not found" % t)
        html = html.replace(t, t + " (contact-level)")
    # Won deals by lead source group above Contracts won; the Prospecting Summary
    html = _once(html, '<div class="lx-grid">\n<div class="lx-card wide"><h3>Contracts won <span class="lx-i" data-note="contracts-won"></span></h3>', CONTRACTS_HTML + '<div class="lx-grid">\n<div class="lx-card wide"><h3>Contracts won <span class="lx-i" data-note="contracts-won"></span></h3>', "the Contracts won card")
    html = _once(html, '<div data-v-live>\n<p class="note">Prospecting has no targets yet. See the Operational view.</p>\n</div>', PROSP_SUMMARY_HTML, "the Prospecting Summary")
    # how the numbers are measured
    html = _once(html, " The marketing source filter only affects MQL, SQL, Opportunity and Customer counts (deals have no original source).", "", "the contact-level source filter text")
    html = _once(html, "It follows the first-touch source and job role filters", "It follows the lead source and job role filters", "the Contacts by stage text")
    html = _once(html, "<div><dt>First and latest touch</dt><dd>First touch is the source that first brought the contact in. Latest touch is the most recent source recorded on the contact today, not at the moment of MQL.</dd></div>",
                 "<div><dt>Lead and deal source</dt><dd>The source, detail and campaign of a lead, and of a New Business deal, are its own, recorded when the lead was created: not the contact’s first or latest touch, which change over time. A deal copies them from its primary lead. Deals of other types have no source (n/a); a New Business deal with none shows Not recorded.</dd></div>", "the touch definition")
    html = _once(html, " Deal source is Latest Touch Source copied from the primary contact, not Latest Traffic Source, and updates when HubSpot refreshes it.", " The old event checks compare the contact’s first or latest touch with a lead’s own source, so they differ by design until the old fields are retired.", "the deal source text")
    s2, k = re.subn(r"document\.querySelectorAll\('\[data-seg=(?:tsrc|dtouch|mktouch)\] button'\)\.forEach\(\(b\) => b\.classList\.toggle\('on', \(p\.\w+ \|\| '\w+'\) === b\.dataset\.v\)\);\n?", "", s2)   # the highlighting of the touch toggles that are gone
    if k < 1:
        raise SystemExit("page_attribution: the touch toggle highlighting was not found")
    scripts[n2], scripts[n0] = s2.rstrip("\n") + "\n", s0
    return dict(page, html=html, scripts=scripts)


# ---- fourth pass (MQL leads by original lead pipeline): Month by month counts MQL leads, Strategic and Prospecting "added" count the leads that started there, with a note of how many moved in
MARK_V4 = "/*ATTR-V4*/"
MQL_PIPE_ID, PROSP_PIPE_ID, STRAT_PIPE_ID = "lead-pipeline-id", "1654501563", "3996662008"


MQL_TEXT_V4 = "MQLs are leads that started in the MQL pipeline (their original pipeline), counted by created date, wherever they are now. The MQL tiles, Month by month, source, job role and the MQL table count them; Strategic and Prospecting count the leads that started there."


def apply_v5(page):
    """The measured-numbers sentence of the fourth pass said MQLs started in the MQL pipeline; they started there or are in it now."""
    old = MQL_TEXT_V4
    if old not in page["html"]:
        return page
    return dict(page, html=page["html"].replace(old, "MQLs are leads that started in the MQL pipeline or are in it now (a lead that moves from Prospecting into MQL when it turns warm is an MQL too), counted by created date, wherever they are now. The MQL tiles, Month by month, source, job role and the MQL table count them; Strategic and Prospecting added count the leads that started there.", 1))


EVENT_NOTE_V3 = " The old event checks compare the contact’s first or latest touch with a lead’s own source, so they differ by design until the old fields are retired."


def apply_v6(page):
    """The two event checks now ask HubSpot for its own count every run and must agree like the others; the note that said they differ by design goes."""
    if EVENT_NOTE_V3 not in page["html"]:
        return page
    return dict(page, html=page["html"].replace(EVENT_NOTE_V3, " The two event checks compare the dashboard with HubSpot’s own count of contacts and deals whose first or latest touch category is Event, and agree like the other checks.", 1))

# ---- seventh pass (Activity performance from HubSpot): every figure in the table is worked out here from lead_attr, deal_attr and act_events (HubSpot marketing events); the monday board gives Cost only.
MARK_V7 = "/*ATTR-V7*/"
NOTE_V7_PERF = [["Shows", "every campaign code (Lead Source Detail 2) found on a lead or a deal, and every HubSpot marketing event that has an event_slug, as Events, Webinars or Campaigns. Calculated by Atlas from HubSpot."],
                ["Definitions", "Leads and Deals are those with the code, created in the Period. MQLs are those leads that started in the MQL pipeline or are in it now; MQL PuM is their Patient List Size. Won, Won PuM (contracted patient list size) and Won value are the closed-won deals; Open pipeline is the amount of open deals. Registrations are the HubSpot marketing event's registrations less cancellations, and Attended its attendance (a webinar series adds up its sessions). Cost comes from the monday ROI board, matched to the code: it is the only thing read from monday. Cost per lead = Cost ÷ Leads, Cost per deal = Cost ÷ Deals, ROI = Won value ÷ Cost; a dash when Cost is blank or zero."],
                ["Codes", "a code is an exact key, never changed before it is grouped: an email lead's code is its contact's Recent Campaign value, a prospecting lead's its Prospecting Campaign value, an event's its event_slug. It is matched to the monday board's slugs after trimming, ignoring case. Leads and deals with no code are on one No campaign recorded row for each lead source category, with no Cost, so the table adds up to every lead."],
                ["Sections", "Events: the code is a HubSpot marketing event's event_slug. Webinars: HubSpot's Contrast webinar events (a session's code is the last part of its URL; its series is its name without a leading Copy of; click a series to open its sessions), plus any code whose leads' Lead Source Category is Webinar. An older lead code without the 8-character suffix counts to the series, not to a session. Campaigns: everything else, named by the marketing event, else the Prospecting Campaign option, else the Recent Campaign option, else its code."],
                ["Applies to", "the Period: a code shows when it has leads or deals created in it, or its event dates overlap it."]]
NOTE_V7_TABLE = [["Click", "a row to list the leads whose Lead Source Detail 2 is its code; a heading to sort."],
                 ["Note", "Registrations and Attended show a dash where HubSpot has no marketing event for the code, or none recorded."]]

ACTIVITY_V7_JS = MARK_A + MARK_V7 + r"""
const actOpen = new Set();
let actSel = null;
const actWin = () => { const B = L.base(), all = L.rangeKey() === 'all' && !dash.params().month; return { all, lo: B.days ? B.days[0] : B[0] + '-01', hi: B.days ? B.days[1] : B[B.length - 1] + '-31' }; };
const gbp0 = (v) => '£' + L.n(Math.round(v));
const gbp2 = (v) => '£' + L.n(Math.round(v * 100) / 100);
const actNum = (v) => (v === undefined || v === null ? '–' : L.n(v));
const actEv = () => ((L.rows('act_events') || {}).events || []);
const actKey = (c) => String(c || '').trim().toLowerCase();   /* only to match the board's slugs: a code is otherwise an exact key */
const actCost = () => new Map(((L.rows('mkt_activity') || {}).items || []).filter((x) => x.cost).map((x) => [actKey(x.code), x.cost]));
const optLbl = (f, v) => (((ATA().labels || {})[f] || {})[v] || '');
const codeName = (code) => { if (!code) return '–'; const e = actEv().find((x) => x.slug === code); return (e && e.name) || optLbl('pc', code) || optLbl('rc', code) || code; };   /* marketing event, Prospecting Campaign, Recent Campaign, else the code */
const FIG = ['leads', 'mqls', 'mql_pum', 'deals', 'won', 'won_pum', 'won_val', 'open'];
/* webinars: a session is a marketing event (its code is its URL's last part); sessions are grouped into series by name; an older lead code without the 8-character suffix is the series' */
const webBase = (s) => String(s).replace(/-[0-9a-f]{8}$/, '');
const webSeries = () => {
const ser = new Map(), slugs = new Map(), baseOf = new Map();
actEv().filter((e) => e.web).forEach((e) => { const nm = e.series || e.name; if (!ser.has(nm)) ser.set(nm, { name: nm, sess: [], bases: new Set() }); ser.get(nm).sess.push(e); ser.get(nm).bases.add(webBase(e.slug)); slugs.set(e.slug, nm); });
ser.forEach((g) => g.bases.forEach((b) => { const cur = baseOf.get(b); if (!cur || ser.get(cur).sess.length < g.sess.length || (ser.get(cur).sess.length === g.sess.length && g.name < cur)) baseOf.set(b, g.name); }));
return { ser, slugs, baseOf };
};
const actRows = (w) => {
const LD = ATA().leads || {}, DL = (L.rows('deal_attr') || {}).deals || {}, cost = actCost(), by = new Map(), WS = webSeries();
const get = (c) => { if (!by.has(c)) by.set(c, { code: c, nc: false, cat: '', leads: 0, mqls: 0, mql_pum: 0, deals: 0, won: 0, won_pum: 0, won_val: 0, open: 0, web: false, nl: 0 }); return by.get(c); };
const inWin = (d) => w.all || (!!d && d >= w.lo && d <= w.hi);
const key = (a) => (a.d2 ? a.d2 : '~' + (a.c || ''));   /* a lead or deal with no code: one row for its lead source category */
Object.keys(LD).forEach((id) => { const a = LD[id], r = get(key(a)); if (!a.d2) { r.nc = true; r.cat = a.c || ''; } if (a.c === 'Webinar') r.web = true; r.nl += 1; if (!inWin(a.cr)) return; r.leads += 1; if (a.mq) { r.mqls += 1; r.mql_pum += a.pl || 0; } });
Object.keys(DL).forEach((id) => { const a = DL[id], r = get(key(a)); if (!a.d2) { r.nc = true; r.cat = a.c || ''; } if (!inWin(a.cr)) return; r.deals += 1; if (a.st === 'won') { r.won += 1; r.won_pum += a.cp || 0; r.won_val += a.am || 0; } else if (a.st === 'open') r.open += a.am || 0; });
actEv().forEach((e) => { get(e.slug).ev = e; });
const overlap = (e) => !!e && !!e.start && e.start <= w.hi && (e.end || e.start) >= w.lo;
const fin = (r, e) => Object.assign(r, { name: r.nc ? 'No campaign recorded' + (r.cat ? ' · ' + atLbl('c', r.cat) : '') : codeName(r.code), start: e ? e.start : '', end: e ? e.end : '', regs: e ? e.regs : undefined, att: e ? e.att : undefined, cost: r.nc ? undefined : cost.get(actKey(r.code)), id: r.code });
const out = [], inSeries = new Set(), kids = new Map();
/* webinar series: the sessions, plus the older codes that are a series' own */
WS.ser.forEach((g, nm) => {
const codes = g.sess.map((e) => e.slug);
by.forEach((r, c) => { if (!r.nc && !WS.slugs.has(c) && WS.baseOf.get(c) === nm) codes.push(c); });
const rows = codes.map((c) => { inSeries.add(c); const r = get(c); return fin(r, r.ev); });
const s = { code: 'series:' + nm, id: 'series:' + nm, name: nm, group: 'Webinars', series: true, codes, leads: 0, mqls: 0, mql_pum: 0, deals: 0, won: 0, won_pum: 0, won_val: 0, open: 0, regs: 0, att: 0, cost: undefined, start: '', end: '' };
rows.forEach((r) => { FIG.forEach((k) => { s[k] += r[k]; }); if (w.all || overlap(r.ev)) { s.regs += r.regs || 0; s.att += r.att || 0; }   /* a session counts when its dates are in the Period */ if (r.cost) s.cost = (s.cost || 0) + r.cost; if (r.start && (!s.start || r.start < s.start)) s.start = r.start; if (r.end && r.end > s.end) s.end = r.end; });
kids.set(s.id, rows.filter((r) => w.all || r.leads || r.deals || overlap(r.ev)).sort((a, b) => (b.start || '').localeCompare(a.start || '') || b.leads - a.leads || a.name.localeCompare(b.name)).map((r) => Object.assign(r, { sess: true, group: 'Webinars', id: r.code })));
if (w.all || s.leads || s.deals || rows.some((r) => overlap(r.ev))) out.push(s);
});
by.forEach((r, c) => {
if (inSeries.has(c)) return;
const e = r.ev;
if (!(w.all || r.leads || r.deals || overlap(e))) return;
const web = !!(e && e.web) || r.web || r.cat === 'Webinar';
const row = fin(r, e);
out.push(Object.assign(row, { group: e && !e.web ? 'Events' : (web ? 'Webinars' : 'Campaigns') }));
if (web) { row.regs = row.regs || 0; row.att = row.att || 0; }   /* a webinar shows numbers, never a dash */
});
out.sort((a, b) => (b.start || '').localeCompare(a.start || '') || b.leads - a.leads || a.name.localeCompare(b.name));
out.kids = kids;
return out;
};
const actCols = (open) => {
const c = (h, k, f) => ({ h, num: 1, f: (r) => (r.foot && r[k] === undefined ? '' : (f || actNum)(r[k])), s: (r) => (r[k] === undefined || r[k] === null ? -1 : r[k]) });
const ratio = (h, f) => ({ h, num: 1, f: (r) => { const v = f(r); return v === null ? '–' : v.txt; }, s: (r) => { const v = f(r); return v === null ? -1 : v.n; } });
const per = (den) => (r) => (!r.cost || !r[den] ? null : { n: r.cost / r[den], txt: gbp2(r.cost / r[den]) });
return [{ h: 'Name', w: 260, min: 140, f: (r) => (r.sess ? '↳ ' + (r.start ? r.start + ' ' : '') + r.name : (r.series ? (open.has(r.id) ? '▾ ' : '▸ ') : '') + r.name), s: (r) => r.name },
{ h: 'Dates', f: (r) => (r.foot ? '' : r.start ? r.start + (r.end && r.end !== r.start ? ' – ' + r.end : '') : '–'), s: (r) => r.start || '' },
c('Registrations', 'regs'), c('Attended', 'att'), c('Leads', 'leads'), c('MQLs', 'mqls'), c('MQL PuM', 'mql_pum'), c('Deals', 'deals'), c('Won', 'won'), c('Won PuM', 'won_pum'),
c('Won value', 'won_val', (v) => (v === undefined || v === null ? '–' : gbp0(v))), c('Open pipeline', 'open', (v) => (v === undefined || v === null ? '–' : gbp0(v))),
c('Cost', 'cost', (v) => (v ? gbp0(v) : '–')), ratio('Cost per lead', per('leads')), ratio('Cost per deal', per('deals')),
ratio('ROI', (r) => (!r.cost || r.won_val === undefined ? null : { n: r.won_val / r.cost, txt: (r.won_val / r.cost).toFixed(1) + '×' }))];
};
D('tbl_activity', ['act_events', 'mkt_activity', 'lead_attr', 'deal_attr', 'mql_leads_a', 'mql_leads_b', 'prosp_leads'], (el) => {
const A = L.rows('mkt_activity') || {}, w = actWin();
const draw = () => {
el.replaceChildren();
const nn = document.createElement('div'); nn.className = 'note';
nn.textContent = 'Calculated by Atlas from HubSpot leads, deals and marketing events. Cost is from the monday ROI board' + (A.asof ? ' (as of ' + A.asof.slice(0, 10) + ')' : '') + ' and is the only figure taken from it.';
el.appendChild(nn);
const items = actRows(w), kids = items.kids;
if (!items.length) { const p = document.createElement('p'); p.className = 'lx-empty'; p.textContent = 'Nothing in this Period'; el.appendChild(p); return; }
const gt = (k) => d3.sum(items, (it) => it[k] || 0);
const tn = document.createElement('div'); tn.className = 'note'; tn.id = 'tbl-activity-total'; tn.textContent = 'All sections: ' + L.n(gt('leads')) + ' leads, ' + L.n(gt('mqls')) + ' MQLs, ' + L.n(gt('deals')) + ' deals, ' + L.n(gt('won')) + ' won (the same leads as the Origination total for this Period).';
el.appendChild(tn);
['Events', 'Webinars', 'Campaigns'].forEach((g) => {
const top = items.filter((it) => it.group === g);
if (!top.length) return;
const rows = [];
top.forEach((it) => { rows.push(it); if (it.series && actOpen.has(it.id)) (kids.get(it.id) || []).forEach((k) => rows.push(k)); });
const sum = (k) => { const v = top.map((it) => it[k]).filter((x) => x !== undefined && x !== null); return v.length ? d3.sum(v) : undefined; };
const tot = { name: 'Total (' + L.n(top.length) + ')', foot: true, regs: sum('regs'), att: sum('att'), leads: sum('leads'), mqls: sum('mqls'), mql_pum: sum('mql_pum'), deals: sum('deals'), won: sum('won'), won_pum: sum('won_pum'), won_val: sum('won_val'), open: sum('open'), cost: sum('cost') };
const h = document.createElement('h4'); h.textContent = g; el.appendChild(h);
const box = document.createElement('div'); box.id = 'tbl-activity-' + g.toLowerCase(); el.appendChild(box);
L.table(box, actCols(actOpen), rows, { foot: tot, sel: (r) => !r.foot && r.id === actSel, onRow: (r) => { if (r.foot) return; if (r.series) { if (actOpen.has(r.id)) actOpen.delete(r.id); else actOpen.add(r.id); } actSel = r.id !== actSel ? r.id : null; draw(); } });
});
if (actSel) {
const LD = ATA().leads || {}, nc = actSel.charAt(0) === '~', sr = items.find((x) => x.id === actSel && x.series), set = sr ? new Set(sr.codes) : null;
const ids = Object.keys(LD).filter((i) => (nc ? !LD[i].d2 && (LD[i].c || '') === actSel.slice(1) : (set ? set.has(LD[i].d2) : LD[i].d2 === actSel)));
const nm = new Map([].concat(L.rows('mql_leads_a'), L.rows('mql_leads_b'), L.rows('prosp_leads')).map((r) => [String(r.id), r]));
const rows = ids.map((i) => Object.assign({ id: i }, nm.get(i) || {}, LD[i])).sort((a, b) => ((a.created || a.cr || '') < (b.created || b.cr || '') ? 1 : -1));
const h = document.createElement('h4'); h.textContent = 'Leads from ' + (nc ? 'No campaign recorded' + (actSel.length > 1 ? ' · ' + atLbl('c', actSel.slice(1)) : '') : (sr ? sr.name : codeName(actSel))) + ' (' + L.n(rows.length) + ')'; el.appendChild(h);
const box = document.createElement('div'); box.id = 'tbl-activity-leads'; el.appendChild(box);
L.table(box, [{ h: 'Lead', f: (r) => r.n || r.name || '–', link: (r) => L.hs('0-136', r.id) }, { h: 'Created', f: (r) => r.created || r.cr || '–', s: (r) => r.created || r.cr || '' }, { h: 'Source', f: (r) => atLbl('c', r.c) }, { h: 'Source detail', f: (r) => atLbl('d1', r.d1) },
{ h: 'Converting touch', f: (r) => atLbl('ct', r.ct) }, { h: 'Stage now', f: (r) => r.stage || '–' }], rows, {});
}
};
draw();
}, true);
"""


def apply_v7(page):
    """Activity performance is calculated by Atlas from HubSpot (lead_attr, deal_attr, act_events); monday gives Cost only. Names of codes come from HubSpot (marketing event, else the Prospecting Campaign option, else the code)."""
    html, scripts = page["html"], list(page["scripts"])
    n2 = next(i for i, x in enumerate(scripts) if "const D = (name, ids, fn, chart)" in x)
    n1 = next(i for i, x in enumerate(scripts) if '"activity-performance"' in x)
    s2 = scripts[n2]
    if MARK_V7 in s2:
        return page
    a, b = s2.index(MARK_A), s2.index("/*ATTR-PROSP*/")
    if not a < b:
        raise SystemExit("page_attribution: the activity block was not found where expected")
    before, after = s2[:a], s2[b:]
    # naming: no monday item name anywhere; the helpers that read the board's items go
    before, k1 = re.subn(r"^const actSlugs = .*\n", "", before, flags=re.M)
    before, k2 = re.subn(r"^const actItem = .*\n", "", before, flags=re.M)
    before, k3 = re.subn(r"^const campName = .*$", "const campName = (slug) => (slug ? codeName(slug) : '–');", before, flags=re.M)
    after, k4 = re.subn(r"^const prCamp = .*$", "const prCamp = (c) => (c ? codeName(c) : 'No campaign recorded');", after, flags=re.M)
    if (k1, k2, k3, k4) != (1, 1, 1, 1):
        raise SystemExit("page_attribution: the naming helpers were not found exactly once (%s)" % ((k1, k2, k3, k4),))
    before, after = before.replace("'mkt_activity'", "'act_events'"), after.replace("'mkt_activity'", "'act_events'")   # the other tables need the names of codes, no longer the board
    s2 = before + ACTIVITY_V7_JS + after
    if re.search(r"\bactSlugs\b|\bactItem\b|\bactAllSlugs\b|\bactIn\b", s2):
        raise SystemExit("page_attribution: a removed activity helper is still referenced; nothing was written")
    s1, k = re.subn(r'"activity-performance": \[\[.*?\]\], "activity-table": \[\[.*?\]\],', '"activity-performance": ' + json.dumps(NOTE_V7_PERF, ensure_ascii=False) + ', "activity-table": ' + json.dumps(NOTE_V7_TABLE, ensure_ascii=False) + ',', scripts[n1], count=1, flags=re.S)
    if k != 1:
        raise SystemExit("page_attribution: the activity notes were not found")
    old_src = 'data-draw="tbl_activity" data-source="mkt_activity lead_attr mql_leads_a mql_leads_b prosp_leads"'
    html = _once(html, old_src, 'data-draw="tbl_activity" data-source="@@ACT@@"', "the activity table's data sources")
    html = re.sub(r'(data-source="[^"]*?)\bmkt_activity\b', r"\1act_events", html)
    html = html.replace('data-source="@@ACT@@"', 'data-source="act_events mkt_activity lead_attr deal_attr mql_leads_a mql_leads_b prosp_leads"')
    scripts[n1], scripts[n2] = s1, s2
    return dict(page, html=html, scripts=scripts)


# ---- eighth pass: the row's list uses the row's Period; a code is named by the monday item whose slug matches when HubSpot has no name for it (label only); the other tables get the board's dataset for that
MARK_V8 = "/*ATTR-V8*/"
CODENAME_V7 = "const codeName = (code) => { if (!code) return '–'; const e = actEv().find((x) => x.slug === code); return (e && e.name) || optLbl('pc', code) || optLbl('rc', code) || code; };   /* marketing event, Prospecting Campaign, Recent Campaign, else the code */"
CODENAME_V8 = (MARK_V8 + "\nconst actNames = () => new Map(((L.rows('mkt_activity') || {}).items || []).filter((x) => x.name).map((x) => [actKey(x.code), x.name]));   /* a label only: the item's name, never a figure */\n"
               "const codeName = (code) => { if (!code) return '–'; const e = actEv().find((x) => x.slug === code); return (e && e.name) || optLbl('pc', code) || optLbl('rc', code) || actNames().get(actKey(code)) || code; };   /* marketing event, Prospecting Campaign, Recent Campaign, monday item name, else the code */")
LEADIDS_JS = r"""const actLeadIds = (sel, items, w) => {
const LD = ATA().leads || {}, nc = sel.charAt(0) === '~', sr = items.find((x) => x.id === sel && x.series), set = sr ? new Set(sr.codes) : null;
const inW = (d) => w.all || (!!d && d >= w.lo && d <= w.hi);   /* the same Period as the row's counts */
return Object.keys(LD).filter((i) => inW(LD[i].cr) && (nc ? !LD[i].d2 && (LD[i].c || '') === sel.slice(1) : (set ? set.has(LD[i].d2) : LD[i].d2 === sel)));
};
"""
IDS_V7 = "const ids = Object.keys(LD).filter((i) => (nc ? !LD[i].d2 && (LD[i].c || '') === actSel.slice(1) : (set ? set.has(LD[i].d2) : LD[i].d2 === actSel)));"
NAMES_OLD = "named by the marketing event, else the Prospecting Campaign option, else the Recent Campaign option, else its code."
NAMES_NEW = "named by the marketing event, else the Prospecting Campaign option, else the Recent Campaign option, else the name of the monday item whose slug matches (a label only), else its code."
COST_OLD = "it is the only thing read from monday."
COST_NEW = "it is the only figure read from monday (an item's name is used only as a label when HubSpot has no name for the code)."
LIST_OLD = "a row to list the leads whose Lead Source Detail 2 is its code;"
LIST_NEW = "a row to list the leads whose Lead Source Detail 2 is its code, created in the Period;"


def apply_v8(page):
    html, scripts = page["html"], list(page["scripts"])
    n2 = next(i for i, x in enumerate(scripts) if "const D = (name, ids, fn, chart)" in x)
    n1 = next(i for i, x in enumerate(scripts) if '"activity-performance"' in x)
    s2, s1 = scripts[n2], scripts[n1]
    if MARK_V8 in s2:
        return page
    s2 = _once(s2, CODENAME_V7, CODENAME_V8, "the code name helper")
    s2 = _once(s2, IDS_V7, "const ids = actLeadIds(actSel, items, w);", "the row's lead list")
    s2 = _once(s2, "D('tbl_activity', [", LEADIDS_JS + "D('tbl_activity', [", "the activity table")
    s2 = re.sub(r"'act_events'(?!, 'mkt_activity')", "'act_events', 'mkt_activity'", s2)   # every table that names a code needs the board's dataset for the label
    html = re.sub(r'(data-source="[^"]*?\bact_events\b)(?![^"]*\bmkt_activity\b)', r"\1 mkt_activity", html)
    for old, new in ((NAMES_OLD, NAMES_NEW), (COST_OLD, COST_NEW), (LIST_OLD, LIST_NEW)):
        s1 = _once(s1, old, new, "the activity note")
    scripts[n1], scripts[n2] = s1, s2
    return dict(page, html=html, scripts=scripts)


# ---- ninth pass (Marketing page brief v1, PR 2): the Summary's Volume and Money tile rows, the As-of stamp and the new lead-based Channel performance table; the code is mkt_summary.js
MARK_V9 = "/*ATTR-V9*/"
MKT_SUMMARY_JS = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mkt_summary.js"), encoding="utf-8").read()
NOTE_V9 = [["Shows", "every lead created in the selected period (MQL and Prospecting pipelines), by lead source channel, with the deals and cost that follow them. Calculated by Atlas from HubSpot; monday gives Cost only."],
           ["Definitions", "MQLs are cohort leads that started in the MQL pipeline or are in it now. MQL → SQL is the MQLs that reached SQL (call scheduled or later) divided by the MQLs. Deals (won) are deals whose primary lead (deal to lead association 583) is in the cohort, each counted once; Won to date is the value of those won deals today, so it will not match Sales, which shows deals closed in the period. PuM counts each organisation once, so the rows do not add up to the total. Cost is the monday Cost for the campaign code, placed in the period by the date of the activity (the HubSpot marketing event start, else the first HubSpot lead with the code, else monday’s own date for it). £/MQL = Cost ÷ MQLs and ROI = Won to date ÷ Cost; the total uses the channels that have a Cost. A dash means no cost recorded; cost but no MQLs says so; cost and nothing won is 0×."],
           ["Outside the totals", "Unattributed won deals closed in the period (no primary lead) and Undated cost (monday Cost with no date at all, in any period) sit under the table and are in no total or tile."],
           ["Click", "a row to filter the new tiles and this table to that channel (the rest of the page follows in a later release); click it again to clear. Headings sort."]]
V9_TILES_OLD = '<section class="lx-tiles six r5" aria-label="Marketing scorecard" data-draw="mkl_tiles" data-source="mkt_daily mkt_cohort"></section>'
V9_TILES_NEW = ('<p class="note" id="mks-asof" data-draw="mks_asof" data-source="recon"></p>\n<h3 class="lx-sh">Volume</h3>\n'
                '<section class="lx-tiles six r5" aria-label="Volume" data-draw="mks_vol" data-source="mkt_daily lead_attr deal_lead act_events mkt_activity mql_leads_a mql_leads_b"></section>\n<h3 class="lx-sh">Money</h3>\n'
                '<section class="lx-tiles six r5" aria-label="Money" data-draw="mks_money" data-source="lead_attr deal_lead act_events mkt_activity"></section>')
V9_MQLDETAIL_OLD = '<div class="lx-grid">\n<div class="lx-card wide"><h3>MQL detail <span class="lx-i" data-note="mql-leads-created"></span></h3><div class="lx-ch" id="tbl-mkleads-l"'
V9_CHAN_CARD = ('<div class="lx-grid">\n<div class="lx-card wide"><h3>Channel performance <span class="lx-i" data-note="channel-performance-leads"></span></h3>'
                '<div class="lx-ch" id="ch-mkchanl" data-draw="mks_chan" data-source="lead_attr deal_lead act_events mkt_activity"></div></div>\n</div>\n')
V9_CSS = ".lx-badge{margin-left:6px;font-size:.7rem;opacity:.7;border:1px solid currentColor;border-radius:8px;padding:0 5px;font-weight:400}.lx table tr.on td{background:rgba(55,138,221,.12)}"


def apply_v9(page):
    html, scripts = page["html"], list(page["scripts"])
    n2 = next(i for i, x in enumerate(scripts) if "const D = (name, ids, fn, chart)" in x)
    n1 = next(i for i, x in enumerate(scripts) if '"activity-performance"' in x)
    s2, s1 = scripts[n2], scripts[n1]
    if MARK_V9 in s2:
        return page
    s2 = _once(s2, "D('ch_mkstage', [", MKT_SUMMARY_JS + "D('ch_mkstage', [", "the Marketing Summary logic")
    s1 = _once(s1, '"actual-performance-and-pum-forecast":', '"channel-performance-leads": ' + json.dumps(NOTE_V9, ensure_ascii=False) + ',"actual-performance-and-pum-forecast":', "the channel note")
    html = _once(html, V9_TILES_OLD, V9_TILES_NEW, "the Summary tiles")
    html = _once(html, V9_MQLDETAIL_OLD, V9_CHAN_CARD + V9_MQLDETAIL_OLD, "the Summary MQL detail card")
    html = _once(html, '<h3>Channel performance <span class="lx-i" data-note="channel-performance"></span></h3>', '<h3>Channel performance (contacts) <span class="lx-i" data-note="channel-performance"></span></h3>', "the contact-level channel card")
    html = html.replace("</style>", V9_CSS + "</style>", 1)
    scripts[n1], scripts[n2] = s1, s2
    return dict(page, html=html, scripts=scripts)


# ---- tenth pass (Marketing page brief v1, PR 3): eight tiles in two rows of four, the Summary in its five sections, Lead progression, the contact-level channel card moved to Operational, the header texts gone
MARK_V10 = "/*ATTR-V10*/"
NOTE_PROG = [["Shows", "the MQL leads created in the selected period as they move MQL → SQL → Opportunity → Won, with the conversion between steps, the median days each completed stage took, and how many leads are still in each stage."],
             ["Definitions", "SQL means a call has been scheduled (Discovery Call Scheduled, Completed or Qualified); a lead with a deal counts as having reached SQL. Opportunity is a lead with a deal whose primary lead it is; Won a lead with a closed-won deal. Still in stage: no SQL yet; SQL but no deal; an open deal and nothing won. Median days: MQL to SQL, SQL to the first deal, deal created to won, for the leads that completed that stage. The age is the average days since the leads were created."]]
CARD_IDS = {"mqlt": "ch-mkmqlt", "life": "ch-mklife", "lab": "ch-mklab", "cap": "ch-mkcap", "chan": "ch-mkchanl", "contacts_chan": "ch-mkchan"}
MONTH_CARD = '<div class="lx-card wide"><h3>MQLs by month, split by channel <span class="lx-i" data-note="mqls-by-month-channel"></span></h3><div class="lx-ch" id="ch-mkmonth" data-draw="mks_month" data-source="lead_attr"></div></div>'
NOTE_MONTH = [["Shows", "the MQL leads created in each month of the selected period, stacked by channel (the same channels as the channel table). The line on MQLs against target is the expected pace: the target spread evenly over the days."],
              ["Click", "a segment or a channel name to filter to that channel; click it again to clear."]]
MKS_CSS = ".mks-trend{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:12px;margin:0 0 12px}@media (max-width:899px){.mks-trend{grid-template-columns:minmax(0,1fr)}}[data-v-live]>.lx-grid:last-child{margin-bottom:0}"
PROG_CARD = '<div class="lx-card wide"><h3>Lead progression <span class="lx-i" data-note="lead-progression"></span></h3><div class="lx-ch" id="ch-mkprog" data-draw="mks_prog" data-source="lead_attr deal_lead"></div></div>'


def _card(body, cid):
    m = re.search(r'<div class="lx-card[^"]*"><h3>(?:(?!</h3>).)*</h3><div class="lx-ch" id="%s"[^>]*></div></div>' % re.escape(cid), body, flags=re.S)
    if not m:
        raise SystemExit("page_attribution: the card %s was not found" % cid)
    return m.group(0)


def apply_v10(page):
    html, scripts = page["html"], list(page["scripts"])
    n2 = next(i for i, x in enumerate(scripts) if "const D = (name, ids, fn, chart)" in x)
    n1 = next(i for i, x in enumerate(scripts) if '"activity-performance"' in x)
    s2, s1 = scripts[n2], scripts[n1]
    if MARK_V10 not in s2:   # the live page has the PR 2 version of the Summary logic: it is replaced as a whole
        a, b = s2.index(MARK_V9), s2.index("D('ch_mkstage', [")
        s2 = s2[:a] + MKT_SUMMARY_JS + s2[b:]
    s1 = s1.replace("placed in the period by the date of the activity (the HubSpot marketing event start, else the first HubSpot lead with the code, else monday’s own date for it)", "placed in the period by the date of the activity (the HubSpot marketing event start, else the first HubSpot lead with the code, else monday’s own date for it)")
    s1 = s1.replace("Unattributed won deals closed in the period (no primary lead) and Undated cost (monday Cost with no date at all, in any period)", "Unattributed won deals closed in the period (no primary lead) and Undated cost (monday Cost with no date at all, in any period)")
    s2 = s2.replace("['cumqt', MO ? 'Cumulative target' :", "['cumqt', MO ? 'Expected pace' :", 1)   # the existing cumulative target line, renamed: no new line
    if '"mqls-by-month-channel"' not in s1:
        s1 = _once(s1, '"channel-performance-leads":', '"mqls-by-month-channel": ' + json.dumps(NOTE_MONTH, ensure_ascii=False) + ',"channel-performance-leads":', "the month chart note")
    if '"lead-progression"' not in s1:
        s1 = _once(s1, '"channel-performance-leads":', '"lead-progression": ' + json.dumps(NOTE_PROG, ensure_ascii=False) + ',"channel-performance-leads":', "the progression note")
    if 'data-draw="mks_prog"' not in html:
        a = html.index("<h2>Marketing Performance</h2>")
        b = html.index("</div>\n<div data-v-ops>", a)
        body = html[a:b]
        cards = {k: _card(body, v) for k, v in CARD_IDS.items()}
        lab = cards["lab"].replace("Lead label of MQLs", "Lead label: MQL leads created in period")
        cap = cards["cap"].replace("Contacts needed to hit the MQL target <span", 'Contacts needed to hit the MQL target <span class="lx-badge">⊘ filter</span> <span', 1).replace('data-draw="ch_mkcap" data-source="', 'data-draw="mks_cap" data-source="lead_attr deal_lead act_events mkt_activity ', 1)
        grid = lambda c, cls="lx-grid": '<div class="%s">\n%s\n</div>\n' % (cls, c)   # noqa: E731
        row = lambda label, draw: '<section class="lx-tiles six r4w mid" aria-label="%s" data-draw="%s" data-source="mkt_daily lead_attr deal_lead act_events mkt_activity mql_leads_a mql_leads_b"></section>\n' % (label, draw)   # noqa: E731
        trend = '<div class="mks-trend">\n%s\n%s\n</div>\n' % (cards["mqlt"].replace('lx-card wide', 'lx-card', 1), MONTH_CARD.replace('lx-card wide', 'lx-card', 1))   # side by side, about 60 / 40
        new_body = ('<h2>Are we on target?</h2>\n' + row("Contacts and MQLs", "mks_row1") + row("Pipeline and return", "mks_row2") +
                    '<h2>How did we get here?</h2>\n' + trend +
                    '<h2>Which channels delivered?</h2>\n' + grid(cards["chan"]) +
                    '<h2>How did leads progress?</h2>\n' + grid(PROG_CARD) +
                    '<h2>What do we need next?</h2>\n' + grid(cap.replace('lx-card"', 'lx-card wide"', 1)))
        html = html[:a] + new_body + html[b:]
        if ".mks-trend" not in html:
            html = html.replace("</style>", MKS_CSS + "</style>", 1)
        # the contact-level channel card belongs in Operational's contact-level section (built in the next release): until then it sits at the end of Operational
        html = _once(html, "<h2>Contact Detail</h2>", grid(cards["contacts_chan"]) + grid(cards["life"]) + grid(lab, "lx-grid two") + "<h2>Contact Detail</h2>", "the end of the Operational activity section")
    scripts[n1], scripts[n2] = s1, s2
    return dict(page, html=html, scripts=scripts)


# ---- eleventh pass (Marketing page brief v1, PR 3): the new tiles follow the other pages' style: the page's own multi-value tiles, pills and four-to-a-row grid
MARK_V11 = "/*ATTR-V11*/"
V9_BADGE_CSS = ".lx-badge{margin-left:6px;font-size:.7rem;opacity:.7;border:1px solid currentColor;border-radius:8px;padding:0 5px;font-weight:400}"


def apply_v11(page):
    html, scripts = page["html"], list(page["scripts"])
    n2 = next(i for i, x in enumerate(scripts) if "const D = (name, ids, fn, chart)" in x)
    s2 = scripts[n2]
    if MARK_V11 not in s2:
        a, b = s2.index(MARK_V9), s2.index("D('ch_mkstage', [")
        s2 = s2[:a] + MKT_SUMMARY_JS + s2[b:]
    html = html.replace(V9_BADGE_CSS, "")   # the heading badge is the page's own lx-badge
    html = html.replace('<section class="lx-tiles six r4" aria-label="Contacts and MQLs"', '<section class="lx-tiles six r4w mid" aria-label="Contacts and MQLs"').replace('<section class="lx-tiles six r4" aria-label="Pipeline and return"', '<section class="lx-tiles six r4w mid" aria-label="Pipeline and return"')
    scripts[n2] = s2
    return dict(page, html=html, scripts=scripts)


# ---- twelfth pass (Marketing page brief v1): the MQL pace wording ("Behind by 211 (316 due by today)")
MARK_V12 = "/*ATTR-V12*/"


def apply_v12(page):
    scripts = list(page["scripts"])
    n2 = next(i for i, x in enumerate(scripts) if "const D = (name, ids, fn, chart)" in x)
    s2 = scripts[n2]
    if MARK_V12 not in s2:
        a, b = s2.index(MARK_V9), s2.index("D('ch_mkstage', [")
        scripts[n2] = s2[:a] + MKT_SUMMARY_JS + s2[b:]
    return dict(page, scripts=scripts)


# ---- thirteenth pass (Marketing page brief v1, PR 4): the Operational page: five tiles and the open-MQL banner, one aligned Activity performance table with one leads list, equal-size charts,
# the contact-level section collapsed, an Owner column on the open MQL lead table; the code is mkt_operational.js
MARK_OPS = "/*ATTR-OPS1*/"
MKT_OPERATIONAL_JS = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mkt_operational.js"), encoding="utf-8").read()
NOTE_OPS = [["Shows", "every lead created in the selected period (MQL and Prospecting pipelines) by campaign code, as Events, Webinars and Campaigns, with the same columns throughout. Calculated by Atlas from HubSpot; monday gives Cost only."],
            ["Definitions", "As the Summary channel table: MQLs are cohort leads that started in the MQL pipeline or are in it now; MQL → SQL is the MQLs that reached SQL; Deals (won) are deals whose primary lead is in the cohort, each counted once; Won to date is their won value today; PuM counts each organisation once. Detail is the event date, the webinar attendance (attended of registered) or, for a campaign, its lead source category."],
            ["Click", "a row to list all of its leads (the non-MQL ones too) below; click it again to go back to the MQL leads of the period. A webinar series opens to its sessions."]]
OPS_CSS = (".mko-three{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:0 0 12px}.mko-three .lx-card{min-height:360px}@media (max-width:1099px){.mko-three{grid-template-columns:minmax(0,1fr)}}"
           ".mko-two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.mko-two .lx-card.wide{grid-column:auto}@media (max-width:899px){.mko-two{grid-template-columns:minmax(0,1fr)}}"
           ".mko-banner{display:flex;gap:8px;align-items:baseline;padding:6px 10px;margin:0 0 10px;border:1px solid rgba(128,128,128,.3);border-radius:6px}.mko-banner a{margin-left:auto}"
           "[data-v-ops]>*:last-child{margin-bottom:0}.lx table tr.mko-grp td{font-weight:600}")


def _card_nav(body, cid):
    m = re.search(r'<div class="lx-card[^"]*"><h3>(?:(?!</h3>).)*</h3>(?:<nav.*?</nav>)?<div class="lx-ch" id="%s"[^>]*></div></div>' % re.escape(cid), body, flags=re.S)
    if not m:
        raise SystemExit("page_attribution: the card %s was not found" % cid)
    return m.group(0)


def apply_v13(page):
    html, scripts = page["html"], list(page["scripts"])
    n2 = next(i for i, x in enumerate(scripts) if "const D = (name, ids, fn, chart)" in x)
    n1 = next(i for i, x in enumerate(scripts) if '"activity-performance"' in x)
    s2, s1 = scripts[n2], scripts[n1]
    if MARK_OPS in s2:   # the live page has an earlier version of the Operational logic: replaced as a whole
        a, b = s2.index(MARK_OPS), s2.index("/*ATTR-OPS1-END*/") + len("/*ATTR-OPS1-END*/")
        s2 = s2[:a] + MKT_OPERATIONAL_JS.rstrip() + s2[b:]
    else:
        s2 = _once(s2, "D('ch_mkstage', [", MKT_OPERATIONAL_JS + "D('ch_mkstage', [", "the Marketing Operational logic")
        s2 = _once(s2, "{ h: 'Campaign / event', w: 190, f: tl((r) => campName(LAT(r.id).d2)) }];", "{ h: 'Campaign / event', w: 190, f: tl((r) => campName(LAT(r.id).d2)) }, { h: 'Owner', w: 150, f: tl((r) => mkoOwner(r.id)) }];", "the open MQL lead table columns")
    if '"operational-activity"' not in s1:
        s1 = _once(s1, '"channel-performance-leads":', '"operational-activity": ' + json.dumps(NOTE_OPS, ensure_ascii=False) + ',"channel-performance-leads":', "the Operational activity note")
    if 'data-draw="mko_tiles"' not in html:
        a = html.index('<section class="lx-tiles six r5 big" aria-label="Contact lifecycle figures" data-draw="mk_tiles"')
        b = html.index("</div>\n</div>\n", html.index('id="tbl-mkmql"', a)) + len("</div>\n</div>\n")
        body = html[a:b]
        ids = {"stage": "tbl-mkstage", "fun": "ch-mkstage", "grp": "ch-mkgroup", "form": "ch-mkform", "role": "ch-mkrolec", "chan": "ch-mkchan", "life": "ch-mklife", "lab": "ch-mklab"}
        c = {k: _card(body, v) for k, v in ids.items()}
        mql = _card_nav(body, "tbl-mkmql")
        plain = lambda x: re.sub(r'class="lx-card[^"]*"', 'class="lx-card"', x, count=1)   # noqa: E731
        wide = lambda x: re.sub(r'class="lx-card[^"]*"', 'class="lx-card wide"', x, count=1)   # noqa: E731
        fun = c["fun"].replace("<h3>Conversion funnel", "<h3>Contact funnel (contacts)", 1)
        src = "mkt_daily lead_attr deal_lead act_events mkt_activity mql_leads_a mql_leads_b strat_leads prosp_leads mkt_mql"
        ctl = '<details class="lx-card wide lx-cfold"><summary><b>Which contacts moved through the stages?</b> <span class="lx-ctxp">contact-level figures, collapsed</span></summary>\n<section class="lx-tiles six r4w mid" aria-label="Contacts" data-draw="mko_ctiles" data-source="mkt_daily"></section>\n<div class="mko-two">\n%s\n</div>\n</details>\n' % "\n".join(
            [wide(c["stage"]), wide(fun), wide(c["life"]), wide(c["chan"]), wide(c["role"]), wide(mql)])
        new_body = ('<div class="lx-ctxp mko-banner" id="mko-banner" data-draw="mko_banner" data-source="lead_attr mql_leads_a mql_leads_b lead_rows_a lead_rows_b"></div>\n'
                    '<h2>How many leads and contacts are in the funnel?</h2>\n<section class="lx-tiles six r5 big" aria-label="Marketing volume" data-draw="mko_tiles" data-source="%s"></section>\n' % src +
                    '<h2 id="sec-camp">What did each activity deliver? <span class="lx-i" data-note="operational-activity"></span></h2>\n<div class="lx-grid">\n'
                    '<div class="lx-card wide"><h3>Events, webinars and campaigns</h3><div class="lx-ch" id="tbl-mkoact" data-draw="mko_act" data-source="lead_attr deal_lead act_events mkt_activity"></div></div>\n</div>\n'
                    '<div class="lx-grid">\n<div class="lx-card wide"><h3>Which leads are these?</h3><div class="lx-ch" id="tbl-mkoleads" data-draw="mko_leads" data-source="lead_attr deal_lead act_events mkt_activity mql_leads_a mql_leads_b prosp_leads strat_leads"></div></div>\n</div>\n'
                    '<h2>Where else did leads come from?</h2>\n<div class="mko-three">\n%s\n%s\n%s\n</div>\n' % (plain(c["grp"]), plain(c["form"]), plain(c["lab"])) + ctl)
        html = html[:a] + new_body + html[b:]
        html = html.replace("</style>", OPS_CSS + "</style>", 1)
    scripts[n1], scripts[n2] = s1, s2
    return dict(page, html=html, scripts=scripts)


def apply_v4(page):
    html, scripts = page["html"], list(page["scripts"])
    n2 = next(i for i, x in enumerate(scripts) if "const D = (name, ids, fn, chart)" in x)
    s2 = scripts[n2]
    if MARK_V4 in s2:
        return page
    s2 = _once(s2, "const srcPass = (r, v) =>", MARK_V4 + "\nconst startedIn = (r, pipe) => { const o = LAT(r.id).op; return !o || o === pipe; };\nconst startedStrat = (r) => startedIn(r, '" + STRAT_PIPE_ID + "'), startedProsp = (r) => startedIn(r, '" + PROSP_PIPE_ID + "'), movedFromMql = (r) => LAT(r.id).op === '" + MQL_PIPE_ID + "';\nconst srcPass = (r, v) =>", "the helpers")
    # Month by month: MQLs are the MQL leads created in each month (by the pipeline they started in), not the contacts that entered the MQL stage
    s2 = _once(s2, "const mq = L.by(cr(L.cont('mql_src', { ms: B.cov })), (r) => B.K(r.date), (r) => r.count);",
               "const mq = L.by(cr([].concat(L.rows('mql_leads_a'), L.rows('mql_leads_b')).filter((r) => !(p.campaign && r.camp !== p.campaign)).map((r) => ({ date: r.created, count: 1 }))), (r) => B.K(r.date), (r) => r.count);", "Month by month MQLs")
    # Strategic added counts the leads that started in Strategic; the note says how many moved in from MQL
    s2 = _once(s2, "D('sb_k_add', SBS, (el) => { const a = sbIn(sbAll());", "D('sb_k_add', SBS, (el) => { const a = sbIn(sbAll().filter(startedStrat));", "Strategic leads added tile")
    s2 = _once(s2, "D('sb_k_add_s', SBS, (el) => { el.textContent = 'created in the period'; });",
               "D('sb_k_add_s', SBS, (el) => { const mv = sbIn(sbAll()).filter(movedFromMql).length; el.textContent = 'created in the period' + (mv ? ' \\u00B7 ' + L.n(mv) + ' moved in from MQL, not counted' : ''); });", "Strategic leads added note")
    s2 = _once(s2, "D('sb_tiles_s', SBS, (el) => { const add = sbIn(sbAll()), open", "D('sb_tiles_s', SBS, (el) => { const add = sbIn(sbAll().filter(startedStrat)), open", "Strategic summary tiles")
    s2 = _once(s2, "(L.rows('strat_leads') || []).filter((r) => inWin(r) && okSrc(srcOf(r))).length", "(L.rows('strat_leads') || []).filter((r) => inWin(r) && startedStrat(r) && okSrc(srcOf(r))).length", "Marketing strategic leads made")
    # Prospecting added counts the leads that started in Prospecting
    s2 = _once(s2, "const prIn = () => { const ms = L.base(); return prAll().filter((r) => r.created && ms.includes(r.created.slice(0, 7)) && L.dayOK(ms, r.created)); };",
               "const prIn = () => { const ms = L.base(); return prAll().filter((r) => r.created && ms.includes(r.created.slice(0, 7)) && L.dayOK(ms, r.created) && startedProsp(r)); };", "Prospecting leads added")
    html = _once(html, "MQL tiles, source, job role and the MQL table count MQL pipeline leads by created date.", "MQLs are leads that started in the MQL pipeline or are in it now (a lead that moves from Prospecting into MQL when it turns warm is an MQL too), counted by created date, wherever they are now. The MQL tiles, Month by month, source, job role and the MQL table count them; Strategic and Prospecting added count the leads that started there.", "the MQL counts text")
    scripts[n2] = s2
    return dict(page, html=html, scripts=scripts)


def _sub_all(text, old, new, count, what):
    if text.count(old) != count:
        raise SystemExit("page_attribution: %s found %d times, expected %d" % (what, text.count(old), count))
    return text.replace(old, new)


def _add_sources(html, draw, extra):
    """data-source of the element drawn by `draw` gains the datasets in `extra` (once each)."""
    m = re.search(r'(data-draw="%s" data-source=")([^"]*)(")' % re.escape(draw), html)
    if not m:
        raise SystemExit("page_attribution: no element drawn by %s" % draw)
    have = m.group(2).split()
    return html[:m.start(2)] + " ".join(have + [x for x in extra.split() if x not in have]) + html[m.end(2):]


def apply(page):
    """-> the page with the attribution parts applied (a new dict); raises SystemExit when an old text is not found exactly once."""
    html, scripts = page["html"], list(page["scripts"])
    n2 = next(i for i, s in enumerate(scripts) if "const D = (name, ids, fn, chart)" in s)
    n1 = next(i for i, s in enumerate(scripts) if "const N = {" in s)
    s2, s1 = scripts[n2], scripts[n1]
    if "/*ATTR-HELPERS*/" not in s2:
        s2 = _once(s2, "\nconst L = window.LX;\n", "\nconst L = window.LX;\n" + HELPERS_JS, "the start of the page logic")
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
    if "/*ATTR-PROSP*/" not in s2:
        s2 = s2.rstrip("\n") + "\n" + MORE_JS
        # Prospecting: the sample sections (tiles, chart, funnel, sequences) become real ones from prosp_leads
        a = html.index('<section class="lx-tiles" aria-label="Prospecting figures"')
        b = html.index('<div class="lx-zone"><b>As of today</b><span class="lx-i" data-note="live-prospects">')
        html = html[:a] + PROSP_HTML + html[b:]
        # Origination: a Lead source card above the contact-level charts, whose first / last touch toggle goes
        html = _once(html, '<div class="lx-card wide" id="mql-srcgroup-o">', LEADSRC_HTML + '<div class="lx-card wide" id="mql-srcgroup-o">', "the Origination source card")
        html = _once(html, TSRC_TOGGLE, "", "the first / last touch toggle")
        html = _once(html, "<h3>MQLs by source and source detail <span", "<h3>MQLs by contact source and detail (latest touch, contact-level) <span", "the contact source heading")
        # Origination MQL table, Strategic tables: Lead source, Campaign / event, Converting touch from lead_attr
        s2 = _once(s2, "D('tbl_mql_rows', ['mql_rows_a', 'mql_rows_b', 'mql_leads_a', 'mql_leads_b', 'lead_reason', 'lead_labels'], (el) => {",
                   "D('tbl_mql_rows', ['mql_rows_a', 'mql_rows_b', 'mql_leads_a', 'mql_leads_b', 'lead_reason', 'lead_labels', 'lead_attr', 'mkt_activity'], (el) => {", "the MQL table registration")
        s2 = _once(s2, "{ h: 'Source', f: t(srcOf) }, { h: 'Campaign', f: t((r) => r.camp || '–') }, { h: 'Stage', f: t((r) => r.stage) }, healthCol,",
                   "{ h: 'Lead source', f: t((r) => srcTxt(LAT(r.id))) }, { h: 'Campaign / event', f: t((r) => campName(LAT(r.id).d2)) }, { h: 'Converting touch', f: t((r) => ctTxt(LAT(r.id))) }, { h: 'Stage', f: t((r) => r.stage) }, healthCol,", "the MQL table columns")
        html = _add_sources(html, "tbl_mql_rows", "lead_attr mkt_activity")
        s2 = _once(s2, "{ h: 'Source', f: t((r) => r.src) }, { h: 'Source detail', f: t((r) => r.sd || '\\u2013') }",
                   "{ h: 'Lead source', f: t((r) => srcTxt(LAT(r.id))) }, { h: 'Campaign / event', f: t((r) => campName(LAT(r.id).d2)) }", "the Strategic table columns")
        s2 = _once(s2, "SBS = ['strat_leads'];", "SBS = ['strat_leads', 'lead_attr', 'mkt_activity'];", "the Strategic dataset list")
        for d in ("tbl_sb_det", "tbl_sb_open", "tbl_sb_all"):
            html = _add_sources(html, d, "lead_attr mkt_activity")
        # Sales and Overview deal tables: Lead source and Origin from deal_attr
        won = "{ h: 'Latest touch source', f: t((r) => (r.src === 'Event' && r.sd ? 'Event \\u00B7 ' + r.sd : r.src || '\\u2013')), pill: (r) => r.src === 'Event' }"
        s2 = _once(s2, won, "{ h: 'Lead source', f: t(dealSrc) }, { h: 'Origin', f: t(dealOrigin) }", "the won deals source column")
        other = "{ h: 'Latest touch source', f: (r) => (r.src === 'Event' && r.sd ? 'Event \\u00B7 ' + r.sd : r.src || '\\u2013'), pill: (r) => r.src === 'Event' }"
        s2 = _sub_all(s2, other, "{ h: 'Lead source', f: (r) => (String(r.deal).startsWith('Total (') ? '' : dealSrc(r)) }, { h: 'Origin', f: (r) => (String(r.deal).startsWith('Total (') ? '' : dealOrigin(r)) }", 2, "the open and all deals source column")
        s2 = _once(s2, "D('tbl_won_rows', ['deals_won', 'svc_churn'], (el) => {", "D('tbl_won_rows', ['deals_won', 'svc_churn', 'deal_attr'], (el) => {", "the won deals registration")
        s2 = _once(s2, "D('tbl_deals', ['deals_open', 'deals_lost', 'deals_won', 'deal_org'], dealsOrRenewals, true);", "D('tbl_deals', ['deals_open', 'deals_lost', 'deals_won', 'deal_org', 'deal_attr'], dealsOrRenewals, true);", "the open deals registration")
        s2 = _once(s2, "D('tbl_dealsl', ['deals_open', 'deals_lost', 'deals_won', 'deal_org'], dealsOrRenewals, true);", "D('tbl_dealsl', ['deals_open', 'deals_lost', 'deals_won', 'deal_org', 'deal_attr'], dealsOrRenewals, true);", "the open deals (live) registration")
        s2 = _once(s2, "'deal_stages_e', 'deals_open', 'deal_org'], (el) => {", "'deal_stages_e', 'deals_open', 'deal_org', 'deal_attr'], (el) => {", "the all deals registration")
        for d in ("tbl_won_rows", "tbl_deals", "tbl_dealsl", "tbl_adeals"):
            html = _add_sources(html, d, "deal_attr")
        # Marketing: Lead source group and MQLs by converting activity from the lead's own attribution
        html = _once(html, '<h3>Marketing sourced or influenced <span class="lx-i" data-note="marketing-sourced-or-influenced"></span></h3><div class="lx-ch" id="ch-mkattr" data-draw="ch_mkattr" data-source="mkt_mql"></div>',
                     '<h3>Lead source group <span class="lx-i" data-note="lead-source-group"></span></h3><div class="lx-ch" id="ch-mkgroup" data-draw="ch_mkgroup" data-source="mql_leads_a mql_leads_b lead_attr"></div>', "the Marketing sourced card")
        html = _once(html, '<div class="lx-ch" id="ch-mkform" data-draw="ch_mkform" data-source="mkt_mql"></div>', '<div class="lx-ch" id="ch-mkform" data-draw="ch_mkct" data-source="mql_leads_a mql_leads_b lead_attr"></div>', "the converting activity card")
        s1 = _once(s1, '"activity-performance":', json.dumps({"lead-source-group": NOTE_GROUP}, ensure_ascii=False)[1:-1] + ',"activity-performance":', "the notes list (group)")
    scripts[n2], scripts[n1] = s2, s1
    return apply_v13(apply_v12(apply_v11(apply_v10(apply_v9(apply_v8(apply_v7(apply_v6(apply_v5(apply_v4(apply_v3(apply_v2(dict(page, html=html, scripts=scripts)))))))))))))


def live(apply_it, dashboard="sales"):
    """Apply the patch to the live Sales page (dashboard 'sales', dataset '_page'). The page as it was is kept first in Atlas (kv_state 'page_backup_sales_<utc time>'), every script is
    syntax-checked with node before anything is written, and the numbers only go to the log. With apply_it false nothing is written (a dry run)."""
    import os
    import subprocess
    import tempfile
    from datetime import datetime, timezone
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    from src.common import Rest
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    rows = rest.select_all("dashboard_datasets", "version,payload", order="name", params={"dashboard": f"eq.{dashboard}", "name": "eq._page"})
    if len(rows) != 1:
        raise SystemExit("page_attribution: the live _page was not found")
    old, version = rows[0]["payload"], rows[0]["version"]
    new = apply(old)
    if new == old:
        print("page_attribution: the live page already has every part; nothing to do")
        return
    for i, sc in enumerate(new["scripts"]):
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as fh:
            fh.write(sc)
        r = subprocess.run(["node", "--check", fh.name], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("page_attribution: script %d does not parse (%s); nothing was written" % (i, r.stderr.strip().splitlines()[-1][:120] if r.stderr.strip() else "?"))
    print("page_attribution: every script parses; html %d -> %d characters, scripts %s -> %s" % (len(old["html"]), len(new["html"]), [len(x) for x in old["scripts"]], [len(x) for x in new["scripts"]]))
    if not apply_it:
        print("page_attribution: dry run, nothing written")
        return
    now = datetime.now(timezone.utc)
    rest.upsert("kv_state", [{"key": f"page_backup_{dashboard}_" + now.strftime("%Y%m%dT%H%M%SZ"), "value": old}], "key")
    rest.upsert("dashboard_datasets", [{"dashboard": dashboard, "name": "_page", "version": version + 1, "payload": new, "updated_at": now.isoformat()}], "dashboard,name")
    print("page_attribution: the live page is patched (version %d -> %d); the old page is kept in Atlas" % (version, version + 1))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--live"]:
        live(len(sys.argv) > 2 and sys.argv[2] == "apply", sys.argv[3] if len(sys.argv) > 3 else "sales")
        sys.exit(0)
    src, dst = sys.argv[1], sys.argv[2]
    out = apply(json.load(open(src, encoding="utf-8")))
    json.dump(out, open(dst, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("page_attribution: written", dst)
