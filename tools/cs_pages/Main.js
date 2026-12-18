/* Customer Success › Overview: the page logic, reading the synced datasets (window.CS.overview, CS.meta). No figure is written here.
   tools/build_cs_dashboard.py puts this in place of the design's script; the design's template and styles are kept. */
var CS = window.CS || {}, O = CS.overview || {}, M = CS.meta || {}, DQ = O.dq || [];
var TYPE_COL = { 'SAR': '#1F4FB8', 'PIP': '#F0A04B', 'Insurance': '#2A9D8F', 'UC & ESA': '#8E5CD9', 'DWP – Health Assessment': '#E76F8A', 'Patient Reports': '#6BAED6', 'MoD': '#A3762C', 'Legal, Court & Police': '#4D5B6A', 'Occupational Health': '#C9B037', 'Other': '#9AA5B1', 'Not recorded': '#C5CCD5' };
var MODEL_COL = { 'eMR+ Freemium': '#7F9BD8', 'eMR+ Subscription': '#1F4FB8', 'Not recorded': '#B8C0C9' };
var REASON_TONE = { 'Notice date soon': ['#FBE7D5', '#8A3B00'], 'Notice date passed': ['#FBE7D5', '#8A3B00'], 'Renewal due': ['#E6EDFB', '#163A87'], 'Volume drop': ['#E6EDFB', '#163A87'], 'Backlog': ['#EEF2F6', '#3D4752'],
  'Breaching freemium': ['#F3E8FF', '#5B21B6'], 'Pilot ending': ['#E3F4EE', '#0F5B45'], 'Pilot overdue': ['#E3F4EE', '#0F5B45'], 'CSM sentiment At-Risk': ['#FDE2E1', '#8F1D1A'], 'Leaving on 31st Jan': ['#FDE2E1', '#8F1D1A'], 'Health status At-Risk': ['#FDE2E1', '#8F1D1A'] };
var MONTH_NAMES = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];   // by month number: en-GB short names are not stable ('Sept'), which printed "undefined"
var FILTER_OF = { notice: ['Notice date soon', 'Notice date passed'], drop: ['Volume drop'], backlog: ['Backlog'], breach: ['Breaching freemium'], pilot: ['Pilot ending', 'Pilot overdue'], sentiment: ['CSM sentiment At-Risk'] };
var MONTH_FULL = { Jan: 'January', Feb: 'February', Mar: 'March', Apr: 'April', May: 'May', Jun: 'June', Jul: 'July', Aug: 'August', Sep: 'September', Oct: 'October', Nov: 'November', Dec: 'December' };
/* A practice link opens that practice's profile (the same way All practices and Expansion do); a row with no code is plain text, never a name search. */
function openOf(code) { return function () { try { window.localStorage.setItem('csmPractice', code); window.localStorage.removeItem('csmProfileNote'); } catch (e) {} if (window.__csPractice) window.__csPractice(code); }; }
function linkOf(code) { var has = !!code && code !== 'No code' && code !== '–'; return { open: has ? openOf(code) : function () {}, linkDisplay: has ? 'inline' : 'none', textDisplay: has ? 'none' : 'inline', hasCode: has }; }
function withLink(r) { return Object.assign({}, r, linkOf(r && r.code)); }
function fmt(n) { return Number(n || 0).toLocaleString('en-GB'); }
function gbp(v) { return (v < 0 ? '−' : '') + '£' + Math.round(Math.abs(v)).toLocaleString('en-GB'); }
function maxOf(a) { return Math.max.apply(null, a.concat([1])); }
function tile(k) {   // a tile as the template draws it: one figure, two figures side by side (pair) or segments
  var t = Object.assign({ hasValue: !k.segs && !k.pair, hasSegs: !!k.segs, hasPair: !!k.pair, valueDisplay: k.pair ? 'none' : 'block', pairColor: k.color || '#232A42', note: '', segCols: 3 }, k);
  if (k.pair) { t.p1n = k.pair[0]; t.p1l = k.pair[1]; t.p2n = k.pair[2]; t.p2l = k.pair[3]; }
  if (k.segList) { t.hasValue = false; t.hasSegs = true; t.segs = k.segList; t.segCols = k.segList.length; }   // a figure with its breakdown under it (the pilot tile: the statuses only, no total)
  if (k.segs) t.segs = [{ n: k.segs[0], l: 'Healthy', bg: '#E3F4EE', fg: '#0F5B45', dot: '#2A9D8F' }, { n: k.segs[1], l: 'Neutral', bg: '#EEF2F6', fg: '#3D4752', dot: '#8A949E' }, { n: k.segs[2], l: 'At-Risk', bg: '#FBE7D5', fg: '#8A3B00', dot: '#C2410C' }];
  if (k.segList && k.info === undefined && typeof k.sub === 'string') {   // data built before the shorter pilot line: shorten it here, the note goes to the (i)
    var pm = k.sub.match(/^(\d+ not scored) \(([^)]*)\)/), ev = k.sub.match(/\s*·?\s*Healthy includes (\d+) Evangelist/), notes = [];
    if (pm) { t.sub = t.sub.replace(pm[0], pm[1]); notes.push('Not scored: ' + pm[2]); }
    if (ev) { t.sub = t.sub.replace(ev[0], ''); notes.push('Healthy includes ' + ev[1] + ' Evangelist'); }
    t.sub = t.sub.replace(/ending in the next (\d+) days/, 'ending \u2264$1 days'); if (notes.length) k = Object.assign({}, k, { info: notes.join('; ') });
  }
  t.info = k.info || ''; t.infoD = k.info ? 'inline-flex' : 'none';   // an (i) beside the label when the tile has a note
  return t;
}
function __sv(v) { if (v === null || v === undefined) return null; if (typeof v === 'number') return v; var s = String(v).trim(); if (s === '' || s === '–' || s === '-') return null; var c = s.replace(/[£,%+]/g, '').replace(/−/g, '-').replace(/\s*(days|d|\/ yr|×)$/, ''); if (c !== '' && !isNaN(c)) return parseFloat(c); if (/\d{4}/.test(s)) { var t = Date.parse(s); if (!isNaN(t)) return t; } return s.toLowerCase(); }
function __sortRows(rows, k, dir, pin) { var keep = rows.filter(function (r) { return pin && pin(r); }); var rest = rows.filter(function (r) { return !(pin && pin(r)); }); rest = rest.slice().sort(function (a, b) { var x = __sv(a[k]), y = __sv(b[k]); if (x === null && y === null) return 0; if (x === null) return 1; if (y === null) return -1; if (typeof x !== typeof y) { x = String(x); y = String(y); } if (typeof x === 'string') return x.localeCompare(y) * dir; return (x - y) * dir; }); return rest.concat(keep); }
function __sortTables(self, v, specs) { var so = self.state.sorts || {}; Object.keys(specs).forEach(function (list) { var sp = specs[list]; var cur = so[list]; if (cur && !sp.inline && v[list]) v[list] = __sortRows(v[list], cur.k, cur.dir, sp.pin); v['h_' + list] = sp.cols.map(function (c) { var on = !!cur && cur.k === c[0] && c[0] !== null; return { label: c[1], align: c[2] || 'left', can: c[0] !== null, arrow: on ? (cur.dir === 1 ? '▲' : '▼') : '', aria: on ? (cur.dir === 1 ? 'ascending' : 'descending') : 'none', color: on ? '#232A42' : '#5B6678', sort: function () { if (c[0] === null) return; var n = Object.assign({}, so); n[list] = { k: c[0], dir: on ? -cur.dir : (c[2] === 'right' ? -1 : 1) }; self.setState({ sorts: n }); } }; }); }); return v; }

