"""All practices and a practice's Portfolio show the calendar year so far (January to the month chosen)."""
import json
import shutil
import subprocess
import sys
import pathlib

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
import cs_bind  # noqa: E402

PORTFOLIO = ("var feeO = P.fee[o], feeS = P.fee[o - 1], k = P.key;\n"
             "r1 = [tile('Total reports', String(oct), sgn(oct - sep) + ' on ' + (CSM.prevName || '') + ' (' + sgn(chg(oct, sep)) + '%)'), tile('Completed', String(P.comp[o]), (oct ? 1 : 0) + '% of submitted \\u00b7 ' + (CSM.prevShort || '') + ' ' + P.comp[o - 1]), tile('In progress', 'x', 'y'), tile('Rejected', String(P.rej[o]), (oct ? 1 : 0).toFixed(1) + '% of submitted \\u00b7 ' + (CSM.prevShort || '') + ' ' + P.rej[o - 1])];\n"
             "k = r1.concat([tile('Gross revenue', gbp(P.gross[o], 2), (CSM.prevShort || '') + ' ' + gbp(P.gross[o - 1], 2) + ' (' + sgn(chg(P.gross[o], P.gross[o - 1])) + '%)'), tile('Fee paying', feeO + '%', '' + (CSM.prevShort || '') + ' ' + feeS + '%'), tatT, sentTile]);")


def test_portfolio_tiles_get_the_year():
    pages = {"Portfolio": {"script": PORTFOLIO}}
    cs_bind.yearly_portfolio(pages)
    s = pages["Portfolio"]["script"]
    for what in ("yTxt(yS(P.tot))", "yTxt(yS(P.comp))", "yTxt(yS(P.rej))", "yTxt(yFee + '%')", "yS(P.gross) + yS(P.credit)", "tile('Net revenue'"):
        assert what in s, what
    with pytest.raises(AssertionError):
        cs_bind.yearly_portfolio({"Portfolio": {"script": "nothing here"}})


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_year_sum_logic():
    js = cs_bind._YEAR_BLOCK
    prog = ("var window = {CS: {month: '2026-03', meta: {month: '2026-12'}}}; var MOm = {months: ['2025-12', '2026-01', '2026-02', '2026-03', '2026-04'], by: {"
            "'2025-12': {pm: {A: [9, 50, 1, 900, [], 9]}}, '2026-01': {pm: {A: [10, 50, 1, 100, [], 5]}}, '2026-02': {pm: {A: [10, 50, 1, 200, [], 5]}}, "
            "'2026-03': {pm: {A: [20, 50, 1, 300, [], 20]}}, '2026-04': {pm: {A: [99, 50, 1, 999, [], 99]}}}}; var PRACTICES = [{c: 'A'}, {c: 'B'}];\n" + js +
            "\nconsole.log(JSON.stringify(PRACTICES.concat([YR])));")
    out = json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True).stdout)
    assert out[0] == {"c": "A", "yr": 40, "yf": 75, "ya": 600}      # January to March 2026 only: not December 2025, not April
    assert out[1] == {"c": "B", "yr": 0, "ya": 0} and out[2] == "2026"


def test_practices_table_columns():
    from cs_bind import yearly_practices, _PRACTICES_MONTH, _AL_CELL
    script = _PRACTICES_MONTH + ("const colDefs = [['a','Amount (' + (CSM.monthShort ? CSM.monthShort[CSM.monthShort.length - 1] : '') + ')','right'],['m','x','left']];\n"
                                 "aL: r.a ? '\\u00a3' + r.a.toLocaleString('en-GB') : '\\u2013',\n"
                                 "const head = ['Open now', 'Amount (' + month + ')', 'Commercial model'];\nreturn [r.op, r.a, r.m, r.st];")
    tpl, out = yearly_practices(_AL_CELL, script)
    assert tpl.count("{{r.yrL}}") == tpl.count("{{r.yfL}}") == tpl.count("{{r.yaL}}") == 1
    assert "['yr','Reports (' + YR + ')'" in out and "yaL:" in out and "'Fee paying % (' + YR + ')'" in out and "r.yr, r.yf === undefined" in out
