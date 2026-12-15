"""monday.com -> the `mkt_activity` dataset: the Cost Marketing enters on the ROI board for each campaign code, and the board's own counts kept only to compare with Atlas's figures (which Atlas
 calculates itself from HubSpot). Read-only: nothing is written to monday. Needs MONDAY_API_TOKEN (a monday personal API token with read access to the board)."""
import os
from datetime import datetime, timezone

import requests

API = "https://api.monday.com/v2"
BOARD = 18436393833   # Primary Care Events & ROI Tracker
GROUPS = {"group_mma185mt": "Events", "group_mma1jer3": "Webinars", "group_mma1n8p9": "Campaigns"}
ITEM_COLS = {   # dataset key -> monday column id (main items)
    "start": "date_mm8bq49e", "end": "date_mm9g4t96", "series": "dropdown_mm9gq5p1", "type": "dropdown_mm901dec", "loc": "text_mm9gfqtt", "period": "dropdown_mm8byzz7",
    "slug": "text_mm9gd88a", "event": "text_mm9g4gsd", "cost": "numeric_mm8bsx0n", "status": "color_mm8bwb9p",
    "regs": "numeric_mma179j6", "att": "numeric_mma1jge8", "leads": "numeric_mma1qmv", "mqls": "numeric_mm8bkhfn", "mql_pum": "numeric_mma1evae", "deals": "numeric_mma1qjnk",
    "won": "numeric_mm8bwdgb", "won_pum": "numeric_mm8bpd3r", "won_val": "numeric_mma1721b", "open": "numeric_mma1yq4x", "synced": "date_mma12n89"}
SESSION_COLS = {   # dataset key -> monday column id (subitems: one webinar session each)
    "date": "date0", "slug": "text_mma1d83z", "event": "text_mma1r2xy", "regs": "numeric_mma1xrf6", "att": "numeric_mma1zrzt", "noshow": "numeric_mma127j2",
    "leads": "numeric_mma1ysw7", "mqls": "numeric_mma1wzgh", "mql_pum": "numeric_mma14h42", "deals": "numeric_mma198ap", "won": "numeric_mma1hfsj",
    "won_pum": "numeric_mma1rdsb", "won_val": "numeric_mma1ep1", "open": "numeric_mma1sh6d"}
TEXT = {"start", "end", "series", "type", "loc", "period", "slug", "event", "synced", "date", "status"}
NOTE = ("Events, webinar series (sessions under each) and marketing campaigns from the monday ROI board, with its figures as they are: Registrations and Attended from the HubSpot "
        "event; Leads, MQLs, MQL PuM (patient list size of the MQL leads), Deals, Won, Won PuM (contracted patient list size), Won value and Open pipeline from HubSpot leads and "
        "deals whose Lead Source Detail 2 is the item's slug (leads created in the item's year, deals created in or after it); Cost entered by Marketing. A series' figures are the "
        "sum of its sessions. Cost per lead, per deal and ROI are worked out on the page from these.")


def _query(cols, sub_cols):
    ids = ", ".join('"%s"' % c for c in cols)
    sids = ", ".join('"%s"' % c for c in sub_cols)
    return ("query ($cursor: String) { boards(ids: [%d]) { items_page(limit: 200, cursor: $cursor) { cursor items { id name group { id } "
            "column_values(ids: [%s]) { id text } subitems { id name column_values(ids: [%s]) { id text } } } } } }") % (BOARD, ids, sids)


def _next_query(cols, sub_cols):
    ids = ", ".join('"%s"' % c for c in cols)
    sids = ", ".join('"%s"' % c for c in sub_cols)
    return ("query ($cursor: String!) { next_items_page(limit: 200, cursor: $cursor) { cursor items { id name group { id } "
            "column_values(ids: [%s]) { id text } subitems { id name column_values(ids: [%s]) { id text } } } } }") % (ids, sids)


def _call(token, query, variables, session=None):
    r = (session or requests).post(API, json={"query": query, "variables": variables}, headers={"Authorization": token, "API-Version": "2025-04"}, timeout=60)
    r.raise_for_status()
    body = r.json()
    if body.get("errors"):
        raise RuntimeError("monday API: " + "; ".join(e.get("message", "?") for e in body["errors"]))
    return body["data"]


def fetch_items(token, session=None):
    """Every item on the board with the columns above (pages of 200)."""
    cols, sub = list(ITEM_COLS.values()), list(SESSION_COLS.values())
    page = _call(token, _query(cols, sub), {"cursor": None}, session)["boards"][0]["items_page"]
    items = list(page["items"])
    while page.get("cursor"):
        page = _call(token, _next_query(cols, sub), {"cursor": page["cursor"]}, session)["next_items_page"]
        items += page["items"]
    return items


def _num(t):
    if t in (None, ""):
        return None
    try:
        f = float(str(t).replace(",", ""))
    except ValueError:
        return None
    return int(f) if f == int(f) else round(f, 2)


