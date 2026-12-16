/*ATTR-MKS3*/
/* Marketing Summary, brief v1 (PR 2): every figure is worked out here from HubSpot data (lead_attr, deal_lead, act_events); monday gives Cost only.
   Lead cohort = every lead created in the selected period, in any pipeline (MQL, Prospecting or Strategic), the same leads as the Origination total. */
const mkAdd = (m, k, v) => { if (!m.has(k) || m.get(k) < v) m.set(k, v); };   /* an organisation is counted once: its largest PuM */
const mkOrgSum = (m) => { let s = 0; m.forEach((v) => { s += v; }); return s; };
const mkNewRow = (name) => ({ name, leads: 0, mqls: 0, sql: 0, pumM: new Map(), deals: 0, won: 0, wonAmt: 0, openN: 0, pipe: 0, pumW: new Map(), cost: 0, cl: 0, cd: 0, cw: 0 });   /* cl, cd, cw: the leads, deals and won value of the activities that have a cost: Cost per lead, Cost per deal and ROI use these only */

/* ---- the activities: one set of rows behind the Summary's Activity summary and the Operational activity cards (same rules, same period) ----
   A lead counts when it was created in the period, in any pipeline; a Sales Pipeline deal is credited once, to its primary lead; PuM once per organisation. An activity is a
   campaign code (Lead Source Detail 2): an Event if HubSpot has a marketing event for it, a Webinar if that event is a webinar (or its leads came from the Webinar source), else a Campaign. Leads with no code are Other sources. */
const MK_GROUPS = ['Events', 'Webinars', 'Campaigns'];
const mkShortName = (n) => String(n || '').split('|').pop().trim();   /* the event name without a HubSpot category prefix ("Event | Industry Event | ...") */
const mkActRows = (lo, hi) => {
  const LD = (ATA().leads) || {}, DL = (L.rows('deal_lead') || {}).deals || {}, EV = (L.rows('act_events') || {}).events || [], ITEMS = (L.rows('mkt_activity') || {}).items || [];
  const today = ukd(new Date().toISOString()), inW = (d) => !!d && d >= lo && d <= hi;
  const by = new Map(), cats = new Map(), lead = new Map(), dealsBy = new Map(), un = { n: 0, amt: 0 };
  const catRow = (c) => { if (!cats.has(c)) cats.set(c, Object.assign(mkNewRow('No campaign recorded · ' + (atLbl('c', c) || 'No source')), { id: '~' + c, group: 'Other sources', sess: true, detail: atLbl('c', c) || '–' })); return cats.get(c); };
  const get = (c) => { if (!by.has(c)) by.set(c, Object.assign(mkNewRow(c), { code: c, id: c, cats: new Map(), web: false, ev: null })); return by.get(c); };
  Object.keys(LD).forEach((id) => {
    const a = LD[id];
    if (a.d2) { const r = get(a.d2); if (a.c === 'Webinar') r.web = true; r.cats.set(a.c || '', (r.cats.get(a.c || '') || 0) + 1); }
    if (!inW(a.cr)) return;
    const r = a.d2 ? get(a.d2) : catRow(a.c || '');
    lead.set(id, r); r.leads += 1;
    if (a.mq) { r.mqls += 1; if (a.sq) r.sql += 1; mkAdd(r.pumM, a.co || 'l' + id, a.pl || 0); }
  });
  Object.keys(DL).forEach((id) => {   /* each deal once, by id, credited to its primary lead's activity; Sales Pipeline deals only */
    const d = DL[id];
    if (d.pp !== 'default') return;
    if (!d.pl) { if (d.st === 'won' && inW(d.cd || d.cr)) { un.n += 1; un.amt += d.am || 0; } return; }
    const r = lead.get(d.pl);
    if (!r) return;
    if (!dealsBy.has(d.pl)) dealsBy.set(d.pl, []);
    dealsBy.get(d.pl).push(d);
    r.deals += 1;
    if (d.st === 'won') { r.won += 1; r.wonAmt += d.am || 0; mkAdd(r.pumW, d.co || 'd' + id, d.cp || 0); } else if (d.st === 'open') { r.openN += 1; r.pipe += d.am || 0; }
  });
  EV.forEach((e) => { get(e.slug).ev = e; });
  let undated = 0, outsideCost = 0;
  const keyOf = new Map([...by.keys()].map((c) => [actKey(c), c]));
  ITEMS.forEach((x) => {   /* Cost: monday items with Status Approved or Done (already filtered), in the period of the item's monday Start Date */
    if (!x.cost) return;
    if (!x.date) { undated += x.cost; return; }
    if (!inW(x.date)) { outsideCost += x.cost; return; }
    get(keyOf.get(actKey(x.code)) || x.code).cost += x.cost;
  });
  by.forEach((r) => { if (r.cost > 0) { r.cl = r.leads; r.cd = r.deals; r.cw = r.wonAmt; } });   /* costed activities only feed the cost ratios */
  const held = (e) => !!e && !!e.start && e.start <= today && e.start <= hi && (e.end || e.start) >= lo;   /* an event held in the period; a future one is not shown until it is held */
  const vis = (r) => r.leads || r.deals || r.cost || held(r.ev);
  const WS = webSeries(), used = new Set(), kids = new Map(), out = [];
  const topCat = (r) => { const c = [...r.cats.entries()].sort((a, b) => b[1] - a[1])[0]; return c ? c[0] : ''; };
  const sumRows = (rs, name) => { const t = Object.assign(mkNewRow(name), { cats: new Map() }); rs.forEach((r) => { ['leads', 'mqls', 'sql', 'deals', 'won', 'wonAmt', 'openN', 'pipe', 'cost', 'cl', 'cd', 'cw'].forEach((k) => { t[k] += r[k]; }); r.pumM.forEach((v, k) => mkAdd(t.pumM, k, v)); r.pumW.forEach((v, k) => mkAdd(t.pumW, k, v)); }); return t; };
  const attTxt = (att, regs) => L.n(att) + ' of ' + L.n(regs) + (regs ? ' (' + L.pct(att / regs) + ')' : '');
  WS.ser.forEach((g, nm) => {   /* a webinar series: its sessions, plus the older codes that are the series' own */
    const codes = g.sess.map((e) => e.slug).concat([...by.keys()].filter((c) => !WS.slugs.has(c) && WS.baseOf.get(c) === nm)), rs = codes.map((c) => get(c));
    codes.forEach((c) => used.add(c));
    const s = Object.assign(sumRows(rs, nm), { id: 'series:' + nm, group: 'Webinars', series: true, codes, regs: 0, att: 0 });
    rs.forEach((r) => { if (held(r.ev)) { s.regs += r.ev.regs || 0; s.att += r.ev.att || 0; } });
    s.detail = attTxt(s.att, s.regs);
    kids.set(s.id, rs.filter(vis).sort((a, b) => ((b.ev && b.ev.start) || '').localeCompare((a.ev && a.ev.start) || '') || b.leads - a.leads).map((r) => Object.assign(r, { name: mkShortName(codeName(r.code)), group: 'Webinars', sess: true, detail: held(r.ev) ? attTxt((r.ev && r.ev.att) || 0, (r.ev && r.ev.regs) || 0) : '–' })));
    if (rs.some(vis)) out.push(s);
  });
  by.forEach((r, c) => {
    if (used.has(c) || !vis(r)) return;
    const e = r.ev, web = !!(e && e.web) || r.web, g = e && !e.web ? 'Events' : (web ? 'Webinars' : 'Campaigns');
    r.name = mkShortName(codeName(c)); r.group = g;
    if (g === 'Events') { r.start = (e && e.start) || ''; r.end = e && e.end && e.end !== e.start ? e.end : ''; }
    r.detail = g === 'Events' ? (e.start ? e.start + (e.end && e.end !== e.start ? ' – ' + e.end : '') : '–') : g === 'Webinars' ? (held(e) ? attTxt((e && e.att) || 0, (e && e.regs) || 0) : '–') : (atLbl('c', topCat(r)) || '–');
    out.push(r);
  });
  out.forEach((r) => { if (!r.name) r.name = mkShortName(r.id); });
  const order = (a, b) => (b.wonAmt - a.wonAmt) || (b.leads - a.leads) || a.name.localeCompare(b.name);
  const groups = {}; MK_GROUPS.forEach((g) => { groups[g] = out.filter((r) => r.group === g).sort(order); });
  const grow = (g) => Object.assign(sumRows(groups[g], g), { group: g, n: groups[g].length });
  const catRows = [...cats.values()].sort((a, b) => b.leads - a.leads || a.name.localeCompare(b.name)), other = Object.assign(sumRows(catRows, 'Other sources'), { group: 'Other sources', id: '~other', series: true, name: 'Other sources (no campaign recorded)', detail: '', n: null });
  kids.set('~other', catRows);
  const rows = MK_GROUPS.map(grow).concat([other]);
  const tot = Object.assign(sumRows(rows, 'Total'), { n: groups.Events.length + groups.Webinars.length + groups.Campaigns.length });
  return { groups, kids, rows, tot, other, un, undated, outsideCost, acts: out, lead, dealsBy };
};
const mkCohort = (lo, hi) => {   /* the Summary's view of the same rows: Events, Webinars, Campaigns, Other sources and their total */
  const A = mkActRows(lo, hi);
  return { rows: A.rows, tot: A.tot, act: A.acts, un: A.un, undated: A.undated, outside: A.outsideCost, groups: A.groups, kids: A.kids };
};

