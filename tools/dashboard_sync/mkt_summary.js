/*ATTR-V9*/
/* Marketing Summary, brief v1 (PR 2): every figure is worked out here from HubSpot data (lead_attr, deal_lead, act_events); monday gives Cost only.
   Lead cohort = leads created in the selected period in the MQL or Prospecting pipeline (now or when created). */
const MK_MQL = 'lead-pipeline-id', MK_PRO = '1654501563', MK_UNK = 'Unknown (should be 0)';
const MK_CHAN = [['Events', ['Event']], ['Email', ['Email Marketing']], ['Webinars', ['Webinar']], ['Website', ['Direct Traffic', 'Organic']], ['Outbound and sales-led', ['Import', 'Oscar API', 'Sales', 'Meeting Link']],
  ['Paid media (incl. Cardiff leaflet)', ['Paid Media']], ['Other (referrals)', ['Referrals', 'Other', 'Workflow']]];
const mkChanOf = (c) => { const h = MK_CHAN.find((x) => x[1].includes(c)); return h ? h[0] : MK_UNK; };
const mkAdd = (m, k, v) => { if (!m.has(k) || m.get(k) < v) m.set(k, v); };   /* an organisation is counted once: its largest PuM */
const mkOrgSum = (m) => { let s = 0; m.forEach((v) => { s += v; }); return s; };
const mkNewRow = (name) => ({ name, leads: 0, mqls: 0, sql: 0, pumM: new Map(), deals: 0, won: 0, wonAmt: 0, openN: 0, pipe: 0, pumW: new Map(), cost: 0 });
const mkCohort = (lo, hi) => {
  const LD = (ATA().leads) || {}, DL = (L.rows('deal_lead') || {}).deals || {}, EV = (L.rows('act_events') || {}).events || [], ITEMS = (L.rows('mkt_activity') || {}).items || [];
  const rows = new Map(MK_CHAN.map((x) => x[0]).concat([MK_UNK]).map((n) => [n, mkNewRow(n)])), tot = mkNewRow('Total'), lead = new Map();
  const inW = (d) => !!d && d >= lo && d <= hi, inCohort = (a) => a.op === MK_MQL || a.op === MK_PRO || a.cu === MK_MQL || a.cu === MK_PRO;
  const code = new Map(), first = new Map();   /* per campaign code: its leads' channels and the date of its first lead */
  Object.keys(LD).forEach((id) => {
    const a = LD[id], r = rows.get(mkChanOf(a.c));
    if (a.d2) { const k = actKey(a.d2); first.set(k, !first.has(k) || a.cr < first.get(k) ? a.cr : first.get(k)); if (!code.has(k)) code.set(k, new Map()); code.get(k).set(r.name, (code.get(k).get(r.name) || 0) + 1); }
    if (!inCohort(a) || !inW(a.cr)) return;
    lead.set(id, r);
    [r, tot].forEach((x) => { x.leads += 1; if (a.mq) { x.mqls += 1; if (a.sq) x.sql += 1; mkAdd(x.pumM, a.co || 'l' + id, a.pl || 0); } });
  });
  const un = { n: 0, amt: 0 }, ids = Object.keys(DL);
  ids.forEach((id) => {   /* each deal once, by id, credited to its primary lead's channel */
    const d = DL[id];
    if (!d.pl) { if (d.st === 'won' && inW(d.cd || d.cr)) { un.n += 1; un.amt += d.am || 0; } return; }
    const r = lead.get(d.pl);
    if (!r) return;
    [r, tot].forEach((x) => { x.deals += 1; if (d.st === 'won') { x.won += 1; x.wonAmt += d.am || 0; mkAdd(x.pumW, d.co || 'd' + id, d.cp || 0); } else if (d.st === 'open') { x.openN += 1; x.pipe += d.am || 0; } });
  });
  const start = new Map(EV.map((e) => [actKey(e.slug), e.start || '']));
  let undated = 0;
  ITEMS.forEach((x) => {   /* Cost by the HubSpot date of its activity: the event's start, else the first lead with the code; none = undated */
    if (!x.cost) return;
    const k = actKey(x.code), date = start.get(k) || first.get(k) || '';
    if (!date) { undated += x.cost; return; }
    if (!inW(date)) return;
    const m = code.get(k), top = m ? [...m.entries()].sort((a, b) => b[1] - a[1])[0][0] : (start.has(k) ? 'Events' : MK_UNK);
    rows.get(top).cost += x.cost; tot.cost += x.cost;
  });
  const list = [...rows.values()].filter((r) => r.leads || r.deals || r.cost || r.name !== MK_UNK);
  const costed = list.filter((r) => r.cost > 0), cm = d3.sum(costed, (r) => r.mqls), cw = d3.sum(costed, (r) => r.wonAmt);
  return { rows: list, tot, un, undated, perMql: tot.cost && cm ? tot.cost / cm : null, roi: tot.cost ? cw / tot.cost : null, costedMqls: cm };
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
const mkChg = (cur, prev) => { if (!prev) return ''; const n = Math.round((cur - prev) / prev * 100); return n === 0 ? '' : (n > 0 ? '▲ ' : '▼ ') + Math.abs(n) + '%'; };
const mkTileEl = (parent, label, v, small, tip, badge) => {
  const t = document.createElement('div'); t.className = 'lx-tile'; t.innerHTML = '<span class="l"></span><b class="v"></b><span class="s"></span>';
  t.children[0].textContent = label; t.children[1].textContent = v; t.children[2].textContent = small;
  if (badge) { const b = document.createElement('span'); b.className = 'lx-badge'; b.textContent = badge; t.children[0].appendChild(b); }
  if (tip) t.title = tip;
  parent.appendChild(t); if (window.LXN) LXN.tile(t);
};
D('mks_asof', ['recon'], (el) => { const a = (L.rows('recon') || {}).asof; el.textContent = a ? 'As of ' + d3.utcFormat('%-d %b %Y')(new Date(a.slice(0, 10) + 'T00:00:00Z')) : ''; });
D('mks_vol', ['mkt_daily', 'lead_attr', 'deal_lead', 'act_events', 'mkt_activity', 'mql_leads_a', 'mql_leads_b'], (el) => {
  el.replaceChildren();
  const { w, lo, hi } = mkRange(), cur = mkCohort(lo, hi), p = dash.params(), s = mkSel(cur, p.chan);
  const lo2 = mkAddM(lo, -12), hi2 = mkAddM(hi, -12), prev = mkCohort(lo2, hi2), ms2 = mkMsDays(lo2, hi2);   /* the same number of days into the previous financial year */
  const nw = mkSum('new', w.got0), en = mkSum('engaged', w.got0), full = mkTgt(w.full), due = mkTgt(w.got);
  const dN = mkChg(nw, mkSum('new', ms2)), dE = mkChg(en, mkSum('engaged', ms2)), dM = mkChg(cur.tot.mqls, prev.tot.mqls);
  mkTileEl(el, 'Contacts', L.n(nw) + ' new · ' + L.n(en) + ' engaged', ['Contacts', dN, dE].filter(Boolean).join(' · '), 'Contacts that entered New, and contacts that entered Engaged, in the selected period. The arrows compare with the same number of days into the previous financial year.', '⊘ filter');
  const fy = w.from0 === mkFyStart() && full ? 'of FY' : 'of target';
  const pace = !full ? 'Targets show for periods inside this financial year' : (cur.tot.mqls >= due ? 'Ahead: ' : 'Behind: ') + L.n(Math.round(due)) + ' due by today';
  mkTileEl(el, 'MQLs vs target', L.n(cur.tot.mqls) + (full ? ' · ' + L.pct(cur.tot.mqls / full) + ' ' + fy : ''), ['Leads', pace, L.n(mkOrgSum(cur.tot.pumM)) + ' PuM', dM].filter(Boolean).join(' · '),
    'MQL leads created in the selected period (started in the MQL pipeline or in it now) against the full-period target. Due by today is the target spread evenly over the days so far. PuM counts each organisation once. The arrows compare with the same number of days into the previous financial year.', '⊘ filter');
  mkTileEl(el, 'MQL → SQL', s.mqls ? L.pct(s.sql / s.mqls) : 'no MQLs', 'Leads', 'MQLs that reached SQL (call scheduled or later) divided by the MQLs, for leads created in the selected period.');
});
D('mks_money', ['lead_attr', 'deal_lead', 'act_events', 'mkt_activity'], (el) => {
  el.replaceChildren();
  const { lo, hi } = mkRange(), cur = mkCohort(lo, hi), s = mkSel(cur, dash.params().chan), sel = dash.params().chan;
  const cost = sel ? s.cost : cur.tot.cost, perMql = sel ? (s.cost && s.mqls ? s.cost / s.mqls : null) : cur.perMql, roi = sel ? (s.cost ? s.wonAmt / s.cost : null) : cur.roi;
  mkTileEl(el, 'Open pipeline', mkGbp(s.pipe), 'Leads · ' + L.n(s.openN) + ' open deals', 'Open deals today whose primary lead was created in the selected period.');
  mkTileEl(el, 'Deals won', L.n(s.won), 'Leads · ' + (s.mqls ? L.pct(s.won / s.mqls) : '0%') + ' of MQLs', 'Closed-won deals whose primary lead was created in the selected period. Each deal is counted once.');
  mkTileEl(el, 'Won to date', mkGbp(s.wonAmt), 'Leads · ' + L.n(mkOrgSum(s.pumW)) + ' PuM', 'Value of deals won so far from leads created in the selected period. Will not match Sales, which shows deals closed in the period. PuM counts each organisation once.');
  mkTileEl(el, 'Cost', cost ? mkGbp(cost) : '–', cost ? (perMql ? mkGbp2(perMql) + ' per MQL (costed channels only)' : 'no MQLs on the costed channels') : 'No cost recorded', 'monday Cost matched to the campaign code, placed in the period by the HubSpot date of the activity: the marketing event start, else the first lead created with the code. Cost with no date is shown under the channel table and left out.');
  mkTileEl(el, 'ROI', roi === null ? '–' : (Math.round(roi * 10) / 10) + '×', 'Costed channels only', 'Won to date divided by Cost, for the channels that have a Cost.');
});
const mkBar = (td, v, max) => { td.style.background = max > 0 ? 'linear-gradient(90deg, rgba(55,138,221,.18) ' + Math.max(0, Math.min(100, v / max * 100)) + '%, transparent 0)' : ''; };
const mkSortKey = { name: (r) => r.name, leads: (r) => r.leads, mqls: (r) => r.mqls, l2m: (r) => (r.leads ? r.mqls / r.leads : -1), m2s: (r) => (r.mqls ? r.sql / r.mqls : -1), deals: (r) => r.deals, won: (r) => r.wonAmt, pipe: (r) => r.pipe,
  cost: (r) => r.cost, per: (r) => (r.cost && r.mqls ? r.cost / r.mqls : -1), roi: (r) => (r.cost ? r.wonAmt / r.cost : -1) };
let mkSortS = { k: 'mqls', dir: -1 };
D('mks_chan', ['lead_attr', 'deal_lead', 'act_events', 'mkt_activity'], (el) => {
  const draw = () => {
    el.replaceChildren();
    const { lo, hi } = mkRange(), cur = mkCohort(lo, hi), sel = dash.params().chan, rows = cur.rows.slice().sort((a, b) => { const x = mkSortKey[mkSortS.k](a), y = mkSortKey[mkSortS.k](b); return mkSortS.dir * (typeof x === 'number' ? x - y : String(x).localeCompare(String(y))); });
    const top = cur.rows.filter((r) => r.mqls).sort((a, b) => b.mqls - a.mqls)[0], cheap = cur.rows.filter((r) => r.cost && r.mqls).sort((a, b) => a.cost / a.mqls - b.cost / b.mqls)[0];
    const line = document.createElement('p'); line.className = 'note'; line.id = 'mks-top';
    line.textContent = top ? 'Top channel: ' + top.name + ' · ' + L.n(top.mqls) + ' of ' + L.n(cur.tot.mqls) + ' MQLs' + (cheap ? ' | Cheapest MQLs: ' + cheap.name + ' at ' + mkGbp2(cheap.cost / cheap.mqls) : '') : 'No MQLs in this period';
    el.appendChild(line);
    const t = document.createElement('table'), head = t.createTHead().insertRow(), cols = [['Channel', 'name'], ['Leads', 'leads'], ['MQLs', 'mqls'], ['Lead → MQL', 'l2m'], ['MQL → SQL', 'm2s'], ['Deals (won)', 'deals'], ['Won to date', 'won'], ['Pipeline', 'pipe'], ['Cost', 'cost'], ['£/MQL', 'per'], ['ROI', 'roi']];
    cols.forEach(([h, k]) => { const th = document.createElement('th'); th.textContent = h + (mkSortS.k === k ? (mkSortS.dir > 0 ? ' ▲' : ' ▼') : ''); th.className = 'srt' + (k === 'name' ? '' : ' n'); th.addEventListener('click', () => { mkSortS = { k, dir: mkSortS.k === k ? -mkSortS.dir : (k === 'name' ? 1 : -1) }; draw(); }); head.appendChild(th); });
    const body = t.createTBody(), mx = (k) => d3.max(rows, (r) => mkSortKey[k](r)) || 0;
    const add = (r, foot) => {
      const tr = (foot ? t.createTFoot() : body).insertRow(); if (!foot) { tr.style.cursor = 'pointer'; if (sel === r.name) tr.className = 'on'; tr.addEventListener('click', () => { dash.setParams({ chan: sel === r.name ? null : r.name }); }); }
      const cell = (txt, small, bar) => { const td = tr.insertCell(); td.className = 'n'; td.textContent = txt; if (small) { const s = document.createElement('small'); s.style.display = 'block'; s.style.opacity = '.7'; s.textContent = small; td.appendChild(s); } if (bar) mkBar(td, bar[0], bar[1]); return td; };
      tr.insertCell().textContent = r.name;
      cell(L.n(r.leads)); cell(L.n(r.mqls), L.n(mkOrgSum(r.pumM)) + ' PuM', foot ? null : [r.mqls, mx('mqls')]); cell(r.leads ? L.pct(r.mqls / r.leads) : '0%'); cell(mkSqlPct(r));
      cell(L.n(r.deals) + ' (' + L.n(r.won) + ')'); cell(mkGbp(r.wonAmt), L.n(mkOrgSum(r.pumW)) + ' PuM', foot ? null : [r.wonAmt, mx('won')]); cell(mkGbp(r.pipe)); cell(r.cost ? mkGbp(r.cost) : '–');
      cell(foot ? (cur.perMql ? mkGbp2(cur.perMql) : '–') : mkPerMql(r), null, foot ? null : [r.cost && r.mqls ? r.cost / r.mqls : 0, mx('per')]); cell(foot ? (cur.roi === null ? '–' : (Math.round(cur.roi * 10) / 10) + '×') : mkRoi(r), null, foot ? null : [r.cost ? r.wonAmt / r.cost : 0, mx('roi')]);
    };
    rows.forEach((r) => add(r, false)); add(Object.assign({}, cur.tot, { name: 'Total' }), true);
    const box = document.createElement('div'); box.className = 'lx-scroll'; box.appendChild(t); el.appendChild(box);
    const u = document.createElement('p'); u.className = 'note'; u.id = 'mks-outside';
    u.textContent = 'Unattributed won deals (no primary lead): ' + L.n(cur.un.n) + ' · ' + mkGbp(cur.un.amt) + '   |   Undated cost: ' + mkGbp(cur.undated) + '   (both outside the totals and tiles above)';
    el.appendChild(u);
  };
  draw();
}, true);
