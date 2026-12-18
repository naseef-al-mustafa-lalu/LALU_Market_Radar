/* Customer Success › Expansion: subscription customers whose NHS list has grown past the size they signed for (window.CS.expansion, built by the sync from the
   practice figures Atlas holds). No figure is written here. The sorting helpers below are the ones the other pages use (the build copies them from Main.js). */
var CS = window.CS || {}, X = CS.expansion || {}, M = CS.meta || {};
var VIEW = 'growth';   // the build sets 'offset' on the Fee offset page: each view is its own page (Atlas's second row switches between them)
function fmt(n) { return Number(n || 0).toLocaleString('en-GB'); }
function gbp(v) { return (v < 0 ? '−' : '') + '£' + Math.round(Math.abs(v)).toLocaleString('en-GB'); }
var MON_ABBR = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
function fd(iso) { if (!iso) return '–'; var p = String(iso).slice(0, 10).split('-'); return Number(p[2]) + ' ' + MON_ABBR[Number(p[1]) - 1] + ' ' + p[0]; }
/*SORT_HELPERS*/
class Component extends DCLogic {
constructor(props) {
  super(props);
  this.state = { sorts: {}, status: 'all', moved: false, model: 'all', q: '', view: VIEW, ovTier: 'all', ovQ: '' };
}
renderVals() {
  const self = this, st = this.state, C = X.counts || {}, P = X.params || { pct: 5, months: 3 };
  const rows = (X.rows || []).filter(function (r) {
    if (st.status !== 'all' && r.status !== st.status) return false;
    if (st.moved && !r.moved) return false;
    if (st.model !== 'all' && r.m !== st.model) return false;
    const q = st.q.trim().toLowerCase();
    return !q || r.n.toLowerCase().indexOf(q) >= 0 || r.c.toLowerCase().indexOf(q) >= 0;
  });
  const sz = function (n, t) { return n ? fmt(n) + (t ? ' ' + t : '') : '–'; };
  const list = rows.map(function (r) {
    return { n: r.n, c: r.c, plan: r.m === 'eMR+ SAR Only' ? 'SAR only' : 'All reports', baseL: sz(r.base, r.tb), nowL: sz(r.now, r.tn), base: r.base || 0, now: r.now || 0,
      chgL: (r.diff > 0 ? '+' : '') + fmt(r.diff) + ' (' + (r.pct > 0 ? '+' : '') + r.pct + '%)', chg: r.pct, move: r.moved ? r.tb + ' → ' + r.tn : '–', arr: r.arr ? gbp(r.arr) : '–', arrV: r.arr || 0,
      upV: r.uplift || 0, up: r.uplift ? gbp(r.uplift) : '–', rev: r.status === 'due' ? 'Review due' : 'From ' + fd(r.from), revBg: r.status === 'due' ? '#FDE2E1' : '#FBE7D5', revFg: r.status === 'due' ? '#8F1D1A' : '#8A3B00',
      stV: r.status === 'due' ? 0 : 1, ren: fd(r.renewal), renV: r.renewal || '', se: r.csm || '–',
      open: function () { try { window.localStorage.setItem('csmPractice', r.c); window.localStorage.removeItem('csmProfileNote'); } catch (e) {} if (window.__csPractice) window.__csPractice(r.c); } };
  });
  const tile = function (label, value, sub, color) { return { label: label, value: value, sub: sub, color: color || '#232A42', hasTrio: false, valueDisplay: 'block' }; };
  const trio = function (label, nums, caps, sub, color) { const t = tile(label, '', sub, color); t.hasTrio = true; t.valueDisplay = 'none'; t.n1 = nums[0]; t.n2 = nums[1]; t.n3 = nums[2]; t.c1 = caps[0]; t.c2 = caps[1]; t.c3 = caps[2]; return t; };   // three values side by side, like the Overview's paired tiles
  const models = Array.from(new Set((X.rows || []).map(function (r) { return r.m; }))).sort();
  const opt = function (v, l, cur) { return { v: v, l: l, sel: v === cur }; };
  const OV = X.offset || {}, OC = OV.counts || {}, OP = OV.params || { off1: 150, off2: 125 };
  const ovAll = (OV.rows || []).filter(function (r) {
    if (st.ovTier !== 'all' && String(r.tier) !== st.ovTier) return false;
    const q = st.ovQ.trim().toLowerCase();
    return !q || r.n.toLowerCase().indexOf(q) >= 0 || r.c.toLowerCase().indexOf(q) >= 0;
  });
  const TIER = { 1: ['Priority 1', '#FDE2E1', '#8F1D1A'], 2: ['Priority 2', '#FBE7D5', '#8A3B00'], 3: ['Priority 3', '#E6EDFB', '#1F4FB8'] };
  const TL = { 1: OP.off1 + '% or more', 2: OP.off2 + '% to under ' + OP.off1 + '%', 3: '100% to under ' + OP.off2 + '%' };   // the priority groups are shown as their thresholds
  const pc = function (v) { return v === null || v === undefined ? '–' : v + '%'; };
  const ovList = ovAll.map(function (r) {
    return { n: r.n, c: r.c, plan: r.m === 'sar' ? 'SAR only' : 'All reports', tierV: r.tier, tierL: TL[r.tier], tierBg: TIER[r.tier][1], tierFg: TIER[r.tier][2], sinceV: r.since, sinceL: pc(r.since),
      lastV: r.last === null || r.last === undefined ? -1 : r.last, lastL: pc(r.last), paceV: r.pace === null || r.pace === undefined ? -1 : r.pace, paceL: pc(r.pace), feesV: r.fees || 0, feesL: gbp(r.fees || 0),
      costV: r.cost || 0, costL: gbp(r.cost || 0), surV: r.surplus || 0, surL: '+' + gbp(r.surplus || 0), pumV: r.pum || 0, pumL: r.pum ? fmt(r.pum) : '–', priceV: r.price || 0, priceL: r.price ? '£' + r.price.toFixed(4) : '–', priceTip: r.priceSrc === 'contract' ? 'Net rate on the contract' : r.priceSrc === 'ACV' ? 'ACV over patients over 12 months' : '', upPctV: r.upPct || 0, upPctL: (r.upPct || 0) + '%', upV: r.uplift || 0, upL: r.uplift ? gbp(r.uplift) : '–', renV: r.renewal || '', ren: r.renewal || '–', se: r.csm || '–',
      open: function () { try { window.localStorage.setItem('csmPractice', r.c); window.localStorage.removeItem('csmProfileNote'); } catch (e) {} if (window.__csPractice) window.__csPractice(r.c); } };
  });
  const csvOf = function (head, lines, name) {
    const cell = function (v) { const t = v === null || v === undefined ? '' : String(v); return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t; };
    const blob = new Blob(['\uFEFF' + [head].concat(lines).map(function (l) { return l.map(cell).join(','); }).join('\r\n')], { type: 'text/csv;charset=utf-8' });
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); document.body.removeChild(a); setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
  };
  const downloadOv = function () {
    csvOf(['Practice', 'Code', 'Patients under management', 'Price per patient per month', 'Uplift %', 'Threshold', 'Covered since go-live %', 'Year at pace %', 'Fees since go-live', 'Subscription since go-live', 'Surplus', 'ACV uplift'],
      ovAll.map(function (r) { return [r.n, r.c, r.pum, r.price, r.upPct, TL[r.tier], r.since, r.pace, r.fees, r.cost, r.surplus, r.uplift]; }), 'fee-offset-above-100.csv');
  };
  const unWhy = {}; (X.unassessed || []).forEach(function (u) { (unWhy[u.why] = unWhy[u.why] || []).push(u.c); });
  const isOff = st.view === 'offset', btn = function (on) { return on ? ['#1F4FB8', '#E6EDFB'] : ['#C5CCD5', '#FFFFFF']; };
  const specs = { ovRows: { cols: [['n', 'Practice'], ['pumV', 'PuM', 'right'], ['priceV', 'Price', 'right'], ['upPctV', 'Uplift %', 'right'], ['tierV', 'Threshold'], ['sinceV', 'Covered', 'right'], ['paceV', 'Year at pace', 'right'],
                                  ['feesV', 'Fees', 'right'], ['costV', 'Subscription', 'right'], ['surV', 'Surplus', 'right'], ['upV', 'ACV uplift', 'right']] },
    rows: { cols: [['n', 'Practice'], ['plan', 'Plan'], ['base', 'Signed for', 'right'], ['now', 'List now', 'right'], ['chg', 'Change', 'right'], ['move', 'Tier'], ['arrV', 'Contracted ARR', 'right'], ['upV', 'Est. extra a year', 'right'], ['stV', 'Review'], ['renV', 'Renewal'], ['se', 'CSM sentiment']] } };
  const csv = function () {
    const cell = function (v) { const s = v === null || v === undefined ? '' : String(v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
    const head = ['Practice', 'Code', 'Plan', 'Signed for', 'Signed tier', 'List now', 'Tier now', 'Change', 'Change %', 'Contracted ARR', 'Estimated extra a year', 'Review', 'Review from', 'Contract start', 'Renewal', 'Notice date', 'CSM sentiment'];
    const lines = [head].concat(rows.map(function (r) { return [r.n, r.c, r.m === 'eMR+ SAR Only' ? 'SAR only' : 'All reports', r.base, r.tb, r.now, r.tn, r.diff, r.pct, r.arr, r.uplift, r.status === 'due' ? 'Review due' : 'Waiting', r.from, r.start, r.renewal, r.notice, r.csm]; })).map(function (l) { return l.map(cell).join(','); });
    const blob = new Blob(['﻿' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'expansion-opportunities.csv'; document.body.appendChild(a); a.click(); document.body.removeChild(a); setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
  };
  const pumSub = function (c) { return c.pumUp === undefined ? '' : '\u2248 ' + fmt(c.pumUp) + ' PuM at each practice\u2019s own rate' + (c.pumDefault ? ' (' + c.pumDefault + ' at the 8p default)' : ''); };   // extra ACV / (rate x 12), summed per practice
  return __sortTables(this, {
    tx: { lede: isOff ? 'Subscription customers whose report fees have covered the whole subscription since go-live (100% or more), in priority tiers by how far above 100% they are.' : 'Subscription customers whose NHS list is ' + P.pct + '% or more above the size they signed for. A contract review can be raised ' + P.months + ' months after the contract start.',
          count: fmt(rows.length) + ' of ' + fmt(C.over || 0) + ' customers', empty: !rows.length, assessed: fmt(C.customers || 0),
          ovCount: fmt(ovList.length) + ' of ' + fmt(OC.over || 0) + ' practices', ovEmpty: !ovList.length, t1Rule: OP.off1 + '%', t2Rule: OP.off2 + '% to ' + OP.off1 + '%' },
    kpis: [tile('Estimated extra ACV', gbp(C.uplift || 0), pumSub(C)),
           tile('Customers over ' + P.pct + '%', fmt(C.over || 0), 'Of ' + fmt(C.customers || 0) + ' subscription customers assessed'),
           tile('Contract review due', fmt(C.due || 0), gbp(C.upliftDue || 0) + ' a year estimated', '#8F1D1A'),
           tile('Waiting out the ' + P.months + ' months', fmt(C.waiting || 0), 'Over ' + P.pct + '%, too soon to review', '#8A3B00'),
           tile('Size tier moved', fmt(C.moved || 0), 'Now in a larger tier than signed')],
    isGrowth: !isOff, isOffset: isOff, showGrowth: function () { self.setState({ view: 'growth' }); }, showOffset: function () { self.setState({ view: 'offset' }); },
    growthBorder: btn(!isOff)[0], growthBg: btn(!isOff)[1], offsetBorder: btn(isOff)[0], offsetBg: btn(isOff)[1],
    offKpis: [tile('Estimated extra ACV', gbp(OC.uplift || 0), pumSub(OC)),
              tile('Practices above 100%', fmt(OC.over || 0), 'Of ' + fmt(C.customers || 0) + ' subscription customers'),
              trio('By priority', [fmt(OC.t1 || 0), fmt(OC.t2 || 0), fmt(OC.t3 || 0)], [OP.off1 + '%+', OP.off2 + '%+', '100%+'], 'Priority 1, 2 and 3 by fee offset'),
              tile('Fees above the subscription', gbp(OC.surplus || 0), 'Since go-live, across these practices')],
    ovRows: ovList, ovQ: st.ovQ, onOvQuery: function (e) { self.setState({ ovQ: e.target.value }); },
    ovTierOpts: [opt('all', 'Any threshold', st.ovTier), opt('1', TL[1], st.ovTier), opt('2', TL[2], st.ovTier), opt('3', TL[3], st.ovTier)], ovTier: st.ovTier,
    setOvTier: function (e) { self.setState({ ovTier: e.target.value }); }, clearOv: function () { self.setState({ ovTier: 'all', ovQ: '' }); }, downloadOv: downloadOv,
    rows: list, hasRows: list.length > 0, q: st.q, onQuery: function (e) { self.setState({ q: e.target.value }); },
    statusOpts: [opt('all', 'Any review status', st.status), opt('due', 'Review due', st.status), opt('waiting', 'Waiting', st.status)], status: st.status,
    setStatus: function (e) { self.setState({ status: e.target.value }); },
    modelOpts: [opt('all', 'Any plan', st.model)].concat(models.map(function (m) { return opt(m, m === 'eMR+ SAR Only' ? 'SAR only' : 'All reports', st.model); })), model: st.model,
    setModel: function (e) { self.setState({ model: e.target.value }); },
    moved: st.moved ? 'true' : 'false', movedBg: st.moved ? '#E6EDFB' : '#FFFFFF', movedBorder: st.moved ? '#1F4FB8' : '#C5CCD5', toggleMoved: function () { self.setState({ moved: !st.moved }); },
    download: csv, clear: function () { self.setState({ status: 'all', moved: false, model: 'all', q: '' }); },
    gapNote: [C.gaps ? fmt(C.gaps) + ' customers have no contracted list size and cannot be assessed: see Data quality.' : '',
              C.unassessed ? fmt(C.unassessed) + ' subscription customers in Atlas could not be assessed: ' + Object.keys(unWhy).map(function (k) { return unWhy[k].length + ' (' + k.charAt(0).toLowerCase() + k.slice(1) + ')'; }).join(', ') + '.' : ''].filter(Boolean).join(' '),
    hasGaps: !!(C.gaps || C.unassessed)
  }, specs);
}
}
