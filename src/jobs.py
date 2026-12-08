"""NHS Jobs vacancy feed -> 'hiring for reports / records' signal.

The public search_xml feed lists every live NHS Jobs advert (limit=100 per page). Employers are identified by their NHS Jobs
employer code (the prefix of the advert reference, e.g. A0095-26-0006). We keep primary-care employers, link each employer code to
a practice or network ONCE (by postcode and name, see candidates_for and matching.py: exact, or similar with a single candidate; otherwise it waits in a
review list), and raise a signal for adverts whose TITLE matches a role we sell into. Anything uncertain is left for a person.
"""
import re
import time
from datetime import date, timedelta
from xml.etree import ElementTree as ET

import requests

from . import matching

FEED = "https://www.jobs.nhs.uk/api/v1/search_xml"
HEADERS = {"User-Agent": "LaluMarketRadar/1.0 (+daily read of the public NHS Jobs feed)"}
MIN_EXPECTED = 3000          # a healthy scan returns >10,000; fewer means the feed misbehaved
SIGNAL_WINDOW_DAYS = 7       # only adverts this recent raise a signal (older ones load silently)

ROLES = [
    ("subject access / SAR", r"subject access|\bsars?\b"),
    ("medico-legal / reports", r"medico.?legal|medical reports?|insurance reports?|reports? (?:administrator|clerk|coordinator|officer)"),
    ("medical secretary", r"medical secretary|medical secretaries|\bmed(?:ical)? sec\b"),
    ("records / summarising", r"summaris|medical records?|health records?|records? (?:clerk|officer|administrator|manager|assistant)|lloyd george|notes summar"),
    ("workflow / document management", r"workflow|document (?:management|handler|administrator)|correspondence"),
    ("information governance", r"information governance|data protection|\bdpo\b"),
    ("digital transformation", r"digital (?:transformation|transition|lead|manager|programme|project|officer|innovation|change|health|clinical|systems?|facilitator|champion)|digital (?:and|&) data|data (?:and|&) digital"
                               r"|transformation (?:lead|manager|programme|project|officer|facilitator)|(?:clinical|health|primary care|practice) (?:systems?|informatics)|informatics|\bit (?:lead|manager|project|facilitator|systems?)|\bgp it\b|systems? (?:lead|manager|administrator)"),
]
DIGITAL_ROLE = "digital transformation"     # raises the same signal with its own next step: the practice is investing in digital change, not hiring for records work
ROLE_RES = [(label, re.compile(rx, re.I)) for label, rx in ROLES]
NETWORK_NAME = re.compile(r"\bpcn\b|primary care network|gp federation|federated gps|gp network|gp collaborative|gp alliance|general practice (?:network|federation)", re.I)
PRIMARY_NAME = re.compile(r"surgery|surgeries|medical (?:centre|center|practice|group|partnership)|health (?:centre|center)|doctors|\bgp\b|family practice|group practice|primary care", re.I)
POSTCODE = re.compile(r"([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[A-Z]{2})\s*$")


def norm_postcode(s):
    m = POSTCODE.search((s or "").upper().strip())
    return m.group(1) + m.group(2) if m else None


def norm_name(s):
    s = (s or "").lower().replace("&amp;", "and").replace("&", "and").replace("’", "").replace("'", "")
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(w for w in s.split() if w not in {"the", "ltd", "limited", "llp", "cic"})


def norm_network(s):
    s = norm_name(s).replace("primary care network", "pcn")
    return " ".join(w for w in s.split() if w not in {"nhs"})


def role_of(title):
    for label, rx in ROLE_RES:
        if rx.search(title or ""):
            return label
    return None


def is_primary_employer(code, name):
    """Primary care employers carry an 'A' employer code; PCNs and federations registered as companies use other letters."""
    return (code or "").startswith("A") or bool(NETWORK_NAME.search(name or ""))