def _row(rec, cols):
    vals = {c["id"]: c.get("text") for c in rec.get("column_values") or []}
    out = {}
    for key, cid in cols.items():
        t = vals.get(cid)
        v = (t or "").strip() if key in TEXT else _num(t)
        if v not in (None, ""):
            out[key] = v
    return out


def build(items, asof=None):
    """The `mkt_activity` payload from the board's items: {note, asof, board, groups, items: [{id, name, group, ...ITEM_COLS, sessions: [{id, name, ...SESSION_COLS}]}]}.
    Items in groups other than the three activity groups are left out; sessions are sorted by date."""
    rows = []
    for it in items:
        g = GROUPS.get((it.get("group") or {}).get("id"))
        if not g:
            continue
        r = {"id": str(it["id"]), "name": (it.get("name") or "").strip(), "group": g}
        r.update(_row(it, ITEM_COLS))
        subs = [dict({"id": str(s["id"]), "name": (s.get("name") or "").strip()}, **_row(s, SESSION_COLS)) for s in it.get("subitems") or []]
        if subs:
            r["sessions"] = sorted(subs, key=lambda s: (s.get("date", ""), s["id"]))
        rows.append(r)
    rows.sort(key=lambda r: (list(GROUPS.values()).index(r["group"]), r.get("start", "9999"), r["name"]))
    return {"note": NOTE, "asof": asof or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "board": BOARD, "groups": list(GROUPS.values()), "items": rows}


COUNTED = ("Approved", "Done")   # a Cost is spend only on an item with one of these Statuses; Declined, Under Review, Pipeline, Working on it, Awaiting Information, Stuck and a blank Status are quotes
FIGS = ("leads", "mqls", "mql_pum", "deals", "won", "won_pum", "won_val", "open", "regs", "att")   # the board's counts: kept only to compare with Atlas's own
REDUCED_NOTE = ("From the monday ROI board, Cost only, matched to the campaign code on the board's HubSpot slug column. `ref` holds the board's own counts for the run-note comparison with Atlas's figures "
                "and is read by nothing else. Every figure on the page is calculated by Atlas from HubSpot.")


def _codes(rec):
    return [x.strip() for x in str(rec.get("slug") or "").split(",") if x.strip()]


def reduce(full):
    """The published `mkt_activity`: [{id, code, cost?, ref?}] from the board's full read (see build). A slug cell can hold several comma-separated slugs (a webinar series): each is split out; the item's Cost is
    on the first slug only (counted once), and only when the item's Status is Approved or Done: any other Status is a quote, not spend, so the item is listed in `excluded` (code, Cost, Status) and carries no Cost.
    An item with one slug also carries the board's counts (ref), and every session's own slug is an entry with the board's counts for the comparison in the run notes. The item's name is kept as a label for the
    page, and its date as the last fallback for placing a Cost in a period; groups and series of the board are dropped."""
    out, excluded = [], []
    for it in full.get("items", []):
        codes = _codes(it)
        counted = it.get("status") in COUNTED
        if it.get("cost") and not counted and codes:
            excluded.append({"code": codes[0], "cost": it["cost"], "status": it.get("status") or "(blank)"})
        for n, c in enumerate(codes):
            e = {"id": it["id"] if len(codes) == 1 else "%s#%d" % (it["id"], n + 1), "code": c}
            if len(codes) == 1:
                e["ref"] = {k: it[k] for k in FIGS if k in it}
            if it.get("name"):
                e["name"] = it["name"]   # a label for a code HubSpot has no name for; never a figure
            if it.get("start"):
                e["date"] = it["start"]   # monday's date for the activity: the last fallback for placing its Cost in a period (after the HubSpot event and the first HubSpot lead)
            if it.get("cost") and n == 0 and counted:   # an item's Cost is counted once, on its first slug, and only when approved or done
                e["cost"] = it["cost"]
            out.append(e)
        for s in it.get("sessions") or []:
            for c in _codes(s):
                out.append({"id": "%s:%s" % (it["id"], s["id"]), "code": c, "ref": {k: s[k] for k in FIGS if k in s}})
    return {"note": REDUCED_NOTE, "asof": full.get("asof"), "board": full.get("board"), "items": out, "excluded": excluded}


def dataset(env=None, session=None):
    """(payload, None) when MONDAY_API_TOKEN is set and the board reads; (None, reason) otherwise, so the sync carries on without it."""
    token = (env or os.environ).get("MONDAY_API_TOKEN")
    if not token:
        return None, "MONDAY_API_TOKEN is not set: mkt_activity (the monday ROI board) was not refreshed"
    try:
        return reduce(build(fetch_items(token, session))), None
    except Exception as e:   # the board is an extra: a monday outage must not stop the HubSpot sync
        return None, "mkt_activity not refreshed: %s" % type(e).__name__
