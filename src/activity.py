"""Activity performance figures per campaign code (Lead Source Detail 2), calculated from Atlas's own HubSpot data: lead_attr (leads), deal_attr (deals) and act_events (marketing events).
The page works the same figures out for the selected Period (tools/dashboard_sync/page_attribution.py); this module does it for all time, for the run-note comparison with the monday board and for the live check."""

FIELDS = ("regs", "att", "leads", "mqls", "mql_pum", "deals", "won", "won_pum", "won_val", "open")
COMPARED = ("leads", "mqls", "mql_pum", "deals", "won", "won_pum", "won_val", "open")   # the board's counts Atlas also calculates (registrations and attendance are checked on the events themselves)


def figures(lead_attr, deal_attr, events, lo="", hi="9999-99-99"):
    """{code: {leads, mqls, mql_pum, deals, won, won_pum, won_val, open, regs?, att?}}: leads and deals created from lo to hi (dates, inclusive); every code on a lead, a deal or an event."""
    out = {}

    def row(code):
        return out.setdefault(code, {k: 0 for k in ("leads", "mqls", "mql_pum", "deals", "won", "won_pum", "won_val", "open")})
    for a in ((lead_attr or {}).get("leads") or {}).values():
        c = a.get("d2")
        if not c:
            continue
        r = row(c)
        if lo <= (a.get("cr") or "") <= hi:
            r["leads"] += 1
            if a.get("mq"):
                r["mqls"] += 1
                r["mql_pum"] += a.get("pl") or 0
    for a in ((deal_attr or {}).get("deals") or {}).values():
        c = a.get("d2")
        if not c:
            continue
        r = row(c)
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


KNOWN = "monday counts only the leads and deals from the item's own year, and matches a webinar's slugs per session"


def warnings(lead_attr, deal_attr, events, board):
    """Run notes (never blocking): where Atlas's own figures for a code differ from the monday board's counts for it, and the codes on leads with no monday item (no cost). Codes and counts only."""
    fig = figures(lead_attr, deal_attr, events)
    items = (board or {}).get("items") or []
    on_board = {i["code"] for i in items}
    out = []
    for i in items:
        ref, mine = i.get("ref") or {}, fig.get(i["code"])
        if mine is None or not ref:
            continue
        diff = ["%s %s (monday %s)" % (k, round(mine[k], 2), ref[k]) for k in COMPARED if k in ref and abs(mine[k] - ref[k]) > 0.5]
        if diff:
            out.append("activity %s: Atlas %s" % (i["code"], ", ".join(diff)))
    if out:
        out.append("activity: %d differences above are known causes: %s" % (len(out), KNOWN))
    lonely = sorted(c for c, r in fig.items() if c not in on_board and (r["leads"] or r["deals"]))
    if lonely:
        out.append("activity: %d codes on leads or deals have no monday item (no cost): %s" % (len(lonely), ", ".join(lonely)))
    return out
