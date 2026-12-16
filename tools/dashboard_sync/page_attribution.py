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


# ---- ninth pass (Marketing page brief, Summary): eight tiles, MQLs against target, the Activity summary (L.table), Lead progression (the page's funnel component) and Contacts needed, each under a question; the
# contact-level cards that were on the Summary move to Operational; the code is mkt_summary.js
MARK_MKS = "/*ATTR-MKS2*/"
MARK_MKS1 = "/*ATTR-MKS1*/"
MKT_SUMMARY_JS = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mkt_summary.js"), encoding="utf-8").read()
NOTE_ACTS = [["Shows", "Events, Webinars and Campaigns (every campaign code, Lead Source Detail 2, on a lead created in the selected period in any pipeline, or with cost in it), and Other sources: leads with no event, webinar or campaign (website, outbound, referrals). The Total equals the tiles. Calculated by Atlas from HubSpot; monday gives Cost only."],
             ["Definitions", "Activities is the number of rows in that Operational table (a webinar series counts once). MQLs are leads that started in the MQL pipeline or are in it now. Deals and Won are Sales Pipeline deals (not Freemium conversions or renewals) whose primary lead (deal to lead association 583) is in the cohort, each counted once; Won value is their won value today, so it will not match Sales, which shows deals closed in the period. PuM counts each organisation once. Cost is monday Cost on items with Status Approved or Done, in the period of the item’s Start Date. Cost per lead, Cost per deal and ROI use the activities that have a cost only: Cost ÷ their Leads, Cost ÷ their Deals, their Won value ÷ Cost (no leads, no deals or 0× when those activities have none)."],
             ["Outside the totals", "Won Sales Pipeline deals closed in the period with no primary lead sit under the table; so does cost with no Start Date."],
             ["Click", "a row to open that table on Operational. Headings sort."]]
NOTE_OPS_PERF = [["Shows", "every campaign code (Lead Source Detail 2) on a lead created in the selected period in any pipeline (MQL, Prospecting or Strategic), and every HubSpot marketing event held in it, as Events, Webinars or Campaigns; an activity is listed when it was held in the period or brought in leads, deals or cost in it. Future events are not listed until they are held. Calculated by Atlas from HubSpot."],
                 ["Definitions", "The same rules as the Summary tiles: Leads are all leads created in the period (the Origination total); MQLs started in the MQL pipeline or are in it now; Deals and Won are Sales Pipeline deals (not Freemium conversions or renewals) credited once to their primary lead; Won value is their won value today; Open pipeline the amount of open deals; PuM counts each organisation once. Detail is the date for an event, how many of the registered attended for a webinar, and the lead source category for a campaign. Cost is monday Cost on items with Status Approved or Done, in the period of the item’s Start Date, matched to the code. Cost per lead, Cost per deal and ROI use the activities that have a cost only (Cost ÷ their Leads, Cost ÷ their Deals, their Won value ÷ Cost); a dash when no cost is recorded."],
                 ["Codes", "a code is an exact key, never changed before it is grouped; it is matched to the monday board’s slugs after trimming, ignoring case. Leads with no code are in the last group, Other sources (no campaign recorded), collapsed under the three tables: one row for each lead source category. It is the Summary's Other sources row."]]
NOTE_OPS_TABLE = [["Click", "a row to list its leads below; a webinar series opens to its sessions; a heading sorts."]]
NOTE_PROGRESSION = [["Shows", "the MQL leads created in the selected period as they move MQL → SQL → Opportunity → Won."],
                    ["Definitions", "SQL means a call has been scheduled (Discovery Call Scheduled, Completed or Qualified); a lead with a deal counts as having reached SQL. Opportunity is a lead with a Sales Pipeline deal whose primary lead it is; Won a lead with a won deal. The tiles and table count deals, and also include deals from non-MQL leads; the line under the funnel gives the difference."]]
MKS_TILES = ('<p class="note" id="mks-asof" data-draw="mks_asof" data-source="lead_attr"></p>\n<h2>Are we on target?</h2>\n'
             '<section class="lx-tiles six r4w mid" aria-label="Contacts and MQLs" data-draw="mks_row1" data-source="mkt_daily lead_attr deal_lead act_events mkt_activity mql_leads_a mql_leads_b"></section>\n'
             '<section class="lx-tiles six r4w mid" aria-label="Pipeline and return" data-draw="mks_row2" data-source="mkt_daily lead_attr deal_lead act_events mkt_activity"></section>\n')
# the Marketing tab's own styles live inside the tab, so nothing outside it changes: no empty space at the foot of the Summary; the Activity summary shows every row and its Total; Contacts needed ends after its figures
MKS_STYLE = '<style>[data-page="mkt"] [data-v-live]>.lx-grid:last-child{margin-bottom:0}#ch-mkacts .lx-scroll{max-height:none}#ch-mkcap,#ch-mkcapx{min-height:0}</style>\n'


def _card(body, cid):
    m = re.search(r'<div class="lx-card[^"]*"><h3>(?:(?!</h3>).)*</h3><div class="lx-ch" id="%s"[^>]*></div></div>' % re.escape(cid), body, flags=re.S)
    if not m:
        raise SystemExit("page_attribution: the card %s was not found" % cid)
    return m.group(0)


