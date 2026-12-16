/*ATTR-MKS2*/
/* Marketing Summary, brief v1 (PR 2): every figure is worked out here from HubSpot data (lead_attr, deal_lead, act_events); monday gives Cost only.
   Lead cohort = leads created in the selected period in the MQL or Prospecting pipeline (now or when created). */
const MK_MQL = 'lead-pipeline-id', MK_PRO = '1654501563';
const mkAdd = (m, k, v) => { if (!m.has(k) || m.get(k) < v) m.set(k, v); };   /* an organisation is counted once: its largest PuM */
const mkOrgSum = (m) => { let s = 0; m.forEach((v) => { s += v; }); return s; };
const mkNewRow = (name) => ({ name, leads: 0, mqls: 0, sql: 0, pumM: new Map(), deals: 0, won: 0, wonAmt: 0, openN: 0, pipe: 0, pumW: new Map(), cost: 0, cl: 0, cd: 0, cw: 0 });   /* cl, cd, cw: the leads, deals and won value of the activities that have a cost: Cost per lead, Cost per deal and ROI use these only */

/* ---- the activities: one set of rows behind the Summary's Activity summary and the three Operational tables (same rules, same period) ----
   A lead counts when it was created in the period in the MQL or Prospecting pipeline (now or when created); a Sales Pipeline deal is credited once, to its primary lead; PuM once per organisation. An activity is a
   campaign code (Lead Source Detail 2): an Event if HubSpot has a marketing event for it, a Webinar if that event is a webinar (or its leads came from the Webinar source), else a Campaign. Leads with no code are Other sources. */