const mkFyStart = () => { const t = ukd(new Date().toISOString()); return (+t.slice(5, 7) >= 10 ? t.slice(0, 4) : String(+t.slice(0, 4) - 1)) + '-10-01'; };
const mkGbp = (v) => '£' + L.n(Math.round(v));
const mkGbp2 = (v) => '£' + L.n(Math.round(v * 100) / 100);
/* display rules: a dash means no cost recorded and nothing else; cost but no MQLs says so; cost and nothing won is 0× */
const mkPerMql = (r) => (!r.cost ? '–' : r.mqls ? mkGbp2(r.cost / r.mqls) : 'no MQLs');
const mkRoi = (r) => (!r.cost || !r.cw ? '–' : (Math.round(r.cw / r.cost * 10) / 10) + '×');   /* Won value of the costed activities ÷ their Cost; a dash until there is both spend and won value */
const mkSqlPct = (r) => (r.mqls ? L.pct(r.sql / r.mqls) : 'no MQLs');
const mkSel = (c, chan) => (chan ? c.rows.find((r) => r.name === chan) || mkNewRow(chan) : c.tot);
const mkRange = () => { const w = mkWin(); return { w, lo: w.from0, hi: w.upto }; };
const mkMsDays = (a, b) => { const ms = []; for (let m = a.slice(0, 7); m <= b.slice(0, 7); m = L.shift(m, 1)) ms.push(m); ms.days = [a, b]; return ms; };
/* the change arrow, as on the other pages (a span in the small line, before its text); a dash when last year's same-day figure is under 50 */
const mkDeltaEl = (small, cur, prev) => {
  const sp = document.createElement('span');
  if (!prev || prev < 50) { sp.className = 'dl flat'; sp.textContent = '–'; small.title = 'Last year’s figure for the same number of days is under 50: too small to compare.'; }
  else { const n = Math.round((cur - prev) / prev * 100); sp.className = 'dl ' + (n === 0 ? 'flat' : n > 0 ? 'up' : 'down'); sp.textContent = (n > 0 ? '▲ ' : n < 0 ? '▼ ' : '') + Math.abs(n) + '%'; small.title = sp.textContent + ' vs the same number of days into the previous financial year (' + L.n(prev) + ').'; }
  small.prepend(sp, document.createTextNode(' · '));
};
/* a tile as on the other pages: label, value (several values go through L.dual: a number with its caption under it), small line; the definition is the hover text */
const mkTileEl = (parent, label, v, small, tip, o = {}) => {
  const t = document.createElement('div'); t.className = 'lx-tile'; t.innerHTML = '<span class="l"></span><b class="v"></b><span class="s"></span>';
  t.children[0].textContent = label;
  if (Array.isArray(v)) L.dual(t.children[1], ...v); else t.children[1].textContent = v;
  t.children[2].textContent = small;
  if (o.delta) mkDeltaEl(t.children[2], o.delta[0], o.delta[1]);
  const filtered = !!dash.params().chan;   /* the pill shows only while a channel filter is set; without one the note is in the tooltip */
  if (o.pill) { const b = document.createElement('span'); b.className = 'lx-at ' + (o.pill === 'Today' ? 'pill-live' : 'pill-period'); b.textContent = o.pill; b.title = o.pill === 'Today' ? 'Today, whatever the selected period' : 'The selected period'; t.children[0].appendChild(b); }
  if (o.badge && filtered) { const b = document.createElement('span'); b.className = 'lx-at pill-fixed'; b.textContent = o.badge; b.title = 'Ignores the channel filter'; t.children[0].appendChild(b); }
  if (tip) { t.dataset.tip = tip + (o.badge && !filtered ? ' Ignores a channel filter when one is set.' : ''); t.title = t.dataset.tip; }   /* the page's note for this tile reads data-tip */
  if (o.onClick) { t.style.cursor = 'pointer'; t.addEventListener('click', o.onClick); }
  if (o.itemClicks && t.querySelectorAll) t.querySelectorAll('.lx-dual .kv').forEach((kv, i) => { if (o.itemClicks[i]) { kv.style.cursor = 'pointer'; kv.title = 'List these leads'; kv.addEventListener('click', (e) => { e.stopPropagation(); o.itemClicks[i](); }); } });   /* one value of a multi-value tile can list its own leads */
  parent.appendChild(t); if (window.LXN) LXN.tile(t);
};
const mkPerLead = (r) => (!r.cost ? '–' : r.cl ? mkGbp2(r.cost / r.cl) : 'no leads');   /* Cost ÷ the leads of the costed activities */
const mkPerDeal = (r) => (!r.cost ? '–' : r.cd ? mkGbp2(r.cost / r.cd) : 'no deals');   /* Cost ÷ the deals of the costed activities */
/* the best channel (and the top activity): the most won to date, ties and an empty year by MQLs */
const mkBest = (list, won, mqls) => { const w = list.filter((r) => won(r) > 0), pool = w.length ? w : list.filter((r) => mqls(r) > 0); return { r: pool.slice().sort((a, b) => won(b) - won(a) || mqls(b) - mqls(a))[0] || null, byWon: w.length > 0 }; };