def apply_v9(page):
    html, scripts = page["html"], list(page["scripts"])
    n2 = next(i for i, x in enumerate(scripts) if "const D = (name, ids, fn, chart)" in x)
    n1 = next(i for i, x in enumerate(scripts) if '"activity-performance"' in x)
    s2, s1 = scripts[n2], scripts[n1]
    s2_before = s2
    if "/*ATTR-MKS3*/" in s2:   # the logic of the next pass is already in the page
        pass
    elif MARK_MKS in s2:   # an earlier version of the Summary logic: replaced as a whole
        a, b = s2.index(MARK_MKS), s2.index("D('ch_mkstage', [")
        s2 = s2[:a] + MKT_SUMMARY_JS + s2[b:]
    elif MARK_MKS1 in s2:
        a, b = s2.index(MARK_MKS1), s2.index("D('ch_mkstage', [")
        s2 = s2[:a] + MKT_SUMMARY_JS + s2[b:]
    else:
        # the Operational activity tables (rows, columns and the table's draw) are now written in mkt_summary.js on the same rows as the Summary: the earlier ones, from "const actRows" to the end of tbl_activity, go
        a = s2.index("const actRows = (w) => {")
        c = s2.index("D('tbl_activity', [", a)
        b = s2.index("\n}, true);\n", c) + len("\n}, true);\n")
        s2 = s2[:a] + s2[b:]
        s2 = _once(s2, "D('ch_mkstage', [", MKT_SUMMARY_JS + "D('ch_mkstage', [", "the Marketing Summary logic")
        s2 = _once(s2, "['cumqt', MO ? 'Cumulative target' :", "['cumqt', MO ? 'Expected pace' :", "the target line name")
    if MARK_MKS not in s2_before and MARK_MKS1 not in s2_before:
        s1, k = re.subn(r'"activity-performance": \[\[.*?\]\], "activity-table": \[\[.*?\]\],', '"activity-performance": ' + json.dumps(NOTE_OPS_PERF, ensure_ascii=False) + ', "activity-table": ' + json.dumps(NOTE_OPS_TABLE, ensure_ascii=False) + ',', s1, count=1, flags=re.S)
        if k != 1:
            raise SystemExit("page_attribution: the activity notes were not found")
    for key, note in (("activity-summary", NOTE_ACTS), ("lead-progression", NOTE_PROGRESSION)):
        if '"%s"' % key not in s1:
            s1 = _once(s1, '"actual-performance-and-pum-forecast":', '"%s": %s,"actual-performance-and-pum-forecast":' % (key, json.dumps(note, ensure_ascii=False)), "the " + key + " note")
    if 'data-draw="mks_row1"' not in html:
        a = html.index("<h2>Marketing Performance</h2>")
        b = html.index("</div>\n<div data-v-ops>", a)
        body = html[a:b]
        cards = {k: _card(body, v) for k, v in {"mqlt": "ch-mkmqlt", "chan_c": "ch-mkchan", "life": "ch-mklife", "cap": "ch-mkcap", "lab": "ch-mklab"}.items()}
        grid = lambda c, cls="lx-grid": '<div class="%s">\n%s\n</div>\n' % (cls, c)   # noqa: E731
        wide = lambda c: re.sub(r'class="lx-card[^"]*"', 'class="lx-card wide"', c, count=1)   # noqa: E731
        chan = ('<div class="lx-card wide"><h3>Activity summary <span class="lx-i" data-note="activity-summary"></span></h3>'
                '<div class="lx-ch" id="ch-mkacts" data-draw="mks_acts" data-source="lead_attr deal_lead act_events mkt_activity"></div></div>')
        prog = ('<div class="lx-card wide"><h3>Lead progression <span class="lx-i" data-note="lead-progression"></span></h3>'
                '<div class="lx-ch" id="ch-mkprog" data-draw="mks_prog" data-source="lead_attr deal_lead"></div></div>')
        cap = wide(cards["cap"]).replace("</div></div>", '</div><div class="lx-ch" id="ch-mkcapx" data-draw="mks_cap" data-source="mkt_daily mkt_cohort lead_attr deal_lead act_events mkt_activity"></div></div>', 1)
        new_body = (MKS_TILES + '<h2>How did we get here?</h2>\n' + grid(wide(cards["mqlt"])) + '<h2>Which activities delivered?</h2>\n' + grid(chan) +
                    '<h2>How did leads progress?</h2>\n' + grid(prog) + '<h2>What do we need next?</h2>\n' + grid(cap))
        html = html[:a] + new_body + html[b:]
        # moved to Operational (rebuilt in the next release): the contact-level channel card, New / Engaged by month and the lead label donut sit just before Contact Detail
        lab = cards["lab"].replace("Lead label of MQLs", "Lead label: MQL leads created in period")
        chc = wide(cards["chan_c"]).replace("<h3>Channel performance <span", "<h3>Channel performance (contacts) <span", 1)
        html = _once(html, "<h2>Contact Detail</h2>", grid(chc) + grid(cards["life"]) + grid(lab, "lx-grid two") + "<h2>Contact Detail</h2>", "the end of the Operational activity section")
    html = html.replace('data-draw="tbl_activity" data-source="act_events mkt_activity lead_attr deal_attr mql_leads_a mql_leads_b prosp_leads"', 'data-draw="tbl_activity" data-source="act_events mkt_activity lead_attr deal_lead mql_leads_a mql_leads_b prosp_leads"')
    if MKS_STYLE not in html:
        html = _once(html, '<div data-page="mkt">\n', '<div data-page="mkt">\n' + MKS_STYLE, "the Marketing tab")
    scripts[n1], scripts[n2] = s1, s2
    return dict(page, html=html, scripts=scripts)


# ---- tenth pass (Marketing page, refinements): the Summary's SQLs, Spend vs return and Best channel tiles, Contacts needed without the two large figures, Lead progression with drop-offs, a lead list that the Activity summary and
# the funnel filter; Operational rebuilt in the agreed order (eight tiles, four activity cards, the lead list, three charts, the collapsed contact section); the code is mkt_summary.js
MARK_MKS3 = "/*ATTR-MKS3*/"
NOTE_PROGRESSION3 = [["Shows", "the MQL leads created in the selected period as they move MQL → SQL → Opportunity → Won: how many reached each stage, how many moved on, and where the rest stopped."],
                     ["Definitions", "Still in stage: the lead is still open in that stage. Lost / disqualified: the lead is Disqualified, Unqualified or Lost; at Opportunity, every deal is lost. Avg days in stage and Over 30 days: how long the leads still in the stage have been in their current stage, as on Origination, Leads by stage."],
                     ["Note", "The tiles and the Activity summary count every deal credited to a lead created in the period, so they also include deals from non-MQL leads, which this funnel does not."],
                     ["Click", "a number in Still in stage, Lost / disqualified or Over 30 days, or a stage name, to list those leads under Which leads are behind these numbers?"]]
NOTE_ACTS3 = [["Shows", "Events, Webinars and Campaigns (every campaign code, Lead Source Detail 2, on a lead created in the selected period in any pipeline, or with cost in it), and Other sources: leads with no event, webinar or campaign (website, outbound, referrals). The Total equals the tiles and the four Operational activity cards. Calculated by Atlas from HubSpot; monday gives Cost only."],
              NOTE_ACTS[1], NOTE_ACTS[2],
              ["Click", "a row to list its leads in Which leads are behind these numbers? (click it again to clear); Open in Operational opens its card. Headings sort."]]
NOTE_LEADS = [["Shows", "the MQL leads created in the selected period, or, after a click, the leads behind a row of the Activity summary (all pipelines) or a funnel stage (MQL leads that reached it or stopped there). Filters combine; Reset clears them."],
              ["Columns", "Activity type and Activity are the group and name of the campaign code on the lead (leads with no code are Other sources). Owner is the lead’s HubSpot owner. Deal is the number of Sales Pipeline deals credited to the lead (those won in brackets); Won value is the value of its won deals."]]
NOTE_OPS_PERF3 = [["Shows", "Events, webinars and campaigns: every campaign code (Lead Source Detail 2) on a lead created in the selected period in any pipeline, and every HubSpot marketing event held in it; an activity is listed when it was held in the period or brought in leads, deals or cost in it. Future events are not listed until they are held. Calculated by Atlas from HubSpot leads, deals and marketing events; Cost is from the monday ROI board and is the only figure taken from it."],
                  NOTE_OPS_PERF[1], NOTE_OPS_PERF[2]]
NOTE_CARD = lambda what, col: [["Shows", what], ["Columns", col + " The other columns are as on the other cards: Leads, MQLs (PuM small), Deals, Won, Won value (PuM small), Open pipeline, Cost, Cost per lead, Cost per deal, ROI."], ["Click", "a row to list its leads below; click it again to clear."]]   # noqa: E731
NOTE_CARDS = {"ops-events": NOTE_CARD("Events: HubSpot marketing events held in the period, and event codes that brought in leads, deals or cost.", "Date is when the event was held."),
              "ops-webinars": NOTE_CARD("Webinars: Contrast webinar events held in the period and codes whose leads came from the Webinar source; a series is one row that opens to its sessions.", "Attended is how many of those registered attended (\"5 of 11 (45%)\")."),
              "ops-campaigns": NOTE_CARD("Campaigns: every other campaign code that brought in leads, deals or cost in the period.", "Type is the lead source category."),
              "ops-other-sources": NOTE_CARD("Other sources (no campaign recorded): leads with no campaign code, in one row for each lead source category, collapsed to one row. It is the Summary’s Other sources row.", "Lead source is the lead source category.")}
