"""Make the Sales dashboard page follow the date of its data instead of fixed months. The page code is stored with the data (never in the repository), so this is applied to that stored copy:
  python3 page_follows_date.py <_page.json in> <_page.json out>
What it changes (and nothing else):
  * the reconciliation checks that read 'this month', 'last month' and 'the month before' (leads created, contacts entered New, cohorts, targets) use months worked out from the data's own date (recon.asof);
  * 'last financial year' (its window and its labels) is the year before the one the targets start (L.TGT.start).
Left as they are on purpose: the financial-year target settings (L.TGT), the help text that describes them, and the deck reconciliation popover (a fixed snapshot of the 21 Oct deck).
Idempotent: a page that already follows the date is returned unchanged."""
import json
import sys

LASTFY = """
L.lastFY = () => { const s = L.TGT.start; return [(+s.slice(0, 4) - 1) + s.slice(4) + '-01', new Date(Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, 0)).toISOString().slice(0, 10)]; };   /* the financial year before the one the targets start: follows L.TGT.start, nothing else */
L.fyText = () => { const f = d3.utcFormat('%b %Y'), a = L.lastFY(); return f(new Date(a[0] + 'T00:00:00Z')) + ' to ' + f(new Date(a[1] + 'T00:00:00Z')); };"""
TGT = "L.TGT = { start: '2026-10', end: '2027-09', q: [300000, 360000, 420000, 480000] };"
ANCHOR_AT = "open = R('deals_open'), P = dash.params();\nconst isS"
ANCHOR = ("open = R('deals_open'), P = dash.params();\nconst AM = String((ctl && ctl.asof) || L.curMonth()).slice(0, 7), sh = (k) => { const t = +AM.slice(0, 4) * 12 + (+AM.slice(5, 7) - 1) + k; "
          "return Math.floor(t / 12) + '-' + String(t % 12 + 1).padStart(2, '0'); }, M0 = sh(0), M1 = sh(-1), M2 = sh(-2);   /* this month, last month and the month before, from the date of the data */\nconst isS")


def patch(page):
    sc = list(page["scripts"])
    if any("M0 = sh(0)" in s for s in sc):
        return page
    i0 = next(i for i, s in enumerate(sc) if TGT in s)
    i2 = next(i for i, s in enumerate(sc) if "const calc = {" in s and "const how = {" in s)
    sc[i0] = sc[i0].replace(TGT, TGT + LASTFY, 1)
    s = sc[i2]
    pc, ph = s.index("const calc = {"), s.index("const how = {")
    mid = s[pc:ph].replace("'2026-11'", "M0").replace("'2026-10'", "M1").replace("'2026-09'", "M2")
    s = s[:pc] + mid + s[ph:]
    assert ANCHOR_AT in s, "anchor for the month helpers not found"
    s = s.replace(ANCHOR_AT, ANCHOR, 1)
    s = s.replace("'Last financial year, Oct 2025 to Sep 2026, Sales pipeline'", "'Last financial year, ' + L.fyText() + ', Sales pipeline'")
    s = s.replace("'Last financial year, Oct 2025 to Sep 2026'", "'Last financial year, ' + L.fyText()")
    s = s.replace("d >= '2025-10-01' && d <= '2026-09-30'", "d >= L.lastFY()[0] && d <= L.lastFY()[1]")
    s = s.replace("a = Date.UTC(2025, 9, 1), b = Date.UTC(2026, 9, 1)", "a = Date.UTC(+L.lastFY()[0].slice(0, 4), +L.lastFY()[0].slice(5, 7) - 1, 1), b = Date.UTC(+L.TGT.start.slice(0, 4), +L.TGT.start.slice(5, 7) - 1, 1)")
    sc[i2] = s
    return dict(page, scripts=sc)


if __name__ == "__main__":
    out = patch(json.load(open(sys.argv[1], encoding="utf-8")))
    json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("patched" if any("M0 = sh(0)" in s for s in out["scripts"]) else "unchanged")
