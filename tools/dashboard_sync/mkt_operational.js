/*ATTR-OPS1*/
/* Marketing Operational, brief v1 (PR 4): the volume tiles, the open-MQL banner, one aligned activity table, one leads list. Every figure is worked out here from HubSpot data; monday gives Cost only. */
const MK_STR = '3996662008';
const mkoOwner = (id) => { const a = LAT(id); return a.ow ? (((ATA().labels || {}).ow || {})[a.ow] || 'Owner ' + a.ow) : 'No owner'; };
D('mko_tiles', ['lead_attr', 'mkt_daily', 'mkt_mql'], (el) => {
  el.replaceChildren();
  const { w, lo, hi } = mkRange(), LD = (ATA().leads) || {}, inW = (d) => !!d && d >= lo && d <= hi;
  let mqlN = 0, proN = 0, strN = 0;
  Object.keys(LD).forEach((id) => { const a = LD[id]; if (!inW(a.cr)) return; if (a.mq) mqlN += 1; if (a.op === MK_PRO) proN += 1; if (a.op === MK_STR) strN += 1; });
  const today = ukd(new Date().toISOString()), now = (L.rows('mkt_mql') || []).filter((r) => r.st === 'Marketing Qualified Lead'), old30 = now.filter((r) => mkDays(r.mql, today) > 30).length;
  mkTileEl(el, 'MQL leads', L.n(mqlN), 'Created in the period', 'Leads created in the selected period that started in the MQL pipeline or are in it now.');
  mkTileEl(el, 'Prospecting leads', L.n(proN), 'Created in the period', 'Leads created in the selected period in the Prospecting pipeline. A lead that started in Prospecting and is in MQL now is in both this and MQL leads.');
  mkTileEl(el, 'Strategic leads', L.n(strN), 'Created in the period', 'Leads created in the selected period in the Strategic pipeline.');
  mkTileEl(el, 'Contacts entered MQL', L.n(mkSum('mql', w.got0)), 'Contacts', 'Contacts whose date entered MQL is in the selected period.');
  mkTileEl(el, 'Contacts in MQL today', L.n(now.length), L.n(old30) + ' over 30 days', 'Contacts whose lifecycle stage is MQL now: today, whatever the selected period.', { pill: 'Today' });
});
D('mko_ctiles', ['mkt_daily'], (el) => {
  el.replaceChildren();
  const { w, lo, hi } = mkRange(), ms2 = mkMsDays(mkAddM(lo, -12), mkAddM(hi, -12)), nw = mkSum('new', w.got0), en = mkSum('engaged', w.got0);
  mkTileEl(el, 'New contacts', L.n(nw), 'Contacts', 'Contacts that entered New in the selected period. The arrow compares with the same number of days into the previous financial year; a dash means last year’s figure is under 50.', { delta: [nw, mkSum('new', ms2)] });
  mkTileEl(el, 'Engaged contacts', L.n(en), 'Contacts', 'Contacts that entered Engaged in the selected period. The arrow compares with the same number of days into the previous financial year; a dash means last year’s figure is under 50.', { delta: [en, mkSum('engaged', ms2)] });
});
D('mko_banner', ['lead_rows_a', 'lead_rows_b', 'lead_attr'], (el) => {
  el.replaceChildren();
  const rows = liveLeadRows().filter((r) => !r.pl), n = rows.length, oldest = d3.max(rows, (r) => ageDays(r.created)) || 0, none = rows.filter((r) => !LAT(r.id).ow).length;
  const b = document.createElement('b'); b.textContent = 'Open MQLs';
  const t = document.createElement('span'); t.className = 'lx-ctxp'; t.textContent = L.n(n) + ' open MQLs · oldest ' + L.n(oldest) + ' days · ' + L.n(none) + ' with no owner';
  const a = document.createElement('a'); a.href = '#'; a.textContent = ' → open in Origination'; a.addEventListener('click', (e) => { if (e.preventDefault) e.preventDefault(); dash.setParams({ tab: 'mql', vmql: 'live', lpipe: 'mql' }); });
  el.appendChild(b); el.appendChild(t); el.appendChild(a);
});
/* the activity table: the lead cohort of the period by campaign code; the same columns for Events, Webinars and Campaigns */
const mkoNew = (name) => Object.assign(mkNewRow(name), { cats: new Map(), web: false, ev: null, nc: false, cat: '' });
const mkoAct = (lo, hi) => {
  const LD = (ATA().leads) || {}, DL = (L.rows('deal_lead') || {}).deals || {}, EV = (L.rows('act_events') || {}).events || [], ITEMS = (L.rows('mkt_activity') || {}).items || [], by = new Map();
  const get = (k) => { if (!by.has(k)) by.set(k, Object.assign(mkoNew(k), { code: k })); return by.get(k); };
  const inW = (d) => !!d && d >= lo && d <= hi, inCohort = (a) => a.op === MK_MQL || a.op === MK_PRO || a.cu === MK_MQL || a.cu === MK_PRO, first = new Map(), lead = new Map();
  Object.keys(LD).forEach((id) => {
    const a = LD[id], key = a.d2 ? a.d2 : '~' + (a.c || ''), r = get(key);
    if (!a.d2) { r.nc = true; r.cat = a.c || ''; } else { const k = actKey(a.d2); first.set(k, !first.has(k) || a.cr < first.get(k) ? a.cr : first.get(k)); }
    if (a.c === 'Webinar') r.web = true;
    r.cats.set(a.c || '', (r.cats.get(a.c || '') || 0) + 1);
    if (!inCohort(a) || !inW(a.cr)) return;
    lead.set(id, r); r.leads += 1;
    if (a.mq) { r.mqls += 1; if (a.sq) r.sql += 1; mkAdd(r.pumM, a.co || 'l' + id, a.pl || 0); }
  });
  Object.keys(DL).forEach((id) => {
    const d = DL[id], r = d.pl ? lead.get(d.pl) : null;
    if (!r) return;
    r.deals += 1;
    if (d.st === 'won') { r.won += 1; r.wonAmt += d.am || 0; mkAdd(r.pumW, d.co || 'd' + id, d.cp || 0); } else if (d.st === 'open') { r.openN += 1; r.pipe += d.am || 0; }
  });
  EV.forEach((e) => { get(e.slug).ev = e; });
  const start = new Map(EV.map((e) => [actKey(e.slug), e.start || '']));
  ITEMS.forEach((x) => {
    if (!x.cost) return;
    const k = actKey(x.code), date = start.get(k) || first.get(k) || x.date || '';
    if (!date || !inW(date)) return;
    const hit = [...by.values()].find((r) => !r.nc && actKey(r.code) === k);
    (hit || get(x.code)).cost += x.cost;
  });
  return by;
};
const mkoSum = (rows) => { const t = mkoNew('Total'); rows.forEach((r) => { ['leads', 'mqls', 'sql', 'deals', 'won', 'wonAmt', 'openN', 'pipe', 'cost'].forEach((k) => { t[k] += r[k]; }); r.pumM.forEach((v, k) => mkAdd(t.pumM, k, v)); r.pumW.forEach((v, k) => mkAdd(t.pumW, k, v)); }); return t; };
const mkoRows = (lo, hi) => {
  const by = mkoAct(lo, hi), WS = webSeries(), ov = (e) => !!e && !!e.start && e.start <= hi && (e.end || e.start) >= lo;
  const vis = (r) => r.leads || r.deals || r.cost || ov(r.ev), out = [], used = new Set(), kids = new Map();
  const topCat = (r) => { const c = [...r.cats.entries()].sort((a, b) => b[1] - a[1])[0]; return c ? c[0] : ''; };
  WS.ser.forEach((g, nm) => {   /* a webinar series: its sessions and the older codes that are the series' own */
    const codes = g.sess.map((e) => e.slug).concat([...by.keys()].filter((c) => !by.get(c).nc && !WS.slugs.has(c) && WS.baseOf.get(c) === nm)), rs = codes.map((c) => by.get(c) || Object.assign(mkoNew(c), { code: c }));
    codes.forEach((c) => used.add(c));
    const s = Object.assign(mkoSum(rs), { id: 'series:' + nm, name: nm, group: 'Webinars', series: true, codes, regs: 0, att: 0 });
    rs.forEach((r) => { if (r.ev && ov(r.ev)) { s.regs += r.ev.regs || 0; s.att += r.ev.att || 0; } });
    s.detail = L.n(s.att) + ' of ' + L.n(s.regs) + (s.regs ? ' (' + L.pct(s.att / s.regs) + ')' : '');
    kids.set(s.id, rs.filter((r) => vis(r)).map((r) => Object.assign(r, { id: r.code, name: codeName(r.code), group: 'Webinars', sess: true, detail: (r.ev ? (r.ev.start || '') + ' · ' : '') + L.n((r.ev && r.ev.att) || 0) + ' of ' + L.n((r.ev && r.ev.regs) || 0) })));
    if (rs.some(vis)) out.push(s);
  });
  const ncRows = [];
  by.forEach((r, c) => {
    if (used.has(c) || !(vis(r) )) return;
    if (r.nc) { ncRows.push(Object.assign(r, { id: c, name: (r.cat ? atLbl('c', r.cat) : 'No source') + ' · no campaign recorded', group: 'Campaigns', sess: true, detail: atLbl('c', r.cat) })); return; }
    const e = r.ev, isWeb = !!(e && e.web) || r.web, g = e && !e.web ? 'Events' : (isWeb ? 'Webinars' : 'Campaigns');
    out.push(Object.assign(r, { id: c, name: codeName(c), group: g, detail: g === 'Events' ? (e.start ? e.start + (e.end && e.end !== e.start ? ' – ' + e.end : '') : '–') : g === 'Webinars' ? L.n((e && e.att) || 0) + ' of ' + L.n((e && e.regs) || 0) + (e && e.regs ? ' (' + L.pct((e.att || 0) / e.regs) + ')' : '') : atLbl('c', topCat(r)) || '–' }));
  });
  if (ncRows.length) { const t = Object.assign(mkoSum(ncRows), { id: '~', name: 'No campaign recorded', group: 'Campaigns', series: true, nc: true, detail: '' }); kids.set('~', ncRows.sort((a, b) => b.leads - a.leads)); out.push(t); }
  out.sort((a, b) => (a.nc ? 1 : 0) - (b.nc ? 1 : 0) || (b.ev ? b.ev.start || '' : '').localeCompare(a.ev ? a.ev.start || '' : '') || b.leads - a.leads || a.name.localeCompare(b.name));
  out.kids = kids;
  return out;
};
const MKO_DETAIL = { Events: 'Date', Webinars: 'Attended', Campaigns: 'Type' };
D('mko_act', ['lead_attr', 'deal_lead', 'act_events', 'mkt_activity'], (el) => {
  const draw = () => {
    el.replaceChildren();
    const { lo, hi } = mkRange(), rows = mkoRows(lo, hi), sel = dash.params().act, kids = rows.kids;
    if (!rows.length) { const p = document.createElement('p'); p.className = 'lx-empty'; p.textContent = 'Nothing in this period'; el.appendChild(p); return; }
    const t = document.createElement('table'), head = t.createTHead().insertRow(), body = t.createTBody();
    ['Name', 'Detail', 'Leads', 'MQLs', 'MQL → SQL', 'Deals (won)', 'Won to date', 'Pipeline', 'Cost', 'ROI'].forEach((h, i) => { const th = document.createElement('th'); th.textContent = h; th.className = i < 2 ? '' : 'n'; head.appendChild(th); });
    const cells = (tr, r) => {
      const c = (txt, small) => { const td = tr.insertCell(); td.className = 'n'; td.textContent = txt; if (small) { const s = document.createElement('small'); s.style.display = 'block'; s.style.opacity = '.7'; s.textContent = small; td.appendChild(s); } };
      c(L.n(r.leads)); c(L.n(r.mqls), L.n(mkOrgSum(r.pumM)) + ' PuM'); c(mkSqlPct(r)); c(L.n(r.deals) + ' (' + L.n(r.won) + ')'); c(mkGbp(r.wonAmt), L.n(mkOrgSum(r.pumW)) + ' PuM'); c(mkGbp(r.pipe)); c(r.cost ? mkGbp(r.cost) : '–'); c(mkRoi(r));
    };
    ['Events', 'Webinars', 'Campaigns'].forEach((g) => {
      const top = rows.filter((r) => r.group === g);
      if (!top.length) return;
      const hr = body.insertRow(); hr.className = 'mko-grp'; hr.style.fontWeight = '600'; hr.style.background = 'rgba(128,128,128,.12)';
      hr.insertCell().textContent = g; hr.insertCell().textContent = MKO_DETAIL[g]; cells(hr, mkoSum(top));
      top.forEach((r) => {
        const add = (x, child) => {
          const tr = body.insertRow(); tr.style.cursor = 'pointer'; if (sel === x.id) tr.className = 'on';
          const n = tr.insertCell(); n.textContent = (child ? '↳ ' : '') + (x.series ? (actOpen.has(x.id) ? '▾ ' : '▸ ') : '') + x.name; if (child) n.style.paddingLeft = '16px';
          tr.insertCell().textContent = x.detail || ''; cells(tr, x);
          tr.addEventListener('click', () => { if (x.series) { if (actOpen.has(x.id)) actOpen.delete(x.id); else actOpen.add(x.id); } dash.setParams({ act: sel === x.id ? null : x.id }); draw(); });
        };
        add(r, false);
        if (r.series && actOpen.has(r.id)) (kids.get(r.id) || []).forEach((k) => add(k, true));
      });
    });
    const box = document.createElement('div'); box.className = 'lx-scroll'; box.appendChild(t); el.appendChild(box);
  };
  draw();
}, true);
/* one leads list: every MQL lead created in the period; click a row of the activity table to see all of that row's leads (the non-MQL ones too) */
D('mko_leads', ['lead_attr', 'deal_lead', 'act_events', 'mql_leads_a', 'mql_leads_b', 'prosp_leads', 'strat_leads', 'lead_rows_a', 'lead_rows_b'], (el) => {
  el.replaceChildren();
  const { lo, hi } = mkRange(), LD = (ATA().leads) || {}, p = dash.params(), act = p.act, inW = (d) => !!d && d >= lo && d <= hi, rows0 = mkoRows(lo, hi), kids = rows0.kids;
  let codes = null, nc = null, title = 'MQL leads created in the period';
  if (act) {
    const hit = rows0.find((r) => r.id === act) || [].concat(...[...kids.values()]).find((r) => r.id === act);
    if (hit) { title = 'Leads from ' + hit.name; if (hit.series) codes = new Set(hit.nc ? null : hit.codes); if (hit.nc && hit.series) nc = new Set(kids.get('~').map((r) => r.cat)); else if (hit.nc) nc = new Set([hit.cat]); else if (!hit.series) codes = new Set([hit.code]); }
  }
  const ids = Object.keys(LD).filter((i) => { const a = LD[i]; if (!inW(a.cr)) return false; if (!act || (!codes && !nc)) return !!a.mq && (!p.chan || mkChanOf(a.c) === p.chan); return nc ? !a.d2 && nc.has(a.c || '') : codes.has(a.d2); });
  const nm = new Map([].concat(L.rows('mql_leads_a') || [], L.rows('mql_leads_b') || [], L.rows('prosp_leads') || [], L.rows('strat_leads') || []).map((r) => [String(r.id), r]));
  const rows = ids.map((i) => Object.assign({ id: i }, nm.get(i) || {}, LD[i])).sort((a, b) => (a.cr < b.cr ? 1 : -1));
  const h = document.createElement('p'); h.className = 'note'; h.id = 'mko-leads-title'; h.textContent = title + ' (' + L.n(rows.length) + ')' + (act ? ' · click the row again to go back to all MQL leads' : ''); el.appendChild(h);
  const box = document.createElement('div'); el.appendChild(box);
  L.table(box, [{ h: 'Lead', w: 220, f: (r) => r.n || r.name || '–', link: (r) => L.hs('0-136', r.id) }, { h: 'Created', f: (r) => r.cr, s: (r) => r.cr }, { h: 'MQL', f: (r) => (r.mq ? 'Yes' : 'No') }, { h: 'Lead source', f: (r) => srcTxt(r) },
    { h: 'Campaign / event', f: (r) => (r.d2 ? campName(r.d2) : '–') }, { h: 'Converting touch', f: (r) => ctTxt(r) }, { h: 'Stage now', f: (r) => r.stage || '–' }, { h: 'PuM', num: 1, f: (r) => (r.pl ? L.n(r.pl) : '–'), s: (r) => r.pl || 0 }, { h: 'Owner', f: (r) => mkoOwner(r.id) }], rows, {});
}, true);
/*ATTR-OPS1-END*/