class Component extends DCLogic {
constructor(props) {
  super(props);
  this.state = { sorts: {}, pumMode: 'patient', hidden: {}, tab: 'summary', dqIssue: 'All', dqQ: '', dqLimit: 25, attn: 'all' };
}
renderVals() {
  const self = this;
  // The Period dropdown: the month chosen (window.CS.month, shared with All practices) swaps the Period tiles, the type mix, the top senders and the figures
  // that name the month; the Today tiles and the rest stay as they are. The sync's own month (M.month) uses the overview as published.
  const MOS = (CS.monthly || {}), MOBY = MOS.by || {}, selM = CS.month && MOBY[CS.month] ? CS.month : (CS.meta || {}).month, SEL = MOBY[selM];
  var O = CS.overview || {}, M = CS.meta || {};
  if (SEL && selM !== M.month) {
    O = Object.assign({}, O, { kpis: (O.kpis || []).map(function (k, i) { return i < SEL.kpis.length ? SEL.kpis[i] : k; }), reportKpis: (O.reportKpis || []).map(function (k, i) { return i < SEL.reportKpis.length ? SEL.reportKpis[i] : k; }),
      types: SEL.types, top: SEL.top, topOther: SEL.topOther, counts_of: Object.assign({}, O.counts_of || {}, SEL.c) });
    M = Object.assign({}, M, SEL.meta);
  }
  const selShort = SEL ? SEL.meta.selShort : (M.monthShort ? M.monthShort[M.monthShort.length - 1] : '');
  const periodOpts = (MOS.months || []).slice(-13).reverse().map(function (m) { return { v: m, l: MOBY[m].meta.monthLabel, sel: m === selM }; });
  const onPeriod = function (e) { CS.month = e.target.value; self.setState({ month: e.target.value }); };
  const drill = function (from, label, f) { return function () { try { window.localStorage.setItem('csmDrill', JSON.stringify({ from: from, label: label, f: f })); } catch (e) {} }; };
  const HE = 'Overview · Customer health';
  const hidden = this.state.hidden, C = O.counts_of || {};
  const lab = M.monthShort || [];
  const typeSeries = (O.typeSeries || []).map(function (t) { return [t[0], TYPE_COL[t[0]] || '#9AA5B1', t[1]]; });
  const specs = {"attention": {"cols": [["name", "Practice"], ["code", "Code"], ["why", "Why"], ["detail", "Detail"], ["model", "Model · CSM sentiment"]]}, "pilots": {"cols": [["name", "Practice"], ["svc", "Service"], ["end", "Pilot ends"], ["days", "Days left", "right"], ["sent", "CSM sentiment"]]}, "churnRecent": {"cols": [["name", "Practice"], ["date", "Churned"], ["model", "Model"], ["reason", "Reason"], ["detail", "Detail"]]}, "top": {"cols": [["name", "Practice"], ["code", "Code"], ["oct", selShort || 'Month', "right"], ["sep", M.prevShort || 'Previous', "right"], ["fee", "Fee paying", "right"], ["tat", "Avg turnaround", "right"], ["open", "In progress", "right"], ["rev", "Amount (" + selShort + ")", "right"]]}, "dqRows": {"cols": [["sev", "Priority"], ["a", "Account"], ["i", "Issue"], ["d", "What needs fixing"], ["n", "Records", "right"], [null, "Fix in HubSpot"]], "inline": true}, "renewals": {"cols": [["name", "Practice"], ["rd", "Renewal date"], ["nd", "Notice date"], ["ps", "Pilot start"], ["pr", "Pilot reports", "right"], ["pt", "Pilot turnaround", "right"], ["model", "Model"], ["st", "Stage"], ["se", "CSM sentiment"], ["en", "Engagement"], ["acv", "ACV", "right"]]}};
  const pumV = function () { const c = self.state.pumMode === 'contracted'; return Object.assign({}, (O.pum || {})[c ? 'contracted' : 'patient'] || {}); };
  const pumT = function () { const c = self.state.pumMode === 'contracted'; return ((O.pum || {}).total || {})[c ? 'contracted' : 'patient'] || 0; };
  const cos = Object.assign({}, (O.pum || {}).cos || {}, (O.pum || {}).inList || {});   // the companies shown per product are the practices the click lists (live service, same product); the Sales figures stay in the dataset
  const attnRows = (O.attention || []).filter(function (r) { return self.state.attn === 'all' || (FILTER_OF[self.state.attn] || []).indexOf(r.why) >= 0; });
  const renMax = maxOf((O.renewMonths || []).map(function (r) { return r[1]; })), sentMax = maxOf((O.renewSent || []).map(function (s) { return s[1]; }));
  const fuMax = maxOf(O.fu || []), scoreMax = maxOf((O.scores || []).map(function (s) { return s[1]; }));
  const senMax = maxOf((O.sentiment || []).map(function (s) { return s[1]; })), engMax = maxOf((O.engagement || []).map(function (s) { return s[1]; }));
  const outMax = maxOf((O.outcomes || []).map(function (s) { return s[1]; })), chMax = maxOf((O.churnMonths || []).map(function (s) { return s[1]; }));
  const cmMax = maxOf((O.churnModels || []).map(function (s) { return s[1]; })), modMax = maxOf((O.models || []).map(function (s) { return s[1]; })), crMax = maxOf((O.churn || []).map(function (s) { return s[1]; }));
  const typeMax = maxOf((O.types || []).map(function (t) { return t[1] + t[2] + t[3]; }));
  const cm = (O.churnMonths || []), peak = cm.reduce(function (a, m) { return m[1] > a[1] ? m : a; }, ['', -1]);
  const pastBy = C.renewalPastBy || {}, pastKeys = Object.keys(pastBy).sort().reverse(), pastTxt = pastKeys.slice(0, 4).map(function (k) { return pastBy[k] + ' in ' + MONTH_NAMES[Number(k.slice(5, 7)) - 1] + (Number(k.slice(0, 4)) !== Number(M.year) ? ' ' + k.slice(0, 4) : ''); }).join(', ');
  const lastM = lab[lab.length - 1] || '';
  return __sortTables(this, {
    tx: {
      lastSync: 'Last sync ' + (M.todayLabel || ''), period: M.monthLabel || '', quarter: M.quarter || '', pumCos: fmt((O.pum || {}).companies),
      curShort: selShort, prevLabel: M.prevShort ? 'vs ' + M.prevShort : '', periodLabel: M.monthLabel || '', monthReports: fmt(C.monthReports), monthChg: (O.kpis && O.kpis[0] ? (O.kpis[0].sub.match(/\(([^)]*)\)/) || ['', ''])[1] : ''), gross: gbp(C.gross || 0), credit: 'Credit notes ' + gbp(C.credit || 0),
      net: 'Net ' + gbp(C.net || 0), grossPrev: (M.prevShort || '') + ' gross ' + gbp(C.grossPrev || 0),
      hsSub: fmt(C.services) + ' services · today', scSub: fmt(C.scored) + ' scored · today', hsStatus: 'Customer Health Score status · ' + fmt(C.services) + ' services', atRisk: fmt(C.atRiskStatus), notScored: fmt(C.notScored), scored: 'Customer Health Score · ' + fmt(C.scored) + ' scored',
      pilotStages: 'Current stage of the ' + fmt(C.pilotEntered) + ' services that entered the 90-day pilot', pilotAcross: 'Across the ' + fmt(C.pilotEntered) + ' services that entered the pilot',
      renewNote: (C.renewNoDecision === C.renewals ? 'None of the ' + C.renewals + ' has a renewal decision recorded (Contract Renewal is blank)' : (C.renewals - C.renewNoDecision) + ' of the ' + C.renewals + ' have a renewal decision recorded')
        + (C.renewAllAtRisk === C.renewals ? ', and all ' + C.renewals + ' are At-Risk on the health score, so sentiment is the only signal.' : '.'),
      pastTitle: fmt(C.renewalPastLive) + ' live services are already past their renewal date', pastShow: C.renewalPastLive > 0, pastGo: drill('Overview \u00b7 Renewals', 'Renewal date passed', { rp: ['Yes'] }),
      pastDetail: ' (' + pastTxt + (pastKeys.length > 4 ? ', the rest earlier' : '') + '). Either the contract renewed and the date wasn’t rolled forward, or the service should be churned.',
      renewTable: C.renewals + ' services · ' + gbp(C.renewalAcv || 0) + ' ACV · soonest first', churnTitle: 'Services churned by month, ' + (M.year || ''),
      churnNote: peak[1] > 0 ? peak[1] + ' of the year’s ' + C.churnedYear + ' churned in ' + MONTH_FULL[peak[0]] + '.' + (cm.length && cm[cm.length - 1][0] !== lastM ? ' ' + MONTH_FULL[cm[cm.length - 1][0]] + ' is to the ' + Number((M.today || '').slice(8, 10)) + 'th.' : '') : '',
      allPractices: 'See all ' + fmt(C.practicesAll) + ' practices', allPracticesRow: 'All reports · ' + fmt(C.practices) + ' practices and other senders', otherNote: 'Companies whose reports carry no GP practice code: a company named Patient, PIP assessment providers, insurers and the like. They are in the totals above but are not practices.', reports: fmt(C.monthReports), reportsPrev: fmt(C.monthReportsPrev),
      fee: (C.feePct || 0) + '%', tat: (C.tat || 0) + ' days', inProgress: fmt(C.inProgress), usage: fmt(C.usageWithStatus) + ' services with a usage status. Freemium needs ' + ((CS.settings || {}).minShare || 60) + '% fee-paying reports.',
      scoresAria: 'Health score distribution: ' + (O.scores || []).filter(function (s) { return s[1]; }).map(function (s) { return s[1] + ' score ' + s[0]; }).join(', '),
      renewAria: 'Renewals by month: ' + (O.renewMonths || []).map(function (r) { return MONTH_FULL[r[0]] + ' ' + (r[1] + r[2]); }).join(', '),
      churnAria: 'Services churned by month in ' + (M.year || '') + ': ' + cm.map(function (m) { return MONTH_FULL[m[0]] + ' ' + m[1]; }).join(', ') + (cm.length && cm[cm.length - 1][0] !== lastM ? ' so far' : ''),
      window: 'Next ' + (((CS.settings || {}).a || {}).renewal || 90) + ' days', due: 'Due in the next ' + (((CS.settings || {}).a || {}).renewal || 90) + ' days, by CSM sentiment',
      renewHead: 'Renewals due in the next ' + (((CS.settings || {}).a || {}).renewal || 90) + ' days'
    },
    kpis: (O.kpis || []).map(tile),
    dqQ: this.state.dqQ,
    dqOnQ: function (e) { self.setState({ dqQ: e.target.value, dqLimit: 25 }); },
    dqIssues: (function () {
      const counts = {}; DQ.forEach(function (r) { counts[r.i] = (counts[r.i] || 0) + 1; });
      const names = ['All'].concat(Object.keys(counts).sort(function (a, b) { return counts[b] - counts[a]; }));
      return names.map(function (nm) { const on = self.state.dqIssue === nm;
        return { label: nm === 'All' ? 'All issues' : nm, n: nm === 'All' ? DQ.length : counts[nm], pressed: on ? 'true' : 'false', border: on ? '#1F4FB8' : '#C5CCD5', bg: on ? '#1F4FB8' : '#FFFFFF', fg: on ? '#FFFFFF' : '#232A42', badgeBg: on ? 'rgba(255,255,255,0.2)' : '#EEF2F6', pick: function () { self.setState({ dqIssue: nm, dqLimit: 25 }); } }; });
    })(),
    dqRows: (function () {
      const q = self.state.dqQ.trim().toLowerCase();
      let list = DQ.filter(function (r) { return (self.state.dqIssue === 'All' || r.i === self.state.dqIssue) && (!q || String(r.a).toLowerCase().indexOf(q) >= 0); });
      self._dqTotal = list.length;
      const so = (self.state.sorts || {}).dqRows; if (so) { const km = { sev: 's' }; list = __sortRows(list, km[so.k] || so.k, so.dir); }
      const sev = { 1: ['High', '#8A3B00', '#C2410C'], 2: ['Medium', '#6B4E00', '#E9C46A'], 3: ['Low', '#3D4752', '#9AA5B1'] };
      return list.slice(0, self.state.dqLimit).map(function (r) { return { a: r.a, i: r.i, d: r.d, n: r.n, u: r.u, u2: r.u2 || '', u2Disp: r.u2 ? 'inline-flex' : 'none', o: String(r.o).toLowerCase(), sev: sev[r.s][0], sevFg: sev[r.s][1], sevDot: sev[r.s][2] }; });
    })(),
    dqTotal: (function () { const q = self.state.dqQ.trim().toLowerCase(); return DQ.filter(function (r) { return (self.state.dqIssue === 'All' || r.i === self.state.dqIssue) && (!q || String(r.a).toLowerCase().indexOf(q) >= 0); }).length; })(),
    dqShown: Math.min(self.state.dqLimit, self._dqTotal || 0),
    dqHasMore: (self._dqTotal || 0) > self.state.dqLimit,
    dqMore: function () { self.setState({ dqLimit: self.state.dqLimit + 25 }); },
    pumModes: [['contracted', 'Contracted list size'], ['patient', 'Patient list size']].map(function (p) { const on = self.state.pumMode === p[0]; return { label: p[1], pressed: on ? 'true' : 'false', bg: on ? '#FFFFFF' : 'transparent', shadow: on ? '0 1px 3px rgba(21,32,43,0.15)' : 'none', fg: on ? '#232A42' : '#5B6678', pick: function () { self.setState({ pumMode: p[0] }); } }; }),
    pumContracted: false,
    pumTotal: fmt(pumT()),
    pumBarLabel: 'PuM by product, ' + (self.state.pumMode === 'contracted' ? 'contracted' : 'patient') + ' list size',
    pumSegs: (function () { const V = pumV(), T = pumT() || 1;
      return [['All Reports', V.ar, '#1F5FC4'], ['SAR Only', V.sar, '#9DB8E6'], ['Freemium', V.fr, '#5B95DE'], ['PAYG (eMR+)', V.pg, '#B9D3F2'], ['Self Service', V.ss, '#F0A030']].map(function (g) { return { w: ((g[1] || 0) / T * 100).toFixed(2) + '%', color: g[2], tip: g[0] + ': ' + fmt(g[1]) }; }); })(),
    pumRows: (function () {
      const c = self.state.pumMode === 'contracted', V = pumV(); ['ar', 'sar', 'fr', 'pg', 'ss'].forEach(function (k) { V[k] = V[k] || 0; });
      const T = V.ar + V.sar + V.fr + V.pg + V.ss || 1;
      const seg = function (v, col) { return { w: (v / T * 100).toFixed(2) + '%', color: col }; };
      const go = function (label, f) { return function () { try { window.localStorage.setItem('csmDrill', JSON.stringify({ from: 'Overview · PuM by product', label: 'Live service: ' + ((f && f.pm) || label), f: f })); } catch (e) {} }; };
      const rows = [
        { label: 'ReportSure Fully Managed', v: V.ar + V.sar + V.fr + V.pg, cos: cos.fm, lvl: 0, bg: '#EEF4FD', segs: [seg(V.ar, '#1F5FC4'), seg(V.sar, '#9DB8E6'), seg(V.fr, '#5B95DE'), seg(V.pg, '#B9D3F2')], dot: false, f: { pm: 'ReportSure Fully Managed' } },
        { label: 'Subscription', v: V.ar + V.sar, cos: cos.sub, lvl: 1, bg: '#F7F9FC', segs: [seg(V.ar, '#1F5FC4'), seg(V.sar, '#9DB8E6')], dot: false, f: { pm: 'Subscription' }, note: c ? 'Contracted' : '' },
        { label: 'All Reports', v: V.ar, cos: cos.ar, lvl: 2, bg: 'transparent', segs: [seg(V.ar, '#1F5FC4')], dot: '#1F5FC4', f: { pm: 'eMR+ Subscription (All Reports)' } },
        { label: 'SAR Only', v: V.sar, cos: cos.sar, lvl: 2, bg: 'transparent', segs: [seg(V.sar, '#9DB8E6')], dot: '#9DB8E6', f: { pm: 'eMR+ SAR Only' } },
        { label: 'Freemium', v: V.fr, cos: cos.fr, lvl: 1, bg: 'transparent', segs: [seg(V.fr, '#5B95DE')], dot: '#5B95DE', f: { pm: 'eMR+ Freemium' }, fixed: true },
        { label: 'PAYG (eMR+)', v: V.pg, cos: cos.pg, lvl: 1, bg: 'transparent', segs: [seg(V.pg, '#B9D3F2')], dot: '#B9D3F2', f: { pm: 'eMR+ PAYG' }, fixed: true },
        { label: 'ReportSure Self Service', v: V.ss, cos: cos.ss, lvl: 0, bg: '#FDF3E6', segs: [seg(V.ss, '#F0A030')], dot: false, f: { pm: 'GP eMR (Self Service)' } }
      ];
      return rows.map(function (r) { return { label: r.label + (c && r.fixed ? ' · patient list size' : ''), bg: r.bg, weight: r.lvl === 0 || r.label === 'Subscription' ? '700' : '400', indent: (12 + r.lvl * 20) + 'px', guide: '0', hasDot: !!r.dot, color: r.dot || 'transparent', segs: r.segs, pum: fmt(r.v), share: (r.v / T * 100).toFixed(1) + '%', cos: r.cos, go: go(r.label, r.f) }; });
    })(),
    reportKpis: (O.reportKpis || []).map(tile),
    customerKpis: (O.customerKpis || []).map(tile),
    retentionKpis: (O.retentionKpis || []).map(tile),
    jumps: [['Pilots', fmt(C.inPilot), 'ret-pilots'], ['Renewals', fmt(C.renewals), 'ret-renewals'], ['Churn', fmt(C.churnedYear), 'ret-churn']].map(function (j) { return { label: j[0], n: j[1], go: function () { try { var el = document.getElementById(j[2]); if (el && el.scrollIntoView) el.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (e) {} } }; }),
    pilotResults: O.pilotResults || [],
    renewMonths: (O.renewMonths || []).map(function (r) { return { label: r[0], n: r[1] + r[2], tip: (MONTH_FULL[r[0]] || r[0]) + '\n' + (r[1] + r[2]) + ' renewal' + (r[1] + r[2] === 1 ? '' : 's') + '\nNext 90 days: ' + r[1] + '\nLater: ' + r[2] + '\nClick to list the practices', go: drill('Overview \u00b7 Renewals by month', (MONTH_FULL[r[0]] || r[0]) + ' renewals', { rm: [r[3]] }), inH: Math.round(r[1] / renMax * 140), laterH: Math.round(r[2] / renMax * 140) }; }),
    renewSent: (O.renewSent || []).map(function (s) { const col = { 'Evangelist': '#1F4FB8', 'Healthy': '#4A6FC4', 'Neutral': '#8A949E', 'At-Risk': '#C2410C', 'Not set': '#E3E8EF' }[s[0]]; return { label: s[0], n: s[1], w: (s[1] / sentMax * 100).toFixed(1) + '%', color: col, go: drill('Overview · Renewals', 'Renewal due · CSM sentiment = ' + s[0], { fl: 'Renewal due', se: s[0] === 'Not set' ? '__none' : s[0] }) }; }),
    fuRows: [['Adhering to contract', 0, '#2A9D8F', 'Adering to contact'], ['Slightly breaching', 1, '#E9C46A', 'Slightly breaching contract'], ['Significantly breaching', 2, '#C2410C', 'Significantly breaching contract'], ['No longer sending', 3, '#8A949E', 'No longer sending']].map(function (f) { const v = (O.fu || [])[f[1]] || 0; return { label: f[0], n: v, w: (v / fuMax * 100).toFixed(1) + '%', color: f[2], go: drill('Overview · Freemium usage', 'Freemium usage = ' + f[0], { fu: f[3] }) }; }),
    renewals: (O.renewals || []).map(withLink).map(function (r) { return Object.assign({}, r, { prL: r.pr === null || r.pr === undefined ? '\u2013' : fmt(r.pr), ptL: r.pt === null || r.pt === undefined ? '\u2013' : r.pt.toFixed(1) + ' d' }); }),
    hsRisk: drill(HE, 'Health score status = At-Risk', { hs: 'At-Risk' }),
    hsNone: drill(HE, 'Health score status = Not scored', { hs: '__none' }),
    tSummary: this.state.tab === 'summary', tReports: this.state.tab === 'reports', tCustomers: this.state.tab === 'customers', tRetention: this.state.tab === 'retention', tData: this.state.tab === 'data',
    tabs: [['summary', 'Summary', fmt(O.flagged) + ' flagged'], ['reports', 'Reports', fmt(C.monthReports)], ['customers', 'Customers & health', fmt(C.services) + ' services'], ['retention', 'Pilots & Retention', fmt(C.renewals) + ' renewals'], ['data', 'Data quality', (O.gaps || []).length + ' gaps']].map(function (t, i) {
      const on = self.state.tab === t[0];
      return { n: (i + 1) + '', label: t[1], badge: t[2], pressed: on ? 'true' : 'false', line: on ? '#30B0C0' : 'transparent', weight: '600', color: on ? '#232A42' : '#3D4752', badgeBg: on ? '#E6EDFB' : '#EEF2F6', badgeFg: on ? '#163A87' : '#3D4752', go: function () { self.setState({ tab: t[0] }); } };
    }),
    hasNext: this.state.tab !== 'data',
    nextLabel: { summary: 'Reports', reports: 'Customers & health', customers: 'Pilots & Retention', retention: 'Data quality', data: '' }[this.state.tab],
    goNext: function () { self.setState({ tab: { summary: 'reports', reports: 'customers', customers: 'retention', retention: 'data', data: 'data' }[self.state.tab] }); const top = function () { try { window.scrollTo(0, 0); document.documentElement.scrollTop = 0; document.body.scrollTop = 0; } catch (e) {} }; top(); setTimeout(top, 0); },   // the next page opens at its top
    months: lab.map(function (l, i) {
      const shown = typeSeries.filter(function (t) { return !hidden[t[0]]; });
      const totals = lab.map(function (x, j) { return shown.reduce(function (a, t) { return a + t[2][j]; }, 0); });
      const max = maxOf(totals);
      const segs = shown.slice().reverse().map(function (t) { return { h: Math.round(t[2][i] / max * 200), color: t[1], tip: t[0] + ': ' + fmt(t[2][i]) }; });
      return { label: l, v: fmt(totals[i]), segs: segs };
    }),
    legend: typeSeries.map(function (t) {
      const off = !!hidden[t[0]];
      return { label: t[0], color: t[1], swatch: off ? '#FFFFFF' : t[1], pressed: off ? 'false' : 'true', bg: off ? '#FFFFFF' : '#EEF2F6', border: off ? '#E3E8EF' : '#C5CCD5', text: off ? '#5B6678' : '#232A42', strike: off ? 'line-through' : 'none',
        toggle: function () { const n = Object.assign({}, hidden); n[t[0]] = !off; self.setState({ hidden: n }); } };
    }),
    showAll: function () { self.setState({ hidden: {} }); },
    hideAll: function () { const n = {}; typeSeries.forEach(function (t) { n[t[0]] = true; }); self.setState({ hidden: n }); },
    chartLabel: 'Reports submitted by month, ' + MONTH_FULL[lab[0]] + ' to ' + MONTH_FULL[lastM] + ' ' + (M.year || '') + ', stacked by report type: ' + typeSeries.filter(function (t) { return !hidden[t[0]]; }).map(function (t) { return t[0]; }).join(', '),
    counts: (O.counts || []).map(function (c) { return { go: drill('Overview · Needs attention', 'Needs attention = ' + c.fl, { fl: c.fl }), label: c.label, sub: c.sub, n: c.n }; }),
    attention: attnRows.slice(0, 10).map(function (r) { const t = REASON_TONE[r.why] || ['#EEF2F6', '#3D4752']; return Object.assign({ bg: t[0], fg: t[1], go: drill('Overview · Practices needing attention', 'Needs attention = ' + r.why, { fl: r.why }) }, r, linkOf(r.code)); }),
    attnFilters: [['all', 'All'], ['notice', 'Notice date soon'], ['drop', 'Volume drop'], ['backlog', 'Backlog'], ['breach', 'Breaching freemium'], ['pilot', 'Pilot'], ['sentiment', 'CSM sentiment']].map(function (f) { const on = self.state.attn === f[0]; return { label: f[1], on: on, pressed: on ? 'true' : 'false', border: on ? '#30B0C0' : '#E3E8EF', bg: on ? '#E3F4F7' : '#FFFFFF', fg: on ? '#116B78' : '#3D4752', weight: on ? '600' : '400', pick: function () { self.setState({ attn: f[0] }); } }; }),
    top: (O.top || []).map(withLink), topOther: O.topOther || [], hasTopOther: (O.topOther || []).length > 0, periodOpts: periodOpts.length ? periodOpts : [{ v: selM || '', l: M.monthLabel || '', sel: true }], onPeriod: onPeriod, selectedPeriod: selM || '',
    types: (O.types || []).map(function (t) {
      const n = t[1] + t[2] + t[3]; const c = t[4] ? Math.round((n - t[4]) / t[4] * 100) : 0; const w = function (v) { return (v / typeMax * 100).toFixed(1) + '%'; };
      return { label: t[0], n: fmt(n), feeW: w(t[1]), nonW: w(t[2]), nrW: w(t[3]), chg: (c > 0 ? '+' : '') + c + '%', chgColor: c <= -15 ? '#8A3B00' : '#3D4752', go: drill('Overview · Report type mix', 'Report type sent in ' + (M.monthName || '') + ' = ' + t[0], { ty: t[0] === 'DWP – Health Assessment' ? 'Health Assessment' : t[0] }), rev: gbp(t[5] || 0) };
    }),
    hsRows: [['At-Risk', C.atRiskStatus, '#C2410C', drill(HE, 'Health score status = At-Risk', { hs: 'At-Risk' })], ['Not scored', C.notScored, '#B8C0C9', drill(HE, 'Health score status = Not scored', { hs: '__none' })]].map(function (r) { return { label: r[0], n: fmt(r[1]), w: (maxOf([C.atRiskStatus || 0, C.notScored || 0]) ? (r[1] || 0) / maxOf([C.atRiskStatus || 0, C.notScored || 0]) * 100 : 0).toFixed(1) + '%', color: r[2], go: r[3] }; }),
    scoreRows: (O.scores || []).map(function (s) { return { label: 'Score ' + s[0], n: fmt(s[1]), w: (scoreMax ? s[1] / scoreMax * 100 : 0).toFixed(1) + '%', color: '#4A6FC4', go: drill(HE, 'Health score = ' + s[0], { sc: s[0] }) }; }),
    scores: (O.scores || []).map(function (s) { return { label: s[0], n: s[1], h: s[1] ? Math.max(3, Math.round(s[1] / scoreMax * 64)) : 0, go: drill(HE, 'Health score = ' + s[0], { sc: s[0] }) }; }),
    sentiment: (O.sentiment || []).map(function (s) { const col = { 'Evangelist': '#1F4FB8', 'Healthy': '#4A6FC4', 'Neutral': '#8A949E', 'At-Risk': '#C2410C', 'Unknown': '#B8C0C9', 'Not recorded': '#E3E8EF' }[s[0]]; return { label: s[0], n: s[1], w: (s[1] / senMax * 100).toFixed(1) + '%', color: col, go: drill(HE, 'CSM sentiment = ' + s[0], { se: s[0] === 'Not recorded' ? '__none' : s[0] }) }; }),
    engagement: (O.engagement || []).map(function (s) { const col = { 'Super Engaged': '#1F4FB8', 'Engaged': '#4A6FC4', 'Minimal': '#8A949E', 'No Engagement': '#C2410C', 'Not recorded': '#E3E8EF' }[s[0]]; return { label: s[0], n: s[1], w: (s[1] / engMax * 100).toFixed(1) + '%', color: col, go: drill(HE, 'Customer engagement = ' + s[0], { en: s[0] === 'Not recorded' ? '__none' : (s[0] === 'Minimal' ? 'Minimal Engagement' : s[0]) }) }; }),
    pilots: (O.pilots || []).map(withLink),
    outcomes: (O.outcomes || []).map(function (o) { const col = { 'In Contract': '#1F4FB8', 'Within 4 wks of notice date': '#F0A04B', 'Renewed': '#4A6FC4', 'Churned': '#6B7480', 'Still in pilot': '#B8C0C9' }[o[0]] || '#9AA5B1'; return { label: o[0], n: o[1], w: (o[1] / outMax * 100).toFixed(1) + '%', color: col, go: drill('Overview · Pilots', 'Pilot outcome = ' + o[0], o[0] === 'Still in pilot' ? { pi: 'In 90-day pilot' } : { pi: 'Pilot completed', st: { 'Within 4 wks of notice date': 'Within 4 weeks of Cancellation Notice Date' }[o[0]] || o[0] }) }; }),
    churnMonths: cm.map(function (m, i) { return { label: m[0], n: m[1], tip: (MONTH_FULL[m[0]] || m[0]) + '\n' + m[1] + ' service' + (m[1] === 1 ? '' : 's') + ' churned\nClick to list the practices', go: drill('Overview \u00b7 Churn by month', 'Churned in ' + (MONTH_FULL[m[0]] || m[0]), { cm: [m[2]] }), h: m[1] ? Math.max(3, Math.round(m[1] / chMax * 130)) : 0, color: (i === cm.length - 1 && m[0] !== lastM) ? '#8FA7DC' : '#4A6FC4' }; }),
    churnModels: (O.churnModels || []).map(function (c) { return { label: c[0], n: c[1], w: (c[1] / cmMax * 100).toFixed(1) + '%' }; }),
    churnRecent: (O.churnRecent || []).map(withLink),
    models: (O.models || []).map(function (m) { return { label: m[0], n: m[1], w: (m[1] / modMax * 100).toFixed(1) + '%', color: MODEL_COL[m[0]] || '#4A6FC4', go: drill('Overview · Services by commercial model', 'Commercial model = ' + m[0], { m: m[0] === 'Not recorded' ? '__none' : m[0] }) }; }),
    churn: (O.churn || []).map(function (c) { const label = c[0] === 'Dissatisfied with service - Report Quality' ? 'Dissatisfied – report quality' : c[0]; return { label: label, n: c[1], w: (c[1] / crMax * 100).toFixed(1) + '%', go: drill('Overview · Churn', 'Churn reason = ' + label, { ch: c[0] }) }; }),
    gaps: (O.gaps || []).map(function (g) { return Object.assign({}, g, { hasPick: !!g.issue, pick: function () { self.setState({ tab: 'data', dqIssue: g.issue, dqLimit: 25 }); } }); })
  }, specs);
}
}
