/* Practice report, ReportSure SAR only (page 2 makes the case for All reports, from the same figures). */
class Component extends DCLogic {
renderVals() {
  var v = common(), o = (P.tot || []).length - 1, sarO = (P.sar || [])[o] || 0, othO = (P.oth || [])[o] || 0;
  var notSar = R.sarYtd !== undefined ? (P.ytdN - R.sarYtd) : 0, avg = (P.conv && P.conv.avgRev) || 0, after = Math.max((P.subAll || 0) - avg, 0);
  var startDay = (P.start || '').replace(/ \d{4}$/, ''), startLong = startDay.replace(/^(\d+) (\w+)$/, function (m, d, mo) { return d + ' ' + ({ Jan: 'January', Feb: 'February', Mar: 'March', Apr: 'April', May: 'May', Jun: 'June', Jul: 'July', Aug: 'August', Sep: 'September', Oct: 'October', Nov: 'November', Dec: 'December' }[mo] || mo); });
  v.summary = 'You submitted ', v.sarO = sarO; v.othO = othO; v.sarYtd = R.sarYtd || 0; v.notSar = notSar; v.notSarPct = P.ytdN ? Math.round(notSar / P.ytdN * 100) + '%' : '0%';
  v.allDone = v.comp === v.oct ? 'All ' + v.oct + ' are completed' : v.comp + ' of ' + v.oct + ' are completed';
  v.sarLine = (sarO === 1 ? 'Only 1 was a subject access request' : sarO + ' were subject access requests');
  v.othLine = othO + (othO === 1 ? ' was another report type' : ' were other report types');
  v.hrsLine = 'Sep ' + v.hrsPrev + ' hrs · YTD ' + v.hrsYtd + ' hrs';
  v.planNote = othO + ' of your ' + v.oct + ' reports in ' + v.month + ' were outside a SAR only plan. An All reports plan would cover them: indicative ' + v.subAll + ' a month, or ' + gbp(after) + ' after your average report fees, against ' + v.subSar + ' for SAR only at your list size of ' + v.list + '. See page 2.';
  v.tatRows = [{ k: 'Average turnaround', v: v.tat }, { k: 'Rejected', v: v.rej }, { k: 'Reports in progress today', v: v.openN }, { k: 'Reports so far this year', v: v.ytdN }];
  v.sinceHead = 'SINCE YOUR PLAN STARTED · ' + startLong.toUpperCase();
  var bm = R.beforeMonths || ['', ''];
  v.sinceRate = (R.perMonthSince || 0).toFixed(1) + ' a month since your plan started, against ' + (R.perMonthBefore === null || R.perMonthBefore === undefined ? '–' : R.perMonthBefore.toFixed(1)) + ' a month from ' + bm[0] + ' to ' + bm[1] + '.';
  v.sarSince = (R.sarSince || 0) + ' since ' + startLong; v.othSince = 'Plus ' + (R.otherSince || 0) + ' other report types handled outside the plan.';
  v.hrsSince = '≈ ' + Math.round(R.hrsSince || 0) + ' hours (est.)';
  v.p2Lede = 'Your SAR only plan covers subject access requests. But ' + (notSar / (P.ytdN || 1) >= 0.4 ? 'nearly half' : notSar / (P.ytdN || 1) >= 0.5 ? 'more than half' : 'some') + ' of the reports you sent this year were other types: ';
  v.p2Of = notSar + ' of ' + v.ytdN; v.p2Oct = othO + ' of your ' + v.oct + ' reports'; v.p2OctLead = 'In ' + v.month + ', ';
  v.p2Tile1 = v.notSarPct; v.p2Tile1s = notSar + ' of the ' + v.ytdN + ' reports you sent'; v.p2Tile2 = (R.otherSince || 0) + ' reports'; v.p2Tile2s = 'other report types since ' + startLong;
  v.p2Tile3h = 'IN ' + v.month.toUpperCase(); v.p2Tile3 = othO + ' of ' + v.oct;
  v.p2Extra = gbp(after - (P.subSar || 0)); v.p2Before = 'Before fees the difference would be ' + gbp((P.subAll || 0) - (P.subSar || 0)) + ' a month.';
  v.p2All = v.subAll; v.p2Avg = '−' + gbp(avg); v.p2After = gbp(after); v.p2Sar = v.subSar;
  v.p2Prices = 'Indicative prices at your list size of ' + v.list + ' patients. Fees are this year’s monthly average and will vary with the requests you send.';
  v.p2Fees = gbp(avg); v.p2FeesPct = 'a month · ' + (P.conv && P.conv.pct !== null ? Math.round(P.conv.pct) : 0) + '% of the plan';
  v.p2FeesText = 'On All reports every report fee goes to your practice. Your fee-paying reports earned ' + gbp((P.grossYtd || 0) + (P.creditYtd || 0)) + ' this year after credit notes (' + Math.round((P.ytdFee || 0) / 100 * (P.ytdN || 0)) + ' of your ' + v.ytdN + ' reports), about ' + gbp(avg) + ' a month. More fee-paying requests would cover more of the plan.';
  v.p2Covers = 'Since ' + startLong + ', ' + (R.otherSince || 0) + ' of your reports were other report types handled outside your plan. On All reports they would all have been included.';
  v.p2Chip = 'Today your plan covers SAR (filled). All reports covers every type above' + (othO ? ', including the other requests you sent in ' + v.month + '.' : '.');
  return v;
}
}
