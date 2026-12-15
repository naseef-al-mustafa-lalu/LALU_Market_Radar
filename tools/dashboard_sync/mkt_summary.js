/*ATTR-V9*//*ATTR-V10*//*ATTR-V11*//*ATTR-V12*/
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
    const k = actKey(x.code), date = start.get(k) || first.get(k) || x.date || '';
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
  if (o.badge) { const b = document.createElement('span'); b.className = 'lx-at pill-fixed'; b.textContent = o.badge; b.title = 'Ignores the channel filter'; t.children[0].appendChild(b); }
  if (o.pill) { const b = document.createElement('span'); b.className = 'lx-at pill-live'; b.textContent = o.pill; b.title = 'Today, whatever the selected period'; t.children[0].appendChild(b); }
  if (tip) t.title = tip;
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
  mkTileEl(el, 'MQLs vs target', [['MQLs', L.n(cur.tot.mqls)]].concat(full ? [[fy, L.pct(cur.tot.mqls / full), due ? cls(cur.tot.mqls / due) : '']] : []), 'Leads · ' + pace + ' · ' + L.n(mkOrgSum(cur.tot.pumM)) + ' PuM',
    'MQL leads created in the selected period (started in the MQL pipeline or in it now) against the full-period target. Due by today is the target spread evenly over the days so far. PuM counts each organisation once. The arrow compares with the same number of days into the previous financial year; a dash means last year’s figure is under 50.', { badge: '⊘ filter', delta: [cur.tot.mqls, prev.tot.mqls] });
  mkTileEl(el, 'MQL → SQL', s.mqls ? L.pct(s.sql / s.mqls) : 'no MQLs', 'Leads', 'MQLs that reached SQL (call scheduled or later) divided by the MQLs, for leads created in the selected period.');
});
D('mks_row2', ['lead_attr', 'deal_lead', 'act_events', 'mkt_activity'], (el) => {
  el.replaceChildren();
  const { lo, hi } = mkRange(), cur = mkCohort(lo, hi), sel = dash.params().chan, s = mkSel(cur, sel);
  const costed = (sel ? [s] : cur.rows).filter((r) => r.cost > 0), spend = d3.sum(costed, (r) => r.cost), ret = d3.sum(costed, (r) => r.wonAmt);
  mkTileEl(el, 'Open pipeline', mkGbp(s.pipe), 'Leads · ' + L.n(s.openN) + ' open deals', 'Open deals today whose primary lead was created in the selected period.');
  mkTileEl(el, 'Won to date', [['Won', mkGbp(s.wonAmt)], ['PuM', L.n(mkOrgSum(s.pumW))]], L.n(s.won) + ' deals', 'Value of deals won so far from leads created in the selected period, and the PuM of the organisations on them. Will not match Sales, which shows deals closed in the period. Each deal is counted once; PuM counts each organisation once.');
  mkTileEl(el, 'Spend vs return', spend ? [['Spent', mkGbp(spend)], ['Won', mkGbp(ret)]] : 'No spend in period', spend ? mkGbp2(ret / spend) + ' back per £1 · channels with a cost only' : (cur.undated ? mkGbp(cur.undated) + ' undated' : ''),
    'monday Cost matched to the campaign code and placed in the period by the date of the activity (the HubSpot event start, else the first HubSpot lead with the code, else monday’s date). The return is Won to date from the same channels. A cost with no date at all is shown as undated and left out.');
  const best = mkBest(cur.rows, (r) => r.wonAmt, (r) => r.mqls).r;
  mkTileEl(el, 'Best channel', best ? best.name : 'No MQLs', best ? (best.wonAmt > 0 ? mkGbp(best.wonAmt) + ' won · ' + L.n(best.mqls) + ' MQLs · by value won' : L.n(best.mqls) + ' MQLs · by MQLs') : '',
    'The channel with the most Won to date; with nothing won in the period, the most MQLs. Ties go to the channel with more MQLs.', { badge: '⊘ filter' });
});
const mkBar = (td, v, max) => { td.style.background = max > 0 ? 'linear-gradient(90deg, rgba(55,138,221,.18) ' + Math.max(0, Math.min(100, v / max * 100)) + '%, transparent 0)' : ''; };
const mkSortKey = { name: (r) => r.name, leads: (r) => r.leads, mqls: (r) => r.mqls, l2m: (r) => (r.leads ? r.mqls / r.leads : -1), m2s: (r) => (r.mqls ? r.sql / r.mqls : -1), deals: (r) => r.deals, won: (r) => r.wonAmt, pipe: (r) => r.pipe,
  cost: (r) => r.cost, per: (r) => (r.cost && r.mqls ? r.cost / r.mqls : -1), roi: (r) => (r.cost ? r.wonAmt / r.cost : -1) };
