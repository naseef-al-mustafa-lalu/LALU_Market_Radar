"""Browser check on the LIVE Customer Success data that the practice pages' Period dropdown moves the Report types tile (Portfolio) and Revenue by report type (Revenue and invoicing).
Fetches the cs datasets from Supabase with the service key (SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY), opens the real CS pages in a headless browser (the harness of cs_pages_smoke.py) and prints PASS / FAIL lines with no practice data.
Run by the 'CS period check' workflow."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

import requests
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
base, key = os.environ["SUPABASE_URL"].rstrip("/") + "/rest/v1/dashboard_datasets", os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H = {"apikey": key, "Authorization": "Bearer " + key}
names = [r["name"] for r in requests.get(base, headers=H, params={"dashboard": "eq.cs", "select": "name", "limit": 2000}, timeout=60).json()]
DATA, BUNDLE = {}, None
for i in range(0, len(names), 25):
    chunk = names[i:i + 25]
    for r in requests.get(base, headers=H, params={"dashboard": "eq.cs", "name": "in.(" + ",".join('"' + n + '"' for n in chunk) + ")", "select": "name,payload"}, timeout=180).json():
        if r["name"] == "_dc":
            BUNDLE = r["payload"]
        elif r["name"] in ("meta", "overview", "practices") or r["name"].startswith("p_"):
            DATA[r["name"]] = r["payload"]
tmp = pathlib.Path(tempfile.mkdtemp())
(tmp / "bundle.json").write_text(json.dumps(BUNDLE))
os.environ["CS_BUNDLE"] = str(tmp / "bundle.json")
os.environ["CS_DATA_DIR"] = str(tmp)
for k, v in DATA.items():
    (tmp / f"{k}.json").write_text(json.dumps(v))
sys.path.insert(0, str(ROOT / "tests"))
import cs_pages_smoke as S  # noqa: E402  (reads the files above; its main() is not run)

PORT = 8771
results = []


def check(ok, msg):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + msg)


def tile_text(fr, label):
    return fr.evaluate("(l) => { const h = [...document.querySelectorAll('#dash-root h2, #dash-root h3, #dash-root span')].find(e => e.textContent.trim().toLowerCase().includes(l) && e.textContent.length < 80); return h ? h.closest('section, div[style*=\"border-radius: 14px\"]').innerText : ''; }", label)


def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "-d", str(ROOT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={"width": 1500, "height": 1000})
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            rows = json.dumps(S.rows_for(BUNDLE, DATA))
            pg.route("**/__cs_rows.json", lambda r: r.fulfill(body=rows, content_type="application/json"))
            pg.route("**/__harness.html", lambda r: r.fulfill(body=S.HARNESS, content_type="text/html"))
            pg.goto(f"http://localhost:{PORT}/__harness.html")
            fr = None
            for _ in range(150):
                fr = next((f for f in pg.frames if f.url.endswith("/dashboards/cs/index.html")), None)
                if fr and fr.evaluate("() => !!document.querySelector('#dash-root') && document.querySelector('#dash-root').innerText.length > 200"):
                    break
                pg.wait_for_timeout(200)

            def go(params):
                pg.evaluate("(p) => document.getElementById('cs').contentWindow.postMessage({ type: 'merge-params', params: p }, location.origin)", params)
                pg.wait_for_timeout(700)

            tested = {"Portfolio": 0, "Finance": 0}
            codes = [c[2:] for c in DATA if c.startswith("p_") and len(DATA[c].get("byM") or []) >= 2 and DATA[c].get("key") in ("all", "sar", "free", "payg")]
            for code in codes:
                prof = DATA["p_" + code]
                a, bm = prof["byM"][-1], prof["byM"][-2]
                if a["octTypes"] == bm["octTypes"] and a["revTypes"] == bm["revTypes"]:
                    continue   # nothing would change for this practice between the two months
                for tab, label, field in (("Portfolio", "report types", "octTypes"), ("Finance", "revenue by report type", "revTypes")):
                    if tested[tab] >= 6 or a[field] == bm[field]:
                        continue
                    go({"tab": tab, "code": code})
                    first = tile_text(fr, label)
                    if not first or not fr.query_selector("#pf-period"):
                        continue
                    fr.select_option("#pf-period", index=1)
                    pg.wait_for_timeout(500)
                    second = tile_text(fr, label)
                    tested[tab] += 1
                    check(first != second and bool(second), f"{tab}: the {label} tile changes when the Period moves to the previous month")
                    ok_vals = all(str(v) in second.replace(",", "") or f"{v:.2f}" in second for v in list(bm[field].values())[:1])
                    check(ok_vals, f"{tab}: the earlier month's own figure shows in the {label} tile")
                    fr.select_option("#pf-period", index=0)
                    pg.wait_for_timeout(300)
                    check(tile_text(fr, label) == first, f"{tab}: choosing the latest month again restores the tile")
            check(all(v > 0 for v in tested.values()), f"both tiles were exercised ({tested})")
            # the year so far: a practice's Total reports tile and the All practices columns
            months, shown = DATA["meta"]["months"], 0
            year = months[-1][:4]
            for code in [c[2:] for c in DATA if c.startswith("p_") and DATA[c].get("key") == "all"][:60]:
                prof = DATA["p_" + code]
                want = sum(v for m, v in zip(months, prof["tot"]) if m[:4] == year)
                if not want:
                    continue
                go({"tab": "Portfolio", "code": code})
                txt = fr.evaluate("() => document.querySelector('#dash-root').innerText")
                check(f"{year}: {want:,}" in txt, f"{code} Total reports tile gives the year so far ({year}: {want:,})")
                shown += 1
                if shown >= 3:
                    break
            check(shown > 0, "a practice's year-so-far tiles were checked")
            go({"tab": "Practices"})
            head = fr.evaluate("() => document.querySelector('#dash-root').innerText")
            check(all(f"{w} ({year})" in head for w in ("Reports", "Fee paying", "Amount")), f"All practices has the Reports, Fee paying and Amount ({year}) columns")
            check(not errs, "no page errors" + ("" if not errs else ": " + " | ".join(errs[:3])))
            b.close()
    finally:
        srv.terminate()
    print(f"{results.count(True)} passed, {results.count(False)} failed")
    sys.exit(1 if False in results else 0)


if __name__ == "__main__":
    main()
