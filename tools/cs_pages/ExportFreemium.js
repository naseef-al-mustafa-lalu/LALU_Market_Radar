/* Practice report, Freemium (no longer offered: the only option shown is moving to a ReportSure subscription). */
class Component extends DCLogic {
renderVals() {
  var v = common(), below = v.belowN, n = v.monthsN;
  v.upDown = v.oct === v.sep ? 'the same as ' : (v.oct > v.sep ? 'up from ' + v.sep + ' in ' : 'down from ' + v.sep + ' in ');
  v.handled = 'ReportSure handled ';
  v.belowSentence = parseInt(v.feeShare, 10) < v.minShare ? 'Only ' : '';
  v.feeSentence = parseInt(v.feeShare, 10) < v.minShare ? ' of your reports were fee paying, below the ' + v.minShare + '% minimum in your agreement.' : ' of your reports were fee paying, within the ' + v.minShare + '% minimum in your agreement.';
  v.belowText = 'Below the ' + v.minShare + '% minimum in ' + below + ' of ' + n + ' months.';
  v.minLabel = v.minShare + '% minimum'; v.minLine = Math.round(v.minShare) + 'px';
  v.breach = parseInt(v.feeShare, 10) < v.minShare;
  v.contract = 'Your agreement asks for at least ' + v.minShare + '% of reports to be fee paying. Yours was ' + v.feeShare + ' in ' + v.month + (below === n ? ' and has been below the minimum in every month this year. ' : (below ? ' and has been below the minimum in ' + below + ' of ' + n + ' months this year. ' : '. '));
  v.review = 'If this isn’t resolved within ' + v.reviewWeeks + ' weeks, a formal service review will take place.';
  v.opt2 = 'Subscription: ' + v.subAll + ' a month for your list size of ' + v.list + ' (indicative).';
  v.opt2b = 'Report fees paid to you: ' + v.netWhole + ' (' + v.month + ' volume).'; v.opt2c = 'Your cost after fees: about ' + v.costAfter + ' a month.';
  v.tatRows = [{ k: 'Average turnaround – fee paying', v: v.tatF === '–' ? '–' : v.tatF + ' days' }, { k: 'Average turnaround – non-fee', v: v.tatN === '–' ? '–' : v.tatN + ' days' }].concat(v.rejRows).concat([{ k: 'Reports in progress today', v: v.openN }]);
  return v;
}
}