def parse_page(xml_text):
    root = ET.fromstring(xml_text)
    total = int(root.findtext("totalResults") or 0)
    out = []
    for v in root.iter("vacancyDetails"):
        ref = (v.findtext("reference") or "").strip()
        out.append({
            "advert_id": (v.findtext("id") or "").strip(), "reference": ref, "employer_code": ref.split("-")[0],
            "employer": (v.findtext("employer") or "").strip(), "title": (v.findtext("title") or "").strip(),
            "post_date": (v.findtext("postDate") or "")[:10] or None, "close_date": (v.findtext("closeDate") or "")[:10] or None,
            "url": (v.findtext("url") or "").strip(), "locations": [(l.text or "").strip() for l in v.iter("location")],
        })
    return total, out


SCAN = {"via": None}     # how the last scan read the feed: "direct" or "supabase"


def proxy_get(supabase_url, key):
    """A requests.get-shaped reader that fetches each feed page through the jobs-feed edge function (Supabase's network, not GitHub's)."""
    def get(url, params=None, headers=None, timeout=90):
        return requests.post(f"{supabase_url.rstrip('/')}/functions/v1/jobs-feed", json={"page": params["page"], "limit": params.get("limit", 100), "sort": params.get("sort")},
                             headers={"Authorization": f"Bearer {key}"}, timeout=timeout)
    return get


def usable(r):
    """A page worth parsing: HTTP 200 with well-formed XML. The feed sometimes answers 200 with an empty body or a block page ("syntax error: line 1, column 0")."""
    if r is None or r.status_code != 200:
        return False
    try:
        ET.fromstring(r.text)
        return True
    except ET.ParseError:
        return False


def fetch_all(get=requests.get, pause=0.5, max_pages=400, fallback=None):
    """Every live advert, newest first. Raises if the scan looks incomplete. A 403 is a block, not a blip: it is not retried, and with a
    fallback reader the scan carries on through that instead."""
    adverts, seen = [], set()
    total = None
    SCAN["via"] = "direct"
    for page in range(1, max_pages + 1):
        r = None
        for attempt in range(3):
            try:
                r = get(FEED, params={"limit": 100, "page": page, "sort": "publicationDateDesc"}, headers=HEADERS, timeout=90)
                if usable(r):
                    break
                if r.status_code == 403:
                    break
            except requests.RequestException:
                r = None
            time.sleep(2 * (attempt + 1))
        if r is not None and (r.status_code == 403 or not usable(r)) and fallback is not None and get is not fallback:
            get, SCAN["via"] = fallback, "supabase"          # blocked: read this and every later page through the edge function
            for attempt in range(3):
                try:
                    r = get(FEED, params={"limit": 100, "page": page, "sort": "publicationDateDesc"}, headers=HEADERS, timeout=90)
                    if usable(r):
                        break
                except requests.RequestException:
                    r = None
                time.sleep(2 * (attempt + 1))
        if not usable(r):
            snippet = re.sub(r"<[^>]+>|\s+", " ", str(getattr(r, "text", "") or ""))[:100].strip()
            via = ", also via Supabase" if SCAN["via"] == "supabase" else ""
            raise RuntimeError(f"NHS Jobs feed failed on page {page}" + (f" (HTTP {r.status_code}{via}{', not XML' if r.status_code == 200 else ''}: {snippet})" if r is not None else ""))
        t, rows = parse_page(r.text)
        total = total or t
        if not rows:
            break
        for a in rows:
            if a["advert_id"] and a["advert_id"] not in seen:
                seen.add(a["advert_id"]); adverts.append(a)
        time.sleep(pause)
    if len(adverts) < MIN_EXPECTED or (total and len(adverts) < 0.9 * total):
        raise RuntimeError(f"NHS Jobs scan incomplete: {len(adverts)} adverts, feed says {total}")
    return adverts, total



def build_pool(practices):
    """Active practices indexed by normalised name and by postcode area, so an employer whose own postcode matches nothing can still be offered likely candidates."""
    by_name, by_area = {}, {}
    for p in practices:
        if p.get("status", "Active") != "Active":
            continue
        by_name.setdefault(norm_name(p["practice_name"]), []).append(p)
        pc = norm_postcode(p.get("postcode"))
        if pc:
            by_area.setdefault(pc[:-3][:4], []).append(p)
    return {"by_name": by_name, "by_area": by_area}


