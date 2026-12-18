"""Expansion review (Customer Success): subscription customers whose NHS list has grown well past the size they signed for.

The figures come from the same fields Atlas holds for the practice, so both parts of Atlas read one number:
- size signed for: the won deal's Contracted Patient List Size, else its Lalu Care line item quantity, else the company's list size (the order Atlas uses);
- size now: the NHS ODS list size (the source of truth, kept in HubSpot by the Atlas sync);
- tier: the practice tiers of the pricing settings (a size's tier is the first tier whose threshold it reaches);
- contracted value: Atlas's contracted ARR for the practice;
- the review can be raised from the contract start date plus the waiting months (settings: Expansion review, default 5% and 3 months)."""
import pandas as pd

from . import names as _names
from .rules import ENDED, NV, PILOT, half_up, sub_cost

DEFAULTS = {"pct": 5, "months": 3}
DEFAULT_RATE = {"all": 0.08, "sar": 0.05}   # £ per patient per month, used for the PuM equivalent of an extra ACV when a practice has no rate of its own (marked as the default): All reports 8p, SAR only 5p
OFFSET_TIERS = (150.0, 125.0)   # priority 1 from this share of the subscription covered by report fees, priority 2 from this one; priority 3 is 100% up to priority 2
MODELS = ("eMR+ Subscription", "eMR+ SAR Only")
ATLAS_MODELS = ("eMR Plus", "eMR+ SAR Only")   # the names Atlas holds for the same two plans
GAP = "Customer with no contracted list size"


def params(settings):
    e = (settings or {}).get("expand") or {}
    off1, off2 = float(e.get("off1") or OFFSET_TIERS[0]), float(e.get("off2") or OFFSET_TIERS[1])
    if not 100 <= off2 < off1:   # Priority 3 starts at 100%, 2 above it, 1 above that: anything else falls back to the defaults
        off1, off2 = OFFSET_TIERS
    return {"pct": float(e.get("pct", DEFAULTS["pct"])), "months": int(e.get("months", DEFAULTS["months"])),
            "off1": off1, "off2": off2,
            "up1": float(e.get("up1") or 0), "up2": float(e.get("up2") or 0), "up3": float(e.get("up3") or 0)}   # the fee uplift (%) to propose for each priority group; 0 until it is set in Settings


def tier_of(size, tiers):
    """'T1' for the first practice tier whose threshold the size reaches, else ''."""
    for t in sorted((t for t in tiers if t.get("route", "practice") == "practice"), key=lambda t: t["tier"]):
        if size is not None and size >= t["threshold"]:
            return f"T{t['tier']}"
    return ""


def signed_size(terms, list_size):
    """(patients, where it came from): the contract, the line item, else the company's list size. The last one is not a contracted figure (a data gap)."""
    terms = terms or {}
    for key, src in (("contracted", "contract"), ("line_qty", "line item")):
        v = terms.get(key)
        if v and float(v) > 0:
            return int(float(v)), src
    if list_size and float(list_size) > 0:
        return int(float(list_size)), "company list size"
    return None, None


def pum_equivalent(uplift, rate, plan="all"):
    """(patients, rate used, was the default used): the extra ACV as patients under management at the practice's own monthly rate (extra ACV / (rate x 12)); no rate means the plan's default (8p All reports, 5p SAR only)."""
    dflt = not rate or rate <= 0
    r = DEFAULT_RATE.get(plan, DEFAULT_RATE["all"]) if dflt else float(rate)
    return (half_up(float(uplift) / (r * 12)) if uplift else None), round(r, 4), dflt


def list_rate(a, b, base, now, arr):
    """The monthly price per patient behind a list-size extra ACV: the price step between the signed and the current size per extra patient, else contracted ARR / signed list size / 12."""
    if a is not None and b is not None and base and now and now != base:
        return round((a - b) / (now - base), 4)
    if arr and base:
        return round(float(arr) / base / 12, 4)
    return None


def in_scope(svc):
    return svc is not None and svc["Commercial Model"] in MODELS and svc["stage"] not in ENDED and svc["stage"] != PILOT


