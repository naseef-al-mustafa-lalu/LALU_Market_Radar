"""Acceptance check for the attribution datasets (lead_attr, deal_attr, prosp_leads, mkt_activity) published on the Sales dashboard. Counts only in the log: PASS / FAIL lines carry
numbers, never an event, campaign, practice or person's name, because the repository (and so its run logs) is public.

  live     (every run after release day): mkt_activity (Cost, and the board's own counts kept for comparison) against the monday board as it is now, and lead_attr's leads per slug against
           HubSpot's own count of leads with that Lead Source Detail 2. Both move as deals progress, so nothing is fixed here.
  fields   (every run, with live): the field test. The new builders (lead_attr, deal_attr, prosp_leads, mkt_activity) and the stored Sales page must not read the old contact and deal
           source fields or datasets (names only, never values). The old builders and the old event reconciliation checks are exempt until the old fields are retired (planned 18 Jan 2027),
           when the exemption and the old builders go together.
  release  (release day only): the fixed figures held in Atlas (kv_state key attribution_release_expected, private): the figures Atlas calculates for a campaign code (and its Cost from
           monday), one Prospecting campaign's lead count, and one lead's source. Kept out of the repository on purpose.

Needs SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, HUBSPOT_TOKEN and MONDAY_API_TOKEN. Exit code 1 on any FAIL."""
import ast
import os
import re
import sys

from . import activity as ACT, marketing_events, monday_activity
from .common import Rest
from .dashboard_pull import lead_links
from .dashboard_controls import f as hs_filter, search_total
from .hubspot_sync import Hub

COMPARE = ("leads", "mqls", "deals", "won")
RELEASE_KEY = "attribution_release_expected"


# the old HubSpot fields: a name read by the new builders or the page is a failure ('lead_source_category' etc. are the new ones and are not caught)
OLD_FIELDS = re.compile(r"(?<![A-Za-z0-9_])(?<!lead_)(?<!deal_)(um_lt_source_\w+|source_category|um_source_detail_1|recent_um_campaign|ft_source_\w+|lt_source_\w+|marketing_lead_source\w*)(?![A-Za-z0-9_])")
# what the page reads from the old source datasets and their keys (the Sales chart read r.src / r.fsrc / r.fsd of the deal rows through a first / last touch switch)
OLD_PAGE = re.compile(r"\bfsrc\b|\bfsd\b|dtouch|mktouch|\bmkLT\b|mkt_mql_lt|okSrc\(r\.|\.(?:fd|ld)\b|data-seg=\"?tsrc|First touch|Latest touch|Last touch")
MONDAY_FIELD = re.compile(r"\.(?:ref|leads|mqls|mql_pum|deals|won|won_pum|won_val|open|regs|att|series|type|start|end|group|sessions|slug|id)\b")   # what the board holds besides Cost and the item's name (a label)
OLD_EXEMPT = re.compile(r"event_contacts|tbl_evrev|tbl_hsrecon|'event_deals', 'deals_won'|event_deals: \(\)")   # the old event checks, until the old fields are retired
BUILDER_NAMES = ("ATTR_PROPS", "SOURCE_GROUP", "_attr", "_attr_labels", "lead_attr", "deal_attr", "prosp_leads")


def builder_sources(text):
    """The source text of the new builders in snapshot_builders.py (by name)."""
    tree, out = ast.parse(text), []
    for node in tree.body:
        names = [node.name] if isinstance(node, (ast.FunctionDef, ast.ClassDef)) else [t.id for t in getattr(node, "targets", []) if isinstance(t, ast.Name)]
        if any(n in BUILDER_NAMES for n in names):
            seg = ast.get_source_segment(text, node) or ""
            out.append(re.sub(r'""".*?"""', "", seg, flags=re.S))   # a docstring may name an old field to say it is replaced
    return out


def field_test(page, builders_text, monday_text=""):
    """[(where, what)] for every old field or dataset the new builders or the stored page still read. Counts only, no values."""
    bad = [("builders", m.group(1)) for seg in builder_sources(builders_text) for m in OLD_FIELDS.finditer(seg)]
    bad += [("monday", m.group(1)) for m in OLD_FIELDS.finditer(re.sub(r'""".*?"""', "", monday_text, flags=re.S))]
    texts = [("page html", page.get("html", ""))] + [(f"page script {i}", t) for i, t in enumerate(page.get("scripts", []))]
    for where, t in texts:
        for m in OLD_PAGE.finditer(t):
            bad.append((where, m.group(0)))
        for m in re.finditer(r"rows\('mkt_activity'\)", t):   # the page reads the board for its Cost and its item name (a label); the rest of that line must not touch another field
            if MONDAY_FIELD.search(t[m.start():].split("\n")[0]):
                bad.append((where, "a monday field other than cost"))
        for m in re.finditer(r"event_deals", t):
            if not OLD_EXEMPT.search(t[max(0, m.start() - 160):m.end() + 160]):
                bad.append((where, "event_deals"))
    return bad


