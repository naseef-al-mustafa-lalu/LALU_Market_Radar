"""The publish gate: open the dashboard exactly as people see it (its own page code, run headless) on the datasets that are about to be published, and read what its reconciliation panel says.
The 93 checks are evaluated by the dashboard page itself against HubSpot's independent totals (recon.checks), so the gate runs the page, not a copy of its rules.
Usage: python3 gate.py <datasets dir> [--page <_page.json>]   (a dataset is <name>.json holding its payload; _page.json holds the dashboard's own markup and scripts)
Prints one JSON line {"agree": n, "total": n, "ok": bool, "differences": [...]}; exit 0 when every check agrees. Numbers only, no business data in the output beyond check names."""
import json
import os
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HOST = """<!doctype html><html><body><iframe id="f" style="width:1400px;height:900px;border:0"></iframe><script>
fetch('/__ds.json').then(r => r.json()).then(rows => {
  window.atlasDb = { from: () => ({ select: () => ({ eq: () => Promise.resolve({ data: rows, error: null }) }) }) };
  document.getElementById('f').src = '/dashboards/sales/index.html#p=' + encodeURIComponent(JSON.stringify({ tab: 'recon' }));
});
</script></body></html>"""
AGREE = re.compile(r"All ([\d,]+) checks agree")
DIFFER = re.compile(r"([\d,]+) discrepanc(?:y|ies) found in ([\d,]+) checks")


def load_datasets(folder, page_path=None):
    rows = []
    for fn in sorted(os.listdir(folder)):
        if fn.endswith(".json"):
            with open(os.path.join(folder, fn), encoding="utf-8") as fh:
                rows.append({"name": fn[:-5], "payload": json.load(fh), "updated_at": "2026-01-01T00:00:00Z"})
    if page_path and not any(r["name"] == "_page" for r in rows):
        with open(page_path, encoding="utf-8") as fh:
            rows.append({"name": "_page", "payload": json.load(fh), "updated_at": "2026-01-01T00:00:00Z"})
    return rows


def serve(rows):
    body = json.dumps(rows).encode()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            path = self.path.split("?")[0]
            if path in ("/", "/host.html"):
                data, kind = HOST.encode(), "text/html"
            elif path == "/__ds.json":
                data, kind = body, "application/json"
            else:
                fp = os.path.normpath(os.path.join(ROOT, path.lstrip("/")))
                if not fp.startswith(ROOT) or not os.path.isfile(fp):
                    self.send_response(404)
                    self.end_headers()
                    return
                data = open(fp, "rb").read()
                kind = {"html": "text/html", "js": "text/javascript", "css": "text/css"}.get(fp.rsplit(".", 1)[-1], "application/octet-stream")
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.end_headers()
            self.wfile.write(data)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def read_panel(url, timeout_ms=60000):
    """The reconciliation message and the differing rows as the page renders them."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        exe = os.environ.get("CHROMIUM_PATH")
        b = p.chromium.launch(**({"executable_path": exe} if exe else {}))
        pg = b.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)[:200]))
        pg.goto(url)
        fr = None
        try:
            pg.wait_for_selector("#f", timeout=timeout_ms)
            for _ in range(int(timeout_ms / 500)):
                fr = pg.frame_locator("#f")
                if fr.locator(".lx-recon").count():
                    break
                pg.wait_for_timeout(500)
            text = fr.locator(".lx-recon").first.inner_text(timeout=5000) if fr.locator(".lx-recon").count() else ""
            diffs = []
            if DIFFER.search(text):
                for tr in fr.locator(".lx-recon + div table tr").all()[1:]:
                    cells = [c.strip() for c in tr.locator("td").all_inner_texts()]
                    if len(cells) >= 5:
                        diffs.append("%s: HubSpot %s vs dashboard %s" % (cells[1], cells[2], cells[3]))
        finally:
            b.close()
    return text, diffs, errors


def gate(folder, page_path=None):
    srv = serve(load_datasets(folder, page_path))
    try:
        text, diffs, errors = read_panel("http://127.0.0.1:%d/" % srv.server_address[1])
    finally:
        srv.shutdown()
    m, d = AGREE.search(text), DIFFER.search(text)
    n = lambda s: int(s.replace(",", ""))  # noqa: E731
    if m:
        total, agree = n(m.group(1)), n(m.group(1))
    elif d:
        total, agree = n(d.group(2)), n(d.group(2)) - n(d.group(1))
    else:
        total, agree = 0, 0   # the panel never rendered: nothing agrees, nothing is published
    return {"agree": agree, "total": total, "ok": total > 0 and agree == total, "differences": diffs[:25], "page_errors": errors[:5]}


if __name__ == "__main__":
    folder = sys.argv[1]
    page = sys.argv[sys.argv.index("--page") + 1] if "--page" in sys.argv else None
    out = gate(folder, page)
    print(json.dumps(out))
    sys.exit(0 if out["ok"] else 1)


def as_checks(result):
    """The gate's answer in the shape dashboard_sync.gate reads: one entry per check, the differing ones named with HubSpot's value and the dashboard's. A panel that never rendered gives no checks, so nothing publishes."""
    bad = []
    for line in result.get("differences", []):
        m = re.match(r"(.*): HubSpot (.*) vs dashboard (.*)$", line)
        bad.append({"name": m.group(1) if m else line, "hubspot": m.group(2) if m else None, "dashboard": m.group(3) if m else None, "agree": False})
    unnamed = max(result["total"] - result["agree"] - len(bad), 0)   # differences beyond the 25 listed
    bad += [{"name": "(not listed)", "hubspot": None, "dashboard": None, "agree": False}] * unnamed
    return [{"name": "check", "agree": True}] * result["agree"] + bad
