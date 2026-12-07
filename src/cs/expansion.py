"""Expansion review (Customer Success): subscription customers whose NHS list has grown well past the size they signed for.

The figures come from the same fields Atlas holds for the practice, so both parts of Atlas read one number:
- size signed for: the won deal's Contracted Patient List Size, else its Lalu Care line item quantity, else the company's list size (the order Atlas uses);
- size now: the NHS ODS list size (the source of truth, kept in HubSpot by the Atlas sync);
- tier: the practice tiers of the pricing settings (a size's tier is the first tier whose threshold it reaches);
- contracted value: Atlas's contracted ARR for the practice;
- the review can be raised from the contract start date plus the waiting months (settings: Expansion review, default 5% and 3 months)."""
import pandas as pd

from .rules import ENDED, NV, PILOT, half_up, sub_cost

DEFAULTS = {"pct": 5, "months": 3}
MODELS = ("eMR+ Subscription", "eMR+ SAR Only")
GAP = "Customer with no contracted list size"


def params(settings):
    e = (settings or {}).get("expand") or {}
    return {"pct": float(e.get("pct", DEFAULTS["pct"])), "months": int(e.get("months", DEFAULTS["months"]))}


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
    if pct < prm["pct"]:
        out["status"] = "under"
        return out
    frm = (start + pd.DateOffset(months=prm["months"])) if start is not None else None
    out["from"] = frm.strftime("%Y-%m-%d") if frm is not None else None
    out["status"] = "due" if frm is None or frm <= pd.Timestamp(today) else "waiting"
    plan = "SAR only" if svc["Commercial Model"] == "eMR+ SAR Only" else "All reports"
    a, b = sub_cost(now, gp["_settings"], plan, exact=True), sub_cost(base, gp["_settings"], plan, exact=True)
    out["uplift"] = half_up((a - b) * 12) if a is not None and b is not None else None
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
                         "arr": r["arr"], "uplift": r["uplift"], "start": r["start"], "from": r["from"], "status": r["status"],
                         "renewal": svc["Contract Renewal Date _d"].strftime("%Y-%m-%d") if pd.notna(svc["Contract Renewal Date _d"]) else None,
                         "notice": svc["Cancellation Notice Date _d"].strftime("%Y-%m-%d") if pd.notna(svc["Cancellation Notice Date _d"]) else None})
    rows.sort(key=lambda r: (r["status"] != "due", -(r["uplift"] or 0), r["n"]))
    due = [r for r in rows if r["status"] == "due"]
    counts = {"customers": n, "over": len(rows), "due": len(due), "waiting": len(rows) - len(due), "moved": sum(1 for r in rows if r["moved"]), "gaps": len(gaps),
              "uplift": half_up(sum(r["uplift"] or 0 for r in rows)), "upliftDue": half_up(sum(r["uplift"] or 0 for r in due)), "arr": half_up(sum(r["arr"] or 0 for r in rows))}
    return {"params": prm, "rows": rows, "counts": counts, "gaps": gaps, "by": by}