NOTE_OPS_LEADS = [["Shows", "the MQL leads created in the selected period; click an activity row (all pipelines), Open MQL leads or No owner to list those instead. Filters combine; Reset clears them. The same list as on the Summary."]]
TILE_NOTES = {"sqls": "MQL leads created in the period that reached call scheduled (SQL).",
              "won-to-date": "Value of deals won so far from leads created in the selected period. Will not match Sales, which shows deals closed in the period.",
              "open-pipeline": "Open Sales Pipeline deals today from leads created in the period.",
              "spend-vs-return": "monday Cost for Approved/Done activities in the period vs won value from those activities. ROI shown once there is both spend and won value.",
              "best-channel": "Activity type with the highest won value (by MQLs if nothing won).",
              "open-mql-leads": "MQL leads in an open stage today (not Qualified, Disqualified or Re-engage); over 30 days is more than 30 days since the lead was created.",
              "no-owner": "Open MQL leads whose HubSpot lead owner is empty.",
              "contacts-in-mql": "Contacts whose lifecycle stage is MQL today; over 30 days is how many have been in it for more than 30 days.",
              "activities-run": "Events held, webinars (a series counts once) and campaigns that brought in leads, deals or cost in the period."}
MKS_STYLE3 = ('<style>[data-page="mkt"] [data-v-live]>.lx-grid:last-child{margin-bottom:0}#ch-mkcap{min-height:0}'
              '[data-page="mkt"] .mk-fit .lx-scroll{max-height:none!important;overflow:visible!important}[data-page="mkt"] .mk-fit table{width:100%!important;table-layout:auto!important}[data-page="mkt"] .mk-fit col{width:auto!important}'
              '[data-page="mkt"] .mk-fit th,[data-page="mkt"] .mk-fit td{white-space:normal!important;overflow-wrap:anywhere}[data-page="mkt"] .mk-fit th.n,[data-page="mkt"] .mk-fit td.n{white-space:nowrap!important;overflow-wrap:normal}'
              '[data-page="mkt"] .mk-fit .lx-rzh{display:none}[data-page="mkt"] .mk-leads .lx-scroll{max-height:36rem!important;overflow-y:auto!important}[data-page="mkt"] .mk-leads th:nth-child(3),[data-page="mkt"] .mk-leads td:nth-child(3){white-space:nowrap!important}'
              '[data-page="mkt"] .lx-card{min-width:0;max-width:100%}[data-page="mkt"] #ch-mkchan{overflow-x:auto}[data-page="mkt"] #ch-mkchan .lx-hb{grid-template-columns:minmax(5rem,1fr) minmax(1rem,0.4fr) max-content minmax(3.6rem,max-content) minmax(3rem,max-content) minmax(3rem,max-content) minmax(3rem,max-content) minmax(9.5rem,max-content)!important;column-gap:6px;min-width:37.5rem}[data-page="mkt"] #ch-mkchan .lx-hb-head span{white-space:nowrap;min-width:0;contain:none;text-align:right}[data-page="mkt"] #ch-mkchan .lx-hb-head span:nth-child(-n+2){text-align:left}[data-page="mkt"] #ch-mkchan .lx-hb-head span:nth-child(3),[data-page="mkt"] #ch-mkchan .lx-hb-head span:nth-child(8){text-align:center}[data-page="mkt"] #ch-mkchan .lx-hb-x{min-width:0;white-space:nowrap;text-align:right}[data-page="mkt"] #ch-mkchan .lx-hwc{flex-wrap:nowrap;justify-content:center;gap:2px 6px}'
              '[data-page="mkt"] .mk-fit.mk-cap .lx-scroll{height:22rem!important;max-height:22rem!important;overflow-y:auto!important;overflow-x:hidden!important}[data-page="mkt"] .mk-fit.mk-fix .lx-scroll{height:22.5rem!important;max-height:22.5rem!important;overflow-y:auto!important;overflow-x:hidden!important}[data-page="mkt"] #tbl-act-events td:nth-child(2),[data-page="mkt"] #tbl-act-events td:nth-child(3),[data-page="mkt"] #tbl-act-events th:nth-child(2),[data-page="mkt"] #tbl-act-events th:nth-child(3){white-space:nowrap!important;overflow-wrap:normal!important}'
              '[data-page="mkt"] .mk-cap thead th,[data-page="mkt"] .mk-fix thead th{position:sticky;top:0;z-index:2}[data-page="mkt"] .mk-cap tfoot td,[data-page="mkt"] .mk-fix tfoot td{position:sticky;bottom:0;z-index:2;background:var(--color-bg)}'
              '[data-page="mkt"] td .lx-srcpill.mkch0{background:#e8effc!important;color:#1f4fb8!important}[data-page="mkt"] td .lx-srcpill.mkch1{background:#e7f5ee!important;color:#0f7a4b!important}[data-page="mkt"] td .lx-srcpill.mkch2{background:#fff4e5!important;color:#8a3b00!important}[data-page="mkt"] td .lx-srcpill.mkch3{background:#fdecec!important;color:#b42318!important}'
              '[data-page="mkt"] td .lx-srcpill.mkch4{background:#f1e9fb!important;color:#6b2fb0!important}[data-page="mkt"] td .lx-srcpill.mkch5{background:#e3f4f7!important;color:#0b6a7a!important}[data-page="mkt"] td .lx-srcpill.mkch6{background:#fde7f3!important;color:#a3175f!important}[data-page="mkt"] td .lx-srcpill.mkch7{background:#e9f7d9!important;color:#3b6d0b!important}'
              '[data-page="mkt"] td .lx-srcpill.mkch8{background:#f7eee0!important;color:#7a5412!important}[data-page="mkt"] td .lx-srcpill.mkch9{background:#eceff3!important;color:#3c4a5c!important}</style>\n')
CAP_OLD_X = "xcols: [{ h: 'Needed' }, { h: 'Cover' }]"
CAP_NEW_X = "xcols: [{ h: 'Needed' }, { h: 'Cover' }, { h: 'Per month' }]"
CAP_OLD_ROW = "x: [nd === null ? '\\u2013' : L.n(Math.ceil(nd)), nd ? L.pct(v / nd) : '\\u2013'] })"
CAP_NEW_ROW = "x: [nd === null ? '\\u2013' : L.n(Math.ceil(nd)), nd ? L.pct(v / nd) : '\\u2013', nd === null ? '\\u2013' : L.n(Math.ceil(nd / mkMonthsLeft()))] })"
CHAN_OLD_ROW = "x: [L.n(e.get(k) || 0), L.n(q.get(k) || 0), n.get(k) ? L.pct((q.get(k) || 0) / n.get(k)) : '\\u2013', { t: a.join(' \\u00B7 '), hwc: [['Hot', a[0]], ['Warm', a[1]], ['Cold', a[2]]] }] }; }).filter((r) => r.v || r.x[1] !== '0')"
CHAN_NEW_ROW = "x: [L.n(e.get(k) || 0), n.get(k) ? L.pct((e.get(k) || 0) / n.get(k)) : '\\u2013', L.n(q.get(k) || 0), e.get(k) ? L.pct((q.get(k) || 0) / e.get(k)) : '\\u2013', { t: a.join(' | '), hwc: [['Hot', a[0]], ['Warm', a[1]], ['Cold', a[2]]] }] }; }).filter((r) => r.v || r.x[2] !== '0')"
CHAN_OLD_X = "xcols: [{ h: 'Engaged' }, { h: 'MQL' }, { h: 'MQL \\u00F7 New' }, { h: 'Hot \\u00B7 warm \\u00B7 cold' }]"
CHAN_NEW_X = "xcols: [{ h: 'Engaged' }, { h: 'Engaged % of New' }, { h: 'MQL' }, { h: 'MQL % of Engaged' }, { h: 'Hot | Warm | Cold' }]"
MONTHS_LEFT_JS = "const mkMonthsLeft = () => { const t = ukd(new Date().toISOString()), fy0 = mkFyStart(); let n = 0; for (let m = fy0.slice(0, 7); m <= (+fy0.slice(0, 4) + 1) + '-09'; m = L.shift(m, 1)) if (m >= t.slice(0, 7)) n += 1; return n || 1; };   /* the months left in the financial year, this one included */\n"


