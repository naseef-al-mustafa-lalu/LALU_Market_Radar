import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
import page_tiles as T  # noqa: E402

CSS_BLOCK = ("html .lx .lx-tiles .lx-tile .s.wrw{flex-wrap:wrap !important;white-space:normal !important}\n"
             "html .lx .lx-tiles .lx-tile .s.wrw .wt{flex:1 1 90px !important}\n"
             "html .lx .lx-tiles .lx-tile .s.wrw .wt::before{content:'x' !important}\n")
JS = ("const pumCap = (el) => { " + T.PUMCAP_NOTE_OLD + " };\n" + T.RENEW_OLD + "\n" + T.MQL_OLD + "\n" + T.PUMM_OLD + "\n")
PAGE = {"html": "<style>a{}\n" + CSS_BLOCK + "</style>", "scripts": ["x", "y", JS]}


def test_the_tile_text_changes():
    out = T.patch(PAGE)
    s = out["scripts"][2]
    assert "const wtSet = " in s and "wtSet(wt, L.gbp(amt), L.n(w.length) + ' won')" in s
    assert "' ending'" not in s.split("const pumCap")[1].split("};")[0]                 # the win-rate tile no longer carries the ending value
    assert "reached call scheduled (SQL)" not in s and "el.append(wr);" in s                # the sentence under the MQL conversion is gone
    assert "' ending' : ''), p); el.title" in s                                             # Total PuM says how much is ending
    assert "flex-wrap:nowrap" in out["html"] and "flex-wrap:wrap" not in out["html"]       # the one-line rules replaced the wrap rules


def test_applying_it_twice_changes_nothing():
    once = T.patch(PAGE)
    assert T.patch(once) == once