/* ---- lead stages, shared by the Summary tile, Lead progression, its drop-offs and the lead lists: one definition ----
   SQL = a call scheduled (the lead's SQL date) or a Sales Pipeline deal; Opportunity = a Sales Pipeline deal whose primary lead it is; Won = a won deal. Lost / disqualified = the lead is Disqualified, Unqualified or Lost,
   or (at Opportunity) every deal is lost. */
const MK_MQLP = 'lead-pipeline-id', MK_PROSP = '1654501563', MK_STRAT = '3996662008', MK_CLOSED = ['qualified', 'disqualified', 'unqualified', 're-engage'], MK_LOST = ['disqualified', 'unqualified', 'lost'];
const mkReach = (a, ds) => ({ sql: !!a.sq || ds.length > 0, opp: ds.length > 0, won: ds.some((d) => d.st === 'won') });
const mkDrop = (a, ds) => {   /* where an MQL lead stopped: [stage, 'still' | 'lost'], or null when it is Won */
  const r = mkReach(a, ds), lost = MK_LOST.includes(String(a.st || '').toLowerCase());
  if (!r.sql) return ['MQL', lost ? 'lost' : 'still'];
  if (!r.opp) return ['SQL', lost ? 'lost' : 'still'];
  if (!r.won) return ['Opportunity', ds.some((d) => d.st === 'open') ? 'still' : 'lost'];
  return null;
};
const mkIsOpen = (a) => a.cu === MK_MQLP && !MK_CLOSED.includes(String(a.st || '').toLowerCase());   /* an open MQL lead: in the MQL pipeline in an open stage today */
const mkOwnerName = (a) => (a.ow ? (((ATA().labels || {}).ow || {})[a.ow] || 'Owner ' + a.ow) : 'No owner');
const MK_STAGES = ['MQL', 'SQL', 'Opportunity', 'Won'];
const MK_PK = { act: 'ldact', fst: 'ldst', fdrop: 'lddrop', lst: 'ldlst', role: 'mkrole', grp: 'mkattr', src: 'mksrc', lab: 'mklab', ct: 'mkct', ch: 'mkch' };   /* the page parameters behind the lead-list filters; the last six are the ones the Operational blocks (and the MQL contacts table) already use, plus mkct / mkch for the converting touch and its channel */
const mkFilters = () => { const p = dash.params(), o = {}; Object.keys(MK_PK).forEach((k) => { o[k] = p[MK_PK[k]] || null; }); return o; };
const mkSet = (o) => dash.setParams(Object.fromEntries(Object.keys(o).map((k) => [MK_PK[k], o[k]])));
const mkResetAll = () => mkSet({ act: null, fst: null, fdrop: null, lst: null, role: null, grp: null, src: null, lab: null, ct: null, ch: null });
const mkPickX = (k) => (v) => { if (v === undefined || v === null || /^All other /.test(v)) return; mkSet({ [k]: dash.params()[MK_PK[k]] === v ? null : v }); };   /* a click on a chart row or slice: set it, a second click clears it */
const MK_LABN = { H: 'Hot', W: 'Warm', C: 'Cold' };
const mkDropWord = (stage, kind) => (kind === 'lost' ? (stage === 'Opportunity' ? 'all deals lost' : 'lost / disqualified') : kind === 'over30' ? 'still in stage over 30 days' : 'still ' + (stage === 'Opportunity' ? 'open' : 'in ' + stage));
/* when each lead entered its current stage (the Origination Leads by stage calculation): the stage date of the lead lists, else the day it was created */
const mkSinceMap = () => { const m = new Map(); [].concat(L.rows('lead_rows_a') || [], L.rows('lead_rows_b') || [], L.rows('prosp_leads') || [], L.rows('strat_leads') || []).forEach((r) => { if (r.since) m.set(String(r.id), r.since); }); return m; };
/* the leads behind the numbers: every lead created in the period (all pipelines); by default the MQL leads. An activity row shows all of its leads; a funnel stage or drop-off narrows to the MQL leads that reached or stopped there. */
const mkLeadList = (lo, hi, f) => {
  const LD = (ATA().leads) || {}, A = mkActRows(lo, hi), today = ukd(new Date().toISOString()), out = [], since = mkSinceMap();
  const jr = new Map(); if (f.role) { const rm = new Map((L.rows('mkt_mql') || []).map((c) => [String(c.id), c.role || 'No job role'])); [].concat(L.rows('mql_leads_a') || [], L.rows('mql_leads_b') || []).forEach((r) => jr.set(String(r.id), rm.get(String(r.cid)) || 'No job role')); }   /* the job role the Job role table counts: the standardised role of the lead's primary contact */
  const LB = L.rows('lead_labels') || {}, GR = (ATA().labels || {}).group || {};
  const passX = (id, a) => {   /* the filters from the Operational blocks: job role, lead source group / source, converting touch (and its channel), lead label */
    if (f.role && jr.get(id) !== f.role) return false;
    if (f.grp && (a.c ? (GR[a.c] || 'Other') : 'Unknown') !== f.grp) return false;
    if (f.src && (a.c ? atLbl('c', a.c) : 'Not recorded') !== f.src) return false;
    if (f.lab && (MK_LABN[LB[id]] || 'No label') !== f.lab) return false;
    if (f.ct && ctTxt(a) !== f.ct) return false;
    if (f.ch && ctTxt(a).split(' \u00B7 ')[0] !== f.ch) return false;
    return true;
  };
  const inRow = (id) => { const r = A.lead.get(id); if (!r) return false; if (MK_GROUPS.concat(['Other sources']).includes(f.act)) return r.group === f.act; if (f.act === '~other') return r.group === 'Other sources'; if (f.act.indexOf('series:') === 0) { const s = A.groups.Webinars.find((x) => x.id === f.act); return !!s && s.codes.includes(r.code); } return r.id === f.act; };
  Object.keys(LD).forEach((id) => {
    const a = LD[id], ds = A.dealsBy.get(id) || [];
    if (f.lst) { if (!mkIsOpen(a) || (f.lst === 'noowner' && a.ow) || (f.lst === 'open30' && !(a.cr && mkDays(a.cr, today) > 30))) return; }
    else {
      if (!a.cr || a.cr < lo || a.cr > hi) return;
      if (f.act && !inRow(id)) return;
      if (f.fst || f.fdrop) { if (!a.mq) return; const r = mkReach(a, ds); if (f.fst === 'SQL' && !r.sql) return; if (f.fst === 'Opportunity' && !r.opp) return; if (f.fst === 'Won' && !r.won) return; if (f.fdrop) { const d = mkDrop(a, ds), [fs, fk] = f.fdrop.split(':'); if (!d || d[0] !== fs) return; if (fk === 'over30') { if (d[1] !== 'still' || mkDays(since.get(id) || a.cr, today) <= 30) return; } else if (d[1] !== fk) return; } }
      else if (!f.act && !a.mq) return;
    }
    if (!passX(id, a)) return;
    const leaf = A.lead.get(id), won = ds.filter((d) => d.st === 'won');
    out.push({ id, a, nm: a.nm || '–', cn: a.cn || '–', cr: a.cr || '', group: leaf ? leaf.group : 'Other sources', actName: leaf ? (leaf.group === 'Other sources' ? 'No campaign recorded' : leaf.name) : '–', owner: mkOwnerName(a), st: a.st || '–', pum: a.pl || 0,
      deal: ds.length ? (won.length ? L.n(ds.length) + ' (' + L.n(won.length) + ' won)' : L.n(ds.length) + (ds.some((d) => d.st === 'open') ? ' open' : ' lost')) : '–', wonAmt: d3.sum(won, (d) => d.am || 0), dn: ds.length, age: a.cr ? mkDays(a.cr, today) : 0 });
  });
  return out.sort((x, y) => (x.cr < y.cr ? 1 : -1));
};
const mkFilterText = (f, lo, hi) => {
  const t = [];
  if (f.lst) t.push(f.lst === 'noowner' ? 'Open MQL leads with no owner' : f.lst === 'open30' ? 'Open MQL leads over 30 days' : 'Open MQL leads');
  if (f.act) t.push(f.act === '~other' ? 'Other sources' : f.act.indexOf('series:') === 0 ? f.act.slice(7) : MK_GROUPS.concat(['Other sources']).includes(f.act) ? f.act : mkShortName(codeName(f.act)));
  if (f.fst) t.push('reached ' + f.fst);
  if (f.fdrop) { const [s, k] = f.fdrop.split(':'); t.push('stopped at ' + s + ': ' + mkDropWord(s, k)); }
  ['role', 'grp', 'src', 'ct', 'ch', 'lab'].forEach((k) => { if (f[k]) t.push(f[k]); });
  return t;
};
/* the filter chips and Reset above a lead list, in the page's own pill style */
const mkChipsEl = (f) => {
  const row = document.createElement('p'); row.className = 'note'; row.id = 'mk-chips';
  const keys = [['lst', 'Open'], ['act', 'Activity'], ['fst', 'Stage'], ['fdrop', 'Drop-off'], ['role', 'Job role'], ['grp', 'Group'], ['src', 'Source'], ['ct', 'Converting activity'], ['ch', 'Channel'], ['lab', 'Label']].filter(([k]) => f[k]);
  if (!keys.length) { row.textContent = 'No filters'; return row; }
  keys.forEach(([k]) => { const b = document.createElement('span'); b.className = 'lx-at pill-fixed'; b.style.cursor = 'pointer'; b.style.marginRight = '6px'; const lab = mkFilterText({ [k]: f[k] })[0]; b.textContent = lab + ' ✕'; b.title = 'Remove this filter'; b.addEventListener('click', () => mkSet({ [k]: null })); row.appendChild(b); });
  const r = document.createElement('button'); r.type = 'button'; r.textContent = 'Reset'; r.className = 'lx-at pill-fixed'; r.style.cursor = 'pointer'; r.addEventListener('click', mkResetAll); row.appendChild(r);
  return row;
};
/* the lead list: the page's own table component; used by the Summary and by Operational (the same columns and the same filters) */
const mkLeadsCard = (el) => {
  el.replaceChildren();
  const { lo, hi } = mkRange(), f = mkFilters(), rows = mkLeadList(lo, hi, f), tx = mkFilterText(f, lo, hi);
  el.appendChild(mkChipsEl(f));
  const nn = document.createElement('p'); nn.className = 'note'; nn.id = 'mk-leads-count';
  nn.textContent = L.n(rows.length) + (tx.length ? (rows.length === 1 ? ' lead · ' : ' leads · ') + tx.join(' · ') : ' MQL leads created in the period');
  el.appendChild(nn);
  if (!rows.length) { const p = document.createElement('p'); p.className = 'lx-empty'; p.textContent = 'No leads for these filters'; el.appendChild(p); return; }
  const box = document.createElement('div'); el.appendChild(box);
  L.table(box, [{ h: 'Lead', w: 200, min: 120, f: (r) => r.nm, s: (r) => r.nm, link: (r) => L.hs('0-136', r.id) }, { h: 'Company', w: 180, min: 100, f: (r) => r.cn, s: (r) => r.cn }, { h: 'Created', f: (r) => r.cr || '–', s: (r) => r.cr },
    { h: 'Activity type', f: (r) => r.group, s: (r) => r.group }, { h: 'Activity', w: 200, min: 120, f: (r) => r.actName, s: (r) => r.actName }, { h: 'Owner', f: (r) => r.owner, s: (r) => r.owner }, { h: 'Stage now', f: (r) => r.st, s: (r) => r.st },
    { h: 'PuM', num: 1, f: (r) => (r.pum ? L.n(r.pum) : '–'), s: (r) => r.pum }, { h: 'Deal', f: (r) => r.deal, s: (r) => r.dn }, { h: 'Won value', num: 1, f: (r) => (r.wonAmt ? mkGbp(r.wonAmt) : '–'), s: (r) => r.wonAmt }], rows, {});
};
const mkGoOps = (group) => {
  if (group === 'Other sources') actOpen.add('~other');   /* the collapsed group opens */
  dash.setParams({ tab: 'mkt', vmkt: 'ops' });
  setTimeout(() => { const e = document.getElementById({ Events: 'tbl-act-events', Webinars: 'tbl-act-webinars', Campaigns: 'tbl-act-campaigns', 'Other sources': 'tbl-act-other' }[group]); if (e && e.scrollIntoView) e.scrollIntoView({ block: 'start' }); }, 400);
};
/* the ten channel / type colours are fixed by name (the classes mkch0..mkch9 carry the colours): the same name has the same colour in every pill on the page */
const MK_CHANNELS = ['Event', 'Email', 'Webinar', 'Website', 'Sales/Customer Success', 'Direct Meeting Link', 'Referrals', 'Paid Media', 'Import', 'Other'];
const mkChanCls = (nm) => { const k = String(nm || '').trim().toLowerCase(); let i = 9; if (/^events?$/.test(k)) i = 0; else if (/^email/.test(k)) i = 1; else if (/^webinars?$/.test(k)) i = 2; else if (/^website/.test(k)) i = 3; else if (/^sales/.test(k)) i = 4; else if (/^direct meeting/.test(k)) i = 5; else if (/^referral/.test(k)) i = 6; else if (/^paid media/.test(k)) i = 7; else if (/^import/.test(k)) i = 8; return 'mkch' + i; };
/* New / Engaged contacts narrowed by the source or job role filter: [[date, n]] from the same per-source / per-role series the Contacts by stage card uses (daily where stored, monthly before that);
   null when no such filter is set (the page's own series is used); empty when a source and a role are both set (not stored together) */
