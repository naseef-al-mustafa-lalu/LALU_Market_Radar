/* Customer Success › Expansion: subscription customers whose NHS list has grown past the size they signed for (window.CS.expansion, built by the sync from the
   practice figures Atlas holds). No figure is written here. The sorting helpers below are the ones the other pages use (the build copies them from Main.js). */
var CS = window.CS || {}, X = CS.expansion || {}, M = CS.meta || {};
function fmt(n) { return Number(n || 0).toLocaleString('en-GB'); }
function gbp(v) { return (v < 0 ? '−' : '') + '£' + Math.round(Math.abs(v)).toLocaleString('en-GB'); }
var MON_ABBR = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
function fd(iso) { if (!iso) return '–'; var p = String(iso).slice(0, 10).split('-'); return Number(p[2]) + ' ' + MON_ABBR[Number(p[1]) - 1] + ' ' + p[0]; }
/*SORT_HELPERS*/
class Component extends DCLogic {
constructor(props) {
  super(props);
  this.state = { sorts: {}, status: 'all', moved: false, model: 'all', q: '' };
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
  const tile = function (label, value, sub, color) { return { label: label, value: value, sub: sub, color: color || '#232A42' }; };
  const models = Array.from(new Set((X.rows || []).map(function (r) { return r.m; }))).sort();
  const opt = function (v, l, cur) { return { v: v, l: l, sel: v === cur }; };
  const specs = { rows: { cols: [['n', 'Practice'], ['c', 'Code'], ['plan', 'Plan'], ['base', 'Signed for', 'right'], ['now', 'List now', 'right'], ['chg', 'Change', 'right'], ['move', 'Tier'], ['arrV', 'Contracted ARR', 'right'], ['upV', 'Est. extra a year', 'right'], ['stV', 'Review'], ['renV', 'Renewal'], ['se', 'CSM sentiment']] } };
  const csv = function () {
    const cell = function (v) { const s = v === null || v === undefined ? '' : String(v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
    const head = ['Practice', 'Code', 'Plan', 'Signed for', 'Signed tier', 'List now', 'Tier now', 'Change', 'Change %', 'Contracted ARR', 'Estimated extra a year', 'Review', 'Review from', 'Contract start', 'Renewal', 'Notice date', 'CSM sentiment'];
    const lines = [head].concat(rows.map(function (r) { return [r.n, r.c, r.m === 'eMR+ SAR Only' ? 'SAR only' : 'All reports', r.base, r.tb, r.now, r.tn, r.diff, r.pct, r.arr, r.uplift, r.status === 'due' ? 'Review due' : 'Waiting', r.from, r.start, r.renewal, r.notice, r.csm]; })).map(function (l) { return l.map(cell).join(','); });
    const blob = new Blob(['﻿' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'expansion-opportunities.csv'; document.body.appendChild(a); a.click(); document.body.removeChild(a); setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
  };
  return __sortTables(this, {
    tx: { lede: 'Subscription customers whose NHS list is ' + P.pct + '% or more above the size they signed for. A contract review can be raised ' + P.months + ' months after the contract start.',
          count: fmt(rows.length) + ' of ' + fmt(C.over || 0) + ' customers', empty: !rows.length, assessed: fmt(C.customers || 0) },
    kpis: [tile('Customers over ' + P.pct + '%', fmt(C.over || 0), 'Of ' + fmt(C.customers || 0) + ' subscription customers assessed'),
           tile('Contract review due', fmt(C.due || 0), gbp(C.upliftDue || 0) + ' a year estimated', '#8F1D1A'),
           tile('Waiting out the ' + P.months + ' months', fmt(C.waiting || 0), 'Over ' + P.pct + '%, too soon to review', '#8A3B00'),
           tile('Size tier moved', fmt(C.moved || 0), 'Now in a larger tier than signed'),
           tile('Estimated extra value', gbp(C.uplift || 0), 'A year, at today’s list sizes · ' + gbp(C.arr || 0) + ' contracted')],
    rows: list, hasRows: list.length > 0, q: st.q, onQuery: function (e) { self.setState({ q: e.target.value }); },
    statusOpts: [opt('all', 'Any review status', st.status), opt('due', 'Review due', st.status), opt('waiting', 'Waiting', st.status)], status: st.status,
    setStatus: function (e) { self.setState({ status: e.target.value }); },
    modelOpts: [opt('all', 'Any plan', st.model)].concat(models.map(function (m) { return opt(m, m === 'eMR+ SAR Only' ? 'SAR only' : 'All reports', st.model); })), model: st.model,
    setModel: function (e) { self.setState({ model: e.target.value }); },
    moved: st.moved ? 'true' : 'false', movedBg: st.moved ? '#E6EDFB' : '#FFFFFF', movedBorder: st.moved ? '#1F4FB8' : '#C5CCD5', toggleMoved: function () { self.setState({ moved: !st.moved }); },
    download: csv, clear: function () { self.setState({ status: 'all', moved: false, model: 'all', q: '' }); },
    gapNote: C.gaps ? fmt(C.gaps) + ' customers have no contracted list size and cannot be assessed: see Data quality.' : '', hasGaps: !!C.gaps
  }, specs);
}
}
