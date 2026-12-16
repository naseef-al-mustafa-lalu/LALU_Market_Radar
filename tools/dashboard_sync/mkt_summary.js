/*ATTR-MKS1*/
/* Marketing Summary, brief v1 (PR 2): every figure is worked out here from HubSpot data (lead_attr, deal_lead, act_events); monday gives Cost only.
   Lead cohort = leads created in the selected period in the MQL or Prospecting pipeline (now or when created). */
const MK_MQL = 'lead-pipeline-id', MK_PRO = '1654501563', MK_UNK = 'Unknown (should be 0)', MK_NOLEADS = 'Cost with no leads yet';
const MK_CHAN = [['Events', ['Event']], ['Email', ['Email Marketing']], ['Webinars', ['Webinar']], ['Website', ['Direct Traffic', 'Organic']], ['Outbound and sales-led', ['Import', 'Oscar API', 'Sales', 'Meeting Link']],
  ['Paid media (incl. Cardiff leaflet)', ['Paid Media']], ['Other (referrals)', ['Referrals', 'Other', 'Workflow']]];
const mkChanOf = (c) => { const h = MK_CHAN.find((x) => x[1].includes(c)); return h ? h[0] : MK_UNK; };
const mkAdd = (m, k, v) => { if (!m.has(k) || m.get(k) < v) m.set(k, v); };   /* an organisation is counted once: its largest PuM */
const mkOrgSum = (m) => { let s = 0; m.forEach((v) => { s += v; }); return s; };
const mkNewRow = (name) => ({ name, leads: 0, mqls: 0, sql: 0, pumM: new Map(), deals: 0, won: 0, wonAmt: 0, openN: 0, pipe: 0, pumW: new Map(), cost: 0 });
const mkCohort = (lo, hi) => {
  const LD = (ATA().leads) || {}, DL = (L.rows('deal_lead') || {}).deals || {}, EV = (L.rows('act_events') || {}).events || [], ITEMS = (L.rows('mkt_activity') || {}).items || [];
  const rows = new Map(MK_CHAN.map((x) => x[0]).concat([MK_UNK, MK_NOLEADS]).map((n) => [n, mkNewRow(n)])), tot = mkNewRow('Total'), lead = new Map();
  const inW = (d) => !!d && d >= lo && d <= hi, inCohort = (a) => a.op === MK_MQL || a.op === MK_PRO || a.cu === MK_MQL || a.cu === MK_PRO;
  const act = new Map(), code = new Map(), first = new Map();   /* act: per campaign code in the cohort, its MQLs and won to date */   /* per campaign code: its leads' channels and the date of its first lead */
  Object.keys(LD).forEach((id) => {
    const a = LD[id], r = rows.get(mkChanOf(a.c));
    if (a.d2) { const k = actKey(a.d2); first.set(k, !first.has(k) || a.cr < first.get(k) ? a.cr : first.get(k)); if (!code.has(k)) code.set(k, new Map()); code.get(k).set(r.name, (code.get(k).get(r.name) || 0) + 1); }
    if (!inCohort(a) || !inW(a.cr)) return;
    lead.set(id, r);
    [r, tot].forEach((x) => { x.leads += 1; if (a.mq) { x.mqls += 1; if (a.sq) x.sql += 1; mkAdd(x.pumM, a.co || 'l' + id, a.pl || 0); } });
    if (a.d2) { if (!act.has(a.d2)) act.set(a.d2, { code: a.d2, mqls: 0, wonAmt: 0 }); if (a.mq) act.get(a.d2).mqls += 1; }
  });
  const un = { n: 0, amt: 0 }, ids = Object.keys(DL);
  ids.forEach((id) => {   /* each deal once, by id, credited to its primary lead's channel */
    const d = DL[id];
    if (d.pp !== 'default') return;   /* marketing figures count Sales Pipeline deals only */
    if (!d.pl) { if (d.st === 'won' && inW(d.cd || d.cr)) { un.n += 1; un.amt += d.am || 0; } return; }
    const r = lead.get(d.pl);
    if (!r) return;
    const ac = act.get((LD[d.pl] || {}).d2);
    if (ac && d.st === 'won') ac.wonAmt += d.am || 0;
    [r, tot].forEach((x) => { x.deals += 1; if (d.st === 'won') { x.won += 1; x.wonAmt += d.am || 0; mkAdd(x.pumW, d.co || 'd' + id, d.cp || 0); } else if (d.st === 'open') { x.openN += 1; x.pipe += d.am || 0; } });
  });
  const start = new Map(EV.map((e) => [actKey(e.slug), e.start || '']));
  let undated = 0, outside = 0;
  ITEMS.forEach((x) => {   /* Cost by the date of its activity: the HubSpot event's start, else the first HubSpot lead with the code, else (last) monday's date for it; none of the three = undated */
    if (!x.cost) return;
    const k = actKey(x.code), date = x.date || '';   /* Cost belongs to the period of its monday Start Date */
    if (!date) { undated += x.cost; return; }
    if (!inW(date)) { outside += x.cost; return; }
    const m = code.get(k), top = m ? [...m.entries()].sort((a, b) => b[1] - a[1])[0][0] : (start.has(k) ? 'Events' : MK_NOLEADS);
    rows.get(top).cost += x.cost; tot.cost += x.cost;
  });
  const list = [...rows.values()].filter((r) => r.leads || r.deals || r.cost || (r.name !== MK_UNK && r.name !== MK_NOLEADS));
  const costed = list.filter((r) => r.cost > 0), cm = d3.sum(costed, (r) => r.mqls), cw = d3.sum(costed, (r) => r.wonAmt);
  return { act: [...act.values()], rows: list, tot, un, undated, outside, perMql: tot.cost && cm ? tot.cost / cm : null, roi: tot.cost ? cw / tot.cost : null, costedMqls: cm };
};
const mkFyStart = () => { const t = ukd(new Date().toISOString()); return (+t.slice(5, 7) >= 10 ? t.slice(0, 4) : String(+t.slice(0, 4) - 1)) + '-10-01'; };
const mkGbp = (v) => '£' + L.n(Math.round(v));
const mkGbp2 = (v) => '£' + L.n(Math.round(v * 100) / 100);
/* display rules: a dash means no cost recorded and nothing else; cost but no MQLs says so; cost and nothing won is 0× */
const mkPerMql = (r) => (!r.cost ? '–' : r.mqls ? mkGbp2(r.cost / r.mqls) : 'no MQLs');
const mkRoi = (r) => (!r.cost ? '–' : (Math.round(r.wonAmt / r.cost * 10) / 10) + '×');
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
  const costed = (sel ? [s] : cur.rows).filter((r) => r.cost > 0), spend = d3.sum(costed, (r) => r.cost), ret = d3.sum(costed, (r) => r.wonAmt);
  mkTileEl(el, 'Open pipeline', mkGbp(s.pipe), L.n(s.openN) + ' open deals', 'Open deals today whose primary lead was created in the selected period. Sales Pipeline deals only (excludes Freemium conversions and renewals).');
  mkTileEl(el, 'Won to date', [['Won', mkGbp(s.wonAmt)], ['PuM', L.n(mkOrgSum(s.pumW))]], L.n(s.won) + ' deals', 'Value of deals won so far from leads created in the selected period. Will not match Sales, which shows deals closed in the period. Sales Pipeline deals only (excludes Freemium conversions and renewals); each deal is counted once, credited to its primary lead; PuM counts each organisation once.');
  mkTileEl(el, 'Spend vs return', spend ? [['Spent', mkGbp(spend)], ['Won', mkGbp(ret)]] : 'No spend in period', spend ? mkGbp2(ret / spend) + ' back per £1 · channels with a cost only' : (cur.undated ? mkGbp(cur.undated) + ' undated' : ''),
    'monday Cost on items with Status Approved or Done, placed in the period of the item’s monday Start Date and matched to channels by campaign code. The return is Won to date from the same channels. A cost with no Start Date is shown as undated and left out.');
  const best = mkBest(cur.rows, (r) => r.wonAmt, (r) => r.mqls).r;
  mkTileEl(el, 'Best channel', best ? best.name : 'No MQLs', best ? (best.wonAmt > 0 ? mkGbp(best.wonAmt) + ' won · ' + L.n(best.mqls) + ' MQLs · by value won' : L.n(best.mqls) + ' MQLs · by MQLs') : '',
    'The channel with the most Won to date; with nothing won in the period, the most MQLs. Ties go to the channel with more MQLs.', { badge: '⊘ filter' });
});
/* Channel performance: the page's table component (L.table); a row click filters the tiles that follow the channel. PuM is the small line under MQLs and Won to date. */
D('mks_chan', ['lead_attr', 'deal_lead', 'act_events', 'mkt_activity'], (el) => {
  const draw = () => {
    el.replaceChildren();
    const { lo, hi } = mkRange(), cur = mkCohort(lo, hi), sel = dash.params().chan, rows = cur.rows.slice();
    const top = mkBest(cur.act, (a) => a.wonAmt, (a) => a.mqls).r, cheap = cur.rows.filter((r) => r.cost && r.mqls).sort((a, b) => a.cost / a.mqls - b.cost / b.mqls)[0];
    const line = document.createElement('p'); line.className = 'note'; line.id = 'mks-top';
    line.textContent = [top ? 'Top activity: ' + String(codeName(top.code)).split('|').pop().trim() + ' · ' + L.n(top.mqls) + ' MQLs · ' + mkGbp(top.wonAmt) + ' won' : '', cheap ? 'Cheapest MQLs: ' + cheap.name + ' ' + mkGbp2(cheap.cost / cheap.mqls) : ''].filter(Boolean).join(' | ') || 'No MQLs in this period';
    el.appendChild(line);
    const box = document.createElement('div'); el.appendChild(box);
    const num = (h, g, f2, s) => ({ h, num: 1, f: g, f2, s });
    const cols = [{ h: 'Channel', w: 210, min: 140, f: (r) => r.name, s: (r) => r.name, warn: (r) => r.name === MK_UNK },
      num('Leads', (r) => L.n(r.leads), null, (r) => r.leads), num('MQLs', (r) => L.n(r.mqls), (r) => L.n(mkOrgSum(r.pumM)) + ' PuM', (r) => r.mqls), num('Lead → MQL', (r) => (r.leads ? L.pct(r.mqls / r.leads) : '0%'), null, (r) => (r.leads ? r.mqls / r.leads : -1)),
      num('MQL → SQL', mkSqlPct, null, (r) => (r.mqls ? r.sql / r.mqls : -1)), num('Deals (won)', (r) => L.n(r.deals) + ' (' + L.n(r.won) + ')', null, (r) => r.deals), num('Won to date', (r) => mkGbp(r.wonAmt), (r) => L.n(mkOrgSum(r.pumW)) + ' PuM', (r) => r.wonAmt),
      num('Pipeline', (r) => mkGbp(r.pipe), null, (r) => r.pipe), num('Cost', (r) => (r.cost ? mkGbp(r.cost) : '–'), null, (r) => r.cost),
      num('£/MQL', (r) => (r.foot ? (cur.perMql ? mkGbp2(cur.perMql) : '–') : mkPerMql(r)), null, (r) => (r.cost && r.mqls ? r.cost / r.mqls : -1)),
      num('ROI', (r) => (r.foot ? (cur.roi === null ? '–' : (Math.round(cur.roi * 10) / 10) + '×') : mkRoi(r)), null, (r) => (r.cost ? r.wonAmt / r.cost : -1))];
    L.table(box, cols, rows, { foot: Object.assign({}, cur.tot, { name: 'Total', foot: true }), sel: (r) => r.name === sel, onRow: (r) => { dash.setParams({ chan: sel === r.name ? null : r.name }); draw(); } });
    const u = document.createElement('p'); u.className = 'note'; u.id = 'mks-outside';
    u.textContent = 'Unattributed won deals closed in period (no primary lead): ' + L.n(cur.un.n) + ' · ' + mkGbp(cur.un.amt);
    u.title = 'Won Sales Pipeline deals with no primary lead are in no row or total. Cost with no monday Start Date (' + mkGbp(cur.undated) + ' in all periods) is also outside the totals.';
    el.appendChild(u);
  };
  draw();
}, true);
/* Lead progression: MQL → SQL → Opportunity → Won for the MQL leads created in the period, in the page's own funnel component. A lead with a deal counts as having reached SQL. */
const mkDays = (a, b) => Math.max(0, Math.round((Date.parse(b + 'T00:00:00Z') - Date.parse(a + 'T00:00:00Z')) / 864e5));
const mkProgress = (lo, hi, chan) => {
  const LD = (ATA().leads) || {}, DL = (L.rows('deal_lead') || {}).deals || {}, deals = new Map();
  Object.keys(DL).forEach((id) => { const d = DL[id]; if (d.pp === 'default' && d.pl) { if (!deals.has(d.pl)) deals.set(d.pl, []); deals.get(d.pl).push(d); } });
  const inW = (d) => !!d && d >= lo && d <= hi;
  let n1 = 0, n2 = 0, n3 = 0, n4 = 0, nd = 0, nw = 0;
  Object.keys(LD).forEach((id) => {
    const a = LD[id];
    if (!(a.op === MK_MQL || a.op === MK_PRO || a.cu === MK_MQL || a.cu === MK_PRO) || !inW(a.cr)) return;
    if (chan && mkChanOf(a.c) !== chan) return;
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
  const { lo, hi } = mkRange(), g = mkProgress(lo, hi, dash.params().chan), names = ['MQL', 'SQL', 'Opportunity', 'Won'], pf = (v) => L.pct(v);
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