def name_candidates(name, postcodes, pool, limit=6):
    """Suggestions only (never auto-linked): the same name elsewhere, or a practice in the same postcode area sharing a distinctive word."""
    found = {}
    for p in pool["by_name"].get(norm_name(name), []):
        found[p["ods_code"]] = p
    words = set(norm_name(name).split()) - matching.GENERIC
    for pc in postcodes:
        for p in pool["by_area"].get(pc[:-3][:4], []):
            if words & (set(norm_name(p["practice_name"]).split()) - matching.GENERIC):
                found.setdefault(p["ods_code"], p)
    return [{"ods_code": p["ods_code"], "name": p["practice_name"], "postcode": p.get("postcode"), "reason": "similar name"} for p in list(found.values())[:limit]]


def network_by_membership(name, cands, networks):
    """The one PCN the employer is (a PCN's services company, e.g. 'Armley PCN Services Limited' for 'Armley PCN'): its distinctive name words equal the PCN's
    and every practice at the employer's postcodes is in that PCN (the PCN's ODS code is the part after 'ods:' in its source_key)."""
    if not cands:
        return None
    extra = matching.NETWORK_WORDS
    mine = matching.distinct(name, extra)
    hits = [n for n in networks if n.get("kind") == "pcn" and mine and matching.distinct(n["name"], extra) == mine]
    if len(hits) != 1:
        return None
    code = str(hits[0].get("source_key") or "").removeprefix("ods:")
    return hits[0] if code and all(p.get("pcn_code") == code for p in cands.values()) else None


def candidates_for(name, postcodes, by_postcode, networks=None, pool=None):
    """Practices at the employer's postcodes. Returns (status, ods_code or None, candidate list, org_id or None).
    A practice employer is linked when exactly one practice there has the same name, or a similar one (matching.best_name).
    A PCN / federation employer is linked when exactly one network has the same normalised name, or, for a PCN, when its distinctive words equal one PCN's
    and every practice at its postcodes is in that PCN. Anything less certain waits in the review list."""
    cands = {p["ods_code"]: p for pc in postcodes for p in by_postcode.get(pc, [])}
    cand_list = [{"ods_code": p["ods_code"], "name": p["practice_name"], "postcode": p.get("postcode")} for p in cands.values()]
    exact = [p for p in cands.values() if norm_name(p["practice_name"]) == norm_name(name)]
    if len(exact) == 1:
        return "auto", exact[0]["ods_code"], cand_list, None
    if NETWORK_NAME.search(name or ""):
        same = [n for n in (networks or []) if norm_network(n["name"]) == norm_network(name)]
        if len(same) == 1:
            return "auto", None, cand_list, same[0]["id"]
        member = network_by_membership(name, cands, networks or [])
        if member:
            return "auto", None, cand_list, member["id"]
        return "network", None, cand_list, None
    how, hit = matching.best_name([{"name": p["practice_name"], "code": p["ods_code"]} for p in cands.values()], name)
    if hit:
        return "auto", hit["code"], cand_list, None
    if pool and not cand_list:
        cand_list = name_candidates(name, postcodes, pool)
    return "review", None, cand_list, None


