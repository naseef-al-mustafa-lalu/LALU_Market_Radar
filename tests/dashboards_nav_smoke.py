"""Browser check for the grouped top menu and the Dashboards tab (embedded dashboard, data from a fake Supabase).
   python tests/dashboards_nav_smoke.py            (needs: pip install playwright && playwright install chromium)
   DASH_DATA_DIR=<folder of dataset .json files> (and DASH_CODE_DIR=<folder with _page.json>, default build/sales) to also render the real dashboard; SHOT_DIR=<folder> for screenshots.
The page is served over http because the dashboard iframe is same-origin with Atlas (it uses Atlas's signed-in client)."""
import json, os, pathlib, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = pathlib.Path(os.environ.get("SHOT_DIR") or tempfile.gettempdir())
DATA = {}
if os.environ.get("DASH_DATA_DIR"):
    for d in (os.environ["DASH_DATA_DIR"], os.environ.get("DASH_CODE_DIR") or str(ROOT / "build" / "sales")):
        for f in pathlib.Path(d).glob("*.json"): DATA[f.stem] = json.loads(f.read_text())
FAKE = """
window.supabase = { createClient: () => {
  const DS = %s, tables = {};
  const chain = (t) => { let rows = []; const c = new Proxy({}, { get: (_, k) => {
      if (k === 'then') return (f, r) => Promise.resolve({ data: rows, error: null, count: rows.length }).then(f, r);
      if (k === 'eq' && t === 'dashboard_datasets') return () => { rows = Object.entries(DS).map(([name, payload]) => ({ name, payload, updated_at: '2026-11-27T09:45:00Z' })); return c; };
      if (k === 'single' || k === 'maybeSingle') return () => Promise.resolve({ data: null, error: null });
      return () => c; } }); return c; };
  return { auth: { getSession: async () => ({ data: { session: { user: { email: 'naseef.al-mustafa@lalu.co.uk', last_sign_in_at: new Date().toISOString() } } } }), onAuthStateChange: () => ({ data: { subscription: { unsubscribe() {} } } }), signOut: async () => { window.__signedOut = true; }, updateUser: async () => ({}) },
    from: (t) => { (window.__tables = window.__tables || []).push(t); return chain(t); }, rpc: async () => ({ data: [] }), functions: { invoke: async () => ({ data: {} }) },
    channel: () => ({ on() { return this; }, subscribe(cb) { cb && cb('SUBSCRIBED'); return this; } }), removeChannel() {} };
} };
""" % json.dumps(DATA)