const mkNEpts = (key) => {
  const p = dash.params(), srcSel = p.mksrc || null, roleSel = p.mkrole || null, exIm = p.mkximp === 'on' && !srcSel;
  if (!(srcSel || roleSel || exIm)) return null;
  if (srcSel && roleSel) return [];
  const id = srcSel || exIm ? 'mkt_chan' : 'mkt_role', C = L.rows(id) || {}, Dd = L.rows(id + '_d') || {}, df = Dd.from || '9999-99-99', ok = (k) => (srcSel ? k === srcSel : roleSel ? k === roleSel : k !== 'Import'), out = [];
  const dm = df.slice(0, 7), inDm = new Map();
  (Dd[key] || []).forEach(([d, k, n]) => { if (!ok(k)) return; out.push([d, n]); if (d.slice(0, 7) === dm) inDm.set(k, (inDm.get(k) || 0) + n); });   /* the daily rows, from the day the daily series starts */
  (C[key] || []).forEach(([m, k, n]) => {   /* the monthly rows before it; in the month it starts, only what the daily rows do not already hold, so the total is the monthly one Contacts by stage uses */
    if (!ok(k) || m > dm) return;
    const left = m === dm ? n - (inDm.get(k) || 0) : n;
    if (left > 0) out.push([m + '-01', left]);
  });
  return out;
};
const mkActCols = (first, o = {}) => {
  const num = (h, f, f2, s, w) => ({ h, num: 1, f, f2, s, w, min: 44 });
  return [Object.assign({ h: first, w: o.w || 150, min: 90, f: (r) => r.name, s: (r) => r.name }, o.name || {}), ...(o.dates ? [{ h: 'Start date', w: 84, min: 70, f: (r) => (r.foot ? '' : r.start || '–'), s: (r) => r.start || '' }, { h: 'End date', w: 84, min: 70, f: (r) => (r.foot ? '' : r.end || '–'), s: (r) => r.end || '' }] : []),
    ...(o.detail ? [Object.assign({ h: o.detail, w: 110, min: 70, f: (r) => (r.foot ? '' : r.detail || '–'), s: (r) => r.detail || '' }, o.pillDetail ? { pill: (r) => !r.foot && !!r.detail && r.detail !== '–', pillCls: (r) => mkChanCls(r.detail) } : {})] : []),
    ...(o.count ? [num('Activities', (r) => (r.n === null || r.n === undefined ? '–' : L.n(r.n)), null, (r) => (r.n === null || r.n === undefined ? -1 : r.n), 62)] : []),
    num('Leads', (r) => L.n(r.leads), null, (r) => r.leads, 54), num('MQLs', (r) => L.n(r.mqls), (r) => L.n(mkOrgSum(r.pumM)) + ' PuM', (r) => r.mqls, 66), num('Deals', (r) => L.n(r.deals), null, (r) => r.deals, 54), num('Won', (r) => L.n(r.won), null, (r) => r.won, 50),
    num('Won value', (r) => mkGbp(r.wonAmt), (r) => L.n(mkOrgSum(r.pumW)) + ' PuM', (r) => r.wonAmt, 92), num('Open pipeline', (r) => mkGbp(r.pipe), null, (r) => r.pipe, 88), num('Cost', (r) => (r.cost ? mkGbp(r.cost) : '–'), null, (r) => r.cost, 62),
    num('Cost per lead', mkPerLead, null, (r) => (r.cost && r.cl ? r.cost / r.cl : -1), 68), num('Cost per deal', mkPerDeal, null, (r) => (r.cost && r.cd ? r.cost / r.cd : -1), 68), num('ROI', mkRoi, null, (r) => (r.cost && r.cw ? r.cw / r.cost : -1), 52)];
};
const mkRoiTitle = (box) => { if (box.querySelectorAll) box.querySelectorAll('th').forEach((th) => { if (/^ROI/.test(th.textContent)) th.title = 'Shown once there is both spend and won value.'; }); };   /* the ROI column's tooltip */
/* Spend vs return, the same figures on the Summary and on Operational: Spent | Won | ROI %, costed activities only (ROI % = (Won − Spent) ÷ Spent) */
const mkSpendTile = (el, cur, pill) => {
  const costed = cur.rows.filter((r) => r.cost > 0), spend = d3.sum(costed, (r) => r.cost), ret = d3.sum(costed, (r) => r.cw);
  mkTileEl(el, 'Spend vs return', spend ? [['Spent', mkGbp(spend)], ['Won', mkGbp(ret)], ['ROI', ret ? L.pct((ret - spend) / spend) : '–']] : 'No spend in period', spend ? 'Channels with a cost only' : (cur.undated ? mkGbp(cur.undated) + ' undated' : ''),
    'monday Cost on items with Status Approved or Done, placed in the period of the item’s monday Start Date and matched to activities by campaign code. Won is the won value of the same activities; ROI % = (Won − Spent) ÷ Spent, shown once there is both spend and won value. A cost with no Start Date is shown as undated and left out.', pill ? { pill } : {});
};