def review(svc, gp, tiers, today, prm):
    """One customer's expansion figures, or None when it is not a subscription customer (or has no NHS list)."""
    if not in_scope(svc) or not gp:
        return None
    now = int(gp["total_patients"]) if gp.get("total_patients") else None
    base, src = signed_size(gp.get("hubspot_contract_terms"), gp.get("hubspot_list_size"))
    arr = float(gp["hubspot_contracted_arr"]) if gp.get("hubspot_contracted_arr") else (float(svc["acv"]) if pd.notna(svc.get("acv")) and svc["acv"] > 0 else None)
    start = pd.Timestamp(gp["hubspot_contract_start"]) if gp.get("hubspot_contract_start") else (svc["Contract Start Date _d"] if pd.notna(svc["Contract Start Date _d"]) else None)   # Atlas's date first: one date for both parts of Atlas
    out = {"base": base, "baseSrc": src, "gap": src != "contract" and src != "line item", "now": now, "arr": arr, "start": start.strftime("%Y-%m-%d") if start is not None else None,
           "tierBase": tier_of(base, tiers), "tierNow": tier_of(now, tiers), "status": "unknown", "pct": None, "diff": None, "from": None, "uplift": None}
    if not base or not now or out["gap"]:
        return out
    pct = (now - base) / base * 100
    out.update({"diff": now - base, "pct": round(pct, 1), "tierMoved": out["tierBase"] != out["tierNow"]})
    plan = "SAR only" if svc["Commercial Model"] == "eMR+ SAR Only" else "All reports"
    a, b = sub_cost(now, gp["_settings"], plan, exact=True), sub_cost(base, gp["_settings"], plan, exact=True)
    out["rate"] = list_rate(a, b, base, now, arr)
    if pct < prm["pct"]:
        out["status"] = "under"
        return out
    frm = (start + pd.DateOffset(months=prm["months"])) if start is not None else None
    out["from"] = frm.strftime("%Y-%m-%d") if frm is not None else None
    out["status"] = "due" if frm is None or frm <= pd.Timestamp(today) else "waiting"
    out["uplift"] = half_up((a - b) * 12) if a is not None and b is not None else None
    out["pumUp"], out["rateUsed"], out["rateDefault"] = pum_equivalent(out["uplift"], out["rate"], "sar" if svc["Commercial Model"] == "eMR+ SAR Only" else "all")
    return out


def build(cur, atlas, tiers, settings, today, names):
    """{"params", "rows": the customers over the threshold, "counts", "gaps": [(service id, name, detail)], "by": {code: review}}"""
    prm = params(settings)
    by, rows, gaps, n = {}, [], [], 0
    for code, svc in cur.items():
        gp = atlas.get(code)
        if gp is not None:
            gp = dict(gp, _settings=settings)
        r = review(svc, gp, tiers, today, prm)
        if r is None:
            continue
        n += 1
        by[code] = r
        nm = names.get(code, code)
        if r["gap"]:
            gaps.append((svc["Service ID"], nm, "No contracted list size on the won deal or its line item" + (f" (the company's list size, {r['base']:,}, is used)" if r["base"] else ""), 1, "Service", 2))
        if r["status"] in ("due", "waiting"):
            rows.append({"n": nm, "c": code, "m": svc["Commercial Model"], "st": svc["stage"], "csm": svc.get("CSM Sentiment") if svc.get("CSM Sentiment") not in (NV, "") else None,
                         "base": r["base"], "tb": r["tierBase"], "now": r["now"], "tn": r["tierNow"], "diff": r["diff"], "pct": r["pct"], "moved": bool(r.get("tierMoved")),
                         "arr": r["arr"], "uplift": r["uplift"], "pumUp": r["pumUp"], "rate": r["rateUsed"], "rateDefault": r["rateDefault"], "start": r["start"], "from": r["from"], "status": r["status"],
                         "renewal": svc["Contract Renewal Date _d"].strftime("%Y-%m-%d") if pd.notna(svc["Contract Renewal Date _d"]) else None,
                         "notice": svc["Cancellation Notice Date _d"].strftime("%Y-%m-%d") if pd.notna(svc["Cancellation Notice Date _d"]) else None})
    unassessed = []   # subscription customers in Atlas that the review could not use, with the reason
    for code, a in atlas.items():
        if code in by or a.get("hubspot_commercial_model") not in ATLAS_MODELS:
            continue
        svc = cur.get(code)
        why = "No Service for this practice code in HubSpot" if svc is None else f"Its current HubSpot Service is {svc['Commercial Model']} ({svc['stage']})"
        unassessed.append({"c": code, "n": names.get(code) or _names.name_of(code, a.get("practice_name") or code), "why": why})
    rows.sort(key=lambda r: (r["status"] != "due", -(r["uplift"] or 0), r["n"]))
    due = [r for r in rows if r["status"] == "due"]
    counts = {"customers": n, "over": len(rows), "due": len(due), "waiting": len(rows) - len(due), "moved": sum(1 for r in rows if r["moved"]), "gaps": len(gaps), "unassessed": len(unassessed),
              "uplift": half_up(sum(r["uplift"] or 0 for r in rows)), "pumUp": sum(r["pumUp"] or 0 for r in rows), "pumDefault": sum(1 for r in rows if r["rateDefault"] and r["uplift"]), "upliftDue": half_up(sum(r["uplift"] or 0 for r in due)), "arr": half_up(sum(r["arr"] or 0 for r in rows))}
    return {"params": prm, "rows": rows, "counts": counts, "gaps": gaps, "by": by, "unassessed": unassessed}


