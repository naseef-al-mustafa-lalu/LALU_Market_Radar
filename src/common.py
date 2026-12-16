"""Shared helpers: config, Supabase REST client, text cleaning, alert mail."""
import html
import os
import re
import sys
from datetime import datetime, timedelta, timezone

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ODS_RE = re.compile(r"^[A-Z][0-9]{5}$")  # GP practice ODS code: 1 letter + 5 digits
ACRONYMS = {"NHS", "GP", "PCN", "ICB", "UK", "CCG", "LLP", "PMS", "GMS", "HC", "MC", "OOH"}
SMALL_WORDS = {"AND", "OF", "THE", "AT", "IN", "ON", "FOR"}


def need_env(*names):
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        sys.exit(f"Missing required environment variables: {', '.join(missing)}")


def norm_ods(value):
    """Return a normalised ODS code or None if it is not a valid GP practice code."""
    code = str(value or "").strip().upper()
    return code if ODS_RE.match(code) else None


def title_case(text):
    """Title-case NHS-style ALL CAPS names; leave mixed-case text untouched."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text or text != text.upper():
        return text
    first = True

    def fix(m):
        nonlocal first
        w = m.group(0)
        if w in ACRONYMS:
            out = w
        elif w in SMALL_WORDS and not first:
            out = w.lower()
        else:
            out = w.capitalize()
        first = False
        return out

    return re.sub(r"[A-Za-z][A-Za-z']*", fix, text)


def esc(value):
    return html.escape(str(value if value is not None else ""), quote=True)


class Rest:
    """Minimal PostgREST client using the service-role key (bypasses RLS)."""

    def __init__(self, url, key):
        self.base = url.rstrip("/") + "/rest/v1"
        self.s = requests.Session()
        self.s.headers.update({"apikey": key, "Authorization": f"Bearer {key}"})
        retry = Retry(total=5, backoff_factor=1.5, status_forcelist=(429, 500, 502, 503, 504),
                      allowed_methods=None)
        self.s.mount("https://", HTTPAdapter(max_retries=retry))

    @staticmethod
    def _ok(r):
        if not r.ok:
            raise RuntimeError(f"{r.request.method} {r.url.split('?')[0]} -> {r.status_code}: {r.text[:300]}")
        return r

    def select_all(self, table, columns="*", order="id", params=None, page=1000):
        rows, offset = [], 0
        while True:
            q = {"select": columns, "order": order, "limit": page, "offset": offset, **(params or {})}
            chunk = self._ok(self.s.get(f"{self.base}/{table}", params=q, timeout=60)).json()
            rows += chunk
            if len(chunk) < page:
                return rows
            offset += page

    def select_in(self, table, columns, key, values, params=None, chunk=200):
        """Rows whose `key` is one of `values` (read in chunks): used to look at a few stored rows without paging the whole table."""
        out = []
        for i in range(0, len(values), chunk):
            ids = ",".join(str(v) for v in values[i:i + chunk])
            out += self._ok(self.s.get(f"{self.base}/{table}", params={"select": columns, key: f"in.({ids})", **(params or {})}, timeout=120)).json()
        return out

    def select_keyset(self, table, columns="id", key="id", params=None, page=1000):
        """Every row in `key` order, paged by 'key greater than the last one seen' instead of OFFSET: a deep OFFSET over a large table (193,000 report deals with their properties)
        runs into the database's statement timeout, while this reads each page from the key's index. `key` must be unique and in `columns` (it is added when missing)."""
        cols = columns if columns == "*" or key in columns.split(",") else f"{columns},{key}"
        rows, last = [], None
        while True:
            q = {"select": cols, "order": key, "limit": page, **(params or {})}
            if last is not None:
                q[key] = f"gt.{last}"
            chunk = self._ok(self.s.get(f"{self.base}/{table}", params=q, timeout=120)).json()
            rows += chunk
            if len(chunk) < page:
                return rows
            last = chunk[-1][key]

    def upsert(self, table, rows, on_conflict, batch=500):
        # PostgREST refuses a batch whose rows do not all carry the same keys ("All object keys must match"), so rows with different keys go in separate posts
        groups = {}
        for r in rows:
            groups.setdefault(tuple(sorted(r)), []).append(r)
        for same in groups.values():
            for i in range(0, len(same), batch):
                self._ok(self.s.post(
                    f"{self.base}/{table}", params={"on_conflict": on_conflict}, json=same[i:i + batch], timeout=120,
                    headers={"Prefer": "resolution=merge-duplicates,missing=default,return=minimal"}))

    def upsert_changed(self, table, rows, on_conflict, volatile=None, max_age_hours=24, batch=500):
        """upsert(), but only the rows that differ from what is stored are written (a row written again unchanged still costs a rewrite of the row, its indexes and the log).
        `volatile` is a timestamp column the writer sets to "now" on every run: it is left out of the comparison, and written only when the stored value is older than max_age_hours,
        so "last synced" stays at most that old. Returns the number of rows written."""
        if not rows:
            return 0
        keys = [k.strip() for k in on_conflict.split(",")]
        cols = sorted({c for r in rows for c in r} | set(keys))
        stored = {tuple(str(r.get(k)) for k in keys): r for r in self.select_all(table, ",".join(cols), order=",".join(keys))}
        cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)

        def stale(v):   # the stored timestamp is missing, unreadable or older than the cutoff
            try:
                t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
                return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)) < cutoff
            except ValueError:
                return True
        todo = []
        for r in rows:
            old = stored.get(tuple(str(r.get(k)) for k in keys))
            if old is None or any(old.get(c) != v for c, v in r.items() if c != volatile) or (volatile and stale(old.get(volatile))):
                todo.append(r)
        if todo:
            self.upsert(table, todo, on_conflict, batch=batch)
        return len(todo)

    def insert(self, table, rows, batch=500, returning=False):
        out = []
        for i in range(0, len(rows), batch):
            r = self._ok(self.s.post(
                f"{self.base}/{table}", json=rows[i:i + batch], timeout=60,
                headers={"Prefer": "return=representation" if returning else "return=minimal"}))
            if returning:
                out += r.json()
        return out

    def patch(self, table, filters, values):
        self._ok(self.s.patch(f"{self.base}/{table}", params=filters, json=values, timeout=60,
                              headers={"Prefer": "return=minimal"}))

    def rpc(self, name, args=None):
        return self._ok(self.s.post(f"{self.base}/rpc/{name}", json=args or {}, timeout=300)).json()

    def delete_in(self, table, column, values, chunk=200, extra=None):
        for i in range(0, len(values), chunk):
            ids = ",".join(str(v) for v in values[i:i + chunk])
            self._ok(self.s.delete(f"{self.base}/{table}", params={column: f"in.({ids})", **(extra or {})}, timeout=60))


def send_alert(subject, body):
    """Best-effort failure notice to Slack (or stderr when Slack is not set up); never raises."""
    from . import slack
    slack.alert(subject, body)


def refresh_contact_status(rest):
    """Ask the database to recalculate every contact's status (Main/Other/held/excluded) after anything that changes it; a failure is returned, never raised, so a load or sync is not undone by it."""
    try:
        return {"contact_status_refreshed": int(rest.rpc("refresh_contact_status") or 0)}
    except Exception as e:  # noqa: BLE001
        return {"contact_status_error": str(e)[:200]}
