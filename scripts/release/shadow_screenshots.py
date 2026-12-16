#!/usr/bin/env python3
"""Private screenshots of the Customer Success pages rendered ENTIRELY from the cs_shadow datasets (no sample data).

    python3 scripts/release/shadow_screenshots.py <design folder> <output folder outside the repo> [--dashboard cs_shadow]

Needs the environment values from the release steps (SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY: read from the environment only, never printed), the private design
folder, and Playwright (python3 -m pip install playwright && python3 -m playwright install chromium). It builds the bundle from the design, reads every dataset of the
dashboard, serves them to the dashboard in a page that plays Atlas (as tests/cs_pages_smoke.py does) and saves one PNG per page. Nothing is written to the project or the
repository; the PNGs hold practice data, so keep them out of git. Use --dashboard cs after publishing to check the live copy."""
import json
import os
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
SECTIONS = [("overview_summary", 0), ("overview_reports", 1), ("overview_retention", 3), ("overview_data_quality", 4)]
PROFILES = [("highbridge", "L85010"), ("hart_health_fleet", "J82110"), ("modality_hull_b81048", "B81048")]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dash = sys.argv[sys.argv.index("--dashboard") + 1] if "--dashboard" in sys.argv else "cs_shadow"
    if "--dashboard" in sys.argv:
        args.remove(dash)
    if len(args) != 2:
        sys.exit(__doc__)
    design, out = pathlib.Path(args[0]), pathlib.Path(args[1])
    for name in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY"):
        if not os.environ.get(name):
            sys.exit(f"{name} is not set in this terminal (see the release steps)")
    if str(out.resolve()).startswith(str(ROOT)):
        sys.exit("the output folder must be outside the repository (the screenshots hold practice data)")
    out.mkdir(parents=True, exist_ok=True)
    build = out / "_build"
    b = subprocess.run([sys.executable, "tools/build_cs_dashboard.py", str(design), str(build)], cwd=ROOT, text=True, capture_output=True)
    if b.returncode != 0:
        sys.exit("the build failed:\n" + (b.stderr or b.stdout)[-1200:])
    subprocess.run(["git", "checkout", "--", "dashboards/cs/index.html"], cwd=ROOT)   # the build rewrites the shell; keep the checkout as it was
    from src.common import Rest
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    rows = [{"dashboard": "cs", "name": r["name"], "payload": r["payload"], "updated_at": r.get("updated_at")} for r in
            rest.select_all("dashboard_datasets", "name,payload,updated_at", order="name", params={"dashboard": f"eq.{dash}", "name": "neq._dc"}, page=25)]
    rows.append({"dashboard": "cs", "name": "_dc", "payload": json.loads((build / "_dc.json").read_text()), "updated_at": "2026-01-01T00:00:00Z"})
    have = {r["name"] for r in rows}
    print(f"{dash}: {len(rows) - 1} datasets read")
    src = (ROOT / "tests" / "cs_pages_smoke.py").read_text()
    harness = re.search(r'HARNESS = """(.*?)"""', src, re.S).group(1)
    from playwright.sync_api import sync_playwright
    port = 8771
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "-d", str(ROOT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    body = json.dumps(rows)
    try:
        with sync_playwright() as p:
            br = p.chromium.launch(executable_path=os.environ["CS_CHROMIUM"], args=["--no-sandbox"]) if os.environ.get("CS_CHROMIUM") else p.chromium.launch()   # CS_CHROMIUM: only for a machine whose browser is not Playwright's own

            def open_dash(width):
                pg = br.new_page(viewport={"width": width, "height": 1000})
                errs = []
                pg.on("pageerror", lambda e: errs.append(str(e)))
                pg.route("**/__cs_rows.json", lambda r: r.fulfill(body=body, content_type="application/json"))
                pg.route("**/__harness.html", lambda r: r.fulfill(body=harness, content_type="text/html"))
                pg.goto(f"http://localhost:{port}/__harness.html")
                fr = None
                for _ in range(150):
                    fr = next((f for f in pg.frames if f.url.endswith("/dashboards/cs/index.html")), None)
                    if fr and fr.evaluate("() => !!document.querySelector('#dash-root') && document.querySelector('#dash-root').innerText.length > 200"):
                        break
                    pg.wait_for_timeout(200)
                return pg, fr, errs

            def post(pg, msg):
                pg.evaluate("(m) => document.getElementById('cs').contentWindow.postMessage(m, location.origin)", msg)
                pg.wait_for_timeout(800)

            for width in (1500, 420):
                pg, fr, errs = open_dash(width)
                post(pg, {"type": "merge-params", "params": {"tab": "Main"}})
                for name, i in SECTIONS:
                    post(pg, {"type": "section-click", "i": i})
                    pg.screenshot(path=str(out / f"{name}_{width}.png"), full_page=True)
                post(pg, {"type": "merge-params", "params": {"tab": "Practices"}})
                pg.screenshot(path=str(out / f"all_practices_{width}.png"), full_page=True)
                for name, code in PROFILES:
                    if "p_" + code not in have:
                        print(f"no profile p_{code} in {dash}: skipped")
                        continue
                    post(pg, {"type": "merge-params", "params": {"tab": "Portfolio", "code": code}})
                    pg.screenshot(path=str(out / f"profile_{name}_{width}.png"), full_page=True)
                print(f"{width}px: page errors {len(errs)}")
            br.close()
    finally:
        srv.terminate()
    print(f"Screenshots saved in {out} (they hold practice data: keep them out of git).")


if __name__ == "__main__":
    main()
