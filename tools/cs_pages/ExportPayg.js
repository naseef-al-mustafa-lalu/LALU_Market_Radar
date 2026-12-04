/* Practice report, Pay as you go (no longer offered: no pay-as-you-go price or option is shown; the next step is a ReportSure subscription). */
class Component extends DCLogic {
renderVals() {
  var v = common();
  v.sameAs = v.oct === v.sep ? 'the same as ' + v.prevMonth : (v.oct > v.sep ? 'up from ' + v.sep + ' in ' + v.prevMonth : 'down from ' + v.sep + ' in ' + v.prevMonth);
  v.progText = v.prog ? v.comp + ' are completed and ' + v.prog + ' ' + (v.prog === 1 ? 'is' : 'are') + ' in progress.' : 'All ' + v.comp + ' are completed.';
  v.sepLine = v.oct === v.sep ? v.prevShort + ' ' + v.sep : v.prevShort + ' ' + v.sep + ' (' + v.chgAscii + ')';
  v.feeTile = v.netWhole; v.feeTileSub = v.feeSub + ' fee-paying reports';
  v.subLine = 'a month, list size ' + v.list;
  v.feesNote = 'With a subscription, all report fees go to your practice (' + v.netWhole + ' in ' + v.month + '), so the net cost is lower than the headline.';
  v.opt2 = 'Subscription: ' + v.subAll + ' a month for all reports (indicative).'; v.opt2b = 'Report fees paid to you: ' + v.netWhole + ' (' + v.month + ' volume).'; v.opt2c = 'Your cost after fees: about ' + v.costAfter + ' a month.';
  v.tatRows = [{ k: 'Average turnaround', v: v.tat }, { k: 'Rejected', v: v.rej }, { k: 'Reports in progress today', v: v.openN }, { k: 'Reports so far this year', v: v.ytdN }, { k: 'Average per month', v: v.perMonth }];
  return v;
}
}
