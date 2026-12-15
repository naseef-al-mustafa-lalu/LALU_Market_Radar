"""HubSpot marketing events -> the `act_events` dataset: every marketing event that carries an event_slug (the campaign code, the same value as Lead Source Detail 2 on its leads and deals),
with its name, series, start and end, registrations (cancellations taken off) and attendance. Atlas pulls these itself; nothing here comes from monday."""
from .dashboard_controls import f, search_rows
from datetime import datetime, timezone

OBJ = "0-54"   # HubSpot's marketing event object
PROPS = ["hs_event_name", "event_slug", "event_series", "hs_start_datetime", "hs_end_datetime", "hs_registrations", "hs_cancellations", "hs_attendees"]
NOTE = ("Marketing events in HubSpot that carry an event_slug (the campaign code). regs = registrations less cancellations (HubSpot's registrations count includes the cancelled ones); att = attendance, left out "
        "when HubSpot has none recorded. Webinar sessions have no slug or series in HubSpot yet, so they do not appear here.")


def _n(v):
    try:
        x = float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None
    return int(x)


def _day(v):
    return str(v)[:10] if v else ""


def build(rows, asof=None):
    """{note, asof, events: [{slug, name, series, start, end, regs, att}]} from the marketing events' properties, oldest first. One event per slug (the most recently created when a slug repeats)."""
    by = {}
    for r in rows:
        slug = (r.get("event_slug") or "").strip()
        if slug:
            by[slug] = r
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
    out.sort(key=lambda e: (e["start"] or "9999", e["slug"]))
    return {"note": NOTE, "asof": asof or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "events": out}


def dataset(hub):
    """(payload, None), or (None, reason) when HubSpot cannot be read, so the sync carries on with the last published copy."""
    try:
        return build(search_rows(hub, OBJ, [[f("event_slug", "HAS_PROPERTY")]], PROPS)), None
    except Exception as e:   # an extra pull: its failure must not stop the rest of the sync
        return None, "act_events not refreshed: %s" % str(e)[:200]   # HubSpot's status and message (no token or record is in it): the reason has to be readable