const mkDays = (a, b) => Math.max(0, Math.round((Date.parse(b + 'T00:00:00Z') - Date.parse(a + 'T00:00:00Z')) / 864e5));
/* the MQL leads created in the period by stage reached, and where the rest stopped (the same definitions as the lead lists) */
const mkStageCounts = (lo, hi) => {
  const LD = (ATA().leads) || {}, A = mkActRows(lo, hi), n = [0, 0, 0, 0], drop = { MQL: { still: 0, lost: 0 }, SQL: { still: 0, lost: 0 }, Opportunity: { still: 0, lost: 0 } }, ages = { MQL: [], SQL: [], Opportunity: [] }, since = mkSinceMap(), today = ukd(new Date().toISOString());
  let nd = 0, nw = 0;
  Object.keys(LD).forEach((id) => {
    const a = LD[id];
    if (!a.cr || a.cr < lo || a.cr > hi) return;
    const ds = A.dealsBy.get(id) || [], won = ds.filter((d) => d.st === 'won');
    if (!a.mq) { nd += ds.length; nw += won.length; return; }   /* deals on non-MQL leads: in the tiles and tables, not in this funnel */
    const r = mkReach(a, ds); n[0] += 1; if (r.sql) n[1] += 1; if (r.opp) n[2] += 1; if (r.won) n[3] += 1;
    const d = mkDrop(a, ds); if (d) { drop[d[0]][d[1]] += 1; if (d[1] === 'still') ages[d[0]].push(mkDays(since.get(id) || a.cr, today)); }   /* days in the current stage of the leads still in the stage */
  });
  return { n, drop, ages, nonMql: { deals: nd, won: nw } };
};
const mkDeltaTxt = (cur, prev) => { if (!prev || prev < 50) return '–'; const p = Math.round((cur - prev) / prev * 100); return (p > 0 ? '▲ ' : p < 0 ? '▼ ' : '') + Math.abs(p) + '%'; };
D('mks_row1', ['mkt_daily', 'lead_attr', 'deal_lead', 'act_events', 'mkt_activity', 'mql_leads_a', 'mql_leads_b'], (el) => {
  el.replaceChildren();
  const { w, lo, hi } = mkRange(), cur = mkCohort(lo, hi), st = mkStageCounts(lo, hi), lo2 = mkAddM(lo, -12), hi2 = mkAddM(hi, -12), prev = mkCohort(lo2, hi2), ms2 = mkMsDays(lo2, hi2);   /* the same number of days into the previous financial year */
  const nw = mkSum('new', w.got0), en = mkSum('engaged', w.got0), full = mkTgt(w.full), due = mkTgt(w.got), cls = (r) => (r >= 1 ? 'cv-good' : r >= 0.9 ? 'cv-mid' : 'cv-low cv-bad');
  mkTileEl(el, 'New contacts', L.n(nw), 'Contacts', 'Contacts that entered New in the selected period. The arrow compares with the same number of days into the previous financial year; a dash means last year’s figure is under 50.', { badge: '⊘ filter', delta: [nw, mkSum('new', ms2)] });
  mkTileEl(el, 'Engaged contacts', L.n(en), 'Contacts', 'Contacts that entered Engaged in the selected period. The arrow compares with the same number of days into the previous financial year; a dash means last year’s figure is under 50.', { badge: '⊘ filter', delta: [en, mkSum('engaged', ms2)] });
  const fy = w.from0 === mkFyStart() && full ? 'Of FY' : 'Of target', dueN = Math.round(due), pace = !full ? 'Targets show for periods inside this financial year' : (cur.tot.mqls >= dueN ? 'Ahead by ' + L.n(cur.tot.mqls - dueN) : 'Behind by ' + L.n(dueN - cur.tot.mqls)) + ' (' + L.n(dueN) + ' due by today)';
  mkTileEl(el, 'MQLs vs target', [['MQLs', L.n(cur.tot.mqls)]].concat(full ? [[fy, L.pct(cur.tot.mqls / full), due ? cls(cur.tot.mqls / due) : '']] : []), pace,
    L.n(mkOrgSum(cur.tot.pumM)) + ' PuM on these MQLs (each organisation counted once). MQL leads created in the selected period (started in the MQL pipeline or in it now) against the full-period target. Due by today is the target spread evenly over the days so far. The arrow compares with the same number of days into the previous financial year; a dash means last year’s figure is under 50.', { badge: '⊘ filter', delta: [cur.tot.mqls, prev.tot.mqls] });
  mkTileEl(el, 'SQLs', st.n[0] ? [['SQLs', L.n(st.n[1])], ['of MQLs', L.pct(st.n[1] / st.n[0])]] : 'no MQLs', 'Leads', 'MQL leads created in the selected period that reached SQL: a call scheduled (Discovery Call Scheduled, Completed or Qualified) or a Sales Pipeline deal. The same definition as Lead progression.');
});
D('mks_row2', ['lead_attr', 'deal_lead', 'act_events', 'mkt_activity'], (el) => {
  el.replaceChildren();
  const { lo, hi } = mkRange(), cur = mkCohort(lo, hi), s = cur.tot;
  mkTileEl(el, 'Open pipeline', mkGbp(s.pipe), L.n(s.openN) + ' open deals', 'Open deals today whose primary lead was created in the selected period. Sales Pipeline deals only (excludes Freemium conversions and renewals).');
  mkTileEl(el, 'Won to date', [['Won', mkGbp(s.wonAmt)], ['PuM', L.n(mkOrgSum(s.pumW))]], L.n(s.won) + ' deals', 'Value of deals won so far from leads created in the selected period. Will not match Sales, which shows deals closed in the period. Sales Pipeline deals only (excludes Freemium conversions and renewals); each deal is counted once, credited to its primary lead; PuM counts each organisation once.');
  mkSpendTile(el, cur);
  const best = mkBest(cur.rows.filter((r) => r.group !== 'Other sources'), (r) => r.wonAmt, (r) => r.mqls).r;   /* Events, Webinars or Campaigns: Other sources is not eligible */
  mkTileEl(el, 'Best channel', best ? [['Activity type', best.name], ['Won', mkGbp(best.wonAmt)], ['MQLs', L.n(best.mqls)]] : 'No MQLs', '',
    'The best of Events, Webinars and Campaigns by value won; with nothing won in the period, by MQLs. Ties go to the one with more MQLs. Other sources is not eligible.', { badge: '⊘ filter' });
});

