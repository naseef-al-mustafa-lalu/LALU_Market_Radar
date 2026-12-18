"""Browser check for Customer Success › Data (Data freshness, Recent runs, then Sources) with made-up runs.   python tests/cs_data_smoke.py"""
import json, pathlib, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
META = {"dataTo": "16 Dec 2026", "monthLabel": "November 2026", "month": "2026-11"}
TASKS = {"synced": "2026-12-16T15:30:00+00:00", "tasks": []}
RUNS = [{"id": 3, "status": "ok", "mode": "changes", "started_at": "2026-12-16T13:03:00Z", "finished_at": "2026-12-16T13:20:00Z", "report": "Dashboard sync (cs, changes run #3): ok\nChecks: 20 of 20 agree\nDatasets written: 238", "records": {}},
        {"id": 2, "status": "checks_failed", "mode": "changes", "started_at": "2026-12-15T13:03:00Z", "finished_at": "2026-12-15T13:20:00Z", "report": "Dashboard sync (cs, changes run #2): checks failed\nChecks: 19 of 20 agree\nDatasets written: 0", "records": {}}]
FAKE = """window.supabase = { createClient: () => {
  const chain = (t) => { let rows = []; const c = new Proxy({}, { get: (_, k) => {
      if (k === 'then') return (f, r) => Promise.resolve({ data: rows, error: null, count: rows.length }).then(f, r);
      if (k === 'eq' && t === 'dashboard_datasets') return (col, v) => { rows = v === 'cs' ? [{ name: 'meta', payload: %s, updated_at: '2026-12-16T13:20:00Z' }, { name: 'tasks', payload: %s, updated_at: '2026-12-16T13:20:00Z' }] : []; return c; };
      if (k === 'single' || k === 'maybeSingle') return () => Promise.resolve({ data: null, error: null });
      return () => c; } }); return c; };
  const rpc = async (n, a) => n === 'my_access' ? { data: { email: 'test.owner@lalu.co.uk', admin: true, access: [{ business: 'care', business_name: 'Lalu Care', team: 'cs', team_name: 'Customer Success', role: 'admin' }] } }
    : n === 'dashboard_sync_recent' ? { data: (a && a.p_dashboard === 'cs') ? %s : [] } : n === 'dashboard_status' ? { data: [{ dashboard: 'cs', updated_at: '2026-12-16T13:20:00Z' }] }
    : n === 'dashboard_sync_schedule' ? { data: { enabled: true, days: [1, 2, 3, 4, 5], hours: [8, 13], can_change: false } } : { data: [] };
  return { auth: { getSession: async () => ({ data: { session: { user: { email: 'test.owner@lalu.co.uk', last_sign_in_at: new Date().toISOString() } } } }), onAuthStateChange: () => ({ data: { subscription: { unsubscribe() {} } } }), signOut: async () => ({}) },
    from: (t) => chain(t), rpc, functions: { invoke: async () => ({ data: {} }) }, channel: () => ({ on() { return this; }, subscribe(cb) { cb && cb('SUBSCRIBED'); return this; } }), removeChannel() {} };
} };""" % (json.dumps(META), json.dumps(TASKS), json.dumps(RUNS))


def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8769", "-d", str(ROOT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1); fails = []
    def check(ok, msg): print(("PASS " if ok else "FAIL ") + msg); (None if ok else fails.append(msg))
    try:
        with sync_playwright() as p:
            pg = p.chromium.launch().new_page(viewport={"width": 1440, "height": 900}); errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.route("**/supabase-js*", lambda r: r.fulfill(body=FAKE, content_type="text/javascript"))
            pg.goto("http://localhost:8769/index.html"); pg.wait_for_selector("#app:not(.hidden)", timeout=15000); pg.wait_for_timeout(500)
            pg.evaluate("showTab('data')"); pg.wait_for_selector("#other-fresh .flex", timeout=8000); pg.wait_for_timeout(300)
            txt = pg.inner_text("#data-other")
            check("Data freshness" in txt and "Recent runs" in txt and "Sources" in txt and txt.index("Data freshness") < txt.index("Recent runs") < txt.index("Sources"), "Data freshness, Recent runs, then Sources")
            check("Report data up to" in txt and "16 Dec 2026" in txt and "Last sync run" in txt and "Next automatic run" in txt, "the freshness tile shows the dashboard's dates and the next run")
            check("Published" in pg.inner_text("#other-runs") and "Checks failed, not published" in pg.inner_text("#other-runs") and "20 of 20 agree" in pg.inner_text("#other-runs") and pg.query_selector_all("#other-runs tbody tr").__len__() == 2, "recent runs come from the Sync log with their checks")
            check(not errs, "no page errors" + ("" if not errs else ": " + errs[0][:120]))
    finally: srv.terminate()
    print("\n" + ("ALL PASSED" if not fails else f"{len(fails)} FAILED")); sys.exit(1 if fails else 0)
main()
