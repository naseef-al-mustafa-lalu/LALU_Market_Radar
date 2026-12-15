"""HubSpot marketing events -> the `act_events` dataset: the events that carry an event_slug (the campaign code, the same value as Lead Source Detail 2 on their leads and deals) and the Contrast webinars.
Atlas pulls these itself; nothing here comes from monday.

A webinar session is a marketing event whose source detail is "Contrast webinars". It has no event_slug: its code is the last path segment of its URL (https://watch.getcontrast.io/register/<slug>), which
equals the code on its leads. Its series is its name without a leading "Copy of ". Several events can share one URL: their registrations and attendance are added together."""
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

WEBINAR_SOURCE = "Contrast webinars"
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
        if att:   # HubSpot has no attendance for an event until it is recorded (an upcoming one reads 0): left out, so the page shows a dash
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


def _row(e):
    """One event of HubSpot's Marketing Events API as the property-style row build() reads. The source detail is the app that created it ("Contrast webinars"); event_slug and event_series are custom properties;
    registrants is HubSpot's registrations count (the cancelled ones included)."""
    cp = {c.get("name"): c.get("value") for c in e.get("customProperties") or []}
    return {"event_slug": cp.get("event_slug"), "event_series": cp.get("event_series"), "hs_event_name": e.get("eventName"), "hs_event_url": e.get("eventUrl"), "hs_object_source_detail_1": (e.get("appInfo") or {}).get("name"),
            "hs_start_datetime": e.get("startDateTime"), "hs_end_datetime": e.get("endDateTime"), "hs_registrations": e.get("registrants"), "hs_cancellations": e.get("cancellations"), "hs_attendees": e.get("attendees")}


def fetch(hub):
    """Every marketing event (pages of 100). HubSpot's CRM search does not support this object; its Marketing Events API does (scope crm.objects.marketing_events.read)."""
    rows, after = [], None
    while True:
        d = hub.call("GET", "/marketing/v3/marketing-events/", params={"limit": 100, **({"after": after} if after else {})})
        rows += [_row(e) for e in d.get("results") or []]
        after = ((d.get("paging") or {}).get("next") or {}).get("after")
        if not after:
            return rows


def dataset(hub):
    """(payload, None), or (None, reason) when HubSpot cannot be read, so the sync carries on with the last published copy. The reason carries HubSpot's status and message."""
    try:
        return build(fetch(hub)), None
    except Exception as e:   # an extra pull: its failure must not stop the rest of the sync
        return None, "act_events not refreshed: %s" % str(e)[:200]   # HubSpot's status and message (no token or record is in it): the reason has to be readable