/* Activity summary: Events, Webinars, Campaigns, Other sources and the Total, in the page's table component (L.table); the Total equals the tiles and the Operational activity cards. A row filters the lead list below;
   "Open in Operational" opens its card. */
D('mks_acts', ['lead_attr', 'deal_lead', 'act_events', 'mkt_activity'], (el) => {
  el.replaceChildren();
  const { lo, hi } = mkRange(), cur = mkCohort(lo, hi), sel = dash.params()[MK_PK.act], rows = cur.rows.map((r) => Object.assign({}, r, { name: r.group === 'Other sources' ? 'Other sources (no cost)' : r.name }));
  const top = mkBest(cur.act, (a) => a.wonAmt, (a) => a.mqls).r;
  const line = document.createElement('p'); line.className = 'note'; line.id = 'mks-top';
  line.textContent = top ? 'Top activity: ' + top.name + ' · ' + L.n(top.mqls) + ' MQLs · ' + mkGbp(top.wonAmt) + ' won' : 'No MQLs in this period';
  el.appendChild(line);
  const box = document.createElement('div'); el.appendChild(box);
  const cols = mkActCols('Activity type', { count: true });
  cols[0].f2 = (r) => (r.foot ? '' : 'Open in Operational →');
  L.table(box, cols, rows, { foot: Object.assign({}, cur.tot, { name: 'Total', foot: true, n: cur.tot.n }), sel: (r) => !r.foot && r.group === sel, onRow: (r) => { if (r.group) mkSet({ act: sel === r.group ? null : r.group }); } });
  mkRoiTitle(box);
  if (box.querySelectorAll) box.querySelectorAll('tbody tr').forEach((tr, i) => {   /* the small line under a row's name is the link to its Operational card */
    const sm = tr.cells && tr.cells[0] && tr.cells[0].querySelector('small'), r = rows[i];
    if (!sm || !r) return;
    const a = document.createElement('a'); a.href = '#'; a.textContent = sm.textContent; a.className = sm.className;
    a.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); mkGoOps(r.group); });
    sm.replaceWith(a);
  });
  const u = document.createElement('p'); u.className = 'note'; u.id = 'mks-outside';
  u.textContent = 'Unattributed won deals closed in period (no primary lead): ' + L.n(cur.un.n) + ' · ' + mkGbp(cur.un.amt);
  u.title = 'Won Sales Pipeline deals with no primary lead are in no row or total. Cost with no monday Start Date (' + mkGbp(cur.undated) + ' in all periods) is also outside the totals.';
  el.appendChild(u);
}, true);

/* Lead progression: the page's funnel, and under it the page's Leads by stage table (hbars): per stage the leads reached, the share that moved on, where the rest stopped (still in the stage, or lost / disqualified), the average days the
   still-in-stage leads have been in their stage and how many of them are over 30 days. A click on a stage, or on a number in Still in stage, Lost / disqualified or Over 30 days, filters the lead list. */
