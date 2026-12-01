"""Browser check for Admin > Dashboards and syncs: the sync log lists each run with its result, time, records, checks and report (fake Supabase).
   python tests/sync_log_smoke.py            (needs: pip install playwright && playwright install chromium)"""
import json, os, pathlib, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNS = [
    {"id": 3, "mode": "full", "status": "ok", "started_at": "2026-12-01T06:15:00Z", "finished_at": "2026-12-01T06:20:47Z", "records": {"contact": 48025, "deal": 299, "api_calls": 900}, "checks_total": 93, "checks_agree": 93, "report": "Checks: 93 of 93 agree", "error": None},
    {"id": 2, "mode": "changes", "status": "checks_failed", "started_at": "2026-11-30T20:35:12Z", "finished_at": "2026-11-30T20:41:00Z", "records": {"contact": 12}, "checks_total": 93, "checks_agree": 91, "report": "Checks: 91 of 93 agree\n- <b>x</b> HubSpot 177 vs dashboard 170", "error": None},
    {"id": 1, "mode": "full", "status": "failed", "started_at": "2026-11-30T19:31:42Z", "finished_at": "2026-11-30T19:36:41Z", "records": None, "checks_total": None, "checks_agree": None, "report": None, "error": "the build stopped"},
]
ACCESS = {"email": "admin@example.com", "role": "super_admin", "admin": True, "super": True, "access": [{"business": "care", "business_name": "Lalu Care", "team": "commercial", "team_name": "Commercial", "role": "admin"}, {"business": "care", "business_name": "Lalu Care", "team": "cs", "team_name": "Customer Success", "role": "admin"}]}
FAKE = """
window.supabase = { createClient: () => {
  const DS = {}, tables = {}, RUNS = %s, ACCESS = %s;
  const chain = (t) => { let rows = []; const c = new Proxy({}, { get: (_, k) => {
      if (k === 'then') return (f, r) => Promise.resolve({ data: rows, error: null, count: rows.length }).then(f, r);
      if (k === 'eq' && t === 'dashboard_datasets') return () => { rows = Object.entries(DS).map(([name, payload]) => ({ name, payload, updated_at: '2026-11-27T09:45:00Z' })); return c; };
      if (k === 'single' || k === 'maybeSingle') return () => Promise.resolve({ data: null, error: null });
      return () => c; } }); return c; };
  return { auth: { getSession: async () => ({ data: { session: { user: { email: 'admin@example.com', last_sign_in_at: new Date().toISOString() } } } }), onAuthStateChange: () => ({ data: { subscription: { unsubscribe() {} } } }), signOut: async () => { window.__signedOut = true; }, updateUser: async () => ({}) },
    from: (t) => { (window.__tables = window.__tables || []).push(t); return chain(t); }, rpc: async (n, a) => { const r = { data: n === 'dashboard_sync_recent' ? (a.p_dashboard === 'sales' ? RUNS : []) : n === 'my_access' ? ACCESS : n === 'dashboard_sync_schedule' ? { enabled: true, days: [1, 3, 5], hours: [7, 13], can_change: true } : [] }; if (n === 'set_dashboard_sync_schedule') window.__saved = a; return r; }, functions: { invoke: async () => ({ data: {} }) },
    channel: () => ({ on() { return this; }, subscribe(cb) { cb && cb('SUBSCRIBED'); return this; } }), removeChannel() {} };
} };
""" % (json.dumps(RUNS), json.dumps(ACCESS))


def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8766", "-d", str(ROOT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
    fails = []

    def check(ok, msg):
        print(("PASS " if ok else "FAIL ") + msg)
        if not ok:
            fails.append(msg)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(**({"executable_path": os.environ["CHROMIUM_PATH"]} if os.environ.get("CHROMIUM_PATH") else {}))
            pg = b.new_page(viewport={"width": 1440, "height": 900}); errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.route("**/supabase-js*", lambda r: r.fulfill(body=FAKE, content_type="text/javascript"))
            pg.goto("http://localhost:8766/index.html"); pg.wait_for_selector("#app:not(.hidden)", timeout=15000); pg.wait_for_timeout(500)
            check(not pg.evaluate("dbMine().map(d => d.id).includes('sales_shadow')"), "there is no shadow dashboard in the Dashboards menu")
            pg.evaluate("openAdmin('dashboards')"); pg.wait_for_selector("#sync-log table", timeout=10000)
            rows = pg.locator("#sync-log tbody tr")
            check(rows.count() == 3, "three runs are listed")
            txt = pg.inner_text("#sync-log")
            check("Published" in txt and "Checks failed, not published" in txt and "Failed" in txt, "each result is named")
            check("5m 47s" in txt and "93 of 93" in txt and "91 of 93" in txt, "time and checks are shown")
            check("48,324" in txt, "records read adds the pulled counts and leaves out the API calls")
            check("Shadow" not in txt and "Live" not in txt, "no Live or Shadow labels: one dashboard, one log")
            pg.locator("#sync-log summary").nth(1).click()
            check("HubSpot 177 vs dashboard 170" in pg.inner_text("#sync-log") and pg.locator("#sync-log b").count() == 0, "the report opens and is shown as text, never as markup")
            check(pg.locator(".ss-day:checked").count() == 3 and pg.locator(".ss-hour:checked").count() == 2 and pg.locator("#ss-on").is_checked(), "the schedule shows the saved days and times")
            check("Next run:" in pg.inner_text("#ss-msg"), "the next run time is shown")
            pg.locator(".ss-day[value='2']").check(); pg.locator(".ss-hour[value='7']").uncheck(); pg.click("#ss-save"); pg.wait_for_timeout(500)
            sv = pg.evaluate("window.__saved")
            check(sv == {"p_enabled": True, "p_days": [1, 2, 3, 5], "p_hours": [13]}, "saving sends the chosen days and times: %s" % sv)
            check(not pg.evaluate("document.documentElement.scrollWidth > innerWidth"), "no sideways scroll on the page")
            check(not errs, "no page errors" + ("" if not errs else ": " + " | ".join(errs[:3])))
            b.close()
    finally:
        srv.terminate()
    print("\n%s" % ("ALL PASSED" if not fails else "%d FAILED" % len(fails))); sys.exit(1 if fails else 0)


main()
