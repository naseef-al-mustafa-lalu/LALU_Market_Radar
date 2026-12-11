"""Browser check for Customer Success › Conversion › Conversion pipeline with made-up deals.   python tests/pipeline_smoke.py"""
import json, pathlib, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
T = lambda i, **k: dict({"id": str(i), "title": f"Practice {i} - Check-in", "practice": f"Practice {i}", "postcode": "", "product": "eMR+ · Subscription", "step": "Month 7 Check-in",
                         "flow": "In-contract success flow", "type": "To Do", "priority": "Medium", "status": "Not Started", "stage": "", "owner": "Test Owner", "due": "2030-01-0%dT08:00:00" % i,
                         "created": "2026-11-20T09:00:00", "modified": "2026-11-20T09:00:00", "open": True, "contact": "Sam", "email": "sam@example.org", "action": "Review usage.", "notes": "Review usage.", "source": "Workflow"}, **k)
TASKS = {"exported": "2026-11-27", "tasks": [T(1), T(2, priority="High", type="Email"), T(3, status="In Progress", owner="Other Owner"), T(4, practice="Cease Surgery", step="Final task: Cease customer")]}
D = lambda i, **k: dict({"id": str(i), "name": f"Practice {i}", "company": f"Practice {i}", "stage": "Closed Won", "owner": "Owner A", "model": "Self service", "type": "",
                         "amount": 1000.0 * i, "pum": 5000.0 * i, "term": 1.0, "created": "2026-01-0%dT" % i, "close": "2026-01-1%d" % i, "won": "2026-01-1%d" % i, "lost": None,
                         "days": float(i), "open": False, "prob": 1.0, "contacts": "", "hConfirmed": None, "hContract": None, "sentAt": None}, **k)
PIPE = {"exported": "2026-11-28", "synced": "2026-11-28T09:05:00+00:00", "deals": [D(1), D(2, owner="Owner B"), D(3, stage="Closed Lost", won=None, lost="2026-02-01", pum=None), D(4, stage="Awaiting Conversion Decision", won=None, open=True, close="2030-12-18", pum=None, amount=None)]}
FAKE = """window.supabase = { createClient: () => { const TK = %s, PIPE = %s;
  const chain = (t) => { let rows = []; const c = new Proxy({}, { get: (_, k) => {
      if (k === 'then') return (f, r) => Promise.resolve({ data: rows, error: null, count: rows.length }).then(f, r);
      if (k === 'eq' && t === 'dashboard_datasets') return (col, v) => { rows = v === 'cs' ? [{ name: 'tasks', payload: TK, updated_at: '2026-11-27T09:00:00Z' }, { name: 'pipeline', payload: PIPE, updated_at: '2026-11-28T09:00:00Z' }] : []; return c; };
      if (k === 'single' || k === 'maybeSingle') return () => Promise.resolve({ data: null, error: null });
      return () => c; } }); return c; };
  return { auth: { getSession: async () => ({ data: { session: { user: { email: 'test.owner@lalu.co.uk', last_sign_in_at: new Date().toISOString() } } } }), onAuthStateChange: () => ({ data: { subscription: { unsubscribe() {} } } }), signOut: async () => {} },
    from: (t) => chain(t), rpc: async (n) => n === 'my_access' ? { data: { email: 'test.owner@lalu.co.uk', admin: false, access: [{ business: 'care', business_name: 'Lalu Care', team: 'cs', team_name: 'Customer Success', role: 'member' }] } } : { data: [] },
    functions: { invoke: async () => ({ data: {} }) }, channel: () => ({ on() { return this; }, subscribe(cb) { cb && cb('SUBSCRIBED'); return this; } }), removeChannel() {} };
} };""" % (json.dumps(TASKS), json.dumps(PIPE))

def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8768", "-d", str(ROOT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1); fails = []
    def check(ok, msg): print(("PASS " if ok else "FAIL ") + msg); (None if ok else fails.append(msg))
    try:
        with sync_playwright() as p:
            pg = p.chromium.launch().new_page(viewport={"width": 1440, "height": 900}); errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.route("**/supabase-js*", lambda r: r.fulfill(body=FAKE, content_type="text/javascript"))
            pg.goto("http://localhost:8768/index.html"); pg.wait_for_selector("#app:not(.hidden)", timeout=15000); pg.wait_for_timeout(500)
            check(pg.inner_text("#tab-csconversion") == "Conversion", "the menu item is called Conversion")
            pg.evaluate("localStorage.removeItem('atlas.conv')"); pg.click("#tab-csconversion"); pg.wait_for_selector(".cp-tiles", timeout=8000)
            check(pg.inner_text("#conv-sub").startswith("Conversion pipeline"), "Conversion pipeline is the first sub-page and opens by default")
            tiles = pg.evaluate("[...document.querySelectorAll('.cp-tile')].map(t => t.innerText.replace(/\\n/g, ' '))")
            check("2 Conversions 15,000 PuM" in tiles[0] and "67%" in tiles[3] and "1 Deals" in tiles[2], "tiles: converted, win rate, open: " + str(tiles)[:160])
            check(pg.inner_text("#cp-fresh") == "Synced from HubSpot 28 Nov, 09:05", "the page says when the sync last read HubSpot: " + pg.inner_text("#cp-fresh"))
            check(pg.evaluate("document.querySelectorAll('#cp-body tbody tr').length") == 4, "the deal table lists won, lost and open deals")
            pg.select_option("[data-cp=owner]", "Owner B"); pg.wait_for_timeout(200)
            check("1 Conversions" in pg.inner_text(".cp-tile").replace("\n", " "), "the owner filter applies")
            pg.click("#conv-sub [data-cv=freemium]"); pg.wait_for_timeout(500)
            check(pg.evaluate("currentTab") == "csconversion" and pg.is_hidden("#view-csconversion"), "Freemium conversion shows the dashboard page instead")
            check(not errs, "no page errors" + ("" if not errs else ": " + errs[0][:120]))
    finally: srv.terminate()
    print("\n" + ("ALL PASSED" if not fails else f"{len(fails)} FAILED")); sys.exit(1 if fails else 0)
main()