def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8765", "-d", str(ROOT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
    fails = []
    def check(ok, msg):
        print(("PASS " if ok else "FAIL ") + msg); (None if ok else fails.append(msg))
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(**({"executable_path": os.environ["CHROMIUM_PATH"]} if os.environ.get("CHROMIUM_PATH") else {}))
            for name, vp in (("desktop", {"width": 1440, "height": 900}), ("mobile", {"width": 390, "height": 844})):
                pg = b.new_page(viewport=vp); errs = []
                pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "favicon" not in m.text else None)
                pg.route("**/supabase-js*", lambda r: r.fulfill(body=FAKE, content_type="text/javascript"))
                pg.goto("http://localhost:8765/index.html"); pg.wait_for_selector("#app:not(.hidden)", timeout=15000); pg.wait_for_timeout(500)
                if name == "mobile":
                    check(not pg.is_visible("#tabs"), "mobile: menu is collapsed")
                    pg.click("#nav-burger"); check(pg.is_visible("#tabs"), "mobile: burger opens the menu")
                else:
                    check(pg.is_visible("#tabs"), "desktop: menu visible")
                check(pg.evaluate("currentTab") == "dashboards", "Atlas opens on Dashboards")
                # Market group
                pg.click('[data-group="market"]'); pg.wait_for_timeout(150)
                check(pg.is_visible("#market-panel"), "Market group opens"); pg.screenshot(path=str(SHOTS / f"nav_{name}_market.png"))
                pg.click("#tab-networks"); pg.wait_for_timeout(300)
                check(not pg.is_visible("#view-networks.hidden") and pg.evaluate("currentTab") == "networks", "Networks opens from the Market group")
                check("is-active" in pg.get_attribute('[data-group="market"]', "class"), "Market group is highlighted for Networks")
                # top level links
                if name == "mobile": pg.click("#nav-burger")
                pg.click("#tab-signals"); pg.wait_for_timeout(200); check(pg.evaluate("currentTab") == "signals", "Signals link works")
                # Dashboards
                if name == "mobile": pg.click("#nav-burger")
                pg.click('[data-group="dashboards"]'); pg.wait_for_timeout(300)   # one dashboard for the team: Dashboards opens it straight away
                check(not pg.is_visible("#db-panel") and pg.evaluate("dbCurrent") == "sales", "Dashboards opens Sales performance directly (no menu for a single dashboard)"); pg.screenshot(path=str(SHOTS / f"nav_{name}_dashboards.png"))
                check(pg.evaluate("currentTab") == "dashboards" and pg.is_visible("#db-host iframe"), "Dashboards tab shows the dashboard frame")
                check("db=sales" in pg.url and "tab=" not in pg.url, "address carries the dashboard (Dashboards is the default tab): " + pg.url.split("?")[-1][:60])
                if DATA:
                    frame = None
                    for _ in range(40):
                        fs = [f for f in pg.frames if "dashboards/sales" in f.url]
                        if fs: frame = fs[0]; break
                        pg.wait_for_timeout(250)
                    frame.wait_for_function("document.querySelectorAll('svg').length > 3", timeout=25000); pg.wait_for_timeout(1500)
                    txt = frame.evaluate("document.body.innerText")
                    bad = frame.evaluate("[...document.querySelectorAll('.lx-empty[title]')].map(e => e.closest('[data-draw]') ? e.closest('[data-draw]').dataset.draw + ': ' + e.title.slice(0, 120) : e.title.slice(0, 120))")
                    check(not bad, "dashboard draws without errors" + ("" if not bad else ": " + " | ".join(bad[:6])))
                    check(frame.evaluate("document.querySelectorAll('svg').length") > 3 and len(txt) > 800, "dashboard has charts and text (%d chars)" % len(txt))
                    check(not frame.is_visible("#dx-status"), "loading message is gone")
                    check(pg.is_visible("#db-fresh") and "Data updated" in pg.inner_text("#db-fresh"), "menu strip shows when the data was updated")
                    pg.screenshot(path=str(SHOTS / f"nav_{name}_dashboard.png"))
                    # a dashboard filter reaches the Atlas address, and survives a reload
                    frame.evaluate("dash.setParams({ tab: 'pipe' })"); pg.wait_for_timeout(600)
                    check("dp=" in pg.url, "dashboard view is kept in the Atlas address")
                    url = pg.url; pg.goto(url); pg.wait_for_selector("#app:not(.hidden)", timeout=15000); pg.wait_for_timeout(3500)
                    frame = [f for f in pg.frames if "dashboards/sales" in f.url][0]; check(frame.evaluate("dash.params().tab") == "pipe", "reload reopens the same dashboard tab")
                # user menu
                if name == "mobile": pg.click("#nav-burger")
                pg.click("#user-btn"); pg.wait_for_timeout(150)
                check("naseef" in pg.inner_text("#user-email") and pg.inner_text("#user-btn") == "NA", "user menu shows the account (%s)" % pg.inner_text("#user-btn"))
                pg.click("#signout"); pg.wait_for_timeout(200); check(pg.evaluate("window.__signedOut === true"), "Sign out still works")
                check(not errs, "no page errors" + ("" if not errs else ": " + " | ".join(errs[:3])))
                pg.close()
            b.close()
    finally: srv.terminate()
    print("\n%s" % ("ALL PASSED" if not fails else "%d FAILED" % len(fails))); sys.exit(1 if fails else 0)
main()
