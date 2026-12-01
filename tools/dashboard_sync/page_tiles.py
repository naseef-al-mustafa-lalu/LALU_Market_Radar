"""Tile text changes to the Sales dashboard page (its code is stored with the data, never in the repository); applied to that stored copy:
  python3 page_tiles.py <_page.json in> <_page.json out>
  * PuM won and win rate tile: the note is one line: [rate  Win rate]  [amount  N won]. The rate and the amount share one style, 'Win rate' and 'N won' share another. The 'ending' value is no longer here.
  * Total PuM tile: 'N companies' now also says how much PuM is ending (contracts ending without a renewal in the period; the hover text says so), the figure that was in the win-rate tile.
  * MQLs converted to call scheduled tile (Origination, operational page): the sentence under the percentage is removed.
  * The earlier wrap rules for the note (a stylesheet block added to fit it) are replaced by one-line rules.
Idempotent."""
import json
import re
import sys

MARK = "const wtSet = "
WTSET = ("const wtSet = (t, big, rest) => { t.replaceChildren(); const b = document.createElement('b'), s = document.createElement('small'); b.textContent = big; s.textContent = rest; t.append(b, s); };   "
         "/* the note under a tile's figure: a bold figure then a small label, in the same two styles as the rate beside it */\n")
PUMCAP_NOTE_OLD = r"wt.className = 'wt'; wt.textContent = L.gbp(amt) + ' · ' + L.n(w.length) + ' won' + (e.length ? ' · ' + L.cmp(L.sum(e, 'pum')) + ' ending' : ''); el.append(wr, wt);"
PUMCAP_NOTE_NEW = r"wt.className = 'wt'; wtSet(wt, L.gbp(amt), L.n(w.length) + ' won'); el.append(wr, wt);"
RENEW_OLD = r"if (t) t.textContent = L.gbp(L.sum(w, 'amount')) + ' · ' + L.n(w.length) + ' renewed · ' + L.n(l.length) + ' lost · net ' + L.sgn(L.sum(w, 'pum') - L.sum(l, 'pum')) + ' PuM';"
RENEW_NEW = r"if (t) wtSet(t, L.gbp(L.sum(w, 'amount')), L.n(w.length) + ' renewed · ' + L.n(l.length) + ' lost · net ' + L.sgn(L.sum(w, 'pum') - L.sum(l, 'pum')) + ' PuM');"
MQL_OLD = "wt.className = 'wt'; wt.textContent = 'of MQLs created in the period have reached call scheduled (SQL)'; el.append(wr, wt);"
MQL_NEW = "el.append(wr);"
PUMM_OLD = "D('k_pumm_s', ['pum_models'], (el) => { const r = L.rows('pum_models'), p = document.createElement('span'); p.className = 'lx-win'; p.textContent = pumBasis() === 'contracted' ? 'Contracted list size' : 'Patient list size'; el.replaceChildren(L.n(d3.sum(r, (x) => x.n)) + ' companies', p); });"
PUMM_NEW = ("D('k_pumm_s', ['pum_models', 'deals_won', 'svc_churn'], (el) => { const r = L.rows('pum_models'), e = L.endRows(), p = document.createElement('span'); p.className = 'lx-win'; p.textContent = pumBasis() === 'contracted' ? 'Contracted list size' : 'Patient list size'; "
            "el.replaceChildren(L.n(d3.sum(r, (x) => x.n)) + ' companies' + (e.length ? ' \\u00B7 ' + L.cmp(L.sum(e, 'pum')) + ' ending' : ''), p); el.title = e.length ? L.n(Math.round(L.sum(e, 'pum'))) + ' PuM ending without a renewal in the selected period (contracts that have ended or are due to end).' : ''; });")
_U = chr(92) + "u00B7"   # the page's source writes the middle dot as the six characters \\u00B7 (not the character itself)
PUMCAP_NOTE_OLD, PUMCAP_NOTE_NEW, RENEW_OLD, RENEW_NEW = (x.replace(chr(183), _U) for x in (PUMCAP_NOTE_OLD, PUMCAP_NOTE_NEW, RENEW_OLD, RENEW_NEW))
CSS_OLD = re.compile(r"html \.lx \.lx-tiles \.lx-tile \.s\.wrw\{flex-wrap:wrap[^\n]*\n(?:html \.lx \.lx-tiles \.lx-tile \.s\.wrw \.wt[^\n]*\n){2}")
CSS_NEW = ("html .lx .lx-tiles .lx-tile .s.wrw{flex-wrap:nowrap !important;white-space:nowrap !important;overflow:hidden !important}\n"
           "html .lx .lx-tiles .lx-tile .s.wrw .wt{display:inline-flex !important;align-items:baseline;gap:4px;flex:1 1 auto !important;min-width:0;white-space:nowrap !important;overflow:hidden !important;text-overflow:ellipsis}\n"
           "html .lx .lx-tiles .lx-tile .s.wrw .wt b{font-size:var(--ds-t-md) !important;font-weight:650 !important;line-height:15px !important;color:var(--ds-fg) !important}\n"
           "html .lx .lx-tiles .lx-tile .s.wrw .wt small{margin:0 !important;font-size:var(--ds-t-2xs) !important;font-weight:600 !important;line-height:15px !important;color:var(--ds-fg-3) !important}\n"
           "html .lx .lx-tiles .lx-tile .s.wrw .wt::before{content:'·' !important;margin:0 6px !important;color:var(--ds-fg-3) !important}\n")


def patch(page):
    sc = list(page["scripts"])
    i = next(k for k, s in enumerate(sc) if "const pumCap = " in s)
    if MARK in sc[i]:
        return page
    s = sc[i]
    for old, new in ((PUMCAP_NOTE_OLD, PUMCAP_NOTE_NEW), (RENEW_OLD, RENEW_NEW), (MQL_OLD, MQL_NEW), (PUMM_OLD, PUMM_NEW)):
        assert old in s, "expected text not found: " + old[:60]
        s = s.replace(old, new, 1)
    s = s.replace("const pumCap = ", WTSET + "const pumCap = ", 1)
    sc[i] = s
    html = page["html"]
    assert CSS_OLD.search(html), "the wrap rules for the note were not found"
    html = CSS_OLD.sub(lambda m: CSS_NEW, html, count=1)
    return dict(page, html=html, scripts=sc)


if __name__ == "__main__":
    out = patch(json.load(open(sys.argv[1], encoding="utf-8")))
    json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("patched" if MARK in "".join(out["scripts"]) else "unchanged")
