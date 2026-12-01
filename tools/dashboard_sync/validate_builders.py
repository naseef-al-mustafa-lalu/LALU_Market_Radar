"""Compare each snapshot builder with the published dataset. Run where the service key is (GitHub):  python -m ... needs SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY.
Prints counts only: how many entries are equal, only in the build, only in the published copy, and the same-key entries whose value differs. No names, no emails."""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from src.common import Rest  # noqa: E402
from src.dashboard_pull import snapshot  # noqa: E402
from src.hubspot_sync import Hub  # noqa: E402

import snapshot_builders as SB  # noqa: E402


VALUE_FIELDS = ("count", "n", "pum")


def entries(x):
    """A dataset as {key: value} so two copies compare entry by entry. Rows with an id are keyed by it; other rows by every field except the counted value."""
    if isinstance(x, dict):
        return {str(k): json.dumps(v, sort_keys=True) for k, v in x.items()}
    out = {}
    for r in x:
        if isinstance(r, dict) and "id" in r:
            out[str(r["id"])] = json.dumps(r, sort_keys=True)
        elif isinstance(r, dict):
            out[json.dumps({k: v for k, v in r.items() if k not in VALUE_FIELDS}, sort_keys=True)] = json.dumps(r, sort_keys=True)
        else:
            out[json.dumps(r, sort_keys=True)] = json.dumps(r, sort_keys=True)
    return out


CUTOFF_MS = 1796031900000   # 27 Nov 2026 09:45 UK: when the published datasets were last built. A record modified after this may legitimately differ.


def modified_after(snap, kind, key):
    rec = snap.get(kind, {}).get(key)
    if rec is None:
        return None
    for f in ("lastmodifieddate", "hs_lastmodifieddate"):
        v = rec.get(f)
        if v:
            try:
                return int(v) >= CUTOFF_MS
            except ValueError:
                from datetime import datetime
                return datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp() * 1000 >= CUTOFF_MS
    return None


KIND_OF = {"sql_src": None, "mql_action": "contact", "svc_churn": "service", "mql_src": None, "mkt_mql_lt": "contact", "lead_reason": "lead", "deal_org": "deal"}


IGNORE = {"svc_churn": ("name",)}   # fields that are hand-written display text in the published copy: reported separately, not counted as differences


def strip(rows, fields):
    return [{k: v for k, v in r.items() if k not in fields} for r in rows] if fields and isinstance(rows, list) else rows


def compare(built, pub, snap=None, kind=None, ignore=()):
    built, pub = strip(built, ignore), strip(pub, ignore)
    b, p = entries(built), entries(pub)
    only_b, only_p = [k for k in b if k not in p], [k for k in p if k not in b]
    differ = [k for k in b if k in p and b[k] != p[k]]
    out = {"built": len(b), "published": len(p), "equal": sum(1 for k in b if k in p and b[k] == p[k]), "only_built": len(only_b), "only_published": len(only_p), "differ": len(differ)}
    if snap and kind:   # how many of the differences are records HubSpot changed after the published build (genuine) and how many are not (a build problem)
        for label, keys in (("only_built", only_b), ("only_published", only_p), ("differ", differ)):
            m = [modified_after(snap, kind, k) for k in keys]
            out[label + "_changed_since"] = sum(1 for x in m if x)
            out[label + "_unchanged_or_unknown"] = sum(1 for x in m if not x)
    return out


def option_labels(hub, obj, prop):
    return {o["value"]: o["label"] for o in hub.call("GET", f"/crm/v3/properties/{obj}/{prop}").get("options", [])}


