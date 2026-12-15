"""HubSpot marketing events -> the `act_events` dataset: the events that carry an event_slug (the campaign code, the same value as Lead Source Detail 2 on their leads and deals) and the Contrast webinars.
Atlas pulls these itself; nothing here comes from monday.

A webinar session is a marketing event whose source detail is "Contrast webinars". It has no event_slug: its code is the last path segment of its URL (https://watch.getcontrast.io/register/<slug>), which
equals the code on its leads. Its series is its name without a leading "Copy of ". Several events can share one URL: their registrations and attendance are added together."""
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

from .dashboard_controls import f, search_rows

OBJ = "0-54"   # HubSpot's marketing event object
WEBINAR_SOURCE = "Contrast webinars"
PROPS = ["hs_event_name", "event_slug", "event_series", "hs_event_url", "hs_object_source_detail_1", "hs_start_datetime", "hs_end_datetime", "hs_registrations", "hs_cancellations", "hs_attendees"]
NOTE = ("Marketing events in HubSpot: those with an event_slug (the campaign code) and the Contrast webinars (code = the last part of the event's URL, series = its name without a leading \"Copy of\"; web = 1). "
        "regs = registrations less cancellations (HubSpot's registrations count includes the cancelled ones); att = attendance, left out when HubSpot has none recorded. Events that share a code are added together.")


def _n(v):
    try:
        x = float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None
    return int(x)


def _day(v):
    return str(v)[:10] if v else ""


def url_slug(url):
    """The code in a webinar's URL: its last path segment."""
    return urlparse(str(url or "")).path.rstrip("/").rsplit("/", 1)[-1].strip()


def series_name(name):
    return re.sub(r"^\s*copy of\s+", "", str(name or ""), flags=re.I).strip()


def build(rows, asof=None):
    """{note, asof, events: [{slug, name, series, start, end, regs, att, web?}]} oldest first. One entry per code: an event with an event_slug (the last one when a slug repeats), and a webinar code
    with the registrations and attendance of every webinar event that shares it added together."""
    by, web = {}, {}
    for r in rows:
        slug = (r.get("event_slug") or "").strip()
        if slug:
            by[slug] = r
        elif (r.get("hs_object_source_detail_1") or "").strip() == WEBINAR_SOURCE and url_slug(r.get("hs_event_url")):
            web.setdefault(url_slug(r.get("hs_event_url")), []).append(r)
    out = []
    for slug, r in by.items():
        e = {"slug": slug, "name": (r.get("hs_event_name") or "").strip() or slug, "series": (r.get("event_series") or "").strip(), "start": _day(r.get("hs_start_datetime")), "end": _day(r.get("hs_end_datetime"))}
        reg = _n(r.get("hs_registrations"))
        if reg is not None:
            e["regs"] = max(reg - (_n(r.get("hs_cancellations")) or 0), 0)
        att = _n(r.get("hs_attendees"))
        if att is not None:
            e["att"] = att
        out.append(e)
    for slug, rs in web.items():
        regs = [max((_n(r.get("hs_registrations")) or 0) - (_n(r.get("hs_cancellations")) or 0), 0) for r in rs]
        atts = [_n(r.get("hs_attendees")) for r in rs if _n(r.get("hs_attendees")) is not None]
        starts, ends = [_day(r.get("hs_start_datetime")) for r in rs if r.get("hs_start_datetime")], [_day(r.get("hs_end_datetime")) for r in rs if r.get("hs_end_datetime")]
        name = series_name(sorted(rs, key=lambda r: str(r.get("hs_start_datetime") or ""))[-1].get("hs_event_name"))
        e = {"slug": slug, "name": name or slug, "series": name or slug, "start": min(starts) if starts else "", "end": max(ends) if ends else "", "regs": sum(regs), "att": sum(atts) if atts else 0, "web": 1}
        out.append(e)
    out.sort(key=lambda e: (e["start"] or "9999", e["slug"]))
    return {"note": NOTE, "asof": asof or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "events": out}


def dataset(hub):
    """(payload, None), or (None, reason) when HubSpot cannot be read, so the sync carries on with the last published copy. The reason carries HubSpot's status and message."""
    try:
        return build(search_rows(hub, OBJ, [[f("event_slug", "HAS_PROPERTY")], [f("hs_object_source_detail_1", "EQ", WEBINAR_SOURCE)]], PROPS)), None
    except Exception as e:   # an extra pull: its failure must not stop the rest of the sync
        return None, "act_events not refreshed: %s" % str(e)[:200]   # HubSpot's status and message (no token or record is in it): the reason has to be readable


def probe(hub):
    """[(label, outcome)] from HubSpot's Marketing Events API: how many events, how they are tagged, which custom properties they carry, and the counts of two spot-check events (numbers only, never a name)."""
    import collections
    out, rows, after = [], [], None
    try:
        while True:
            d = hub.call("GET", "/marketing/v3/marketing-events/", params={"limit": 100, **({"after": after} if after else {})})
            rows += d.get("results") or []
            after = ((d.get("paging") or {}).get("next") or {}).get("after")
            if not after:
                break
    except Exception as e:
        return [("list", str(e)[:260])]
    cp = lambda r: {c.get("name"): c.get("value") for c in r.get("customProperties") or []}   # noqa: E731
    out.append(("events", str(len(rows))))
    out.append(("by app and type", str(collections.Counter(((r.get("appInfo") or {}).get("name"), r.get("eventType")) for r in rows).most_common(8))))
    out.append(("custom property names", str(sorted({k for r in rows for k in cp(r)}))))
    out.append(("with event_slug", str(sum(1 for r in rows if cp(r).get("event_slug")))))
    out.append(("url hosts", str(collections.Counter(__import__("urllib.parse").parse.urlparse(r.get("eventUrl") or "").netloc for r in rows).most_common(5))))
    out.append(("source-like values", str(collections.Counter(str(cp(r).get(k)) for r in rows for k in cp(r) if "source" in k.lower()).most_common(6))))
    for i, slug in enumerate(("best-practice-birmingham-2026-10", "best-practice-birmingham-2025-10")):
        for r in rows:
            if cp(r).get("event_slug") == slug:
                out.append(("spot %d" % (i + 1), "registrants=%s attendees=%s cancellations=%s noShows=%s" % (r.get("registrants"), r.get("attendees"), r.get("cancellations"), r.get("noShows"))))
    return out
