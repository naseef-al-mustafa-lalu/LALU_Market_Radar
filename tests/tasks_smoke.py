"""Browser check for Customer Success › Tasks (board and list) with made-up tasks.   python tests/tasks_smoke.py"""
import json, pathlib, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
T = lambda i, **k: dict({"id": str(i), "title": f"Practice {i} - Check-in", "practice": f"Practice {i}", "postcode": "", "product": "eMR+ · Subscription", "step": "Month 7 Check-in",
                         "flow": "In-contract success flow", "type": "To Do", "priority": "Medium", "status": "Not Started", "stage": "", "owner": "Test Owner", "due": "2030-01-0%dT08:00:00" % i,
                         "created": "2026-11-20T09:00:00", "modified": "2026-11-20T09:00:00", "open": True, "contact": "Sam", "email": "sam@example.org", "action": "Review usage.", "notes": "Review usage.", "source": "Workflow"}, **k)
TASKS = {"exported": "2026-11-27", "synced": "2026-11-27T15:30:00+00:00", "tasks": [T(1), T(2, priority="High", type="Email", contactSrc="notes"), T(3, status="In Progress", owner="Other Owner"), T(4, practice="Cease Surgery", step="Final task: Cease customer"), T(5, practice="Done Surgery", status="Completed", open=False, owner="Other Owner", due="2020-01-01T08:00:00", completed="2020-01-02T09:00:00")]}
FAKE = """window.supabase = { createClient: () => { const TK = %s;
  const chain = (t) => { let rows = []; const c = new Proxy({}, { get: (_, k) => {
      if (k === 'then') return (f, r) => Promise.resolve({ data: rows, error: null, count: rows.length }).then(f, r);
      if (k === 'eq' && t === 'dashboard_datasets') return (col, v) => { rows = v === 'cs' ? [{ name: 'tasks', payload: TK, updated_at: '2026-11-27T09:00:00Z' }] : []; return c; };
      if (k === 'single' || k === 'maybeSingle') return () => Promise.resolve({ data: null, error: null });
      return () => c; } }); return c; };
  return { auth: { getSession: async () => ({ data: { session: { user: { email: 'test.owner@lalu.co.uk', last_sign_in_at: new Date().toISOString() } } } }), onAuthStateChange: () => ({ data: { subscription: { unsubscribe() {} } } }), signOut: async () => {} },
    from: (t) => chain(t), rpc: async (n) => n === 'my_access' ? { data: { email: 'test.owner@lalu.co.uk', admin: false, access: [{ business: 'care', business_name: 'Lalu Care', team: 'cs', team_name: 'Customer Success', role: 'member' }] } } : { data: [] },
    functions: { invoke: async () => ({ data: {} }) }, channel: () => ({ on() { return this; }, subscribe(cb) { cb && cb('SUBSCRIBED'); return this; } }), removeChannel() {} };
} };""" % json.dumps(TASKS)

def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8768", "-d", str(ROOT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1); fails = []
    def check(ok, msg): print(("PASS " if ok else "FAIL ") + msg); (None if ok else fails.append(msg))
    try:
        with sync_playwright() as p:
            pg = p.chromium.launch().new_page(viewport={"width": 1440, "height": 900}); errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.route("**/supabase-js*", lambda r: r.fulfill(body=FAKE, content_type="text/javascript"))
            pg.goto("http://localhost:8768/index.html"); pg.wait_for_selector("#app:not(.hidden)", timeout=15000); pg.wait_for_timeout(500)
            check(pg.is_visible("#tab-tasks") and not pg.is_visible("[data-group=market]"), "Customer Success menu has Tasks, not the commercial pages")
            for _ in range(2):   # a task title on a CS profile: the dashboard frame posts open-task (a repeat must not close the panel)
                pg.evaluate("window.postMessage({ source: 'atlas-dashboard', dashboard: 'cs', type: 'open-task', id: '2' }, location.origin)"); pg.wait_for_timeout(400)
            pg.wait_for_selector("#tk-detail:not([hidden])", timeout=8000)
            check("from task notes" in pg.inner_text("#tk-detail"), "a contact read from the notes is labelled \"from task notes\"")
            check(pg.is_visible("#view-tasks") and "Practice 2" in pg.inner_text("#tk-detail"), "open-task switches to Tasks and opens that task's panel, also when sent twice: " + pg.inner_text("#tk-detail")[:40].replace("\n", " "))
            pg.click("#tk-detail .tk-x"); pg.wait_for_timeout(200)
            pg.click("#tab-tasks"); pg.wait_for_selector(".tk-board", timeout=8000)
            lanes = pg.evaluate("[...document.querySelectorAll('.tk-lane')].map(l => l.querySelector('header span').textContent + ':' + l.querySelectorAll('.tk-kcard').length)")
            check(lanes[:2] == ["Not Started:3", "In Progress:1"], "board groups by status: " + str(lanes))
            check(pg.inner_text("#tk-fresh") == "Synced from HubSpot 27 Nov, 15:30", "the page says when the sync last read HubSpot: " + pg.inner_text("#tk-fresh"))
            pg.click("[data-pop=view]"); pg.select_option(".tk-pop select[data-g]", "priority"); pg.wait_for_timeout(200)
            check(pg.evaluate("document.querySelector('.tk-lane header span').textContent") == "High", "group by priority puts High first")
            pg.mouse.click(5, 700); pg.select_option("select[data-f=owner]", "@me"); pg.wait_for_timeout(200)
            check(pg.evaluate("document.querySelectorAll('.tk-kcard').length") == 3, "My tasks shows the signed-in person's tasks")
            pg.click("[data-pop=view]"); pg.select_option(".tk-pop select[data-g]", "status"); pg.mouse.click(5, 700)   # back to grouping by status
            pg.select_option("select[data-f=owner]", ""); pg.wait_for_timeout(200)
            pg.click("#tasks-sub [data-tv=list]"); pg.wait_for_selector(".tk-table")
            order = pg.evaluate("[...document.querySelectorAll('.tk-table tbody tr')].map(r => r.textContent.includes('Done Surgery') ? 'done' : 'open')")
            check(order[-1] == "done" and "done" not in order[:-1], "the list shows open tasks first and completed tasks last: " + str(order))
            pg.click(".tk-table th button[data-sort=practice]"); pg.wait_for_timeout(200)
            check(pg.evaluate("document.querySelector('.tk-table tbody tr td').textContent").startswith("Cease"), "list sorts by a clicked column")
            pg.click("[data-pop=cols]"); pg.click(".tk-pop input[data-k=email]"); pg.wait_for_timeout(200)
            check("Contact email" in pg.inner_text(".tk-table thead"), "a column can be added")
            pg.mouse.click(5, 700); pg.click(".tk-table tbody tr"); check(pg.is_visible("#tk-detail"), "a task opens its details")
            check(not errs, "no page errors" + ("" if not errs else ": " + errs[0][:120]))
    finally: srv.terminate()
    print("\n" + ("ALL PASSED" if not fails else f"{len(fails)} FAILED")); sys.exit(1 if fails else 0)
main()