def discover_mql_action(snap, pub):
    """Which contact property gives the action? For each published action label: how many of its MQL contacts have each candidate property, how many have its date within 3 days before the MQL date,
    and the top values of the text candidates. Counts and category values only."""
    from datetime import datetime
    act = pub["mql_action"]
    dates = ["recent_conversion_date", "first_conversion_date", "hs_email_last_click_date", "hs_email_first_click_date", "hs_sales_email_last_clicked", "engagements_last_meeting_booked", "hs_email_last_open_date",
             "hs_latest_meeting_activity", "hs_sales_email_last_replied", "hs_analytics_first_timestamp", "hs_analytics_last_timestamp", "hs_email_first_send_date"]
    texts = ["recent_conversion_event_name", "first_conversion_event_name", "hs_latest_source", "hs_latest_source_data_1", "hs_analytics_first_touch_converting_campaign"]

    def ms(v):
        if v in (None, ""):
            return None
        try:
            return int(v)
        except ValueError:
            return datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp() * 1000

    out = {}
    for cid, label in act.items():
        c = snap["contact"].get(cid)
        if not c:
            continue
        m = ms(c.get(SB.MQL))
        row = out.setdefault(label, {"n": 0, "has": collections.Counter(), "near": collections.Counter(), "text": {t: collections.Counter() for t in texts}})
        row["n"] += 1
        for d in dates:
            v = ms(c.get(d))
            if v is not None:
                row["has"][d] += 1
                if m is not None and 0 <= (m - v) <= 3 * 86400000:
                    row["near"][d] += 1
        for t in texts:
            row["text"][t][str(c.get(t))[:40]] += 1
    gaps = {}
    cats = {}
    for cid, label in act.items():
        c = snap["contact"].get(cid)
        if not c or ms(c.get(SB.MQL)) is None:
            continue
        for d in ("recent_conversion_date", "first_conversion_date", "hs_email_last_click_date", "hs_sales_email_last_clicked", "engagements_last_meeting_booked"):
            v = ms(c.get(d))
            if v is not None:
                gaps.setdefault((label, d), []).append(round((ms(c[SB.MQL]) - v) / 86400000, 1))
        cats.setdefault(label, collections.Counter())[(c.get("source_category"), c.get("um_source_detail_1"))] += 1
    for (label, d), g in sorted(gaps.items()):
        g.sort()
        q = lambda f: g[min(len(g) - 1, int(f * len(g)))]  # noqa: E731
        print("GAP days MQL minus", d, "|", label, "n=%d" % len(g), "min", g[0], "p10", q(0.1), "median", q(0.5), "p90", q(0.9), "max", g[-1])
    for label, c in cats.items():
        print("SOURCE", label, dict(c.most_common(6)))
    for label, row in sorted(out.items(), key=lambda x: -x[1]["n"]):
        print("ACTION", label, "n=%d" % row["n"], "| has:", dict(row["has"]), "| within 3 days before MQL:", dict(row["near"]))
        for t in texts:
            print("   ", label, t, dict(row["text"][t].most_common(5)))