def _set_note(s1, key, value):
    txt = json.dumps(value, ensure_ascii=False)
    pat = re.compile(r'"%s": \[\[.*?\]\],' % re.escape(key), re.S)
    if pat.search(s1):
        return pat.sub(lambda m: '"%s": %s,' % (key, txt), s1, count=1)
    return _once(s1, '"actual-performance-and-pum-forecast":', '"%s": %s,"actual-performance-and-pum-forecast":' % (key, txt), "the " + key + " note")


def _card_nav(body, cid):
    m = re.search(r'<div class="lx-card[^"]*"><h3>(?:(?!</h3>).)*</h3>(?:<nav.*?</nav>)?<div class="lx-ch" id="%s"[^>]*></div></div>' % re.escape(cid), body, flags=re.S)
    if not m:
        raise SystemExit("page_attribution: the card %s was not found" % cid)
    return m.group(0)


def apply_v10(page):
    html, scripts = page["html"], list(page["scripts"])
    n2 = next(i for i, x in enumerate(scripts) if "const D = (name, ids, fn, chart)" in x)
    n1 = next(i for i, x in enumerate(scripts) if '"activity-performance"' in x)
    s2, s1 = scripts[n2], scripts[n1]
    start = next((m for m in (MARK_MKS3, MARK_MKS, MARK_MKS1) if m in s2), None)
    if start is None:
        raise SystemExit("page_attribution: the Marketing Summary logic was not found")
    a, b = s2.index(start), s2.index("D('ch_mkstage', [")
    s2 = s2[:a] + MKT_SUMMARY_JS + s2[b:]
    if "const mkMonthsLeft" not in s2:
        s2 = _once(s2, "const mkCapCalc = ", MONTHS_LEFT_JS + "const mkCapCalc = ", "the contacts-needed calculation")
    if "{ h: 'Per month' }" not in s2:
        s2 = _once(s2, CAP_OLD_X, CAP_NEW_X, "the contacts-needed columns")
        s2 = _once(s2, CAP_OLD_ROW, CAP_NEW_ROW, "the contacts-needed rows")
    if "Engaged % of New" not in s2 and "{ h: 'Eng %' }" not in s2:
        s2 = _once(s2, CHAN_OLD_X, CHAN_NEW_X, "the contacts-by-source columns")
        s2 = _once(s2, CHAN_OLD_ROW, CHAN_NEW_ROW, "the contacts-by-source rows")
    for key, note in (("lead-progression", NOTE_PROGRESSION3), ("activity-summary", NOTE_ACTS3), ("summary-leads", NOTE_LEADS), ("activity-performance", NOTE_OPS_PERF3), ("ops-leads", NOTE_OPS_LEADS), ("activity-table", NOTE_OPS_TABLE)):
        s1 = _set_note(s1, key, note)
    for key, note in NOTE_CARDS.items():
        s1 = _set_note(s1, key, note)
    # the Summary
    asof = '<p class="note" id="mks-asof" data-draw="mks_asof" data-source="lead_attr"></p>\n'
    html = html.replace(asof, "")
    capx = '<div class="lx-ch" id="ch-mkcapx" data-draw="mks_cap" data-source="mkt_daily mkt_cohort lead_attr deal_lead act_events mkt_activity"></div>'
    html = html.replace(capx, "")
    if 'data-draw="mks_leads"' not in html:
        leads = ('<h2>Which leads are behind these numbers?</h2>\n<div class="lx-grid">\n<div class="lx-card wide"><h3>Leads <span class="lx-i" data-note="summary-leads"></span></h3>'
                 '<div class="lx-ch" id="tbl-mkleadsum" data-draw="mks_leads" data-source="lead_attr deal_lead act_events mkt_activity mql_leads_a mql_leads_b"></div></div>\n</div>\n')
        m0 = html.index('<h2>Are we on target?</h2>')
        e = html.index("</div>\n<div data-v-ops>", m0)
        html = html[:e] + leads + html[e:]
    html = re.sub(r'<style>\[data-page="mkt"\][^<]*</style>\n', "", html)   # the Marketing tab's own styles, replaced by this pass's set
    html = _once(html, '<div data-page="mkt">\n', '<div data-page="mkt">\n' + MKS_STYLE3, "the Marketing tab")
    # Operational
    if 'data-draw="mko_row1"' not in html:
        ops = html.index('<div data-v-ops>', html.index('<div data-page="mkt">'))
        a = html.index("<h2>Marketing Performance ", ops)
        b = html.index("</div>\n</div>\n", html.index('id="tbl-mkmql"', a)) + len("</div>\n</div>\n")
        body = html[a:b]
        c = {k: _card(body, v) for k, v in {"stage": "tbl-mkstage", "fun": "ch-mkstage", "grp": "ch-mkgroup", "form": "ch-mkform", "role": "ch-mkrolec", "chan": "ch-mkchan", "life": "ch-mklife"}.items()}
        mql = _card_nav(body, "tbl-mkmql")
        c["form"] = c["form"].replace('data-draw="ch_mkct"', 'data-draw="mko_ct"')
        fill = lambda x: re.sub(r'class="lx-card[^"]*"', 'class="lx-card fillh"', x, count=1)   # noqa: E731
        chan = c["chan"].replace("<h3>Channel performance (contacts)", "<h3>Contacts by source", 1)
        src = "act_events mkt_activity lead_attr deal_lead"
        card = lambda title, note, cid, draw: ('<div class="lx-grid">\n<div class="lx-card wide"><h3>%s <span class="lx-i" data-note="%s"></span></h3><div class="lx-ch" id="%s" data-draw="%s" data-source="%s"></div></div>\n</div>\n' % (title, note, cid, draw, src))   # noqa: E731
        lab = ('<div class="lx-card"><h3>Lead label: MQL leads created in the period <span class="lx-i" data-note="lead-label-mql-leads"></span></h3>'
               '<div class="lx-ch" id="ch-mklab" data-draw="mko_lab" data-source="lead_attr lead_labels"></div></div>')
        new_body = ('<h2>What came in, and what needs doing?</h2>\n'
                    '<section class="lx-tiles six r4w mid" aria-label="Leads and contacts" data-draw="mko_row1" data-source="mkt_daily mkt_mql lead_attr"></section>\n'
                    '<section class="lx-tiles six r4w mid" aria-label="Open leads and activities" data-draw="mko_row2" data-source="lead_attr deal_lead act_events mkt_activity"></section>\n'
                    '<h2 id="sec-camp">Which activities worked? <span class="lx-i" data-note="activity-performance"></span></h2>\n'
                    + card("Events", "ops-events", "tbl-act-events", "tbl_act_events") + card("Webinars", "ops-webinars", "tbl-act-webinars", "tbl_act_webinars")
                    + card("Campaigns", "ops-campaigns", "tbl-act-campaigns", "tbl_act_campaigns") + card("Other sources (no campaign recorded)", "ops-other-sources", "tbl-act-other", "tbl_act_other")
                    + '<h2>Where did leads come from, and how good are they?</h2>\n<div class="lx-grid two">\n%s\n%s\n</div>\n<div class="lx-grid two">\n%s\n%s\n</div>\n' % (lab, c["grp"], c["form"], c["role"])
                    + '<h2>Which leads are behind these numbers?</h2>\n<div class="lx-grid">\n<div class="lx-card wide"><h3>Leads <span class="lx-i" data-note="ops-leads"></span></h3>'
                      '<div class="lx-ch" id="tbl-mkleadops" data-draw="mko_leads" data-source="lead_attr deal_lead act_events mkt_activity mql_leads_a mql_leads_b"></div></div>\n</div>\n'
                    + '<div class="lx-grid">\n%s %s\n</div>\n<div class="lx-grid two">\n%s\n%s\n</div>\n' % (c["stage"], c["fun"], fill(c["life"]), fill(chan))
                    + '<h2>Contact Detail</h2>\n<div class="lx-grid">\n%s\n</div>\n' % mql)
        html = html[:a] + new_body + html[b:]
    # Lead progression: the funnel keeps its card; the stage table is its own card directly below, as MQL to qualified stage velocity is
    if 'data-draw="mks_progtbl"' not in html:
        m = re.search(r'<div class="lx-card wide"><h3>Lead progression[^<]*(?:<span[^>]*></span>)?</h3>.*?id="ch-mkprog"[^>]*></div></div>', html, re.S)
        if not m:
            raise SystemExit("page_attribution: the Lead progression card was not found")
        card2 = ('<div class="lx-card wide"><h3>Lead progression by stage <span class="lx-i" data-note="lead-progression-by-stage"></span></h3>'
                 '<div class="lx-ch" id="tbl-mkprog" data-draw="mks_progtbl" data-source="lead_attr deal_lead lead_rows_a lead_rows_b prosp_leads strat_leads"></div></div>')
        html = html[:m.end()] + '\n</div>\n<div class="lx-grid">\n' + card2 + html[m.end():]
    extra = {"tbl-mkleadsum": " mk-leads", "tbl-mkleadops": " mk-leads", "tbl-act-events": " mk-fix", "tbl-act-webinars": " mk-fix", "tbl-act-campaigns": " mk-fix", "ch-mkform": " mk-cap", "ch-mkrolec": " mk-cap", "ch-mkgroup": " mk-cap"}
    for cid in ("ch-mkacts", "tbl-mkprog", "tbl-mkleadsum", "tbl-mkleadops", "tbl-act-events", "tbl-act-webinars", "tbl-act-campaigns", "tbl-act-other", "ch-mkgroup", "ch-mkform", "ch-mkrolec"):
        html = re.sub(r'<div class="lx-ch(?: mk-(?:fit|leads|cap|fix))*" id="%s"' % re.escape(cid), '<div class="lx-ch mk-fit%s" id="%s"' % (extra.get(cid, ""), cid), html)
    s1 = _set_note(s1, "lead-progression-by-stage", [["Shows", "the funnel figures as a table."], ["Click", "a stage row or a number to list those leads; click a column heading to sort."]])
    # Lead progression: one subtitle line under the card title, as on Origination
    sub = '<p class="note">MQL leads created in the period: how many reached each stage, how many moved on, and where the rest stopped. Click a number to list those leads.</p>'
    m = re.search(r'<h3>Lead progression[^<]*(?:<span[^>]*></span>)?</h3>', html)
    if m and sub not in html:
        html = html[:m.end()] + sub + html[m.end():]
    pm = '["Per month", "the contacts needed for the rest of the financial year divided by the months left in it, this one included."]'
    mm = re.search(r'"contacts-needed-to-hit-the-mql-target": \[\[.*?\]\](?=,)', s1, re.S)
    if mm and "Per month" not in mm.group(0):
        s1 = s1[:mm.end() - 1] + "," + pm + "]" + s1[mm.end():]
    for k, t in TILE_NOTES.items():
        s1 = _set_note(s1, "tile:%s@mkt" % k, [["Shows", t]])
    s1 = _set_note(s1, "lead-label-mql-leads", [["Shows", "the MQL leads created in the period by their lead label (Hot, Warm, Cold or No label) as set in HubSpot today. Every MQL lead is counted, so the total equals the MQL leads created figure."]])
    scripts[n1], scripts[n2] = s1, s2
    return dict(page, html=html, scripts=scripts)


