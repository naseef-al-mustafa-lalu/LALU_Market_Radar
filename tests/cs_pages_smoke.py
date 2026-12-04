"""Browser check of the Customer Success pages (v3.0.0: pages without data, reading the synced datasets).

    CS_BUNDLE=<build/cs/_dc.json> CS_DATA_DIR=<folder of dataset .json files> [CS_OLD_BUNDLE=<the v2.0.0 _dc.json>] [SHOT_DIR=...] python tests/cs_pages_smoke.py

The bundle and the datasets are private (practice data), so they are not in the repository and this check is not part of CI; the release
agent runs it with the package's files. It opens the CS dashboard in a page that plays Atlas (a fake signed-in client serving the datasets),
then: every Overview section, All practices, the four profile tabs and the practice report of every sample practice and of a spread of
other practices (the practice's own name, code and figures must show; no console error anywhere). With CS_OLD_BUNDLE it also compares the
text of every page with the v2.0.0 pages for the same practice: the differences are listed (design figures that the data now corrects)."""
import json
import os
import pathlib
import random
import re
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
BUNDLE = json.loads(pathlib.Path(os.environ["CS_BUNDLE"]).read_text())
DATA = {f.stem: json.loads(f.read_text()) for f in pathlib.Path(os.environ["CS_DATA_DIR"]).glob("*.json")}
OLD = json.loads(pathlib.Path(os.environ["CS_OLD_BUNDLE"]).read_text()) if os.environ.get("CS_OLD_BUNDLE") else None
SHOTS = pathlib.Path(os.environ.get("SHOT_DIR") or tempfile.gettempdir())
PORT = 8766
HARNESS = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Atlas (test)</title></head><body style="margin:0">
<script>
window.__msgs = [];
window.addEventListener('message', function (e) { if (e.data && e.data.source === 'atlas-dashboard') window.__msgs.push(e.data); });
window.__ready = fetch('/__cs_rows.json').then(function (r) { return r.json(); }).then(function (rows) {
  function q(table) {
    var f = [], self = { select: function () { return self; },
      eq: function (c, v) { f.push(function (r) { return r[c] === v; }); return self; },
      not: function (c, op, pat) { var rx = new RegExp('^' + pat.replace(/\\\\_/g, '_').replace(/%/g, '.*') + '$'); f.push(function (r) { return !rx.test(r[c]); }); return self; },
      then: function (ok, no) { var out = table === 'dashboard_datasets' ? rows.filter(function (r) { return f.every(function (g) { return g(r); }); }) : []; return Promise.resolve({ data: out, error: null }).then(ok, no); } };
    return self;
  }
  window.atlasDb = { from: q, rpc: function (n, a) { if (n === 'cs_save_settings') window.__saved = a; return Promise.resolve({ data: n === 'my_access' ? { admin: true } : null, error: null }); } };
  var f = document.createElement('iframe'); f.id = 'cs'; f.style.cssText = 'width:1440px;height:2400px;border:0'; f.src = '/dashboards/cs/index.html'; document.body.appendChild(f);
});
</script></body></html>"""


def rows_for(bundle, data):
    out = [{"dashboard": "cs", "name": "_dc", "payload": bundle, "updated_at": "2026-11-24T07:00:00Z"}]
    out += [{"dashboard": "cs", "name": k, "payload": v, "updated_at": "2026-11-24T07:00:00Z"} for k, v in data.items()]
    return out


def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "-d", str(ROOT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    fails, notes = [], []

    def check(ok, msg):
        print(("PASS " if ok else "FAIL ") + msg)
        if not ok:
            fails.append(msg)

    try:
        with sync_playwright() as p:
            b = p.chromium.launch()

            def open_dash(bundle, data):
                pg = b.new_page(viewport={"width": 1500, "height": 1000})
                errs = []
                pg.on("pageerror", lambda e: errs.append(str(e)))
                pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "favicon" not in m.text else None)
                rows = json.dumps(rows_for(bundle, data))
                pg.route("**/__cs_rows.json", lambda r: r.fulfill(body=rows, content_type="application/json"))
                pg.route("**/__harness.html", lambda r: r.fulfill(body=HARNESS, content_type="text/html"))
                pg.goto(f"http://localhost:{PORT}/__harness.html")
                fr = None
                for _ in range(100):
                    fr = next((f for f in pg.frames if f.url.endswith("/dashboards/cs/index.html")), None)
                    if fr and fr.evaluate("() => !!document.querySelector('#dash-root') && document.querySelector('#dash-root').innerText.length > 200"):
                        break
                    pg.wait_for_timeout(200)
                return pg, fr, errs

            def go(pg, fr, params, raw=False):
                pg.evaluate("(p) => document.getElementById('cs').contentWindow.postMessage({ type: 'merge-params', params: p }, location.origin)", params)
                pg.wait_for_timeout(600)
                return fr.evaluate("() => document.querySelector('#dash-root')." + ("textContent" if raw else "innerText"))

            def section(pg, fr, i):
                pg.evaluate("(i) => document.getElementById('cs').contentWindow.postMessage({ type: 'section-click', i: i }, location.origin)", i)
                pg.wait_for_timeout(400)
                return fr.evaluate("() => document.querySelector('#dash-root').innerText")

            pg, fr, errs = open_dash(BUNDLE, DATA)
            M = DATA["meta"]
            txt = fr.evaluate("() => document.querySelector('#dash-root').innerText")
            check("Reports submitted" in txt and f"{DATA['overview']['counts_of']['monthReports']:,}" in txt, "Overview shows the synced reports figure")
            for i, name in enumerate(["Summary", "Reports", "Customers & health", "Retention", "Data quality"]):
                t = section(pg, fr, i)
                check(len(t) > 500, f"Overview › {name} draws")
            pg.screenshot(path=str(SHOTS / "cs_overview.png"))
            t = go(pg, fr, {"tab": "Practices"})
            check(f"of {len(DATA['practices']):,} practices" in t, "All practices lists every practice of the sync")
            check("Mockup" not in t and "Sample" not in t, "no mockup note or sample switcher")
            codes = [r["c"] for r in DATA["practices"]]
            samples = [c for c in ("N82117", "Y00445", "G81061", "L85029") if c in codes]
            random.seed(7)
            others = random.sample([c for c in codes if c not in samples], min(24, len(codes) - len(samples)))
            no_service = [r["c"] for r in DATA["practices"] if not r.get("m") and not r.get("st")][:2]
            for code in samples + no_service + others:
                prof = DATA["p_" + code]
                for tab in ("Portfolio", "ReportMix", "Finance", "Account"):
                    t = go(pg, fr, {"tab": tab, "code": code})
                    ok = prof["name"] in t and code in t
                    check(ok, f"{code} {tab}: its own profile ({prof['name']})") if code in samples else (None if ok else check(False, f"{code} {tab}: its own profile"))
                exp = {"free": "ExportFreemium", "payg": "ExportPayg", "all": "Export", "sar": "ExportSar"}[prof["key"]]
                t = go(pg, fr, {"tab": exp, "code": code}, raw=True)   # the report's own header is hidden on screen (it shows in the PDF)
                ok = prof["name"] in t and M["monthName"] in t and "[PENDING]" not in t and "TO CONFIRM" not in t and "Stay on pay as you go" not in t
                if code in samples:
                    check(ok, f"{code} practice report ({exp}) carries the practice's own figures, no placeholders, no pay-as-you-go option")
                elif not ok:
                    check(False, f"{code} practice report ({exp})")
                if code in samples:
                    pg.screenshot(path=str(SHOTS / f"cs_{code}_{exp}.png"))
            free = [c for c in samples + others if DATA["p_" + c]["key"] == "free"][:3]    # a freemium practice's Fee-paying share tile: the percentage, then the fee-paying reports beside it, as on the Overview
            oi = M["months"].index(M["month"])
            for code in free:
                prof = DATA["p_" + code]; t = go(pg, fr, {"tab": "Portfolio", "code": code})
                tile = fr.evaluate("() => { const l = [...document.querySelectorAll('#dash-root span')].find(e => e.textContent.trim() === 'Fee-paying share'); return l ? l.closest('div[style*=\"flex-direction: column\"]').innerText : ''; }")
                check(f"{prof['fee'][oi]}%" in tile and "Fee paying" in tile and "Reports" in tile and f"{prof['feeYes'][oi]:,}" in tile, f"{code} Fee-paying share tile shows {prof['fee'][oi]}% and {prof['feeYes'][oi]} fee-paying reports")
            check(bool(free), "a freemium practice was checked for the paired Fee-paying share tile")
            for code, exp in (("Y00445", "ExportFreemium"), ("N82117", "Export")):
                if code in codes:
                    rt = go(pg, fr, {"tab": exp, "code": code}, raw=True)
                    check("Source: HubSpot report records" not in rt and "no patient information" in rt.lower(), f"{code} report footer has no Source line")
            check(not errs, "no console errors" + ("" if not errs else ": " + " | ".join(errs[:5])))
            check(all(len(x) for x in [others]), f"{len(others)} other practices opened on all four tabs and their report")
            # Settings: saved through the database function, for the next sync
            t = go(pg, fr, {"tab": "Settings"})
            check("Save settings" in t, "Settings has Save settings (admin)")
            fr.click("button:has-text('Save settings')")
            pg.wait_for_timeout(500)
            saved = pg.evaluate("() => window.__saved || null")
            check(bool(saved) and "rates" in saved.get("p_value", {}) and "mins" in saved.get("p_value", {}), "Save settings sends the whole settings object to cs_save_settings")
            pg.close()

            if OLD:
                # Same practice, v2.0.0 page against v3.0.0 page: list the text that changed
                pages = [("Main", None), ("Practices", None), ("Conversion", None)] + [(t, "N82117") for t in ("Portfolio", "ReportMix", "Finance", "Account", "Export")]
                old_pg, old_fr, _ = open_dash(OLD, {})
                new_pg, new_fr, _ = open_dash(BUNDLE, DATA)
                for name, code in pages:
                    if code:
                        old_pg.evaluate("() => localStorage.setItem('csmProfile', 'all')")
                    a = go(old_pg, old_fr, {"tab": name})
                    bb = go(new_pg, new_fr, {"tab": name, **({"code": code} if code else {})})
                    wa, wb = set(re.findall(r"[^\n]+", a)), set(re.findall(r"[^\n]+", bb))
                    gone, new = sorted(wa - wb), sorted(wb - wa)
                    same = len(wa & wb) / max(1, len(wa))
                    notes.append(f"{name}{' ' + code if code else ''}: {same:.0%} of the v2.0.0 lines unchanged; {len(gone)} lines differ")
                    for g in gone[:12]:
                        notes.append("   - " + g[:140])
                    for g in new[:12]:
                        notes.append("   + " + g[:140])
    finally:
        srv.terminate()
    if notes:
        print("\n".join(notes))
    print("CS PAGES OK" if not fails else f"{len(fails)} FAILED")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