def discover_sql_src(snap, pub):
    """Which dates give sql_src? Each candidate (a set of records and a date on them) is turned into monthly counts for the published months and compared with the published vector."""
    months = [r["month"] for r in pub["sql_src"]]
    target = {r["month"]: r["count"] for r in pub["sql_src"]}
    Q = "hs_v2_date_entered_qualified_stage_id_233247981"
    leads = {i: l for i, l in snap["lead"].items() if l.get("hs_pipeline") == SB.MQL_PIPELINE}
    qual = {i: l for i, l in leads.items() if l.get(Q)}

    def contact_of(l):
        cid = l.get("hs_primary_contact_id") or ((l.get("_assoc") or {}).get("contacts") or [None])[0]
        return snap["contact"].get(str(cid)) if cid else None

    def first_deal(c, pipeline=None):
        ds = [snap["deal"][d] for d in (c.get("_assoc") or {}).get("deals", []) if d in snap["deal"] and (pipeline is None or snap["deal"][d].get("pipeline") == pipeline)]
        return min((d["createdate"] for d in ds if d.get("createdate")), default=None)

    cands = {}
    for name, prop in (("lead qualified date", Q), ("lead created", "hs_createdate"), ("lead entered Discovery Call Scheduled", "hs_v2_date_entered_2218634480"), ("lead entered Discovery Call Completed", "hs_v2_date_entered_4992794873"),
                       ("lead entered attempting", "hs_v2_date_entered_attempting_stage_id_745667965"), ("lead entered connected", "hs_v2_date_entered_connected_stage_id_2058487257")):
        cands["qualified leads by " + name] = [l.get(prop) for l in qual.values()]
        cands["all MQL leads by " + name] = [l.get(prop) for l in leads.values()]
    for name, prop in (("SQL date", "hs_v2_date_entered_salesqualifiedlead"), ("opportunity date", "hs_v2_date_entered_opportunity"), ("MQL date", SB.MQL), ("created", "createdate"), ("customer date", "hs_v2_date_entered_customer")):
        cands["contacts of qualified leads by " + name] = [(contact_of(l) or {}).get(prop) for l in qual.values()]
        cands["contacts of all MQL leads by " + name] = [(contact_of(l) or {}).get(prop) for l in leads.values()]
    cands["all contacts by SQL date"] = [c.get("hs_v2_date_entered_salesqualifiedlead") for c in snap["contact"].values()]
    cands["contacts of qualified leads by first deal created"] = [first_deal(contact_of(l) or {}) for l in qual.values()]
    cands["contacts of qualified leads by first Sales deal created"] = [first_deal(contact_of(l) or {}, "default") for l in qual.values()]

    def vec(vals):
        c = collections.Counter(SB._date_utc(v)[:7] for v in vals if v)
        return {m: c.get(m, 0) for m in months}
    rows = []
    for name, vals in cands.items():
        vv = vec(vals)
        rows.append((sum(abs(vv[m] - target[m]) for m in months), name, sum(vv.values()), vv == target))
    D = "hs_v2_date_entered_2218634480"
    best = vec([l.get(D) for l in leads.values()])
    print("SQLSRC month differences (built minus published), non-zero only:", {m: best[m] - target[m] for m in months if best[m] != target[m]})
    late = [l for l in leads.values() if l.get(D) and SB._date_utc(l.get(D)) >= "2026-11-27"]
    print("SQLSRC leads whose Discovery Call Scheduled date is on or after 27 Nov:", len(late), "| leads with the date and modified after the published build:", len([l for l in leads.values() if l.get(D) and (SB._ts(l.get("hs_lastmodifieddate")) or 0) >= CUTOFF_MS]))
    print("SQLSRC published total", sum(target.values()))
    for dist, name, tot, exact in sorted(rows)[:8]:
        print("SQLSRC distance %3d | total %3d | exact %s | %s" % (dist, tot, exact, name))