def apply_v11(page):
    """Operational order: tiles, Contacts by stage (full width), Which activities worked?, Where did leads come from?, the lead list, then a new How are contacts converting? section
    (Conversion funnel full width, then Contacts entering each stage | Contacts by source), then Contact Detail. Only the order and that one heading change."""
    html = page["html"]
    ops = html.index("<div data-v-ops>", html.index('<div data-page="mkt">'))
    if "<h2>How are contacts converting?</h2>" in html[ops:]:
        return page
    x0 = html.find('<div class="lx-grid">\n<div class="lx-card wide"><h3>Contacts by stage', ops)
    a0 = html.find('<h2 id="sec-camp">', ops)
    if min(x0, a0) < 0:
        raise SystemExit("page_attribution: the Operational blocks to reorder were not found")
    x1 = html.index('\n</div>\n', html.index('id="ch-mkstage"', x0)) + len('\n</div>\n')
    block = html[x0:x1]
    stage, fun = _card(block, "tbl-mkstage"), _card(block, "ch-mkstage")
    grid = lambda c: '<div class="lx-grid">\n%s\n</div>\n' % c   # noqa: E731
    out = html[:x0] + '<h2>How are contacts converting?</h2>\n' + grid(fun) + html[x1:]
    a1 = out.index('<h2 id="sec-camp">', ops)
    return dict(page, html=out[:a1] + grid(stage) + out[a1:])


def apply_v12(page):
    """A contact source (or job role) filter reaches all three Contacts entering each stage charts (New and Engaged, not only MQL), each marked (filtered); the retired "First touch <source>" wording is
    removed from Contacts by stage and the Conversion funnel (the filter chip says what is selected)."""
    scripts = list(page["scripts"])
    n2 = next(i for i, x in enumerate(scripts) if "const D = (name, ids, fn, chart)" in x)
    s2 = scripts[n2]
    if "mkNEpts(key, from)" in s2:
        return page
    s2 = _once(s2, "src = key === 'mql' && F ? (L.rows('mkt_mql') || []).filter((r) => r.mql && mkPass(r)).map((r) => [r.mql.slice(0, 10), 1]) : (D0[key] || []);",
               "src = key === 'mql' && F ? (L.rows('mkt_mql') || []).filter((r) => r.mql && mkPass(r)).map((r) => [r.mql.slice(0, 10), 1]) : (key !== 'mql' && mkNEpts(key, from)) || (D0[key] || []);", "the entering-each-stage series")
    s2 = _once(s2, "hd.textContent = name + (key === 'mql' && F ? ' (filtered)' : '') + ' · '",
               "hd.textContent = name + (key === 'mql' ? (F ? ' (filtered)' : '') : mkNEpts(key) ? ' (filtered)' : (F ? ' (not filtered)' : '')) + ' · '", "the entering-each-stage heading")
    if s2.count("srcSel ? 'first touch ' + srcSel : null, ") != 2:
        raise SystemExit("page_attribution: the First touch notes were not found twice")
    s2 = s2.replace("srcSel ? 'first touch ' + srcSel : null, ", "")
    s2 = _once(s2, "' Entered the stage in the Period is not stored for New and Engaged with a job role and Exclude imports together.' : ''); el.insertBefore(note, el.firstChild); }",
               "' Entered the stage in the Period is not stored for New and Engaged with a job role and Exclude imports together.' : ''); if (scope) el.insertBefore(note, el.firstChild); }", "the Contacts by stage note")
    scripts[n2] = s2
    return dict(page, scripts=scripts)


def apply_v13(page):
    """Origination, Operational view: the KPI tiles (MQL cycle figures) are two rows of four, not six and two. A rule scoped to that view, stronger than the page's own tile rules."""
    html = page["html"]
    if "/*ORIG-TILES*/" in html:
        return page
    tag = '<div data-page="mql">'
    if tag not in html:
        return page
    css = ('<style>/*ORIG-TILES*/@media (min-width:761px){.lx [data-page="mql"] [data-v-ops] section.lx-tiles.six.r4{grid-template-columns:repeat(4,minmax(0,1fr))!important}}</style>\n')
    return dict(page, html=html.replace(tag, tag + "\n" + css, 1))