D('mks_prog', ['lead_attr', 'deal_lead', 'lead_rows_a', 'lead_rows_b', 'prosp_leads', 'strat_leads'], (el) => {
  const { lo, hi } = mkRange(), g = mkStageCounts(lo, hi), f = mkFilters(), pf = (v) => L.pct(v), mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
  const cols = MK_STAGES.map((nm, i) => ({ i, label: nm + ' ' + L.n(g.n[i]), full: nm, n: g.n[i], days: null, conv: i < 3 && g.n[i] ? g.n[i + 1] / g.n[i] : null, lost: null }));
  const pick = (i) => mkSet({ fst: f.fst === MK_STAGES[i] ? null : MK_STAGES[i], fdrop: null });
  drawFunnel(el, cols, { nodays: true, sqrt: true, lost: false, rateFmt: pf, aria: 'Lead progression from MQL to Won', empty: 'No MQL leads created in this period', onClick: pick, selected: (i) => f.fst === MK_STAGES[i] });
  const chips = el.querySelector && el.querySelector('.lx-fkey'); if (chips) chips.remove();   /* the funnel's chip legend is not used here */
});
/* Lead progression by stage: the page's own plain, sortable table (the component under "MQL to qualified stage velocity"), in its own card below the funnel */
D('mks_progtbl', ['lead_attr', 'deal_lead', 'lead_rows_a', 'lead_rows_b', 'prosp_leads', 'strat_leads'], (el) => {
  el.replaceChildren();
  const { lo, hi } = mkRange(), g = mkStageCounts(lo, hi), f = mkFilters(), pf = (v) => L.pct(v), mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
  const pick = (i) => mkSet({ fst: f.fst === MK_STAGES[i] ? null : MK_STAGES[i], fdrop: null });
  if (!g.n[0]) { const p = document.createElement('p'); p.className = 'lx-empty'; p.textContent = 'No MQL leads created in this period'; el.appendChild(p); return; }
  const days = (nm) => g.ages[nm] || [], num = (nm, k) => (nm === 'Won' ? null : k === 'still' ? g.drop[nm].still : k === 'lost' ? g.drop[nm].lost : days(nm).filter((x) => x > 30).length);
  const rows = MK_STAGES.map((nm, i) => ({ i, nm, n: g.n[i], share: g.n[i] / g.n[0], moved: i < 3 ? g.n[i + 1] : null, conv: i < 3 && g.n[i] ? g.n[i + 1] / g.n[i] : null, still: num(nm, 'still'), lost: num(nm, 'lost'), avg: nm === 'Won' || !days(nm).length ? null : mean(days(nm)), over: num(nm, 'over') }));
  const dash_ = '\u2013', cell = (v) => (v === null || v === undefined ? '' : L.n(v));
  const box = el;
  L.table(box, [{ h: 'Stage', w: 120, min: 80, f: (r) => r.nm, s: (r) => r.i }, { h: 'Reached', num: 1, f: (r) => L.n(r.n), s: (r) => r.n, f2: (r) => pf(r.share) },
    { h: 'Moved on', num: 1, f: (r) => (r.moved === null ? '' : L.n(r.moved)), f2: (r) => (r.conv === null ? '' : pf(r.conv)), s: (r) => (r.moved === null ? -1 : r.moved) },
    { h: 'Still in stage', num: 1, f: (r) => cell(r.still), s: (r) => (r.still === null ? -1 : r.still) }, { h: 'Lost / disqualified', num: 1, f: (r) => cell(r.lost), s: (r) => (r.lost === null ? -1 : r.lost) },
    { h: 'Avg days in stage', num: 1, f: (r) => (r.nm === 'Won' ? '' : r.avg === null ? dash_ : fdays(r.avg)), s: (r) => (r.avg === null ? -1 : r.avg) }, { h: 'Over 30 days', num: 1, f: (r) => (r.over === null ? '' : r.over ? L.n(r.over) : dash_), s: (r) => (r.over === null ? -1 : r.over) }],
  rows, { sel: (r) => f.fst === r.nm, onRow: (r) => pick(r.i) });
  if (box.addEventListener) {   /* a number in Still in stage, Lost / disqualified or Over 30 days lists those leads (the click is told apart by its column and its stage row) */
    if (box._mkcell) box.removeEventListener('click', box._mkcell, true);
    box._mkcell = (e) => {
      const td = e.target && e.target.closest ? e.target.closest('td') : null, tr = td && td.parentNode; if (!td || !tr || !tr.children) return;
      const ci = [...tr.children].indexOf(td), kind = { 3: 'still', 4: 'lost', 6: 'over30' }[ci], nm = tr.children[0] && tr.children[0].textContent.trim(), st = MK_STAGES.indexOf(nm);
      if (!kind || st < 0 || st > 2 || !/[1-9]/.test(td.textContent)) return;
      e.stopPropagation(); e.preventDefault(); const key = nm + ':' + kind, cur = mkFilters().fdrop; mkSet({ fdrop: cur === key ? null : key, fst: null });
    };
    box.addEventListener('click', box._mkcell, true);
  }
});
D('mks_leads', ['lead_attr', 'deal_lead', 'act_events', 'mkt_activity', 'mql_leads_a', 'mql_leads_b'], mkLeadsCard, true);