def discover_event_deals(snap, pub):
    """How is event_deals made? Contact counts per event, the touch date, and the deals, each compared with the snapshot (counts and categories only)."""
    d = pub["event_deals"]
    ev = {i: c for i, c in snap["contact"].items() if c.get("source_category") == "Event"}
    cnt = collections.Counter(c.get("um_source_detail_1") for c in ev.values())
    print("EVENT contacts published:", d["contacts"], "| snapshot source_category=Event by detail:", dict(cnt))
    touch = d["touch"]
    print("EVENT touch contacts published %d, in snapshot Event contacts %d, overlap %d" % (len(touch), len(ev), len(set(touch) & set(ev))))
    cand = {"createdate": "createdate", "first analytics timestamp": "hs_analytics_first_timestamp", "first conversion": "first_conversion_date", "recent conversion": "recent_conversion_date", "MQL date": SB.MQL,
            "New date": "hs_v2_date_entered_lead", "SQL date": "hs_v2_date_entered_salesqualifiedlead"}
    for name, prop in cand.items():
        ok = tot = 0
        for i, tv in touch.items():
            c = snap["contact"].get(i)
            if not c:
                continue
            tot += 1
            ok += (SB._date_utc(c.get(prop)) == list(tv.values())[0])
        print("EVENT touch date = %s: %d of %d" % (name, ok, tot))
    names = {"best practice": "Best Practice", "lmc": "LMC Conference", "management in practice": "Management In Practice", "digital transformation": "Digital Transformation Summit (Pathfinder)"}

    def by_text(txt):
        low = (txt or "").lower()
        return next((v for k, v in names.items() if k in low), None)
    pub_by_event = {i: list(v)[0] for i, v in touch.items()}

    def score(label, found):   # found: {contact id: event}
        both = set(found) & set(pub_by_event)
        right = sum(1 for i in both if found[i] == pub_by_event[i])
        print("EVENTSET %-58s found %3d | in published %3d | same event %3d | missing from published %3d" % (label, len(found), len(both), right, len(set(pub_by_event) - set(found))))
    A = {i: c.get("um_source_detail_1") for i, c in snap["contact"].items() if c.get("source_category") == "Event"}
    B = {i: c.get("um_lt_source_detail_1") for i, c in snap["contact"].items() if c.get("um_lt_source_category") == "Event"}
    T = {}
    for i, c in snap["contact"].items():
        for f in ("first_conversion_event_name", "recent_conversion_event_name", "um_source_detail_1", "um_lt_source_detail_1", "hs_analytics_first_touch_converting_campaign", "hs_analytics_last_touch_converting_campaign"):
            e = by_text(c.get(f))
            if e:
                T[i] = e
                break
    U = {**{i: v for i, v in T.items()}, **{i: v for i, v in B.items() if i not in T}, **{i: v for i, v in A.items() if i not in T}}
    score("first-touch category Event (by um_source_detail_1)", {i: (v if v in pub_by_event.values() else "Other") for i, v in A.items()})
    score("latest-touch category Event (by um_lt_source_detail_1)", {i: (v if v in set(pub_by_event.values()) else "Other") for i, v in B.items()})
    score("event named in form / source / campaign text", T)
    score("text, else latest touch, else first touch", U)
    print("EVENTSET text matches by event:", dict(collections.Counter(T.values())), "| published by event:", dict(collections.Counter(pub_by_event.values())))
    miss = [i for i in pub_by_event if i not in U]
    print("EVENTSET published touch contacts the union misses: %d; their first-touch category / latest-touch category / first conversion name:" % len(miss),
          [(snap["contact"].get(i, {}).get("source_category"), snap["contact"].get(i, {}).get("um_lt_source_category"), (snap["contact"].get(i, {}).get("first_conversion_event_name") or "")[:50]) for i in miss[:8]])
    FIELDS = ("first_conversion_event_name", "recent_conversion_event_name", "um_source_detail_1", "um_lt_source_detail_1", "hs_analytics_first_touch_converting_campaign", "hs_analytics_last_touch_converting_campaign")
    DATES = {"first_conversion_date": "first_conversion_date", "recent_conversion_date": "recent_conversion_date", "createdate": "createdate", "MQL": SB.MQL, "first_timestamp": "hs_analytics_first_timestamp"}
    cross = collections.defaultdict(collections.Counter)
    for i, tv in touch.items():
        c = snap["contact"].get(i)
        if not c:
            continue
        field = next((f for f in FIELDS if by_text(c.get(f))), "category fallback")
        want = list(tv.values())[0]
        hit = [n for n, p in DATES.items() if SB._date_utc(c.get(p)) == want]
        cross[field][tuple(hit) or ("none",)] += 1
    for f, cc in cross.items():
        print("EVENTDATE contacts matched by %s -> published touch date equals:" % f, {" & ".join(k): v for k, v in cc.most_common(6)})
    ev_of = U
    cand = {}
    for i, dl in snap["deal"].items():
        if dl.get("pipeline") not in ("default", "2298660077"):
            continue
        es = {ev_of[c] for c in (dl.get("_assoc") or {}).get("contacts", []) if c in ev_of}
        if es:
            cand[i] = sorted(es)
    pdeals0 = {r[1]: r for r in d["deals"]}
    print("EVENTDEALS candidate deals (Sales or Conversion pipeline, linked to an event contact): %d | published %d | overlap %d | only candidate %d | only published %d | deals with 2+ events %d" % (len(cand), len(pdeals0), len(set(cand) & set(pdeals0)), len(set(cand) - set(pdeals0)), len(set(pdeals0) - set(cand)), sum(1 for v in cand.values() if len(v) > 1)))
    same_event = sum(1 for i in set(cand) & set(pdeals0) if pdeals0[i][0] in cand[i])
    print("EVENTDEALS same event among the overlap:", same_event)
    for i in sorted(set(pdeals0) - set(cand))[:5]:
        dl = snap["deal"].get(i) or {}
        cs = (dl.get("_assoc") or {}).get("contacts", [])
        print("EVENTDEALS only-published:", {"pipeline": dl.get("pipeline"), "contacts": len(cs), "event contacts": sum(1 for c in cs if c in ev_of), "event": pdeals0[i][0], "status": pdeals0[i][2], "closed": str(dl.get("hs_is_closed"))})
    for i in sorted(set(pdeals0) - set(cand))[:5]:
        dl = snap["deal"].get(i) or {}
        cs = (dl.get("_assoc") or {}).get("contacts", [])
        print("EVENTDEALS only-published deal sources:", {k: dl.get(k) for k in ("ft_source_category", "ft_source_detail_1", "lt_source_category", "lt_source_detail_1")}, "| associated contacts' first/latest touch:", [(snap["contact"].get(c, {}).get("source_category"), snap["contact"].get(c, {}).get("um_source_detail_1"), snap["contact"].get(c, {}).get("um_lt_source_category"), snap["contact"].get(c, {}).get("um_lt_source_detail_1")) for c in cs], "| published event", pdeals0[i][0])
    ext = {i for i, dl in snap["deal"].items() if dl.get("pipeline") in ("default", "2298660077") and (dl.get("ft_source_category") == "Event" or dl.get("lt_source_category") == "Event")}
    print("EVENTDEALS deals whose own first or latest source category is Event: %d | in published %d | published deals that are not in the candidate but are in this set: %d" % (len(ext), len(ext & set(pdeals0)), len((ext & set(pdeals0)) - set(cand))))
    for i in sorted(set(cand) - set(pdeals0))[:5]:
        dl = snap["deal"][i]
        print("EVENTDEALS only-candidate:", {"pipeline": dl.get("pipeline"), "created": SB._date_utc(dl.get("createdate")), "closed": str(dl.get("hs_is_closed")), "won": str(dl.get("hs_is_closed_won")), "events": cand[i]})
    pdeals = {r[1]: r for r in d["deals"]}
    pipes = collections.Counter((snap["deal"].get(i) or {}).get("pipeline", "not in snapshot") for i in pdeals)
    print("EVENT published deals by pipeline:", dict(pipes))
    evc = set(ev)
    linked = collections.defaultdict(set)
    for i, dl in snap["deal"].items():
        for cid in (dl.get("_assoc") or {}).get("contacts", []):
            if cid in evc:
                linked[i].add(cid)
    print("EVENT deals linked to an Event-source contact: %d (published %d, overlap %d); by pipeline %s" % (len(linked), len(pdeals), len(set(linked) & set(pdeals)), dict(collections.Counter(snap["deal"][i].get("pipeline") for i in linked))))
    ok = collections.Counter()
    for i, r in pdeals.items():
        dl = snap["deal"].get(i)
        if not dl:
            continue
        ok["created"] += (SB._date_utc(dl.get("createdate")) == r[3])
        ok["closedate"] += (SB._date_utc(dl.get("closedate")) == r[4])
        ok["amount"] += (abs(float(dl.get("amount") or 0) - float(r[5] or 0)) < 0.01)
        ok["pum contracted"] += (int(float(dl.get("contracted_patient_list_size") or dl.get("patient_list_size") or 0)) == int(r[6] or 0))
        ok["status won"] += ((str(dl.get("hs_is_closed_won")).lower() == "true") == (r[2] == "won"))
    print("EVENT deal field agreement (of %d published deals in the snapshot): %s" % (sum(1 for i in pdeals if i in snap["deal"]), dict(ok)))
    print("EVENT deal statuses published:", dict(collections.Counter(r[2] for r in d["deals"])))


