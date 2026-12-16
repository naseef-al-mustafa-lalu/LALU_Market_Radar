/* Customer Success › Freemium conversion: page logic reading the synced dataset window.CS.conversion. No figure is written here. */
var CS = window.CS || {}, V = CS.conversion || {}, M = CS.meta || {};
var TIER_COL = { 'Priority 1 (0–25%)': '#C2410C', 'Priority 2 (25–50%)': '#F0A04B', 'Priority 3 (50–75%)': '#E9C46A', 'Priority 4 (75–100%)': '#7F9BD8', 'Priority 5 (over 100%)': '#1F4FB8', 'Priority 6 (Compliant)': '#2A9D8F', 'No list size': '#B8C0C9', 'Total': 'transparent' };
var SHORT_COL = { P1: '#C2410C', P2: '#F0A04B', P3: '#E9C46A', P4: '#7F9BD8', P5: '#1F4FB8', P6: '#2A9D8F' };
function __sv(v) { if (v === null || v === undefined) return null; if (typeof v === 'number') return v; var s = String(v).trim(); if (s === '' || s === '–' || s === '-') return null; var c = s.replace(/[£,%+]/g, '').replace(/−/g, '-').replace(/\s*(days|d|\/ yr|×)$/, ''); if (c !== '' && !isNaN(c)) return parseFloat(c); if (/\d{4}/.test(s)) { var t = Date.parse(s); if (!isNaN(t)) return t; } return s.toLowerCase(); }
function __sortRows(rows, k, dir, pin) { var keep = rows.filter(function (r) { return pin && pin(r); }); var rest = rows.filter(function (r) { return !(pin && pin(r)); }); rest = rest.slice().sort(function (a, b) { var x = __sv(a[k]), y = __sv(b[k]); if (x === null && y === null) return 0; if (x === null) return 1; if (y === null) return -1; if (typeof x !== typeof y) { x = String(x); y = String(y); } if (typeof x === 'string') return x.localeCompare(y) * dir; return (x - y) * dir; }); return rest.concat(keep); }
function __sortTables(self, v, specs) { var so = self.state.sorts || {}; Object.keys(specs).forEach(function (list) { var sp = specs[list]; var cur = so[list]; if (cur && !sp.inline && v[list]) v[list] = __sortRows(v[list], cur.k, cur.dir, sp.pin); v['h_' + list] = sp.cols.map(function (c) { var on = !!cur && cur.k === c[0] && c[0] !== null; return { label: c[1], align: c[2] || 'left', can: c[0] !== null, arrow: on ? (cur.dir === 1 ? '▲' : '▼') : '', aria: on ? (cur.dir === 1 ? 'ascending' : 'descending') : 'none', color: on ? '#232A42' : '#5B6678', sort: function () { if (c[0] === null) return; var n = Object.assign({}, so); n[list] = { k: c[0], dir: on ? -cur.dir : (c[2] === 'right' ? -1 : 1) }; self.setState({ sorts: n }); } }; }); }); return v; }
/* A practice link opens that practice's profile (the same way All practices and Expansion do); a row with no code is plain text, never a name search. */
function openOf(code) { return function () { try { window.localStorage.setItem('csmPractice', code); window.localStorage.removeItem('csmProfileNote'); } catch (e) {} if (window.__csPractice) window.__csPractice(code); }; }
function linkOf(code) { var has = !!code && code !== 'No code' && code !== '–'; return { open: has ? openOf(code) : function () {}, linkDisplay: has ? 'inline' : 'none', textDisplay: has ? 'none' : 'inline', hasCode: has }; }
function fmt(n) { return Number(n || 0).toLocaleString('en-GB'); }
function gbp(v) { return v === null || v === undefined ? '–' : '£' + Math.round(v).toLocaleString('en-GB'); }
function pc(a, b) { return b ? (a / b * 100).toFixed(1) + '%' : '0.0%'; }
class Component extends DCLogic {
constructor(props) { super(props); this.state = { sorts: {}, all: false }; }
renderVals() {
  var self = this, F = V.funnel || {};
  var specs = {"cohorts": {"cols": [["name", "Priority cohort"], ["n", "Practices", "right"], ["conv", "Converted", "right"], ["pct", "Conversion", "right"], ["mrev", "Monthly revenue", "right"], ["trev", "Revenue " + (V.range || ''), "right"], ["sub", "Avg subscription / month", "right"], ["up", "Annualised uplift", "right"]]}, "convRows": {"cols": [["name", "Practice"], ["tier", "Tier"], ["list", "List size", "right"], ["rev", "Monthly revenue", "right"], ["sub", "Subscription / month", "right"], ["gap", "Gap / month", "right"], ["year", "Gap / year", "right"], ["contract", "Contract"], ["reps", "Reports / month", "right"], ["total", "Reports (" + (V.range || '') + ")", "right"], ["fee", "Fee paying", "right"]]}};
  specs.cohorts.pin = function (r) { return r.name === 'Total'; };
  var go = function (label, f) { return function () { try { window.localStorage.setItem('csmDrill', JSON.stringify({ from: 'Freemium conversion', label: label, f: f })); } catch (e) {} }; };
  var funnelRows = [
    ['Freemium services', 'Everyone who started on freemium', F.freemium_services, '#B9CBF2', '#232A42', '', ''],
    ['Still active', fmt(F.ceased) + ' have ceased their contract', F.still_active, '#8FA7DC', '#232A42', Math.round(F.still_active / (F.freemium_services || 1) * 100) + '%', 'of all freemium'],
    ['Breaching or in conversion', 'Breaching contract (' + fmt(F.breaching) + ') or already talking', F.breaching_or_in_conversion, '#4A6FC4', '#FFFFFF', Math.round(F.breaching_or_in_conversion / (F.still_active || 1) * 100) + '%', 'of active'],
    ['In discussions or converted', fmt(F.in_discussions) + ' in discussions', F.in_discussions_or_converted, '#1F4FB8', '#FFFFFF', Math.round(F.in_discussions_or_converted / (F.breaching_or_in_conversion || 1) * 100) + '%', 'of breaching'],
    ['Converted to subscription', fmt(F.converted_patients) + ' patients', F.converted, '#0F5B45', '#FFFFFF', Math.round(F.converted / (F.in_discussions_or_converted || 1) * 100) + '%', 'of those in discussions']
  ];
  var rows = (V.rows || []).slice(0, self.state.all ? undefined : 10);
  var disc = V.discussions || [];
  return __sortTables(this, {
    tx: {
      lastSync: 'Last sync ' + (M.todayLabel || ''),
      lede: 'Freemium practices with at least ' + (V.minMonths || 3) + ' months of reports, ' + (V.range || '') + ', ranked by how far their report revenue falls short of an all-reports subscription',
      funnelNote: 'The funnel counts every freemium service by its HubSpot stage, with no minimum activity. The tiles and tables below use the ' + fmt(V.practices) + ' practices that have at least ' + (V.minMonths || 3) + ' months of reports, because they need a reliable monthly average to compare against a subscription. ' + fmt(F.converted) + ' of ' + fmt(F.freemium_services) + ' freemium services have converted so far (' + pc(F.converted, F.freemium_services) + ').',
      tierNote: 'Tier = report revenue as a share of the practice’s discounted all-reports subscription. Practices within the ' + (V.minShare || 60) + '% fee-paying minimum go to Priority 6 whatever their share. ' + (V.noListSize ? (V.noListSize + ' ' + (V.noListSize === 1 ? 'has' : 'have') + ' no list size in HubSpot, so no tier. ') : '') + 'Rows include converted practices, as in the workbook; the ' + gbp(V.opportunity) + ' headline counts only those not yet converted.',
      allNot: self.state.all ? 'Show the 10 largest gaps' : 'All ' + fmt(V.notConverted) + ' not yet converted',
      discTotal: fmt(disc.length) + ' practices · ' + gbp(V.discussionsTotal) + ' a year of uplift between them',
      funnelAria: 'Freemium conversion funnel: ' + fmt(F.freemium_services) + ' freemium services, ' + fmt(F.still_active) + ' still active, ' + fmt(F.breaching_or_in_conversion) + ' breaching contract or in conversion, ' + fmt(F.in_discussions_or_converted) + ' in discussions or converted, ' + fmt(F.converted) + ' converted'
    },
    toggleAll: function () { self.setState({ all: !self.state.all }); },
    funnel: funnelRows.map(function (f) {
      return { label: f[0], sub: f[1], n: f[2], w: Math.max(12, f[2] / (F.freemium_services || 1) * 100).toFixed(1) + '%', color: f[3], text: f[4], step: f[5], stepSub: f[6], stepColor: '#232A42',
        go: go('Freemium pipeline stage = ' + f[0], { fz: f[0] }) };
    }),
    convKpis: [
      { label: 'Freemium practices', value: fmt(V.practices), sub: fmt(V.notConverted) + ' not converted · ' + (V.minMonths || 3) + '+ months of reports', note: '' },
      { label: 'Converted', value: fmt(V.converted), sub: pc(V.converted, V.practices) + ' · ' + fmt(V.inDiscussions) + ' more in discussions', note: '' },
      { label: 'Realised monthly uplift', value: gbp(F.converted_mrr), sub: 'Actual MRR from converted practices · ' + fmt(F.converted_patients) + ' patients', note: F.converted_mrr_count < F.converted ? 'MRR is recorded for ' + F.converted_mrr_count + ' of the ' + F.converted + ' converted services, so this understates the realised uplift.' : '' },
      { label: 'Annualised opportunity', value: gbp(V.opportunity), sub: fmt(V.belowSub) + ' of the ' + fmt(V.notConverted) + ' earn less than a subscription', note: '' },
      { label: 'Converted list size', value: fmt(F.converted_patients), sub: 'Patients in converted practices', note: '' }
    ],
    cohorts: (V.cohorts || []).map(function (c) {
      var tot = c[0] === 'Total';
      return { name: c[0], color: TIER_COL[c[0]] || '#B8C0C9', n: c[1], conv: c[2], pct: pc(c[2], c[1]), mrev: gbp(c[3]), trev: gbp(c[4]), sub: gbp(c[5]), up: gbp(c[6]), weight: tot ? '700' : '400', bg: tot ? '#F4F6F8' : 'transparent',
        go: go('Freemium priority tier = ' + c[0], tot ? {} : { ti: c[0] === 'No list size' ? 'No list size' : c[0].replace('–', '-').replace('over 100%', '>100%') }) };
    }),
    convRows: rows.map(function (p) {
      return Object.assign(linkOf(p[1]), { name: p[0], code: p[1], tier: p[2], color: SHORT_COL[p[2]] || '#B8C0C9', list: p[3] ? fmt(p[3]) : '–', rev: gbp(p[4]), sub: gbp(p[5]), gap: gbp(p[6]), year: gbp(p[7]), contract: p[8], cColor: p[8] === 'Breach' ? '#8A3B00' : '#0F5B45',
        reps: Number(p[9]).toFixed(1), total: fmt(p[10]), fee: p[11] === null ? '–' : p[11] + '%', feeColor: p[11] !== null && p[11] < (V.minShare || 60) ? '#8A3B00' : '#0F5B45' });
    }),
    discussions: disc.map(function (q) { return Object.assign(linkOf(q[2]), { name: q[0], year: q[1] ? '£' + fmt(q[1]) + ' / yr' : 'Earns more already' }); }),
    convDefs: [
      { name: 'Practices in scope', rule: 'Services in the eMR+ Service (Freemium & PAYG) pipeline at Freemium utilising, Freemium, Freemium Inactive, In discussions to convert or Converted to Subscription, linked to their reports by the company’s GP ODS code, with reports in at least ' + (V.minMonths || 3) + ' of the months in range.' },
      { name: 'Conversion status', rule: 'Converted = stage Converted to Subscription; In discussions = In discussions to convert; everything else Active.' },
      { name: 'Patient list size', rule: 'Patient List Size on the service’s finance record in HubSpot.' },
      { name: 'Months with reports', rule: 'Months in range with at least one report deal.' },
      { name: 'Monthly revenue', rule: 'Report deal Amount (£0 or more, cancelled and handed-back deals left out, credit notes taken off) ÷ months with reports.' },
      { name: 'Reports per month', rule: 'Report deals in range ÷ months with reports.' },
      { name: 'Non-fee %', rule: 'Reports with Fee Paying Deal? = No ÷ (all reports − reports with it blank).' },
      { name: 'Contract status', rule: 'Breach if non-fee % is above ' + (100 - (V.minShare || 60)) + '% (the ' + (V.minShare || 60) + '% fee-paying minimum), otherwise Compliant.' },
      { name: 'Subscription / month', rule: 'List size × the all-reports rate, less the size discount (Settings › Rates).' },
      { name: '% of subscription', rule: 'Monthly revenue ÷ discounted subscription.' },
      { name: 'Gap (uplift) / month and year', rule: 'Discounted subscription − monthly revenue, never below £0; × 12 for the year.' },
      { name: 'Priority tier', rule: 'Compliant → Priority 6. Otherwise by % of subscription: under 25% P1, 25–50% P2, 50–75% P3, 75–100% P4, 100%+ P5.' },
      { name: 'Realised monthly uplift', rule: 'Actual MRR Agreed on converted services (finance record).' },
      { name: 'Annualised opportunity', rule: 'Sum of the yearly gap for practices not yet converted.' }
    ]
  }, specs);
}
}