def apply_v14(page):
    """Every lead-list filter shows as a chip in the top filter bar (Activity / Activity type, Reached stage, Stopped at, Open leads, Converting activity, Channel); the filtered MQL series of Contacts entering each stage
    counts the MQL contacts by their own source, the basis Contacts by source uses."""
    html, scripts = page["html"], list(page["scripts"])
    n2 = next(i for i, x in enumerate(scripts) if "const D = (name, ids, fn, chart)" in x)
    s2 = scripts[n2]
    if 'data-clear="ldact"' not in html:
        reset = '<button type="button" class="lx-reset">Reset filters</button>'
        if html.count(reset) != 1:
            raise SystemExit("page_attribution: the Reset filters button was not found once")
        chip = lambda k, label, lab_draw=None: '<button class="chip" data-clear="%s" hidden>%s <b data-draw="chip_%s">\u2014</b> \u00d7</button>\n' % (k, ('<span data-draw="chip_%s_k">%s</span>' % (k, label)) if lab_draw else label, k)   # noqa: E731
        chips = (chip("ldact", "Activity", True) + chip("ldst", "Reached stage") + chip("lddrop", "Stopped at") + chip("ldlst", "Open leads") + chip("mkct", "Converting activity") + chip("mkch", "Channel"))
        html = html.replace(reset, chips + reset, 1)
    if "(r.src || 'Other') === (dash.params().mksrc || (r.src || 'Other'))" not in s2:
        s2 = _once(s2, "filter((r) => r.mql && mkPass(r)).map((r) => [r.mql.slice(0, 10), 1]) : (key !== 'mql' && mkNEpts(key, from))",
                   "filter((r) => r.mql && mkPass(r, 'mksrc') && (r.src || 'Other') === (dash.params().mksrc || (r.src || 'Other'))).map((r) => [r.mql.slice(0, 10), 1]) : (key !== 'mql' && mkNEpts(key, from))", "the filtered MQL series")
    scripts[n2] = s2
    return dict(page, html=html, scripts=scripts)


def apply_v15(page):
    """Contacts by source (Operational): short column labels (the full meaning is in the info note); the header and the rows share one grid (the CSS gives every column a width that fits its header)."""
    scripts = list(page["scripts"])
    n2 = next(i for i, x in enumerate(scripts) if "const D = (name, ids, fn, chart)" in x)
    n1 = next(i for i, x in enumerate(scripts) if '"activity-performance"' in x)
    s2, s1 = scripts[n2], scripts[n1]
    old = "valHead: 'New and share', xcols: [{ h: 'Engaged' }, { h: 'Engaged % of New' }, { h: 'MQL' }, { h: 'MQL % of Engaged' }, { h: 'Hot | Warm | Cold' }]"
    if old in s2:
        s2 = s2.replace(old, "valHead: 'New', xcols: [{ h: 'Engaged' }, { h: 'Eng %' }, { h: 'MQL' }, { h: 'MQL %' }, { h: 'Label' }]", 1)
        pat = re.compile(r'"channel-performance":\s*\[\[.*?\]\](?=,)', re.S)
        m = pat.search(s1)
        if not m:
            raise SystemExit("page_attribution: the Contacts by source note was not found")
        note = [["Shows", "contacts and MQLs by source."],
                ["Columns", "New: contacts that entered New. Engaged: contacts that entered Engaged. Eng %: Engaged ÷ New. MQL: MQL contacts. MQL %: MQL ÷ Engaged. Label: Hot | Warm | Cold, the lead label of each source’s MQLs today, not at the moment of MQL."],
                ["Applies to", "the Period, in whole months (exact days for This week). New and Engaged follow a source or job role filter, not the other filters."],
                ["Click", "a source to filter the page."]]
        s1 = s1[:m.start()] + '"channel-performance": ' + json.dumps(note, ensure_ascii=False) + s1[m.end():]
    scripts[n2], scripts[n1] = s2, s1
    return dict(page, scripts=scripts)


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
    return apply_v15(apply_v14(apply_v13(apply_v12(apply_v11(apply_v10(apply_v9(apply_v8(apply_v7(apply_v6(apply_v5(apply_v4(apply_v3(apply_v2(dict(page, html=html, scripts=scripts)))))))))))))))


def live(apply_it, dashboard="sales", expect_version=None):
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
    if expect_version is not None and version != expect_version:
        raise SystemExit("page_attribution: the %s page is version %d, not the version %d this was checked against; nothing was written. Copy the page again and check again." % (dashboard, version, expect_version))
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
    bkey = f"page_backup_{dashboard}_" + now.strftime("%Y%m%dT%H%M%SZ")
    rest.upsert("kv_state", [{"key": bkey, "value": old}], "key")
    if dashboard == "sales":   # the backup taken before a live release is never pruned
        rest.rpc("protect_kv", {"p_key": bkey, "p_reason": "taken before the live release of page version %d" % (version + 1), "p_by": "page_attribution"})
    rest.upsert("dashboard_datasets", [{"dashboard": dashboard, "name": "_page", "version": version + 1, "payload": new, "updated_at": now.isoformat()}], "dashboard,name")
    print("page_attribution: the live page is patched (version %d -> %d); the old page is kept in Atlas" % (version, version + 1))
    print("page_attribution: %d older page backups removed (the last %d for %s are kept)" % (prune_backups(rest, dashboard), KEEP_BACKUPS, dashboard))


KEEP_BACKUPS = 5
KEEP_DAYS = 7


def backups_to_delete(rows, dashboard, keep=KEEP_BACKUPS, days=KEEP_DAYS):
    """rows: [{'key', 'protected'}]. -> the timestamped page backups of `dashboard` ('page_backup_<dashboard>_<utc time>') that may go. Kept: the newest `keep`, the newest one of each of the last `days` days
    that have backups, and every protected row. The newest backup is the predecessor of the page that is live now. Named backups (a suffix after the time) and the other dashboard's backups are never listed."""
    pat = re.compile(r"^page_backup_%s_(\d{8})T\d{6}Z$" % re.escape(dashboard))
    mine = sorted((r["key"], bool(r.get("protected"))) for r in rows if pat.match(r["key"]))
    keep_keys = {k for k, prot in mine if prot} | {k for k, _ in mine[-keep:]} if keep > 0 else {k for k, prot in mine if prot}
    newest_per_day = {}
    for k, _ in mine:
        newest_per_day[pat.match(k).group(1)] = k       # sorted ascending: the last of a day wins
    keep_keys |= {newest_per_day[d] for d in sorted(newest_per_day)[-days:]}
    return [k for k, _ in mine if k not in keep_keys]


def prune_backups(rest, dashboard, keep=KEEP_BACKUPS, days=KEEP_DAYS):
    """Remove old page backups of `dashboard` (see backups_to_delete). What will be deleted is printed and written to kv_protect_log first; a protected row is never deleted (the database refuses it too). Returns how many were removed."""
    rows = rest.select_all("kv_state", "key,protected", order="key", params={"key": f"like.page_backup_{dashboard}_*"})
    old = backups_to_delete(rows, dashboard, keep, days)
    print("page_attribution: pruning %s: %d to delete, %d kept (%d protected): %s" % (dashboard, len(old), len(rows) - len(old), sum(1 for r in rows if r.get("protected")), ", ".join(old) or "none"))
    if old:
        rest.upsert("kv_protect_log", [{"key": k, "action": "prune", "by_email": "page_attribution", "reason": "not protected; outside the last %d backups and the newest of each of the last %d days" % (keep, days)} for k in old], "id")   # logged before anything is deleted
        rest.delete_in("kv_state", "key", old)
    return len(old)


