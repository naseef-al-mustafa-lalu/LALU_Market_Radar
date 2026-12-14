"""Acceptance check for the attribution datasets (lead_attr, deal_attr, prosp_leads, mkt_activity) published on the Sales dashboard. Counts only in the log: PASS / FAIL lines carry
numbers, never an event, campaign, practice or person's name, because the repository (and so its run logs) is public.

  live     (every run after release day): mkt_activity against the monday board as it is now (Leads, MQLs, Deals, Won of every item), and lead_attr's leads per slug against
           HubSpot's own count of leads with that Lead Source Detail 2. Both move as deals progress, so nothing is fixed here.
  release  (release day only): the fixed figures held in Atlas (kv_state key attribution_release_expected, private): item figures by slug, one Prospecting campaign's lead
           count, and one lead's source. Kept out of the repository on purpose.

Needs SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, HUBSPOT_TOKEN and MONDAY_API_TOKEN. Exit code 1 on any FAIL."""
import os
import sys

from . import monday_activity
from .common import Rest
from .dashboard_controls import f as hs_filter, search_total
from .hubspot_sync import Hub

COMPARE = ("leads", "mqls", "deals", "won")
RELEASE_KEY = "attribution_release_expected"


def published(rest, name, dashboard="sales"):
    rows = rest.select_all("dashboard_datasets", "payload", order="name", params={"dashboard": f"eq.{dashboard}", "name": f"eq.{name}"})
    return rows[0]["payload"] if rows else None


def compare_with_board(activity, board):
    """[(index, field, published, board)] for every item whose Leads, MQLs, Deals or Won differ between the published mkt_activity and the board read now (items matched by id)."""
    now = {str(i["id"]): i for i in board.get("items", [])}
    bad = []
    for n, it in enumerate(activity.get("items", []), 1):
        b = now.get(str(it["id"]))
        if b is None:
            bad.append((n, "missing from the board", None, None))
            continue
        for k in COMPARE:
            if int(it.get(k) or 0) != int(b.get(k) or 0):
                bad.append((n, k, it.get(k), b.get(k)))
    return bad


def leads_per_slug(lead_attr):
    out = {}
    for a in (lead_attr.get("leads") or {}).values():
        if a.get("d2"):
            out[a["d2"]] = out.get(a["d2"], 0) + 1
    return out


def release_failures(expected, activity, lead_attr, prosp, deal_attr=None):
    """Fixed release-day figures against the published datasets: [(label, wanted, got)]."""
    bad, items = [], {i.get("slug"): i for i in activity.get("items", []) if i.get("slug")}
    for n, (slug, want) in enumerate(sorted((expected.get("items") or {}).items()), 1):
        it = items.get(slug)
        for k, v in sorted(want.items()):
            got = None if it is None else it.get(k)
            if got is None or abs(float(got) - float(v)) > 0.5:
                bad.append((f"release item {n} {k}", v, got))
    for n, (camp, want) in enumerate(sorted((expected.get("prosp") or {}).items()), 1):
        got = sum(1 for r in prosp if r.get("camp") == camp)
        if got != want:
            bad.append((f"release campaign {n} leads", want, got))
    for n, w in enumerate(expected.get("lead_sources") or [], 1):
        got = [a for a in (lead_attr.get("leads") or {}).values() if a.get("d2") == w["slug"]]
        if not got or not any(a.get("c") == w["c"] for a in got):
            bad.append((f"release lead source {n}", w["c"], sorted({a.get("c") for a in got})))
    for n, w in enumerate(expected.get("deals") or [], 1):   # a deal checked by its HubSpot id, never by name
        got = ((deal_attr or {}).get("deals") or {}).get(str(w["id"])) or {}
        for k in ("c", "d2"):
            if k in w and got.get(k) != w[k]:
                bad.append((f"release deal {n} {k}", w[k], got.get(k)))
    return bad


def main(mode="live"):
    env = os.environ
    rest = Rest(env["SUPABASE_URL"], env["SUPABASE_SERVICE_ROLE_KEY"])
    hub = Hub(env["HUBSPOT_TOKEN"])
    results = []

    def check(ok, msg):
        results.append(ok)
        print(("PASS " if ok else "FAIL ") + msg)

    activity, lead_attr, prosp, deal_attr = published(rest, "mkt_activity"), published(rest, "lead_attr"), published(rest, "prosp_leads"), published(rest, "deal_attr")
    for name, v in (("mkt_activity", activity), ("lead_attr", lead_attr), ("prosp_leads", prosp)):
        check(v is not None, f"{name} is published")
    if None in (activity, lead_attr, prosp):
        sys.exit(1)
    check(bool(activity.get("asof")), "mkt_activity carries its 'as of' date")
    if mode == "release":
        row = rest.select_all("kv_state", "value", order="key", params={"key": f"eq.{RELEASE_KEY}"})
        check(bool(row), "the release-day figures are held in Atlas")
        for label, want, got in release_failures(row[0]["value"], activity, lead_attr, prosp, deal_attr) if row else []:
            check(False, f"{label}: expected {want}, published {got}")
        if row and not release_failures(row[0]["value"], activity, lead_attr, prosp, deal_attr):
            check(True, "every release-day figure matches the published datasets")
    else:
        board, why = monday_activity.dataset()
        check(board is not None, "the monday board was read" + ("" if board else f" ({why})"))
        if board is not None:
            bad = compare_with_board(activity, board)
            for n, k, a, b in bad:
                check(False, f"mkt_activity item {n}: {k} published {a}, board {b}")
            check(not bad, f"all {len(activity.get('items', []))} mkt_activity items agree with the board (Leads, MQLs, Deals, Won)")
        per = leads_per_slug(lead_attr)
        off = 0
        for n, (slug, got) in enumerate(sorted(per.items()), 1):
            want = search_total(hub, "leads", [[hs_filter("lead_source_detail_2", "EQ", slug)]])
            if want != got:
                off += 1
                check(False, f"lead_attr slug {n}: {got} leads published, HubSpot has {want}")
        check(off == 0, f"lead_attr leads per slug agree with HubSpot for all {len(per)} slugs")
    print(f"{results.count(True)} passed, {results.count(False)} failed")
    sys.exit(1 if False in results else 0)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "live")
