/* Practice reports (Export, ExportSar, ExportFreemium, ExportPayg): shared helpers. The figures are the practice's own, from its synced
   profile (window.CS.profile) and the period (window.CS.meta); nothing is written here. Pay as you go and Freemium are never offered as a choice. */
var CS = window.CS || {}, P = CS.profile || {}, M = CS.meta || {}, ST = CS.settings || {}, R = P.report || {};
var MONTH_FULL = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
function fmt(n) { return Number(n || 0).toLocaleString('en-GB'); }
function gbp(v, dp) { v = Number(v || 0); return (v < 0 ? '−' : '') + '£' + Math.abs(v).toLocaleString('en-GB', { minimumFractionDigits: dp || 0, maximumFractionDigits: dp || 0 }); }
function round(v) { return Math.floor(Number(v || 0) + 0.5); }
function chgPct(a, b) { if (!b) return 0; var c = (a - b) / b * 100; return c >= 0 ? Math.floor(c + 0.5) : -Math.floor(-c + 0.5); }
function signed(c) { return (c > 0 ? '+' : c < 0 ? '−' : '') + Math.abs(c) + '%'; }
function wd(h) { var d = h / (ST.workday || 7.5); return d >= 1.5 ? String(Math.round(d)) : d.toFixed(1); }
function tdays(x) { return x ? Number(x).toFixed(1) + ' days' : '–'; }
function common() {
  var n = (P.tot || []).length, o = n - 1, s = n - 2, tot = P.tot || [], hrs = P.hrs || [];
  var max = Math.max.apply(null, tot.concat([1])), hmax = Math.max.apply(null, hrs.concat([1]));
  var ty = Object.keys(P.octTypes || {}).sort(function (a, b) { return P.octTypes[b] - P.octTypes[a]; });
  var top = ty.slice(0, 6).map(function (k) { return [k === 'Health Assessment' ? 'DWP – Health Assessment' : k, P.octTypes[k]]; });
  var rest = ty.slice(6).reduce(function (a, k) { return a + P.octTypes[k]; }, 0); if (rest) top.push(['Other types', rest]);
  var tm = Math.max.apply(null, top.map(function (t) { return t[1]; }).concat([1]));
  var rejTop = Object.keys(P.rejR || {}).sort(function (a, b) { return P.rejR[b] - P.rejR[a]; })[0];
  var oct = tot[o] || 0, sep = tot[s] || 0, c = chgPct(oct, sep);
  return {
    name: P.name || '', code: P.code || '', chip: P.chip || '', periodLine: (M.monthLabel || '') + ', compared with ' + (M.prevName || ''),
    source: 'Source: HubSpot report records, ' + (M.todayLabel || '') + ' · no patient information · time saved is an estimate',
    month: M.monthName || '', prevMonth: M.prevName || '', prevShort: M.prevShort || '',
    oct: oct, sep: sep, chg: signed(c), chgAscii: (c > 0 ? '+' : c < 0 ? '-' : '') + Math.abs(c) + '%',
    diffText: oct === sep ? 'the same as ' + (M.prevName || '') : Math.abs(oct - sep) + (oct < sep ? ' fewer than ' : ' more than ') + (M.prevName || '') + ' (' + signed(c) + ')',
    comp: (P.comp || [])[o] || 0, prog: (P.prog || [])[o] || 0, rej: (P.rej || [])[o] || 0, compPct: oct ? Math.round((P.comp || [])[o] / oct * 100) + '%' : '0%',
    rejNote: (P.rej || [])[o] && rejTop ? ', ' + P.rejR[rejTop] + ' of them ' + (rejTop === 'No reason recorded' ? 'with no reason recorded' : 'as ' + rejTop.toLowerCase().replace(/request$/, 'requests')) : '',
    hrs: Math.round(hrs[o] || 0), hrsPrev: Math.round(hrs[s] || 0), hrsYtd: Math.round(P.ytdHrs || 0), days: wd(hrs[o] || 0),
    tat: tdays((P.tatA || [])[o]), tatF: P.tatF && P.tatF[o] ? P.tatF[o].toFixed(1) : '–', tatN: P.tatN && P.tatN[o] ? P.tatN[o].toFixed(1) : '–',
    monthBars: tot.map(function (v, i) { return { v: v, h: Math.round(v / max * 100) + 'px', l: (M.monthShort || [])[i] ? M.monthShort[i][0] : '' }; }),
    monthLetters: (M.monthShort || []).map(function (m) { return { l: m[0] }; }),
    comboBars: tot.map(function (v, i) { return { v: v, hrs: Math.round(hrs[i] || 0), l: (M.monthShort || [])[i] ? M.monthShort[i][0] : '', h: Math.round(v / max * 100) + 'px', hh: Math.round((hrs[i] || 0) / hmax * 100) + 'px' }; }),
    feeBars: (P.fee || []).map(function (v, i) { return { v: v + '%', h: Math.round(v / 100 * 100) + 'px', l: (M.monthShort || [])[i] ? M.monthShort[i][0] : '' }; }),
    sarBars: (P.sar || []).map(function (v, i) { var t = v + (P.oth || [])[i]; return { v: t, a: Math.round(v / max * 100) + 'px', b: Math.round(((P.oth || [])[i] || 0) / max * 100) + 'px', l: (M.monthShort || [])[i] ? M.monthShort[i][0] : '' }; }),
    types: top.map(function (t) { return { label: t[0], n: t[1], w: (t[1] / tm * 100).toFixed(1) + '%' }; }),
    rejRows: Object.keys(P.rejR || {}).sort(function (a, b) { return P.rejR[b] - P.rejR[a]; }).map(function (k) { return { k: 'Rejected – ' + k.toLowerCase(), v: P.rejR[k] }; }),
    openN: P.openN || 0, ytdN: P.ytdN || 0, perMonth: Math.round(R.perMonthAvg || 0),
    feeSub: P.feeSub || 0, feeComp: P.feeComp || 0, net: gbp(P.net, 2), ytdFees: gbp((P.grossYtd || 0) + (P.creditYtd || 0), 2),
    list: fmt(P.patients), subAll: gbp(P.subAll), subSar: gbp(P.subSar), netWhole: gbp(P.net), costAfter: gbp(R.costAfterFees),
    minShare: ST.minShare || 60, reviewWeeks: ST.review || 8, feeShare: ((P.fee || [])[o] || 0) + '%', feeSharePrev: ((P.fee || [])[s] || 0) + '%',
    belowN: (P.fee || []).filter(function (f) { return f < (ST.minShare || 60); }).length, monthsN: (P.fee || []).length
  };
}