def compare(dashboard="sales_shadow", base="sales"):
    """Print how the preview page differs from the live page: the Marketing tab's HTML is taken out of both, then every other difference is listed (counts and the first characters of each changed line; no data)."""
    import difflib
    import os
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    from src.common import Rest
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    pages = {}
    for d in (base, dashboard):
        rows = rest.select_all("dashboard_datasets", "version,payload", order="name", params={"dashboard": f"eq.{d}", "name": "eq._page"})
        if len(rows) != 1:
            raise SystemExit("page_attribution: the %s _page was not found" % d)
        pages[d] = rows[0]
    print("compare: %s is version %d, %s is version %d" % (base, pages[base]["version"], dashboard, pages[dashboard]["version"]))

    def marketing(html):
        a, b = html.index('<div data-page="mkt">'), html.index('<div data-page="pipe">')
        return html[:a] + html[b:], html[a:b]
    (h0, m0), (h1, m1) = marketing(pages[base]["payload"]["html"]), marketing(pages[dashboard]["payload"]["html"])
    print("compare: Marketing tab html %d -> %d characters" % (len(m0), len(m1)))

    def show(name, a, b):
        hunks = [g for g in difflib.SequenceMatcher(None, a.split("\n"), b.split("\n"), autojunk=False).get_grouped_opcodes(0)]
        n = 0
        for g in hunks:
            for tag, i1, i2, j1, j2 in g:
                if tag == "equal":
                    continue
                n += 1
                first = (a.split("\n")[i1] if i1 < i2 else b.split("\n")[j1])[:110]
                print("compare: %s hunk %d: %s, %d old / %d new lines, starts: %s" % (name, n, tag, i2 - i1, j2 - j1, first))
        if not n:
            print("compare: %s identical" % name)
    show("html outside the Marketing tab", h0, h1)
    for i, (x, y) in enumerate(zip(pages[base]["payload"]["scripts"], pages[dashboard]["payload"]["scripts"])):
        show("script %d" % i, x, y)
    print("compare: scripts %d -> %d" % (len(pages[base]["payload"]["scripts"]), len(pages[dashboard]["payload"]["scripts"])))