def sync(rest, practices, today=None, fetch=fetch_all):
    """Returns stats. `practices` = iterable of gp_practices rows (ods_code, practice_name, postcode, status)."""
    today = today or date.today()
    adverts, total = fetch()
    practices = list(practices)
    pool = build_pool(practices)
    by_postcode = {}
    for p in practices:
        if p.get("status", "Active") == "Active" and p.get("postcode"):
            by_postcode.setdefault(norm_postcode(p["postcode"]) or "", []).append(p)

    # employers (primary care only)
    emp = {}
    for a in adverts:
        if not is_primary_employer(a["employer_code"], a["employer"]):
            continue
        e = emp.setdefault(a["employer_code"], {"employer_code": a["employer_code"], "employer_name": a["employer"], "postcodes": set()})
        e["postcodes"].update(filter(None, (norm_postcode(l) for l in a["locations"])))
    networks = [n for n in rest.select_all("organisations", "id,kind,name,source_key", order="name") if n["kind"] in ("pcn", "federation", "group")]
    existing = {r["employer_code"]: r for r in rest.select_all("job_employers", order="employer_code")}
    now_iso = today.isoformat()
    emp_rows, counts = [], {"auto": 0, "confirmed": 0, "review": 0, "network": 0, "rejected": 0}
    for code, e in emp.items():
        old = existing.get(code)
        keep = old and old["match_status"] in ("confirmed", "rejected")
        status, ods, cands, org = candidates_for(e["employer_name"], e["postcodes"], by_postcode, networks, pool)
        row = {"employer_code": code, "employer_name": e["employer_name"], "postcodes": sorted(e["postcodes"]), "candidates": cands, "last_seen": now_iso}
        if keep:
            row.update(match_status=old["match_status"], ods_code=old["ods_code"], org_id=old.get("org_id"))
        else:
            row.update(match_status=status, ods_code=ods, org_id=org)
        counts[row["match_status"]] += 1
        emp_rows.append(row)
    rest.upsert("job_employers", emp_rows, "employer_code")
    for r in emp_rows:      # an employer that has just become linked by the matcher: file the signals it already raised (a person's confirm does this in link_job_employer)
        if r["match_status"] == "auto" and (existing.get(r["employer_code"]) or {}).get("match_status") not in ("auto", "confirmed"):
            rest.patch("sales_triggers", {"employer_code": f"eq.{r['employer_code']}", "ods_code": "is.null", "org_id": "is.null"},
                       {k: r[k] for k in ("ods_code", "org_id") if r.get(k)})
    linked = lambda r: r["match_status"] in ("auto", "confirmed")
    ods_of = {r["employer_code"]: (r["ods_code"] if linked(r) else None) for r in emp_rows}
    org_of = {r["employer_code"]: (r.get("org_id") if linked(r) else None) for r in emp_rows}

    # role adverts
    rows = []
    for a in adverts:
        if a["employer_code"] not in emp:
            continue
        role = role_of(a["title"])
        if role:
            rows.append({"advert_id": a["advert_id"], "employer_code": a["employer_code"], "ods_code": ods_of.get(a["employer_code"]), "org_id": org_of.get(a["employer_code"]),
                         "reference": a["reference"], "title": a["title"], "matched_role": role, "post_date": a["post_date"],
                         "close_date": a["close_date"], "url": a["url"], "locations": a["locations"], "last_seen": now_iso})
    known = {r["advert_id"]: r["signalled"] for r in rest.select_all("job_adverts", "advert_id,signalled", order="advert_id")}
    cutoff = (today - timedelta(days=SIGNAL_WINDOW_DAYS)).isoformat()
    signals = []
    for r in rows:
        r["signalled"] = known.get(r["advert_id"], False)
        if r["signalled"]:
            continue
        if (r["post_date"] or "") >= cutoff:        # recent: raise it now, wherever it can be filed (practice, network, or the unlinked list)
            sig = {"trigger_type": "JOB_REPORT_ROLE", "headline": f"Hiring: {r['title']}",
                   "description": f"{emp[r['employer_code']]['employer_name']} advertised \"{r['title']}\" ({r['matched_role']}) on NHS Jobs"
                                  f"{', closing ' + r['close_date'] if r['close_date'] else ''}.", "url": r["url"],
                   "action": ("The practice is investing in digital change. A good moment to introduce Lalu's reports and records tooling alongside it." if r["matched_role"] == DIGITAL_ROLE
                              else "The practice is recruiting for work Lalu can take on. Offer to cover reports and records instead of, or while, they hire.")}
            if r["ods_code"]:
                sig["ods_code"] = r["ods_code"]
            elif r["org_id"]:
                sig["org_id"] = r["org_id"]
            else:
                sig["employer_code"] = r["employer_code"]      # unlinked: lives in the feed until you link the employer
            sig["employer_code"] = r["employer_code"]
            signals.append(sig)
        r["signalled"] = True     # older adverts load silently
    rest.upsert("job_adverts", rows, "advert_id")
    if signals:
        keys = {k for s in signals for k in s}      # PostgREST rejects a batch whose rows have different keys (PGRST102), so every row carries every key
        rest.insert("sales_triggers", [{k: s.get(k) for k in keys} for s in signals])
    return {"jobs_scanned": len(adverts), "jobs_feed_total": total, "job_employers": len(emp_rows), "job_employer_status": counts,
            "job_role_adverts": len(rows), "job_signals": len(signals), **({"jobs_via": SCAN["via"]} if SCAN["via"] else {})}
