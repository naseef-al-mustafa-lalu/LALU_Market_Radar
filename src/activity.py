"""Activity performance figures per campaign code (Lead Source Detail 2), calculated from Atlas's own HubSpot data: lead_attr (leads), deal_attr (deals) and act_events (marketing events).
The page works the same figures out for the selected Period (tools/dashboard_sync/page_attribution.py); this module does it for all time, for the run-note comparison with the monday board and for the live check.

A campaign code is an exact key: an email lead's code is its contact's Recent Campaign value as it is, a prospecting lead's the Prospecting Campaign value as it is, an event's the event_slug. Codes are never
lowercased or slugified for grouping; they are matched to the monday board's slugs after trimming, case-insensitively. A lead or deal with no code is counted on a row of its own for its lead source category."""

NONE = "~"   # a row key for leads and deals with no code: NONE + the lead source category (so "~Email Marketing")
ZERO = ("leads", "mqls", "mql_pum", "deals", "won", "won_pum", "won_val", "open")
COMPARED = ("leads", "mqls", "mql_pum", "deals", "won", "won_pum", "won_val", "open")   # the board's counts Atlas also calculates (registrations and attendance are checked on the events themselves)
KNOWN = "monday counts only the leads and deals from the item's own year, and matches a webinar's slugs per session"


def norm(code):
    """The key a code is matched to the monday board's slugs by: trimmed, case-insensitive. Only ever used for that match."""
    return str(code or "").strip().casefold()


def figures(lead_attr, deal_attr, events, lo="", hi="9999-99-99"):
    """{code: {leads, mqls, mql_pum, deals, won, won_pum, won_val, open, regs?, att?}}: leads and deals created from lo to hi (dates, inclusive); every code on a lead, a deal or an event, and a NONE+category row
    for the leads and deals with no code."""
    out = {}

    def row(key):
        return out.setdefault(key, {k: 0 for k in ZERO})
    for a in ((lead_attr or {}).get("leads") or {}).values():
        r = row(a["d2"] if a.get("d2") else NONE + (a.get("c") or ""))
        if lo <= (a.get("cr") or "") <= hi:
            r["leads"] += 1
            if a.get("mq"):
                r["mqls"] += 1
                r["mql_pum"] += a.get("pl") or 0
    for a in ((deal_attr or {}).get("deals") or {}).values():
        r = row(a["d2"] if a.get("d2") else NONE + (a.get("c") or ""))
        if lo <= (a.get("cr") or "") <= hi:
            r["deals"] += 1
            if a.get("st") == "won":
                r["won"] += 1
                r["won_pum"] += a.get("cp") or 0
                r["won_val"] += a.get("am") or 0
            elif a.get("st") == "open":
                r["open"] += a.get("am") or 0
    for e in (events or {}).get("events") or []:
        r = row(e["slug"])
        for k in ("regs", "att"):
            if k in e:
                r[k] = e[k]
    return out


def warnings(lead_attr, deal_attr, events, board):
    """Run notes (never blocking): where Atlas's own figures for a code differ from the monday board's counts for it, and the codes on leads with no monday item (no cost). Codes and counts only."""
    fig = figures(lead_attr, deal_attr, events)
    items = (board or {}).get("items") or []
    mine = {}   # the board's key -> Atlas's figures for every exact code that matches it
    for code, r in fig.items():
        if not code.startswith(NONE):
            mine.setdefault(norm(code), []).append(r)
    on_board = {norm(i["code"]) for i in items}
    out = []
    for i in items:
        ref, rows = i.get("ref") or {}, mine.get(norm(i["code"]))
        if not rows or not ref:
            continue
        diff = ["%s %s (monday %s)" % (k, round(sum(r[k] for r in rows), 2), ref[k]) for k in COMPARED if k in ref and abs(sum(r[k] for r in rows) - ref[k]) > 0.5]
        if diff:
            out.append("activity %s: Atlas %s" % (i["code"], ", ".join(diff)))
    if out:
        out.append("activity: %d differences above are known causes: %s" % (len(out), KNOWN))
    lonely = sorted(c for c, r in fig.items() if not c.startswith(NONE) and norm(c) not in on_board and (r["leads"] or r["deals"]))
    if lonely:
        out.append("activity: %d codes on leads or deals have no monday item (no cost): %s" % (len(lonely), ", ".join(lonely)))
    return out


def total_warnings(lead_attr, deal_attr, events, leads_all, leads_month, month):
    """Run notes (never blocking): the table's total Leads must equal the number of leads created (any pipeline), for all time and for the current month ('YYYY-MM'). leads_all and leads_month are
    HubSpot's own counts."""
    out = []
    for label, lo, hi, want in (("all time", "", "9999-99-99", leads_all), ("this month", month + "-01", month + "-31", leads_month)):
        got = sum(r["leads"] for r in figures(lead_attr, deal_attr, events, lo, hi).values())
        if got != want:
            out.append("activity: the Activity performance total Leads (%s) is %d, the leads created in HubSpot are %d" % (label, got, want))
    return out