def figures(dashboard="sales_shadow"):
    """Run the Marketing page code (mkt_summary.js) in node against the stored datasets of `dashboard` and print the counts it would show (counts only, no names): the check for a preview before it is released."""
    import os
    import subprocess
    import tempfile
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    from src.common import Rest
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    data = {r["name"]: r["payload"] for r in rest.select_all("dashboard_datasets", "name,payload", order="name", params={"dashboard": f"eq.{dashboard}", "name": "in.(lead_attr,mkt_chan,mkt_chan_d,lead_labels,lead_rows_a,lead_rows_b,deal_lead,act_events,mkt_activity,mkt_mql,mql_leads_a,mql_leads_b,prosp_leads,strat_leads)"})}
    web = re.search(r"const webBase.*?return \{ ser, slugs, baseOf \};\n\};", ACTIVITY_V7_JS, flags=re.S).group(0)
    prelude = FIGURES_NODE.replace("%DATA%", json.dumps(data)).replace("%WEB%", web)
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as fh:
        fh.write(prelude + "\n" + MKT_SUMMARY_JS + "\n" + FIGURES_TAIL)
    r = subprocess.run(["node", fh.name], capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise SystemExit("page_attribution: the figures run failed: " + r.stderr[-400:])
    print(r.stdout)


FIGURES_NODE = r"""
const data = %DATA%;
class El { constructor(t) { this.tag = t; this.children = []; this._t = ''; this.style = {}; this.id = ''; this.className = ''; this.title = ''; this.dataset = {}; }
  set textContent(v) { this._t = String(v); this.children = []; } get textContent() { return this._t + this.children.map((c) => c.textContent).join(''); }
  set innerHTML(v) { this.children = (String(v).match(/<(span|b)\b/g) || []).map(() => new El('span')); }
  appendChild(c) { this.children.push(c); return c; } prepend(...n) { this.children.unshift(...n); } replaceChildren() { this.children = []; this._t = ''; } addEventListener() {}
  insertRow() { const r = new El('tr'); this.children.push(r); return r; } }
const document = { createElement: (t) => new El(t), createTextNode: (t) => { const e = new El('#t'); e.textContent = t; return e; }, getElementById: () => null };
const window = {}, draws = {}, D = (n, i, f) => { draws[n] = f; }, params = {}, dash = { params: () => params, setParams: (o) => Object.assign(params, o), draw: () => {} };
const d3 = { sum: (a, f) => a.reduce((s, x) => s + (f ? f(x) : x), 0), max: (a, f) => a.reduce((m, x) => Math.max(m, f ? f(x) : x), -Infinity), mean: (a) => a.reduce((s, x) => s + x, 0) / a.length };
const fdays = (x) => Math.round(x) + ' days';
const L = { hbars: (box, rows, o) => { box.hb = { rows, o }; }, donut: (box, rows, o) => { box.dn = { rows, o }; }, dual: (el, ...it) => { el.replaceChildren(); const w = new El('span'); it.forEach(([cap, v]) => { const k = new El('span'), n = new El('span'), c = new El('span'); n.textContent = v; c.textContent = cap; k.appendChild(n); k.appendChild(c); w.appendChild(k); }); el.appendChild(w); },
  rows: (n) => data[n], n: (x) => Number(x).toLocaleString('en-GB'), pct: (x) => Math.round(x * 100) + '%', shift: (m, k) => { const t = +m.slice(0, 4) * 12 + +m.slice(5, 7) - 1 + k; return String(Math.floor(t / 12)) + '-' + String(t % 12 + 1).padStart(2, '0'); }, hs: () => '' };
const today0 = new Date().toISOString().slice(0, 10), ATA = () => data.lead_attr, actKey = (c) => String(c || '').trim().toLowerCase(), ukd = () => today0;
const actEv = () => ((data.act_events || {}).events || []), optLbl = () => '', atLbl = (f, v) => (v ? (((ATA().labels || {})[f] || {})[v] || v) : '');
const LAT = (id) => (((ATA().leads) || {})[String(id)] || {}), ctTxt = (a) => (a && a.ct ? atLbl('ct', a.ct) + (a.ctd ? ' \u00B7 ' + atLbl('ctd', a.ctd) : '') : '\u2013');
const codeName = (c) => { const e = actEv().find((x) => x.slug === c); return e ? e.name : c; };
const FY0 = (+today0.slice(5, 7) >= 10 ? today0.slice(0, 4) : String(+today0.slice(0, 4) - 1)) + '-10-01';
const mkWin = () => ({ from0: FY0, upto: today0, got0: 'g0', got: 'g', full: 'f', to: '2027-09-30' });
const mkSum = () => 0, mkRates = () => ({ rEM: 0.2, rNE: 0.5 }), mkTgt = () => 0, mkAddM = (d, n) => (+d.slice(0, 4) + Math.round(n / 12)) + d.slice(4);
const drawFunnel = (el, cols, o) => { el.funnel = cols.map((c) => [c.label, c.n]); };
L.table = (box, cols, rows, o) => { box.tbl = { cols, rows, o }; }; L.mqlTarget = () => 0;
const actOpen = new Set();
%WEB%
"""
FIGURES_TAIL = r"""
const tiles = (name) => { const el = new El('s'); draws[name](el); return el.children.map((t) => [t.children[0].textContent, t.children[1].children.length ? t.children[1].children[0].children.map((k) => k.children[0].textContent + ' ' + k.children[1].textContent).join(' | ') : t.children[1].textContent]); };
const out = {}; const { lo, hi } = mkRange(), A = mkActRows(lo, hi), cnt = (f) => mkLeadList(lo, hi, Object.assign({ act: null, fst: null, fdrop: null, lst: null }, f)).length;
out.tiles = { summary_row1: tiles('mks_row1'), summary_row2: tiles('mks_row2'), ops_row1: tiles('mko_row1'), ops_row2: tiles('mko_row2') };
out.activity_summary = A.rows.map((r) => [r.group, r.n === null ? '-' : r.n, r.leads, r.mqls, r.deals, r.won, Math.round(r.wonAmt), Math.round(r.pipe), Math.round(r.cost)]).concat([['Total', A.tot.n, A.tot.leads, A.tot.mqls, A.tot.deals, A.tot.won, Math.round(A.tot.wonAmt), Math.round(A.tot.pipe), Math.round(A.tot.cost)]]);
const st = mkStageCounts(lo, hi); out.funnel = { reached: st.n, drops: st.drop, nonMql: st.nonMql };
out.lead_list_counts = { default_mql: cnt({}), events: cnt({ act: 'Events' }), webinars: cnt({ act: 'Webinars' }), campaigns: cnt({ act: 'Campaigns' }), other_sources: cnt({ act: 'Other sources' }), reached_sql: cnt({ fst: 'SQL' }), reached_opp: cnt({ fst: 'Opportunity' }), reached_won: cnt({ fst: 'Won' }),
  drop_mql_still: cnt({ fdrop: 'MQL:still' }), drop_mql_lost: cnt({ fdrop: 'MQL:lost' }), drop_sql_still: cnt({ fdrop: 'SQL:still' }), drop_sql_lost: cnt({ fdrop: 'SQL:lost' }), drop_opp_still: cnt({ fdrop: 'Opportunity:still' }), drop_opp_lost: cnt({ fdrop: 'Opportunity:lost' }), open_mql: cnt({ lst: 'open' }), no_owner: cnt({ lst: 'noowner' }) };
out.cards = {}; ['events', 'webinars', 'campaigns', 'other'].forEach((k) => { const c = new El('d'); draws['tbl_act_' + k](c); const t = c.tbl; out.cards[k] = t ? { rows: t.rows.length, total: [t.o.foot.leads, t.o.foot.mqls, t.o.foot.deals, t.o.foot.won, Math.round(t.o.foot.wonAmt), Math.round(t.o.foot.pipe), Math.round(t.o.foot.cost)] } : null; });
const stT = new El('p'); draws['mks_progtbl'](stT); const cellv = (c, r) => c.f(r) + (c.f2 && c.f2(r) ? ' / ' + c.f2(r) : ''); out.stage_table = stT ? [stT.tbl.cols.map((c) => c.h)].concat(stT.tbl.rows.map((r) => stT.tbl.cols.map((c) => cellv(c, r)))) : null;
const jrs = new Map(); (data.mkt_mql || []).forEach((r) => jrs.set(r.role || 'No job role', (jrs.get(r.role || 'No job role') || 0) + 1));
const pm = [...jrs.keys()].filter((k) => /practice/i.test(k) && /manager/i.test(k)), LDa = (ATA().leads) || {}, bp = new Set(Object.values(LDa).filter((a) => a.ctd && /best practice/i.test(atLbl('ctd', a.ctd))).map((a) => ctTxt(a)));
const hot = 'Hot', c2 = (f) => cnt(f);
out.filter_counts = { job_roles: Object.fromEntries(pm.map((k) => [k, c2({ role: k })])), source_Event: c2({ src: 'Event' }), groups: Object.fromEntries([...new Set(Object.values(LDa).map((a) => (a.c ? (((ATA().labels || {}).group || {})[a.c] || 'Other') : 'Unknown')))].map((g) => [g, c2({ grp: g })])),
  best_practice: Object.fromEntries([...bp].map((k) => [k, c2({ ct: k })])), label_Hot: c2({ lab: hot }), label_Warm: c2({ lab: 'Warm' }), label_Cold: c2({ lab: 'Cold' }), label_none: c2({ lab: 'No label' }), open: c2({ lst: 'open' }), open_over_30: c2({ lst: 'open30' }), no_owner: c2({ lst: 'noowner' }), Event_and_Hot: c2({ src: 'Event', lab: hot }), channel_Event: c2({ ch: 'Event' }) };
const lab = new El('p'); draws['mko_lab'](lab); out.lead_label_donut = lab.dn ? lab.dn.rows.map((r) => [r.label, r.v]) : null;
const ctb = new El('p'); draws['mko_ct'](ctb); out.converting_activity = ctb.tbl ? ctb.tbl.rows.map((r) => [r.ch, r.act, r.v]) : null;
const cidm = new Map(); [].concat(data.mql_leads_a || [], data.mql_leads_b || []).forEach((l) => { if (l.cid && !cidm.has(String(l.cid))) cidm.set(String(l.cid), l.id); });
const mqlc = (data.mkt_mql || []).filter((r) => r.mql && r.mql >= lo && r.mql <= hi), srcOf = (r) => { const a = LAT(cidm.get(String(r.id)) || ''); return a.c ? atLbl('c', a.c) : 'Not recorded'; }, stg = (r) => ({ 'Marketing Qualified Lead': 'MQL', 'Sales Qualified Lead': 'SQL' })[r.st] || r.st;
const keysSeen = new Set(((data.mkt_chan || {}).new || []).map((r) => r[1]).concat(((data.mkt_chan_d || {}).new || []).map((r) => r[1])));
const months = []; for (let m = lo.slice(0, 7); m <= hi.slice(0, 7); m = L.shift(m, 1)) months.push(m);
out.source_totals = Object.fromEntries(['Event', 'Import', 'Webinar'].map((sname) => { params.mksrc = sname; const sum = (k) => (mkNEpts(k, lo) || []).filter(([d]) => d >= lo && d <= hi).reduce((a, [, n]) => a + n, 0);
  const chart = { New: sum('new'), Engaged: sum('engaged'), MQL: mqlc.filter((x) => (x.src || 'Other') === sname).length }; params.mksrc = null;
  const mon = (k) => ((data.mkt_chan || {})[k] || []).filter(([m, s]) => s === sname && months.includes(m)).reduce((a, [, , n]) => a + n, 0);
  return [sname, { chart, table: { New: mon('new'), Engaged: mon('engaged'), MQL: mqlc.filter((x) => (x.src || 'Other') === sname).length } }]; }));
out.source_keys = [...keysSeen].sort();
out.mql_contacts_table = { all: mqlc.length, source_Event: mqlc.filter((r) => srcOf(r) === 'Event').length, stage_MQL: mqlc.filter((r) => stg(r) === 'MQL').length, stage_SQL: mqlc.filter((r) => stg(r) === 'SQL').length };
out.series_rows = A.groups.Webinars.filter((r) => r.series).length;
console.log(JSON.stringify(out, null, 1));
"""


if __name__ == "__main__":
    if sys.argv[1:2] == ["--figures"]:
        figures(sys.argv[2] if len(sys.argv) > 2 else "sales_shadow")
        sys.exit(0)
    if sys.argv[1:2] == ["--compare"]:
        compare(sys.argv[2] if len(sys.argv) > 2 else "sales_shadow")
        sys.exit(0)
    if sys.argv[1:2] == ["--live"]:
        ev = None
        if "--expect-version" in sys.argv:
            ev = int(sys.argv[sys.argv.index("--expect-version") + 1])
        live(len(sys.argv) > 2 and sys.argv[2] == "apply", sys.argv[3] if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else "sales", ev)
        sys.exit(0)
    src, dst = sys.argv[1], sys.argv[2]
    out = apply(json.load(open(src, encoding="utf-8")))
    json.dump(out, open(dst, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("page_attribution: written", dst)
