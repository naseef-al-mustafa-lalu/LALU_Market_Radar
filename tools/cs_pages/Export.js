/* Practice report, ReportSure All reports. */
class Component extends DCLogic {
renderVals() {
  var v = common(), cv = P.cover || {}, mon = (P.cover && P.cover.months) || [];
  v.finRows = [{ k: 'Fee-paying reports submitted', v: v.feeSub }, { k: 'Fee-paying reports completed', v: v.feeComp }, { k: 'Report fees (after credit notes)', v: v.net },
    { k: 'Passed back to your practice', v: P.passedBack === null || P.passedBack === undefined ? '–' : gbp(P.passedBack, 2) + ' (' + (P.net ? Math.round(P.passedBack / P.net * 100) : 100) + '%)' }, { k: 'Year-to-date report fees', v: v.ytdFees }];
  v.tatRows = [{ k: 'Average turnaround – fee paying', v: v.tatF === '–' ? '–' : v.tatF + ' days' }, { k: 'Average turnaround – non-fee', v: v.tatN === '–' ? '–' : v.tatN + ' days' }].concat(v.rejRows).concat([{ k: 'Reports in progress today', v: v.openN }]);
  v.hasCover = !!(P.cover && P.mrr);
  v.coverMonth = (cv.oct === null || cv.oct === undefined ? '–' : cv.oct + '%'); v.coverMonthText = v.month + ' · ' + v.net + ' of ' + gbp(P.mrr, 2);
  v.coverSince = (cv.since === null || cv.since === undefined ? '–' : cv.since + '%');
  v.coverSinceText = 'Since ' + (P.start || '').replace(/ \d{4}$/, '').replace(/^(\d+) (\w+)$/, function (m, d, mo) { return d + ' ' + ({ Jan: 'January', Feb: 'February', Mar: 'March', Apr: 'April', May: 'May', Jun: 'June', Jul: 'July', Aug: 'August', Sep: 'September', Oct: 'October', Nov: 'November', Dec: 'December' }[mo] || mo); }) + ' · ' + gbp(cv.sinceFees) + ' of ' + gbp(cv.sinceCost);
  v.coverText = 'Every report fee goes to your practice, and Lalu keeps only the subscription. Fees from your fee-paying reports have covered ' + (cv.since >= 100 ? 'all' : cv.since >= 50 ? 'more than half' : cv.since >= 25 ? 'more than a quarter' : (cv.since || 0) + '%') + ' of your ReportSure subscription since it started.';
  v.hasSince = !!(R.perMonthSince !== undefined && R.perMonthBefore !== null && R.perMonthBefore !== undefined);
  v.sinceRate = Math.round(R.perMonthSince || 0) + ' reports a month';
  var up = chgPct(R.perMonthSince || 0, R.perMonthBefore || 0), bm = R.beforeMonths || ['', ''];
  v.sinceText = ((R.perMonthSince || 0) >= (R.perMonthBefore || 0) ? 'Up from ' : 'Down from ') + Math.round(R.perMonthBefore || 0) + ' a month between ' + bm[0] + ' and ' + bm[1] + ' (' + (up > 0 ? '+' : up < 0 ? '−' : '') + Math.abs(up) + '%). We estimate ' + v.hrsYtd + ' hours saved so far this year.';
  return v;
}
}