const MK_GROUPS = ['Events', 'Webinars', 'Campaigns'];
const mkShortName = (n) => String(n || '').split('|').pop().trim();   /* the event name without a HubSpot category prefix ("Event | Industry Event | ...") */
const mkActRows = (lo, hi) => {
  const LD = (ATA().leads) || {}, DL = (L.rows('deal_lead') || {}).deals || {}, EV = (L.rows('act_events') || {}).events || [], ITEMS = (L.rows('mkt_activity') || {}).items || [];
  const today = ukd(new Date().toISOString()), inW = (d) => !!d && d >= lo && d <= hi, inCohort = (a) => a.op === MK_MQL || a.op === MK_PRO || a.cu === MK_MQL || a.cu === MK_PRO;
  const by = new Map(), cats = new Map(), lead = new Map(), un = { n: 0, amt: 0 };
  const catRow = (c) => { if (!cats.has(c)) cats.set(c, Object.assign(mkNewRow('No campaign recorded · ' + (atLbl('c', c) || 'No source')), { id: '~' + c, group: 'Other sources', sess: true, detail: atLbl('c', c) || '–' })); return cats.get(c); };
  const get = (c) => { if (!by.has(c)) by.set(c, Object.assign(mkNewRow(c), { code: c, id: c, cats: new Map(), web: false, ev: null })); return by.get(c); };
  Object.keys(LD).forEach((id) => {
    const a = LD[id];
    if (a.d2) { const r = get(a.d2); if (a.c === 'Webinar') r.web = true; r.cats.set(a.c || '', (r.cats.get(a.c || '') || 0) + 1); }
    if (!inCohort(a) || !inW(a.cr)) return;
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
  return { groups, kids, rows, tot, other, un, undated, outsideCost, acts: out };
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
const mkRoi = (r) => (!r.cost ? '–' : (Math.round(r.cw / r.cost * 10) / 10) + '×');   /* Won value of the costed activities ÷ their Cost */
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
  if (o.badge && filtered) { const b = document.createElement('span'); b.className = 'lx-at pill-fixed'; b.textContent = o.badge; b.title = 'Ignores the channel filter'; t.children[0].appendChild(b); }
  if (tip) t.title = tip + (o.badge && !filtered ? ' Ignores a channel filter when one is set.' : '');
  parent.appendChild(t); if (window.LXN) LXN.tile(t);
};
const mkPerLead = (r) => (!r.cost ? '–' : r.cl ? mkGbp2(r.cost / r.cl) : 'no leads');   /* Cost ÷ the leads of the costed activities */
const mkPerDeal = (r) => (!r.cost ? '–' : r.cd ? mkGbp2(r.cost / r.cd) : 'no deals');   /* Cost ÷ the deals of the costed activities */
/* the best channel (and the top activity): the most won to date, ties and an empty year by MQLs */
const mkBest = (list, won, mqls) => { const w = list.filter((r) => won(r) > 0), pool = w.length ? w : list.filter((r) => mqls(r) > 0); return { r: pool.slice().sort((a, b) => won(b) - won(a) || mqls(b) - mqls(a))[0] || null, byWon: w.length > 0 }; };
D('mks_row1', ['mkt_daily', 'lead_attr', 'deal_lead', 'act_events', 'mkt_activity', 'mql_leads_a', 'mql_leads_b'], (el) => {
  el.replaceChildren();
  const { w, lo, hi } = mkRange(), cur = mkCohort(lo, hi), p = dash.params(), s = mkSel(cur, p.chan);
  const lo2 = mkAddM(lo, -12), hi2 = mkAddM(hi, -12), prev = mkCohort(lo2, hi2), ms2 = mkMsDays(lo2, hi2);   /* the same number of days into the previous financial year */
  const nw = mkSum('new', w.got0), en = mkSum('engaged', w.got0), full = mkTgt(w.full), due = mkTgt(w.got), cls = (r) => (r >= 1 ? 'cv-good' : r >= 0.9 ? 'cv-mid' : 'cv-low cv-bad');
  mkTileEl(el, 'New contacts', L.n(nw), 'Contacts', 'Contacts that entered New in the selected period. The arrow compares with the same number of days into the previous financial year; a dash means last year’s figure is under 50.', { badge: '⊘ filter', delta: [nw, mkSum('new', ms2)] });
  mkTileEl(el, 'Engaged contacts', L.n(en), 'Contacts', 'Contacts that entered Engaged in the selected period. The arrow compares with the same number of days into the previous financial year; a dash means last year’s figure is under 50.', { badge: '⊘ filter', delta: [en, mkSum('engaged', ms2)] });
  const fy = w.from0 === mkFyStart() && full ? 'Of FY' : 'Of target', dueN = Math.round(due), pace = !full ? 'Targets show for periods inside this financial year' : (cur.tot.mqls >= dueN ? 'Ahead by ' + L.n(cur.tot.mqls - dueN) : 'Behind by ' + L.n(dueN - cur.tot.mqls)) + ' (' + L.n(dueN) + ' due by today)';
  mkTileEl(el, 'MQLs vs target', [['MQLs', L.n(cur.tot.mqls)]].concat(full ? [[fy, L.pct(cur.tot.mqls / full), due ? cls(cur.tot.mqls / due) : '']] : []), pace,
    L.n(mkOrgSum(cur.tot.pumM)) + ' PuM on these MQLs (each organisation counted once). MQL leads created in the selected period (started in the MQL pipeline or in it now) against the full-period target. Due by today is the target spread evenly over the days so far. PuM counts each organisation once. The arrow compares with the same number of days into the previous financial year; a dash means last year’s figure is under 50.', { badge: '⊘ filter', delta: [cur.tot.mqls, prev.tot.mqls] });
  mkTileEl(el, 'MQL → SQL', s.mqls ? L.pct(s.sql / s.mqls) : 'no MQLs', 'Leads', 'MQLs that reached SQL (call scheduled or later) divided by the MQLs, for leads created in the selected period.');
});
D('mks_row2', ['lead_attr', 'deal_lead', 'act_events', 'mkt_activity'], (el) => {
  el.replaceChildren();
  const { lo, hi } = mkRange(), cur = mkCohort(lo, hi), sel = dash.params().chan, s = mkSel(cur, sel);
  const costed = (sel ? [s] : cur.rows).filter((r) => r.cost > 0), spend = d3.sum(costed, (r) => r.cost), ret = d3.sum(costed, (r) => r.cw);   /* the return is the won value of the costed activities only */
  mkTileEl(el, 'Open pipeline', mkGbp(s.pipe), L.n(s.openN) + ' open deals', 'Open deals today whose primary lead was created in the selected period. Sales Pipeline deals only (excludes Freemium conversions and renewals).');
  mkTileEl(el, 'Won to date', [['Won', mkGbp(s.wonAmt)], ['PuM', L.n(mkOrgSum(s.pumW))]], L.n(s.won) + ' deals', 'Value of deals won so far from leads created in the selected period. Will not match Sales, which shows deals closed in the period. Sales Pipeline deals only (excludes Freemium conversions and renewals); each deal is counted once, credited to its primary lead; PuM counts each organisation once.');
  mkTileEl(el, 'Spend vs return', spend ? [['Spent', mkGbp(spend)], ['Won', mkGbp(ret)]] : 'No spend in period', spend ? mkGbp2(ret / spend) + ' back per £1 · channels with a cost only' : (cur.undated ? mkGbp(cur.undated) + ' undated' : ''),
    'monday Cost on items with Status Approved or Done, placed in the period of the item’s monday Start Date and matched to activities by campaign code. The return is Won to date from the same activities. A cost with no Start Date is shown as undated and left out.');
  const best = mkBest(cur.rows.filter((r) => r.group !== 'Other sources'), (r) => r.wonAmt, (r) => r.mqls).r;   /* Events, Webinars or Campaigns: Other sources is not eligible */
  mkTileEl(el, 'Best channel', best ? best.name : 'No MQLs', best ? (best.wonAmt > 0 ? mkGbp(best.wonAmt) + ' won · ' + L.n(best.mqls) + ' MQLs · by value won' : L.n(best.mqls) + ' MQLs · by MQLs') : '',
    'The best of Events, Webinars and Campaigns: the most Won to date; with nothing won in the period, the most MQLs. Ties go to the one with more MQLs. Other sources is not eligible.', { badge: '⊘ filter' });
});

/* Activity summary: Events, Webinars, Campaigns, Other sources and the Total, in the page's table component (L.table); the Total is the three Operational tables plus Other sources and equals the tiles. A row opens its table on Operational. */
const mkGoOps = (group) => {
  if (group === 'Other sources') actOpen.add('~other');   /* the collapsed group opens */
  dash.setParams({ tab: 'mkt', vmkt: 'ops' });
  setTimeout(() => { const e = document.getElementById('tbl-activity-' + String(group).toLowerCase().replace(/ /g, '-')); if (e && e.scrollIntoView) e.scrollIntoView({ block: 'start' }); }, 400);
};
const mkActCols = (first, o = {}) => {
  const num = (h, f, f2, s) => ({ h, num: 1, f, f2, s });
  return [Object.assign({ h: first, w: o.w || 220, min: 140, f: (r) => r.name, s: (r) => r.name }, o.name || {}), ...(o.detail ? [{ h: 'Detail', w: 150, f: (r) => (r.foot ? '' : r.detail || '–'), s: (r) => r.detail || '' }] : []),
    ...(o.count ? [num('Activities', (r) => (r.n === null || r.n === undefined ? '–' : L.n(r.n)), null, (r) => (r.n === null || r.n === undefined ? -1 : r.n))] : []),
    num('Leads', (r) => L.n(r.leads), null, (r) => r.leads), num('MQLs', (r) => L.n(r.mqls), (r) => L.n(mkOrgSum(r.pumM)) + ' PuM', (r) => r.mqls), num('Deals', (r) => L.n(r.deals), null, (r) => r.deals), num('Won', (r) => L.n(r.won), null, (r) => r.won),
    num('Won value', (r) => mkGbp(r.wonAmt), (r) => L.n(mkOrgSum(r.pumW)) + ' PuM', (r) => r.wonAmt), num('Open pipeline', (r) => mkGbp(r.pipe), null, (r) => r.pipe), num('Cost', (r) => (r.cost ? mkGbp(r.cost) : '–'), null, (r) => r.cost),
    num('Cost per lead', mkPerLead, null, (r) => (r.cost && r.cl ? r.cost / r.cl : -1)), num('Cost per deal', mkPerDeal, null, (r) => (r.cost && r.cd ? r.cost / r.cd : -1)), num('ROI', mkRoi, null, (r) => (r.cost ? r.cw / r.cost : -1))];
};
D('mks_acts', ['lead_attr', 'deal_lead', 'act_events', 'mkt_activity'], (el) => {
  el.replaceChildren();
  const { lo, hi } = mkRange(), cur = mkCohort(lo, hi), rows = cur.rows.map((r) => Object.assign({}, r, { name: r.group === 'Other sources' ? 'Other sources (no cost)' : r.name }));
  const top = mkBest(cur.act, (a) => a.wonAmt, (a) => a.mqls).r;
  const line = document.createElement('p'); line.className = 'note'; line.id = 'mks-top';
  line.textContent = top ? 'Top activity: ' + top.name + ' · ' + L.n(top.mqls) + ' MQLs · ' + mkGbp(top.wonAmt) + ' won' : 'No MQLs in this period';
  el.appendChild(line);
  const box = document.createElement('div'); el.appendChild(box);
  const cols = mkActCols('Activity type', { count: true });
  L.table(box, cols, rows, { foot: Object.assign({}, cur.tot, { name: 'Total', foot: true, n: cur.tot.n }), onRow: (r) => { if (r.group) mkGoOps(r.group); } });
  const u = document.createElement('p'); u.className = 'note'; u.id = 'mks-outside';
  u.textContent = 'Unattributed won deals closed in period (no primary lead): ' + L.n(cur.un.n) + ' · ' + mkGbp(cur.un.amt);
  u.title = 'Won Sales Pipeline deals with no primary lead are in no row or total. Cost with no monday Start Date (' + mkGbp(cur.undated) + ' in all periods) is also outside the totals.';
  el.appendChild(u);
}, true);
/* Lead progression: MQL → SQL → Opportunity → Won for the MQL leads created in the period, in the page's own funnel component. A lead with a deal counts as having reached SQL. */
const mkDays = (a, b) => Math.max(0, Math.round((Date.parse(b + 'T00:00:00Z') - Date.parse(a + 'T00:00:00Z')) / 864e5));
const mkProgress = (lo, hi) => {
  const LD = (ATA().leads) || {}, DL = (L.rows('deal_lead') || {}).deals || {}, deals = new Map();
  Object.keys(DL).forEach((id) => { const d = DL[id]; if (d.pp === 'default' && d.pl) { if (!deals.has(d.pl)) deals.set(d.pl, []); deals.get(d.pl).push(d); } });
  const inW = (d) => !!d && d >= lo && d <= hi;
  let n1 = 0, n2 = 0, n3 = 0, n4 = 0, nd = 0, nw = 0;
  Object.keys(LD).forEach((id) => {
    const a = LD[id];
    if (!(a.op === MK_MQL || a.op === MK_PRO || a.cu === MK_MQL || a.cu === MK_PRO) || !inW(a.cr)) return;
    const ds = deals.get(id) || [], won = ds.filter((d) => d.st === 'won');
    if (!a.mq) { nd += ds.length; nw += won.length; return; }   /* deals on non-MQL cohort leads: in the tiles and table, not in this funnel */
    n1 += 1;
    if (a.sq || ds.length) n2 += 1;
    if (ds.length) n3 += 1;
    if (won.length) n4 += 1;
  });
  return { n: [n1, n2, n3, n4], nonMql: { deals: nd, won: nw } };
};
D('mks_prog', ['lead_attr', 'deal_lead'], (el) => {
  const { lo, hi } = mkRange(), g = mkProgress(lo, hi), names = ['MQL', 'SQL', 'Opportunity', 'Won'], pf = (v) => L.pct(v);
  const cols = names.map((nm, i) => ({ i, label: nm, full: nm, n: g.n[i], days: null, conv: i < 3 && g.n[i] ? g.n[i + 1] / g.n[i] : null, sub: i ? (g.n[0] ? pf(g.n[i] / g.n[0]) + ' of MQL' : '') : '', lost: null }));
  drawFunnel(el, cols, { nodays: true, sqrt: true, lost: false, rateFmt: pf, aria: 'Lead progression from MQL to Won', empty: 'No MQL leads created in this period' });
  const nm = g.nonMql, note = document.createElement('p'); note.className = 'note'; note.id = 'mks-nonmql';
  note.textContent = nm.deals ? 'Tiles and table also include ' + L.n(nm.deals) + ' deal' + (nm.deals === 1 ? '' : 's') + ' (' + L.n(nm.won) + ' won) from non-MQL leads.' : 'No deals from non-MQL leads in this period.';
  el.appendChild(note);
});
/* Contacts needed, second line: the MQLs still needed this financial year (the full-year target less the MQL leads created so far) and the contacts needed each month for the rest of it, at the page's
   last-12-months rates; drawn under the existing Contacts needed bars. */
D('mks_cap', ['mkt_daily', 'mkt_cohort', 'lead_attr', 'deal_lead', 'act_events', 'mkt_activity'], (el) => {
  el.replaceChildren();
  const today = ukd(new Date().toISOString()), fy0 = mkFyStart(), months = [];
  for (let m = fy0.slice(0, 7); m <= (+fy0.slice(0, 4) + 1) + '-09'; m = L.shift(m, 1)) months.push(m);
  const T = d3.sum(months, (m) => L.mqlTarget(m) || 0), got = mkCohort(fy0, today).tot.mqls, R = Math.max(0, T - got), left = months.filter((m) => m >= today.slice(0, 7)).length || 1;
  const rt = mkRates(), nE = rt.rEM ? R / rt.rEM : null, nN = nE !== null && rt.rNE ? nE / rt.rNE : null;
  el.title = 'MQLs still needed this FY = the full-year target less the MQL leads created so far this financial year. Contacts needed per month = the New contacts that would produce them at the Engaged → MQL (' + L.pct(rt.rEM) + ') and New → Engaged (' + L.pct(rt.rNE) + ') rates of the last 12 months of new contacts (deliverable only), divided by the months left, this one included (' + L.n(left) + ').';
  L.dual(el, ['MQLs still needed this FY', L.n(Math.ceil(R))], ['Contacts needed per month (rest of FY)', nN === null ? '–' : L.n(Math.ceil(nN / left))]);
});
D('mks_asof', ['lead_attr'], (el) => { el.textContent = 'As of ' + new Date().toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Europe/London' }); });


/* Operational: the Events, Webinars and Campaigns tables (same twelve columns in each); a row opens its leads below; a webinar series opens to its sessions. */
D('tbl_activity', ['act_events', 'mkt_activity', 'lead_attr', 'deal_lead', 'mql_leads_a', 'mql_leads_b', 'prosp_leads'], (el) => {
  const A = L.rows('mkt_activity') || {};
  const draw = () => {
    el.replaceChildren();
    const { lo, hi } = mkRange(), cur = mkActRows(lo, hi), kids = cur.kids;
    const nn = document.createElement('div'); nn.className = 'note';
    nn.textContent = 'Calculated by Atlas from HubSpot leads, deals and marketing events. Cost is from the monday ROI board' + (A.asof ? ' (as of ' + A.asof.slice(0, 10) + ')' : '') + ' and is the only figure taken from it.';
    el.appendChild(nn);
    if (!cur.acts.length) { const p = document.createElement('p'); p.className = 'lx-empty'; p.textContent = 'Nothing in this Period'; el.appendChild(p); return; }
    const tn = document.createElement('div'); tn.className = 'note'; tn.id = 'tbl-activity-total';
    tn.textContent = 'All sections: ' + L.n(cur.tot.leads) + ' leads, ' + L.n(cur.tot.mqls) + ' MQLs, ' + L.n(cur.tot.deals) + ' deals, ' + L.n(cur.tot.won) + ' won, with Other sources (leads with no event, webinar or campaign): the Summary total for this Period.';
    el.appendChild(tn);
    MK_GROUPS.concat(['Other sources']).forEach((g) => {
      const other = g === 'Other sources', top = other ? (cur.rows[3].leads || cur.rows[3].deals ? [cur.rows[3]] : []) : cur.groups[g];
      if (!top.length) return;
      const rows = [];
      top.forEach((it) => { rows.push(it); if (it.series && actOpen.has(it.id)) (kids.get(it.id) || []).forEach((k) => rows.push(k)); });
      const h = document.createElement('h4'); h.textContent = other ? 'Other sources (no campaign recorded)' : g; el.appendChild(h);
      const box = document.createElement('div'); box.id = 'tbl-activity-' + g.toLowerCase().replace(/ /g, '-'); el.appendChild(box);
      const cols = mkActCols('Name', { detail: true });
      cols[0].f = (r) => (r.foot ? r.name : r.sess ? '↳ ' + r.name : (r.series ? (actOpen.has(r.id) ? '▾ ' : '▸ ') : '') + r.name);
      const tot = Object.assign({}, cur.rows.find((x) => x.group === g), { name: other ? 'Total' : 'Total (' + L.n(top.length) + ')', foot: true });
      L.table(box, cols, rows, { foot: tot, sel: (r) => !r.foot && r.id === actSel, onRow: (r) => { if (r.foot) return; if (r.series) { if (actOpen.has(r.id)) actOpen.delete(r.id); else actOpen.add(r.id); } actSel = r.id !== actSel ? r.id : null; draw(); } });
    });
    if (actSel) {
      const LD = ATA().leads || {}, sr = cur.groups.Webinars.find((x) => x.id === actSel && x.series), set = sr ? new Set(sr.codes) : null;
      const ids = Object.keys(LD).filter((i) => { const a = LD[i]; return (a.op === MK_MQL || a.op === MK_PRO || a.cu === MK_MQL || a.cu === MK_PRO) && !!a.cr && a.cr >= lo && a.cr <= hi && (actSel.charAt(0) === '~' ? !a.d2 && (actSel === '~other' || (a.c || '') === actSel.slice(1)) : (set ? set.has(a.d2) : a.d2 === actSel)); });
      const nm = new Map([].concat(L.rows('mql_leads_a') || [], L.rows('mql_leads_b') || [], L.rows('prosp_leads') || []).map((r) => [String(r.id), r]));
      const rows = ids.map((i) => Object.assign({ id: i }, nm.get(i) || {}, LD[i])).sort((a, b) => ((a.created || a.cr || '') < (b.created || b.cr || '') ? 1 : -1));
      const h = document.createElement('h4'); h.textContent = 'Leads from ' + (sr ? sr.name : actSel === '~other' ? 'Other sources (no campaign recorded)' : actSel.charAt(0) === '~' ? 'No campaign recorded · ' + (atLbl('c', actSel.slice(1)) || 'No source') : mkShortName(codeName(actSel))) + ' (' + L.n(rows.length) + ')'; el.appendChild(h);
      const box = document.createElement('div'); box.id = 'tbl-activity-leads'; el.appendChild(box);
      L.table(box, [{ h: 'Lead', f: (r) => r.n || r.name || '–', link: (r) => L.hs('0-136', r.id) }, { h: 'Created', f: (r) => r.created || r.cr || '–', s: (r) => r.created || r.cr || '' }, { h: 'Source', f: (r) => atLbl('c', r.c) }, { h: 'Source detail', f: (r) => atLbl('d1', r.d1) },
        { h: 'Converting touch', f: (r) => atLbl('ct', r.ct) }, { h: 'Stage now', f: (r) => r.stage || '–' }], rows, {});
    }
  };
  draw();
}, true);