def published(rest, name, dashboard="sales"):
    rows = rest.select_all("dashboard_datasets", "payload", order="name", params={"dashboard": f"eq.{dashboard}", "name": f"eq.{name}"})
    return rows[0]["payload"] if rows else None


def compare_with_board(activity, board):
    """[(index, field, published, board)] for every entry whose Cost or board counts (Leads, MQLs, Deals, Won) differ between the published mkt_activity and the board read now (matched by id)."""
    now = {str(i["id"]): i for i in board.get("items", [])}
    bad = []
    for n, it in enumerate(activity.get("items", []), 1):
        b = now.get(str(it["id"]))
        if b is None:
            bad.append((n, "missing from the board", None, None))
            continue
        for k in COMPARE:
            if int((it.get("ref") or {}).get(k) or 0) != int((b.get("ref") or {}).get(k) or 0):
                bad.append((n, k, (it.get("ref") or {}).get(k), (b.get("ref") or {}).get(k)))
        if float(it.get("cost") or 0) != float(b.get("cost") or 0):
            bad.append((n, "cost", it.get("cost"), b.get("cost")))
    return bad


def leads_per_slug(lead_attr):
    out = {}
    for a in (lead_attr.get("leads") or {}).values():
        if a.get("d2"):
            out[a["d2"]] = out.get(a["d2"], 0) + 1
    return out


def release_failures(expected, activity, lead_attr, prosp, deal_attr=None, events=None):
    """Fixed release-day figures against the published datasets: [(label, wanted, got)]. A campaign code's figures are the ones Atlas calculates (ACT.figures); its Cost is the board's."""
    bad = []
    figs, cost = ACT.figures(lead_attr, deal_attr, events), {i.get("code"): i.get("cost") for i in activity.get("items", [])}
    for n, (slug, want) in enumerate(sorted((expected.get("items") or {}).items()), 1):
        for k, v in sorted(want.items()):
            got = cost.get(slug) if k == "cost" else (figs.get(slug) or {}).get(k)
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

    activity, lead_attr, prosp, deal_attr, events = published(rest, "mkt_activity"), published(rest, "lead_attr"), published(rest, "prosp_leads"), published(rest, "deal_attr"), published(rest, "act_events")
    for name, v in (("mkt_activity", activity), ("lead_attr", lead_attr), ("prosp_leads", prosp), ("act_events", events)):
        check(v is not None, f"{name} is published")
    if None in (activity, lead_attr, prosp):   # act_events may be missing: that is reported, and the HubSpot read below says why
        sys.exit(1)
    check(bool(activity.get("asof")), "mkt_activity carries its 'as of' date")
    page = published(rest, "_page")
    here = os.path.dirname(os.path.abspath(__file__))
    old = field_test(page or {}, open(os.path.join(here, "..", "tools", "dashboard_sync", "snapshot_builders.py"), encoding="utf-8").read(), open(os.path.join(here, "monday_activity.py"), encoding="utf-8").read())
    for where, what in sorted(set(old)):
        check(False, f"field test: {where} reads {what}")
    check(page is not None and not old, "field test: the new builders and the stored page read none of the old source fields or datasets")
    if mode == "release":
        row = rest.select_all("kv_state", "value", order="key", params={"key": f"eq.{RELEASE_KEY}"})
        check(bool(row), "the release-day figures are held in Atlas")
        for label, want, got in release_failures(row[0]["value"], activity, lead_attr, prosp, deal_attr, events) if row else []:
            check(False, f"{label}: expected {want}, published {got}")
        if row and not release_failures(row[0]["value"], activity, lead_attr, prosp, deal_attr, events):
            check(True, "every release-day figure matches the published datasets")
    else:
        board, why = monday_activity.dataset()
        check(board is not None, "the monday board was read" + ("" if board else f" ({why})"))
        if board is not None:
            bad = compare_with_board(activity, board)
            for n, k, a, b in bad:
                check(False, f"mkt_activity item {n}: {k} published {a}, board {b}")
            check(not bad, f"all {len(activity.get('items', []))} mkt_activity entries agree with the board (Cost, and its Leads, MQLs, Deals, Won kept for comparison)")
        try:   # the deal to lead links the Marketing page's cohort figures rest on: counts only
            ids = sorted(((published(rest, "deal_attr") or {}).get("deals") or {}))[:1000]
            ln = lead_links(hub, ids)
            check(bool(ln), f"HubSpot returns deal to lead associations: {len(ln)} of {len(ids)} attributed deals have a lead, {sum(1 for v in ln.values() if v['primary'])} a primary lead (type 583), {sum(1 for v in ln.values() if len(v['primary']) > 1)} two or more")
        except Exception as e:
            check(False, f"the deal to lead associations could not be read ({str(e)[:200]})")
        ds, why = marketing_events.dataset(hub)   # the sync's own pull, read-only: counts and HubSpot's reason, never an event
        check(ds is not None, "the HubSpot marketing events can be read" + ("" if ds else f" ({why})"))
        if ds is not None:
            check(bool(ds["events"]), f"{len(ds['events'])} marketing events carry an event_slug")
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
