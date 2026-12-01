import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
import page_follows_date as P  # noqa: E402

PAGE = {"html": "<div/>", "scripts": [
    "const a = 1;\n" + P.TGT + "\nconst b = 2;",
    "x; const R = (id) => 1, ctl = R('recon'), open = R('deals_open'), P = dash.params();\nconst isS = 1; const calc = { a: () => cv('2026-10', 1), b: () => cv('2026-11', 1), c: () => dv('2026-09', 4), d: () => x.month === '2026-11' };\nconst how = { z: '2026-10' };\n"
    "const FYA = () => { const inW = (d) => !!d && d >= '2025-10-01' && d <= '2026-09-30'; };\n"
    "const FYD = () => { const a = Date.UTC(2025, 9, 1), b = Date.UTC(2026, 9, 1); };\n"
    "tgForm(el, 'Last financial year, Oct 2025 to Sep 2026', []); tgForm(el, 'Last financial year, Oct 2025 to Sep 2026, Sales pipeline', []);"]}


def test_the_page_follows_the_data_date_and_only_in_the_checks():
    out = P.patch(PAGE)
    s0, s1 = out["scripts"]
    assert "L.lastFY = " in s0 and "L.fyText = " in s0
    assert "cv(M1, 1)" in s1 and "cv(M0, 1)" in s1 and "dv(M2, 4)" in s1 and "x.month === M0" in s1
    assert "{ z: '2026-10' }" in s1                      # outside the calc object nothing is touched
    assert "M0 = sh(0), M1 = sh(-1), M2 = sh(-2)" in s1 and "(ctl && ctl.asof)" in s1
    assert "d >= L.lastFY()[0] && d <= L.lastFY()[1]" in s1 and "L.TGT.start" in s1
    assert "'Last financial year, ' + L.fyText() + ', Sales pipeline'" in s1 and "'2025-10-01'" not in s1


def test_patching_twice_changes_nothing():
    once = P.patch(PAGE)
    assert P.patch(once) == once
