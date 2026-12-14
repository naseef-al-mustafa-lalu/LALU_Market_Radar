"""The practice pages' Period dropdown: pSync (the helper every profile page runs first) must put the chosen month's own report types, rejection reasons and fees on the profile.
Runs the page's real helper text in node, so a wiring change in tools/cs_bind.py that stops the widgets following the month fails here."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import cs_bind  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node not installed")


def run(month, with_by=True):
    by = [{"octTypes": {"SAR": 4}, "rejR": {}, "feeSub": 1}, {"octTypes": {"SAR": 3, "DWP": 2}, "rejR": {"Duplicate Request": 1}, "feeSub": 2}, {"octTypes": {"SAR": 9}, "rejR": {}, "feeSub": 5}]
    P = {"tot": [4, 5, 9], "octTypes": by[-1]["octTypes"], "rejR": by[-1]["rejR"], "feeSub": 5, **({"byM": by} if with_by else {})}
    js = f"""var CSM = {{ monthShort: ['Aug','Sep','Oct'], months: ['2026-08','2026-09','2026-10'], monthName: 'October' }}; var window = {{ CS: {{ month: {json.dumps(month)} }} }};
{cs_bind._PROFILE_HELPER}
var P = {json.dumps(P)}; var i = pSync(P); console.log(JSON.stringify({{ i: i, types: P.octTypes, rej: P.rejR, fee: P.feeSub, name: CSM.monthName }}));"""
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_choosing_an_earlier_month_puts_that_months_figures_on_the_profile():
    got = run("2026-09")
    assert got["i"] == 1 and got["types"] == {"SAR": 3, "DWP": 2} and got["rej"] == {"Duplicate Request": 1} and got["fee"] == 2 and got["name"] == "September"


def test_the_latest_month_and_an_unknown_month_show_the_latest_figures():
    for m in ("2026-10", "2099-01", ""):
        got = run(m)
        assert got["i"] == 2 and got["types"] == {"SAR": 9} and got["fee"] == 5


def test_a_profile_without_per_month_figures_still_renders():
    got = run("2026-09", with_by=False)
    assert got["i"] == 1 and got["types"] == {"SAR": 9}      # an older dataset: the latest month's figures, no error
