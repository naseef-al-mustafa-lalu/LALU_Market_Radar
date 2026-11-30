"""Snapshot records -> the pull files the build reads, in the layout of HubSpot's SQL tool: a JSON envelope of rows whose properties hold the raw value plus a `_iso` form for dates and a `_formatted` form (the label) for
options, pipelines, stages and owners. Writing exactly that layout lets every validated build rule run unchanged on API data. Counts only in logs: rows carry names and ids (as the pulls always did) and are never printed."""
import json
import re
from datetime import datetime, timezone

ISO_DT = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]00:00)$")
ESCAPED = ("dealname", "hs_lead_name", "firstname", "lastname", "company")
ISO_D = re.compile(r"^\d{4}-\d\d-\d\d$")


def _ms(v):
    s = str(v).replace("Z", "+00:00")
    return int(datetime.fromisoformat(s).astimezone(timezone.utc).timestamp() * 1000)


def _iso(ms):
    """ISO time in UTC with milliseconds, and no fraction at all when it is a whole second (as the tool writes it)."""
    base = datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    return base + ("Z" if ms % 1000 == 0 else ".%03dZ" % (ms % 1000))


def tool_props(props, record_id, labels=None, wanted=()):
    """One record's properties as the SQL tool returns them. Strings are trimmed (the API keeps trailing spaces the tool dropped); date-times become milliseconds with a `_iso` twin; date-only values become midnight UTC
    in milliseconds with a `_iso` twin; `labels` ({property: {value: label}}) add the `_formatted` label; every property in `wanted` that has no value is an empty string, as the tool returns it."""
    out = {"hs_object_id": str(record_id)}
    for k, v in props.items():
        if k == "_assoc" or v in (None, ""):
            continue
        if isinstance(v, str):
            v = v.strip()
            if k in ESCAPED:
                v = v.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")   # the tool HTML-escapes name text; the build unescapes it
        if isinstance(v, str) and ISO_DT.match(v):
            ms = _ms(v)
            out[k], out[k + "_iso"] = str(ms), _iso(ms)
        elif isinstance(v, str) and ISO_D.match(v):
            ms = _ms(v + "T00:00:00Z")
            out[k], out[k + "_iso"] = str(ms), v + "T00:00:00Z"
        else:
            out[k] = v
    for k, m in (labels or {}).items():
        if out.get(k) in m:
            out[k + "_formatted"] = m[out[k]]
    for k in wanted:
        out.setdefault(k, "")
    return out


def envelope(object_type, rows):
    """The saved-result file: [{'text': '{"results":[{"content": "<row json>"}]}', 'type': 'text'}] (what leads.load reads)."""
    results = [{"content": json.dumps({"objectTypeId": object_type, "properties": r})} for r in rows]
    return [{"text": json.dumps({"results": results}), "type": "text"}]


def write_rows(path, object_type, records, labels=None, keep=None, wanted=()):
    """records: {id: props}. keep: a filter on the properties. Rows are in id order. Returns how many were written."""
    rows = [tool_props(p, i, labels, wanted) for i, p in sorted(records.items(), key=lambda x: int(x[0])) if keep is None or keep(p)]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(envelope(object_type, rows), f)
    return len(rows)
