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


def fy_start(today):
    """The first day of the financial year (1 October) that contains today, as 'YYYY-MM-DD'."""
    return "%04d-10-01" % (today.year if today.month >= 10 else today.year - 1)


def cost_dates(board, events, lead_attr):
    """{board code: (date, where it came from)} for every entry with a Cost: the start of the marketing event with that code (matched trimmed, ignoring case) ('event'), else the date the first lead with that
    code was created ('lead'), else monday's own date for the item ('monday'), else ('', ''): undated, which the Marketing page keeps out of every total."""
    ev = {norm(e["slug"]): e.get("start") or "" for e in (events or {}).get("events") or []}
    first = {}
    for a in ((lead_attr or {}).get("leads") or {}).values():
        if a.get("d2") and a.get("cr"):
            k = norm(a["d2"])
            first[k] = min(first.get(k, "9999"), a["cr"])
    out = {}
    for i in (board or {}).get("items") or []:
        if not i.get("cost"):
            continue
        k = norm(i["code"])
        out[i["code"]] = (ev.get(k), "event") if ev.get(k) else (first.get(k), "lead") if first.get(k) else (i.get("date"), "monday") if i.get("date") else ("", "")
    return out


def cohort_notes(deal_lead, lead_attr, events, board, today):
    """Run notes (never blocking) for the Marketing page's cohort figures: won deals with no primary lead (all time and this financial year, count and value), deals with two primary leads, and the monday Cost
    with no HubSpot date. Counts, values and deal ids only."""
    deals = (deal_lead or {}).get("deals") or {}
    out, fy = [], fy_start(today)
    lost = [d for d in deals.values() if d.get("st") == "won" and not d.get("pl")]
    this = [d for d in lost if (d.get("cd") or d.get("cr") or "") >= fy]
    out.append("deals: %d won deals have no primary lead (£%s); %d of them closed this financial year (£%s); each of the %d deals is counted once" % (
        len(lost), format(round(sum(d.get("am") or 0 for d in lost)), ","), len(this), format(round(sum(d.get("am") or 0 for d in this)), ","), len(deals)))
    two = sorted(i for i, d in deals.items() if d.get("mp"))
    if two:
        out.append("deals: %d deals have two primary leads (credited to the earliest-created): %s" % (len(two), ", ".join(two)))
    ex = (board or {}).get("excluded") or []
    if ex:
        out.append("cost: £%s of monday Cost on %d items is not counted because the Status is not Approved or Done: %s" % (format(round(sum(e["cost"] for e in ex)), ","), len(ex), ", ".join("%s (%s)" % (e["code"], e["status"]) for e in sorted(ex, key=lambda e: e["code"]))))
    dates = cost_dates(board, events, lead_attr)
    costs = {i["code"]: i["cost"] for i in (board or {}).get("items") or [] if i.get("cost")}
    by_monday = sorted(c for c, d in dates.items() if d[1] == "monday")
    if by_monday:
        out.append("cost: £%s of monday Cost on %d codes is dated by monday's own date (no HubSpot event, no HubSpot lead): %s" % (format(round(sum(costs[c] for c in by_monday)), ","), len(by_monday), ", ".join(by_monday)))
    undated = sorted(c for c, d in dates.items() if not d[0])
    if undated:
        out.append("cost: £%s of monday Cost on %d codes has no date at all (no HubSpot event, no HubSpot lead, no monday date): %s" % (format(round(sum(costs[c] for c in undated)), ","), len(undated), ", ".join(undated)))
    return out