let mkSortS = { k: 'mqls', dir: -1 };
D('mks_chan', ['lead_attr', 'deal_lead', 'act_events', 'mkt_activity'], (el) => {
  const draw = () => {
    el.replaceChildren();
    const { lo, hi } = mkRange(), cur = mkCohort(lo, hi), sel = dash.params().chan, rows = cur.rows.slice().sort((a, b) => { const x = mkSortKey[mkSortS.k](a), y = mkSortKey[mkSortS.k](b); return mkSortS.dir * (typeof x === 'number' ? x - y : String(x).localeCompare(String(y))); });
    const top = mkBest(cur.act, (a) => a.wonAmt, (a) => a.mqls).r, cheap = cur.rows.filter((r) => r.cost && r.mqls).sort((a, b) => a.cost / a.mqls - b.cost / b.mqls)[0];
    const line = document.createElement('p'); line.className = 'note'; line.id = 'mks-top';
    line.textContent = [top ? 'Top activity: ' + codeName(top.code) + ' (' + L.n(top.mqls) + ' MQLs, ' + mkGbp(top.wonAmt) + ' won to date)' : '', cheap ? 'Cheapest MQLs: ' + cheap.name + ' at ' + mkGbp2(cheap.cost / cheap.mqls) : ''].filter(Boolean).join(' | ') || 'No MQLs in this period';
    el.appendChild(line);
    const t = document.createElement('table'), hd = t.createTHead(), gr = hd.insertRow(), head = hd.insertRow(), cols = [['Channel', 'name'], ['Leads', 'leads'], ['MQLs', 'mqls'], ['Lead → MQL', 'l2m'], ['MQL → SQL', 'm2s'], ['Deals (won)', 'deals'], ['Won to date', 'won'], ['Pipeline', 'pipe'], ['Cost', 'cost'], ['£/MQL', 'per'], ['ROI', 'roi']];
    [['', 1], ['Volume', 2], ['Conversion', 3], ['Value', 2], ['Return', 3]].forEach(([h, n]) => { const th = document.createElement('th'); th.textContent = h; th.colSpan = n; th.style.textAlign = 'center'; th.style.borderBottom = '1px solid rgba(128,128,128,.4)'; gr.appendChild(th); });
    cols.forEach(([h, k]) => { const th = document.createElement('th'); th.textContent = h + (mkSortS.k === k ? (mkSortS.dir > 0 ? ' ▲' : ' ▼') : ''); th.className = 'srt' + (k === 'name' ? '' : ' n'); th.addEventListener('click', () => { mkSortS = { k, dir: mkSortS.k === k ? -mkSortS.dir : (k === 'name' ? 1 : -1) }; draw(); }); head.appendChild(th); });
    const body = t.createTBody(), mx = (k) => d3.max(rows, (r) => mkSortKey[k](r)) || 0;
    const add = (r, foot) => {
      const tr = (foot ? t.createTFoot() : body).insertRow(); if (!foot) { tr.style.cursor = 'pointer'; if (sel === r.name) tr.className = 'on'; if (r.name === MK_UNK) tr.style.background = 'rgba(216,90,48,.18)'; tr.addEventListener('click', () => { dash.setParams({ chan: sel === r.name ? null : r.name }); }); }
      const cell = (txt, small, bar) => { const td = tr.insertCell(); td.className = 'n'; td.textContent = txt; if (small) { const s = document.createElement('small'); s.style.display = 'block'; s.style.opacity = '.7'; s.textContent = small; td.appendChild(s); } if (bar) mkBar(td, bar[0], bar[1]); return td; };
      tr.insertCell().textContent = r.name;
      cell(L.n(r.leads)); cell(L.n(r.mqls), L.n(mkOrgSum(r.pumM)) + ' PuM', foot ? null : [r.mqls, mx('mqls')]); cell(r.leads ? L.pct(r.mqls / r.leads) : '0%'); cell(mkSqlPct(r));
      cell(L.n(r.deals) + ' (' + L.n(r.won) + ')'); cell(mkGbp(r.wonAmt), L.n(mkOrgSum(r.pumW)) + ' PuM', foot ? null : [r.wonAmt, mx('won')]); cell(mkGbp(r.pipe)); cell(r.cost ? mkGbp(r.cost) : '–');
      cell(foot ? (cur.perMql ? mkGbp2(cur.perMql) : '–') : mkPerMql(r), null, foot ? null : [r.cost && r.mqls ? r.cost / r.mqls : 0, mx('per')]); cell(foot ? (cur.roi === null ? '–' : (Math.round(cur.roi * 10) / 10) + '×') : mkRoi(r), null, foot ? null : [r.cost ? r.wonAmt / r.cost : 0, mx('roi')]);
    };
    rows.forEach((r) => add(r, false)); add(Object.assign({}, cur.tot, { name: 'Total' }), true);
    const box = document.createElement('div'); box.className = 'lx-scroll'; box.appendChild(t); el.appendChild(box);
    const u = document.createElement('p'); u.className = 'note'; u.id = 'mks-outside';
    u.textContent = 'Unattributed won deals closed in period (no primary lead): ' + L.n(cur.un.n) + ' · ' + mkGbp(cur.un.amt) + '   |   Undated cost (all periods): ' + mkGbp(cur.undated) + '   (both outside the totals and tiles)';
    el.appendChild(u);
  };
  draw();
}, true);
/* Lead progression: MQL → SQL → Opportunity → Won for the MQL leads created in the period. A lead with a deal counts as having reached SQL; the median days are for the stages that have completed. */
const mkMedian = (a) => { if (!a.length) return null; const s = a.slice().sort((x, y) => x - y), m = Math.floor(s.length / 2); return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
const mkDays = (a, b) => Math.max(0, Math.round((Date.parse(b + 'T00:00:00Z') - Date.parse(a + 'T00:00:00Z')) / 864e5));
const mkProgress = (lo, hi, chan) => {
  const LD = (ATA().leads) || {}, DL = (L.rows('deal_lead') || {}).deals || {}, deals = new Map();
  Object.keys(DL).forEach((id) => { const d = DL[id]; if (d.pl) { if (!deals.has(d.pl)) deals.set(d.pl, []); deals.get(d.pl).push(d); } });
  const inW = (d) => !!d && d >= lo && d <= hi, today = ukd(new Date().toISOString());
  let n1 = 0, n2 = 0, n3 = 0, n4 = 0, open = 0, all = 0, ageSum = 0;
  const d12 = [], d23 = [], d34 = [];
  Object.keys(LD).forEach((id) => {
    const a = LD[id];
    if (!(a.op === MK_MQL || a.op === MK_PRO || a.cu === MK_MQL || a.cu === MK_PRO) || !inW(a.cr)) return;
    if (chan && mkChanOf(a.c) !== chan) return;
    all += 1; ageSum += mkDays(a.cr, today);
    if (!a.mq) return;
    const ds = deals.get(id) || [], won = ds.filter((d) => d.st === 'won');
    n1 += 1;
    if (a.sq || ds.length) n2 += 1;
    if (ds.length) n3 += 1;
    if (won.length) n4 += 1;
    if (ds.some((d) => d.st === 'open') && !won.length) open += 1;
    if (a.sq) d12.push(mkDays(a.cr, a.sq));
    if (ds.length && a.sq) d23.push(mkDays(a.sq, ds.map((d) => d.cr).filter(Boolean).sort()[0] || a.sq));
    if (won.length) { const w = won.slice().sort((x, y) => (x.cd || '9').localeCompare(y.cd || '9'))[0]; if (w.cd && w.cr) d34.push(mkDays(w.cr, w.cd)); }
  });
  return { steps: [['MQL', n1], ['SQL', n2], ['Opportunity', n3], ['Won', n4]], still: [n1 - n2, n2 - n3, open, null], med: [mkMedian(d12), mkMedian(d23), mkMedian(d34)], age: all ? ageSum / all : null };
};
D('mks_prog', ['lead_attr', 'deal_lead'], (el) => {
  el.replaceChildren();
  const { lo, hi } = mkRange(), g = mkProgress(lo, hi, dash.params().chan), top = g.steps[0][1] || 1;
  g.steps.forEach(([name, n], i) => {
    const row = document.createElement('div'); row.className = 'mks-step'; row.style.margin = '6px 0';
    const bar = document.createElement('div'); bar.style.background = 'rgba(55,138,221,.55)'; bar.style.height = '22px'; bar.style.width = Math.max(2, n / top * 100) + '%'; bar.style.borderRadius = '3px';
    const lab = document.createElement('div'); lab.textContent = name + ' · ' + L.n(n) + (i && g.steps[i - 1][1] ? ' · ' + L.pct(n / g.steps[i - 1][1]) + ' of ' + g.steps[i - 1][0] : '');
    row.appendChild(lab); row.appendChild(bar);
    if (g.still[i] !== null) { const st = document.createElement('small'); st.style.opacity = '.7'; st.textContent = L.n(g.still[i]) + ' still in stage' + (g.med[i] !== null ? ' · median ' + L.n(g.med[i]) + ' d in stage' : ''); row.appendChild(st); }
    el.appendChild(row);
  });
  const note = document.createElement('p'); note.className = 'note'; note.id = 'mks-age';
  note.textContent = g.age === null ? 'No leads created in this period' : 'Leads from this period are on average ' + L.n(Math.round(g.age)) + ' days old';
  el.appendChild(note);
});
/* MQLs by month, split by channel: stacked bars of the MQL leads created in each month of the period; a click on a segment filters to that channel. */
const MK_COL = ['#378ADD', '#1D9E75', '#BA7517', '#7F77DD', '#D85A30', '#D4537E', '#888780'];
D('mks_month', ['lead_attr'], (el) => {
  el.replaceChildren();
  const { lo, hi } = mkRange(), LD = (ATA().leads) || {}, sel = dash.params().chan, names = MK_CHAN.map((x) => x[0]).concat([MK_UNK]), months = [];
  for (let m = lo.slice(0, 7); m <= hi.slice(0, 7); m = L.shift(m, 1)) months.push(m);
  const by = new Map(months.map((m) => [m, new Map()]));
  Object.keys(LD).forEach((id) => { const a = LD[id]; if (!a.mq || !a.cr || a.cr < lo || a.cr > hi) return; const m = by.get(a.cr.slice(0, 7)), ch = mkChanOf(a.c); if (m) m.set(ch, (m.get(ch) || 0) + 1); });
  const sum = (m) => d3.sum([...by.get(m).values()]), max = d3.max(months, sum) || 1;
  const leg = document.createElement('p'); leg.className = 'lx-leg';
  names.forEach((n, i) => { const sp = document.createElement('span'), sw = document.createElement('i'); sw.style.background = MK_COL[i % MK_COL.length]; sp.appendChild(sw); sp.appendChild(document.createTextNode(n)); if (sel && sel !== n) sp.className = 'off'; sp.style.cursor = 'pointer'; sp.addEventListener('click', () => dash.setParams({ chan: sel === n ? null : n })); leg.appendChild(sp); });
  el.appendChild(leg);
  const chart = document.createElement('div'); chart.style.display = 'flex'; chart.style.alignItems = 'flex-end'; chart.style.gap = '8px'; chart.style.height = '170px';
  months.forEach((m) => {
    const col = document.createElement('div'); col.style.flex = '1'; col.style.display = 'flex'; col.style.flexDirection = 'column'; col.style.justifyContent = 'flex-end'; col.style.textAlign = 'center';
    const tot = document.createElement('small'); tot.textContent = L.n(sum(m)); col.appendChild(tot);
    names.slice().reverse().forEach((n) => {
      const v = by.get(m).get(n) || 0; if (!v) return;
      const seg = document.createElement('div'); seg.style.height = Math.max(2, v / max * 120) + 'px'; seg.style.background = MK_COL[names.indexOf(n) % MK_COL.length]; seg.style.opacity = !sel || sel === n ? '1' : '.25'; seg.style.cursor = 'pointer';
      seg.title = n + ': ' + L.n(v) + ' MQLs in ' + m; seg.addEventListener('click', () => dash.setParams({ chan: sel === n ? null : n })); col.appendChild(seg);
    });
    const lab = document.createElement('small'); lab.textContent = m.slice(5) + '/' + m.slice(2, 4); col.appendChild(lab); chart.appendChild(col);
  });
  el.appendChild(chart);
});
/* Contacts needed: the MQLs still needed this financial year and the contacts needed each month for the months left; the rates are the page's own (the last 12 months of new contacts) */
D('mks_cap', ['mkt_daily', 'mkt_cohort', 'mql_leads_a', 'mql_leads_b', 'lead_attr', 'deal_lead', 'act_events', 'mkt_activity'], (el) => {
  el.replaceChildren();
  const today = ukd(new Date().toISOString()), fy0 = mkFyStart(), months = [];
  for (let m = fy0.slice(0, 7); m <= (+fy0.slice(0, 4) + 1) + '-09'; m = L.shift(m, 1)) months.push(m);
  const T = d3.sum(months, (m) => L.mqlTarget(m) || 0), got = mkCohort(fy0, today).tot.mqls, R = Math.max(0, T - got), left = months.filter((m) => m >= today.slice(0, 7)).length || 1;
  const rt = mkRates(), nE = rt.rEM ? R / rt.rEM : null, nN = nE !== null && rt.rNE ? nE / rt.rNE : null;
  const strip = document.createElement('div'); strip.id = 'mks-cap-strip';
  strip.title = 'MQLs still needed this financial year = the full-year target less the MQL leads created so far. Contacts needed = the New contacts that would produce them at the Engaged → MQL and New → Engaged rates of the last 12 months of new contacts (deliverable contacts only); Engaged contacts needed are in the detail. Per month = that divided by the months left, this one included.';
  L.dual(strip, ['MQLs still needed this FY', L.n(Math.ceil(R))], ['Contacts needed', nN === null ? '–' : L.n(Math.ceil(nN))], ['Contacts needed per month (' + L.n(left) + ' left)', nN === null ? '–' : L.n(Math.ceil(nN / left))]);
  el.appendChild(strip);
  const dt = document.createElement('details'), sm = document.createElement('summary'), box = document.createElement('div'); sm.textContent = 'Detail'; dt.appendChild(sm); dt.appendChild(box); el.appendChild(dt);
  mkCapChart(box, mkCapCalc(), 'Targets show for periods inside this financial year');
});