/* ---- Operational ---- */
D('mko_row1', ['mkt_daily', 'mkt_mql', 'lead_attr'], (el) => {
  el.replaceChildren();
  const { w, lo, hi } = mkRange(), LD = (ATA().leads) || {}, lo2 = mkAddM(lo, -12), hi2 = mkAddM(hi, -12), ms2 = mkMsDays(lo2, hi2), today = ukd(new Date().toISOString()), c = { m: 0, p: 0, s: 0 };
  Object.keys(LD).forEach((id) => { const a = LD[id]; if (!a.cr || a.cr < lo || a.cr > hi) return; const op = a.op || a.cu; if (op === MK_PROSP) c.p += 1; else if (op === MK_STRAT) c.s += 1; else c.m += 1; });   /* by the pipeline a lead started in */
  const en = mkSum('engaged', w.got0), ml = mkSum('mql', w.got0), now = (L.rows('mkt_mql') || []).filter((r) => r.st === 'Marketing Qualified Lead'), old30 = now.filter((r) => mkDays(r.mql, today) > 30).length;
  mkTileEl(el, 'Leads\u00A0created', [['MQL', L.n(c.m)], ['Prospecting', L.n(c.p)], ['Strategic', L.n(c.s)]], '', 'Leads created in the selected period, by the pipeline each started in (an MQL here is a lead that started in the MQL pipeline; a lead that moved in later is counted where it started).', { pill: 'Period' });   /* the non-breaking space keeps the page from turning this tile's figures into coloured blocks */
  mkTileEl(el, 'Engaged contacts', [['Engaged', L.n(en)], ['vs last FY', mkDeltaTxt(en, mkSum('engaged', ms2))]], '', 'Contacts that entered Engaged in the selected period, and the change on the same number of days into the previous financial year; a dash means last year’s figure is under 50.', { pill: 'Period' });
  mkTileEl(el, 'Contacts entered MQL', [['Entered MQL', L.n(ml)], ['of Engaged', en ? L.pct(ml / en) : '–']], '', 'Contacts that entered MQL in the selected period, and that number as a share of the contacts that entered Engaged in it.', { pill: 'Period' });
  mkTileEl(el, 'Contacts in MQL', [['In MQL', L.n(now.length)], ['over 30 days', L.n(old30)]], '', 'Contacts whose lifecycle stage is MQL today, and how many have been in it for more than 30 days.', { pill: 'Today' });
});
D('mko_row2', ['lead_attr', 'deal_lead', 'act_events', 'mkt_activity'], (el) => {
  el.replaceChildren();
  const { lo, hi } = mkRange(), LD = (ATA().leads) || {}, cur = mkCohort(lo, hi), f = mkFilters(), today = ukd(new Date().toISOString());
  const open = Object.keys(LD).filter((id) => mkIsOpen(LD[id])), over = open.filter((id) => LD[id].cr && mkDays(LD[id].cr, today) > 30).length, noOwner = open.filter((id) => !LD[id].ow).length;
  mkTileEl(el, 'Open MQL leads', [['open', L.n(open.length)], ['over 30 days', L.n(over)]], '', 'MQL leads in an open stage today (not Qualified, Disqualified or Re-engage); over 30 days is more than 30 days since the lead was created. Click to list them.', { pill: 'Today', onClick: () => mkSet({ lst: f.lst === 'open' ? null : 'open', act: null, fst: null, fdrop: null }), itemClicks: [null, () => mkSet({ lst: f.lst === 'open30' ? null : 'open30', act: null, fst: null, fdrop: null })] });
  mkTileEl(el, 'No owner', L.n(noOwner), 'Open MQL leads with no owner', 'Open MQL leads whose HubSpot lead owner is empty. Click to list them.', { pill: 'Today', onClick: () => mkSet({ lst: f.lst === 'noowner' ? null : 'noowner', act: null, fst: null, fdrop: null }) });
  mkTileEl(el, 'Activities run', [['Events', L.n(cur.groups.Events.length)], ['Webinars', L.n(cur.groups.Webinars.length)], ['Campaigns', L.n(cur.groups.Campaigns.length)]], '', 'Events held, webinars (a series counts once) and campaigns that brought in leads, deals or cost in the selected period; future events are not counted until they are held.', { pill: 'Period' });
  mkSpendTile(el, cur, 'Period');
});
/* the four activity cards: the same twelve columns; a row lists its leads in the lead list below; a webinar series and Other sources open to their rows */
const MK_DETAIL = { Events: 'Date', Webinars: 'Attended', Campaigns: 'Type', 'Other sources': 'Lead source' };
const mkActCard = (el, group) => {
  el.replaceChildren();
  const { lo, hi } = mkRange(), cur = mkActRows(lo, hi), sel = dash.params()[MK_PK.act], other = group === 'Other sources', kids = cur.kids;
  const top = other ? (cur.rows[3].leads || cur.rows[3].deals ? [cur.rows[3]] : []) : cur.groups[group];
  if (!top.length) { const p = document.createElement('p'); p.className = 'lx-empty'; p.textContent = 'Nothing in this Period'; el.appendChild(p); return; }
  const rows = [];
  top.forEach((it) => { rows.push(it); if (it.series && actOpen.has(it.id)) (kids.get(it.id) || []).forEach((k) => rows.push(k)); });
  const cols = mkActCols('Name', group === 'Events' ? { dates: true } : { detail: MK_DETAIL[group], pillDetail: group === 'Campaigns' });
  const nm = (r) => (group === 'Campaigns' ? String(r.name).replace(/^Email\s*-\s*/i, '') : r.name);   /* the Type column already says Email */
  cols[0].f = (r) => (r.foot ? r.name : r.sess ? '↳ ' + nm(r) : (r.series ? (actOpen.has(r.id) ? '▾ ' : '▸ ') : '') + nm(r));
  const tot = Object.assign({}, cur.rows.find((x) => x.group === group), { name: other ? 'Total' : 'Total (' + L.n(top.length) + ')', foot: true });
  L.table(el, cols, rows, { foot: tot, sel: (r) => !r.foot && r.id === sel, onRow: (r) => { if (r.foot) return; if (r.series) { if (actOpen.has(r.id)) actOpen.delete(r.id); else actOpen.add(r.id); } mkSet({ act: sel === r.id ? null : r.id, lst: null, fst: null, fdrop: null }); } });
  mkRoiTitle(el);
};
const MK_CARD_SRC = ['act_events', 'mkt_activity', 'lead_attr', 'deal_lead'];
D('tbl_act_events', MK_CARD_SRC, (el) => mkActCard(el, 'Events'), true);
D('tbl_act_webinars', MK_CARD_SRC, (el) => mkActCard(el, 'Webinars'), true);
D('tbl_act_campaigns', MK_CARD_SRC, (el) => mkActCard(el, 'Campaigns'), true);
D('tbl_act_other', MK_CARD_SRC, (el) => mkActCard(el, 'Other sources'), true);
D('mko_leads', ['lead_attr', 'deal_lead', 'act_events', 'mkt_activity', 'mql_leads_a', 'mql_leads_b'], mkLeadsCard, true);
/* Lead label: the MQL leads created in the period by their own HubSpot lead label (Hot, Warm, Cold, or No label): every MQL lead is in exactly one slice */
/* MQLs by converting activity: the Channel (the part before ' · ') as a coloured pill, the converting activity (the part after it), the MQL leads and their share; a click on a row lists its leads, a click on the pill lists the channel's leads */
D('mko_ct', ['mql_leads_a', 'mql_leads_b', 'lead_attr'], (el) => {
  const { lo, hi } = mkRange(), LD = (ATA().leads) || {}, f = mkFilters(), m = new Map();
  [].concat(L.rows('mql_leads_a') || [], L.rows('mql_leads_b') || []).filter((r) => r.created && r.created >= lo && r.created <= hi).forEach((r) => { const k = ctTxt(LD[String(r.id)] || {}); m.set(k, (m.get(k) || 0) + 1); });
  const tot = d3.sum([...m.values()]), rows = [...m].map(([k, v]) => { const i = k.indexOf(' \u00B7 '); return { k, v, ch: i < 0 ? k : k.slice(0, i), act: i < 0 ? '' : k.slice(i + 3) }; }).sort((a, b) => b.v - a.v || (a.k < b.k ? -1 : 1));
  if (!rows.length) { el.replaceChildren(); const p = document.createElement('p'); p.className = 'lx-empty'; p.textContent = 'Nothing for this selection'; el.appendChild(p); return; }
  L.table(el, [{ h: 'Converting activity', w: 170, min: 90, f: (r) => (r.foot ? r.k : r.act || '\u2013'), s: (r) => r.act }, { h: 'Channel', w: 130, min: 80, f: (r) => (r.foot ? '' : r.ch), s: (r) => r.ch, pill: (r) => !r.foot && r.ch !== '\u2013', pillCls: (r) => mkChanCls(r.ch) },
    { h: 'MQL leads', num: 1, f: (r) => L.n(r.v), s: (r) => r.v }, { h: 'Share', num: 1, f: (r) => (tot ? L.pct(r.v / tot) : '\u2013'), s: (r) => r.v }], rows,
  { sel: (r) => !r.foot && (r.k === f.ct || (!f.ct && r.ch === f.ch)), onRow: (r) => { if (!r.foot) mkSet({ ct: f.ct === r.k ? null : r.k, ch: null, lst: null }); }, foot: { k: 'Total (' + rows.length + ' activities)', v: tot, ch: '', act: '', foot: true } });
  if (el.addEventListener) {   /* the channel pill lists the whole channel */
    if (el._mkpill) el.removeEventListener('click', el._mkpill, true);
    el._mkpill = (e) => { const t = e.target; if (!t || !t.classList || !t.classList.contains('lx-srcpill')) return; e.stopPropagation(); e.preventDefault(); const c = mkFilters().ch; mkSet({ ch: c === t.textContent ? null : t.textContent, ct: null, lst: null }); };
    el.addEventListener('click', el._mkpill, true);
  }
}, true);
D('mko_lab', ['lead_attr', 'lead_labels'], (el) => {
  const { lo, hi } = mkRange(), LD = (ATA().leads) || {}, LB = L.rows('lead_labels') || {}, m = new Map();
  Object.keys(LD).forEach((id) => { const a = LD[id]; if (!a.mq || !a.cr || a.cr < lo || a.cr > hi) return; const k = { H: 'Hot', W: 'Warm', C: 'Cold' }[LB[id]] || 'No label'; m.set(k, (m.get(k) || 0) + 1); });
  L.donut(el, ['Hot', 'Warm', 'Cold', 'No label'].filter((k) => m.get(k)).map((k) => ({ key: k, label: k, v: m.get(k) })), { fmt: L.n, name: 'MQL leads', centre: 'MQL leads', aria: 'Lead label of the MQL leads created in the period', onClick: mkPickX('lab'), selected: mkFilters().lab });
}, true);