def offset_overage(d, settings, rows):
    """The fees counted twice in the offset totals: a report deal (or credit note) linked to two practices of the list counts in each practice's own row (correct there), but the totals must
    count it once. `rows` are the offset rows ({'c': code, 'start': 'D Mon YYYY'}); a deal counts for a practice when it was created on or after that practice's contract start.
    Returns the amount to take off the total fees (and the total surplus)."""
    import pandas as pd

    from .figures import credit_notes, reports
    start = {r["c"]: pd.to_datetime(r.get("start"), errors="coerce") for r in rows}
    start = {c: s for c, s in start.items() if pd.notna(s)}
    if len(start) < 2:
        return 0.0
    x = d[d["practice"].isin(start)]
    rep, cn = reports(x), credit_notes(x, settings)
    over = 0.0
    for part, keep in ((rep, lambda a: a >= 0), (cn, lambda a: a < 0)):
        if not len(part):
            continue
        part = part[pd.Series([bool(created >= start[pr]) for created, pr in zip(part["created"], part["practice"])], index=part.index)]
        part = part.drop_duplicates(["Deal ID", "practice"])
        per = part.groupby("Deal ID")["practice"].nunique()
        for deal, k in per[per > 1].items():
            amt = part.loc[part["Deal ID"] == deal, "amount"].iloc[0]
            if pd.notna(amt) and keep(amt):
                over += float(amt) * (k - 1)
    return round(over, 2)


def offset(profiles, prm, atlas=None, overage=0.0):
    """Practices whose report fees have covered 100% or more of the subscription since go-live, in priority tiers (1 at `off1`% and above, 2 from `off2`%, 3 from 100%).
    `profiles` are the practice profiles (their 'cover' block holds the figures); `atlas` the Atlas rows by ODS code, for patients under management (the NHS list size, the signed size when the
    list is unknown) and the price per patient (the contract's net rate, else ACV over patients). The extra ACV is the ACV times the uplift % set for the priority group.
    Returns {"rows", "counts", "params"}."""
    rows = []
    atlas = atlas or {}
    for p in profiles:
        cv = p.get("cover") if isinstance(p.get("cover"), dict) else None
        if not cv or cv.get("since") is None or cv["since"] < 100:
            continue
        tier = 1 if cv["since"] >= prm["off1"] else 2 if cv["since"] >= prm["off2"] else 3
        a = atlas.get(p["code"]) or {}
        pum = float(a["total_patients"]) if a.get("total_patients") and float(a["total_patients"]) > 0 else float(a.get("hubspot_signed_size") or 0)
        net = (a.get("hubspot_contract_terms") or {}).get("net_rate") if isinstance(a.get("hubspot_contract_terms"), dict) else None
        acv = p.get("acv")
        price, src = (round(float(net), 4), "contract") if net else ((round(acv / 12 / pum, 4), "ACV") if acv and pum else (None, None))
        up = round((acv or 0) * prm.get(f"up{tier}", 0) / 100, 2)
        pum_up, rate_used, rate_dflt = pum_equivalent(up, price)
        rows.append({"n": p["name"], "c": p["code"], "m": p.get("key"), "mrr": cv.get("mrr"), "acv": p.get("acv"), "since": cv["since"], "last": cv.get("oct"), "pace": cv.get("yearPace"),
                     "fees": cv.get("sinceFees"), "cost": cv.get("sinceCost"), "surplus": round((cv.get("sinceFees") or 0) - (cv.get("sinceCost") or 0), 2), "days": cv.get("sinceDays"),
                     "pum": half_up(pum) if pum else None, "price": price, "priceSrc": src, "upPct": prm.get(f"up{tier}", 0), "uplift": up, "pumUp": pum_up, "rate": rate_used, "rateDefault": rate_dflt, "tier": tier, "start": p.get("start"), "renewal": p.get("renewal"), "notice": p.get("notice"), "csm": p.get("sent")})
    rows.sort(key=lambda r: (r["tier"], -r["since"], r["n"]))
    t = lambda n: sum(1 for r in rows if r["tier"] == n)   # noqa: E731
    return {"rows": rows, "counts": {"over": len(rows), "t1": t(1), "t2": t(2), "t3": t(3), "uplift": half_up(sum(r["uplift"] for r in rows)), "pumUp": sum(r["pumUp"] or 0 for r in rows), "pumDefault": sum(1 for r in rows if r["rateDefault"] and r["uplift"]),
                                  "surplus": half_up(sum(r["surplus"] for r in rows) - overage), "fees": half_up(sum(r["fees"] or 0 for r in rows) - overage)},   # totals count each deal once
            "params": {k: prm[k] for k in ("off1", "off2", "up1", "up2", "up3")}}


def fee_block(profile, prm, offset_row):
    """The fee offset figures a practice's profile shows: share of the subscription covered since go-live, the fees and the cost, its priority group and the fee uplift proposed, and the PuM equivalent."""
    cv = profile.get("cover") if isinstance(profile.get("cover"), dict) else None
    if not cv or cv.get("since") is None:
        return None
    out = {"since": cv["since"], "fees": cv.get("sinceFees"), "cost": cv.get("sinceCost"), "off1": prm["off1"], "off2": prm["off2"], "tier": None}
    if offset_row:
        out.update({"tier": offset_row["tier"], "upPct": offset_row["upPct"], "uplift": offset_row["uplift"], "pumUp": offset_row["pumUp"], "rate": offset_row["rate"], "rateDefault": offset_row["rateDefault"]})
    return out