def main():
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    dash = os.environ.get("DS_DASHBOARD") or "sales_shadow"
    snap = {k: snapshot(rest, dash, k) for k in ("contact", "deal", "lead", "company", "service")}
    print("snapshot:", {k: len(v) for k, v in snap.items()})
    if os.environ.get("DS_DISCOVER") == "event_deals":
        discover_event_deals(snap, {"event_deals": [r["payload"] for r in rest.select_all("dashboard_datasets", "payload", order="name", params={"dashboard": "eq.sales", "name": "eq.event_deals"})][0]})
        return
    if os.environ.get("DS_DISCOVER") == "sql_src":
        discover_sql_src(snap, {"sql_src": [r["payload"] for r in rest.select_all("dashboard_datasets", "payload", order="name", params={"dashboard": "eq.sales", "name": "eq.sql_src"})][0]})
        return
    if os.environ.get("DS_DISCOVER") == "mql_action":
        pub0 = {r["name"]: r["payload"] for r in rest.select_all("dashboard_datasets", "name,payload", order="name", params={"dashboard": "eq.sales", "name": "eq.mql_action"})}
        discover_mql_action(snap, pub0)
        return
    pub = {r["name"]: r["payload"] for r in rest.select_all("dashboard_datasets", "name,payload", order="name", params={"dashboard": "eq.sales"})}
    pc = pub["cohort_days"]["rows"]
    pm = {r[0]: r for r in pc}
    for name, tz in (("UTC", None), ("UK", "Europe/London")):
        built = {r[0]: r for r in SB.cohort_days(snap, tz=tz)["rows"]}
        same = [m for m in pm if m in built and built[m] == pm[m]]
        col = [sum(1 for m in pm if m in built and built[m][i] != pm[m][i]) for i in range(1, 8)]
        print("COHORT %s: months published %d, equal rows %d, rows differing per column (sql,nA,sumA,nB,sumB,nC,sumC): %s" % (name, len(pm), len(same), col))
        print("COHORT %s totals built vs published (sql,nA,sumA,nB,sumB,nC,sumC): %s vs %s" % (name, [sum(built[m][i] for m in pm if m in built) for i in range(1, 8)], [sum(pm[m][i] for m in pm) for i in range(1, 8)]))
    built = {r[0]: r for r in SB.cohort_days(snap)["rows"]}
    print("COHORT rows that differ (built vs published, month: sql,nA,sumA,nB,sumB,nC,sumC):", {m: (built[m][1:], pm[m][1:]) for m in pm if m in built and built[m] != pm[m]})
    late = [c for c in snap["contact"].values() if c.get("hs_v2_date_entered_salesqualifiedlead") and SB._day(c["hs_v2_date_entered_salesqualifiedlead"], SB.UTC).isoformat() >= "2026-11-18"]
    print("COHORT contacts that reached SQL on or after 18 Nov (the published build date):", len(late), "| months they entered New:", sorted((SB._day(c.get("hs_v2_date_entered_lead"), SB.UTC) or SB._day("0", SB.UTC)).strftime("%Y-%m") for c in late))
    ed, pe = SB.event_deals(snap), pub["event_deals"]
    bt, pt = {k: list(v.items())[0] for k, v in ed["touch"].items()}, {k: list(v.items())[0] for k, v in pe["touch"].items()}
    print("EVENTBUILD contacts: built %s | published %s" % (ed["contacts"], pe["contacts"]))
    print("EVENTBUILD touch: built %d, published %d, in both %d, same event+date %d, same event %d" % (len(bt), len(pt), len(set(bt) & set(pt)), sum(1 for k in set(bt) & set(pt) if bt[k] == pt[k]), sum(1 for k in set(bt) & set(pt) if bt[k][0] == pt[k][0])))
    bd, pdd = {r[1]: r for r in ed["deals"]}, {r[1]: r for r in pe["deals"]}
    both = set(bd) & set(pdd)
    print("EVENTBUILD deals: built %d, published %d, in both %d, identical rows %d | differing rows by column (event,status,created,closed,amount,PuM,MQL,event date): %s" % (len(bd), len(pdd), len(both), sum(1 for k in both if bd[k] == pdd[k]),
          [sum(1 for k in both if bd[k][j] != pdd[k][j]) for j in (0, 2, 3, 4, 5, 6, 7, 8)]))
    hub = Hub(os.environ["HUBSPOT_TOKEN"])
    stage_labels = {st["id"]: st["label"] for pl in hub.call("GET", "/crm/v3/pipelines/leads").get("results", []) for st in pl.get("stages", [])}
    dql = {"analytics_source": {}, "lead_reason": option_labels(hub, "leads", "hs_lead_disqualification_reason"), "lead_stage": stage_labels}
    from datetime import date as _d
    import copy
    asof_snap = {k: dict(v) for k, v in snap.items()}
    asof_snap["contact"] = copy.deepcopy(snap["contact"])
    moved = 0
    for c in asof_snap["contact"].values():   # the reset workflow moves overdue contacts back to Engaged: a contact that entered its current stage after 23 Nov and had reached SQL was at SQL on 23 Nov
        e = SB._day(c.get("hs_v2_date_entered_current_stage"), SB.UTC)
        if c.get("lifecyclestage") in ("2207373534", "lead") and e and e > _d(2026, 11, 23) and c.get("hs_v2_date_entered_salesqualifiedlead"):
            c["lifecyclestage"] = "salesqualifiedlead"
            moved += 1
    print("DQSEG contacts treated as still at SQL on 23 Nov (entered their current stage later):", moved)
    seg = SB.dq_segment(asof_snap, dql, _d(2026, 11, 23))   # as of the published build date, so only genuine changes since then differ
    pm2 = {m["id"]: m for m in pub["dq_segment"]["members"]}
    bm = {m["id"]: m for m in seg["members"]}
    print("DQSEG n built vs published:", seg["n"], pub["dq_segment"]["n"], "| left", seg["left"], pub["dq_segment"]["left"])
    print("DQSEG members: built %d, published %d, in both %d, only built %d, only published %d, same state among both %d" % (len(bm), len(pm2), len(set(bm) & set(pm2)), len(set(bm) - set(pm2)), len(set(pm2) - set(bm)), sum(1 for i in set(bm) & set(pm2) if bm[i]["st"] == pm2[i]["st"])))
    for i in sorted(set(pm2) - set(bm))[:6]:   # published members the build lacks: why (no names)
        c = snap["contact"].get(i) or {}
        leads = [snap["lead"].get(x, {}).get("hs_pipeline_stage") for x in (c.get("_assoc") or {}).get("leads", [])]
        print("DQSEG only-published:", {"lc": c.get("lifecyclestage"), "sql": bool(c.get("hs_v2_date_entered_salesqualifiedlead")), "lead stages": [stage_labels.get(x, x) for x in leads], "deals": [str(snap["deal"].get(x, {}).get("hs_is_closed")) for x in (c.get("_assoc") or {}).get("deals", [])], "published": {k: pm2[i].get(k) for k in ("lc", "st", "path", "lead", "deal")}, "in snapshot": bool(c)})
    for i in sorted(set(bm) - set(pm2))[:6]:
        m = bm[i]
        print("DQSEG only-built:", {k: m.get(k) for k in ("lc", "st", "path", "lead", "deal", "sql", "dq")})
    labels = {"analytics_source": option_labels(hub, "contacts", "hs_analytics_source"), "lead_reason": option_labels(hub, "leads", "hs_lead_disqualification_reason")}
    for name, fn in SB.BUILDERS.items():
        print(name, json.dumps(compare(fn(snap, labels, pub.get(name)) if name == "svc_churn" else fn(snap, labels), pub[name], snap, KIND_OF.get(name), IGNORE.get(name, ()))))
        if name == "svc_churn":
            bn = {r["id"]: r["name"] for r in fn(snap, labels, None)}
            print("svc_churn name agreement with the published names:", sum(1 for r in pub[name] if bn.get(r["id"]) == r["name"]), "of", len(pub[name]))
    ma = SB.mql_action(snap)
    mis = collections.Counter((pub["mql_action"][i], ma[i]) for i in pub["mql_action"] if i in ma and ma[i] != pub["mql_action"][i])
    print("mql_action: published label -> built label, where they differ:", {"%s -> %s" % k: v for k, v in mis.most_common(12)})
    for i in pub["mql_action"]:
        if i in ma and ma[i] != pub["mql_action"][i]:   # the 18: gaps in days (MQL minus each candidate) so the tie-break and the event rule can be read off
            c = snap["contact"][i]
            g = {k[:5]: round((SB._ts(c[SB.MQL]) - SB._ts(c[p])) / 86400000, 2) for k, p in (("form", "recent_conversion_date"), ("mkt click", "hs_email_last_click_date"), ("sales click", "hs_sales_email_last_clicked"),
                 ("meeting", "engagements_last_meeting_booked"), ("created", "createdate"), ("first ts", "hs_analytics_first_timestamp"), ("last ts", "hs_analytics_last_timestamp")) if c.get(p)}
            print("MISMATCH published=%s built=%s src=%s/%s gaps=%s" % (pub["mql_action"][i], ma[i], c.get("source_category"), c.get("um_source_detail_1"), g))
    mq = [i for i, c in snap["contact"].items() if c.get(SB.MQL) and i not in pub["mkt_mql_lt"]]   # contacts with an MQL date that the published list lacks: their dates and stage (no names)
    print("MQL contacts missing from the published list:", [{"lc": snap["contact"][i].get("lifecyclestage"), "mql": SB._date_utc(snap["contact"][i].get(SB.MQL)), "modified": snap["contact"][i].get("lastmodifieddate", "")[:10], "created": snap["contact"][i].get("createdate", "")[:10]} for i in mq][:6])
    raw = collections.Counter(l.get("hs_lead_disqualification_reason") for l in snap["lead"].values() if l.get("hs_lead_disqualification_reason"))
    pr = {r["id"]: r["r"] for r in pub["lead_reason"]}
    cross = collections.defaultdict(collections.Counter)
    for i, l in snap["lead"].items():
        if i in pr:
            cross[l.get("hs_lead_disqualification_reason")][pr[i]] += 1
    print("lead reason raw -> published label:", {k: dict(c) for k, c in cross.items()})
    extra = [i for i, l in snap["lead"].items() if l.get("hs_lead_disqualification_reason") and l.get("hs_pipeline") == SB.MQL_PIPELINE and i not in pr]
    print("leads with a reason, not published: by stage", dict(collections.Counter(snap["lead"][i].get("hs_pipeline_stage") for i in extra)), "| published ids no longer a lead with a reason:", len([i for i in pr if not snap["lead"].get(i, {}).get("hs_lead_disqualification_reason")]))
    po = {r["id"]: r["t"] for r in pub["deal_org"]}
    gone = collections.Counter(("not in snapshot" if i not in snap["deal"] else "now closed" if str(snap["deal"][i].get("hs_is_closed")).lower() == "true" else "still open") for i in po if i not in {r["id"] for r in SB.deal_org(snap)})
    print("deal_org: published deals not in the build:", dict(gone), "| open deals missing from the published list:", len([r for r in SB.deal_org(snap) if r["id"] not in po]))
    ps = {r["id"]: r for r in pub["svc_churn"]}
    sv = snap["service"]
    def prof(ids):
        c = collections.Counter()
        for i in ids:
            s = sv.get(i)
            if s is None:
                c["not in snapshot"] += 1
                continue
            a = s.get("_assoc") or {}
            c[("stage=%s" % s.get("hs_pipeline_stage"), "churned=%s" % bool(s.get("date_churned")), "deal=%s" % bool(a.get("deals")), "company=%s" % bool(a.get("companies")))] += 1
        return {str(k): v for k, v in c.most_common(10)}
    print("svc_churn published services (by stage / churned / has deal / has company):", prof(ps))
    print("svc_churn all services in HubSpot:", prof(sv))
    eq = collections.Counter()
    for i, r in ps.items():
        s = sv.get(i) or {}
        a = s.get("_assoc") or {}
        eq["name"] += (s.get("hs_name") == r["name"])
        eq["churned"] += ((s.get("date_churned") or "")[:10] == r["churned"])
        eq["created"] += ((s.get("hs_createdate") or "")[:10] == r["created"])
        eq["deal"] += ((a.get("deals") or [""])[0] == r["deal"])
        eq["company"] += ((a.get("companies") or [""])[0] == r["company"])
    print("svc_churn field agreement (of %d):" % len(ps), dict(eq))
    nm = collections.Counter()
    samples = []
    for i, r in ps.items():
        s = sv.get(i) or {}
        a = s.get("_assoc") or {}
        cn = (snap["company"].get((a.get("companies") or [""])[0]) or {}).get("name") or ""
        hn = s.get("hs_name") or ""
        nm["= company name"] += (cn == r["name"])
        nm["= hs_name"] += (hn == r["name"])
        nm["hs_name starts with published"] += hn.startswith(r["name"])
        nm["published starts with company name"] += r["name"].startswith(cn) and bool(cn)
        if len(samples) < 4 and cn != r["name"]:
            samples.append({"published": r["name"], "company": cn, "service": hn})
    print("svc_churn name agreement:", dict(nm), "| samples (business names):", samples)
    print("lead reasons labels:", dict(list(labels["lead_reason"].items())[:14]))
    print("lead reasons in HubSpot:", dict(raw.most_common(12)))
    print("lead reasons published:", dict(collections.Counter(r["r"] for r in pub["lead_reason"]).most_common(12)))
    print("company org_type values:", dict(collections.Counter(c.get("org_type") for c in snap["company"].values()).most_common(8)))


if __name__ == "__main__":
    main()
