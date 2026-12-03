"""Fakes for the Customer Success sync tests: a HubSpot API (both portals) built from plain records, and an in-memory Supabase REST client."""
import json
from datetime import datetime, timezone


class FakeRest:
    """The few PostgREST calls the sync makes (select_all, upsert, insert, patch, rpc, delete_in) on in-memory tables."""

    def __init__(self, tables=None):
        self.t = {k: list(v) for k, v in (tables or {}).items()}
        self.seq = 0

    def _match(self, row, params):
        for k, v in (params or {}).items():
            op, _, val = v.partition(".")
            if op == "eq" and str(row.get(k)) != val:
                return False
            if op == "in" and str(row.get(k)) not in [x.strip('"') for x in val.strip("()").split(",")]:
                return False
        return True

    def select_all(self, table, columns="*", order="id", params=None, page=1000):
        rows = [r for r in self.t.get(table, []) if self._match(r, params)]
        cols = None if columns == "*" else [c.strip() for c in columns.split(",")]

        def pick(r, c):   # PostgREST column forms: name, alias:props->>key, alias:props->k1->k2
            if ":" not in c:
                return c, r.get(c)
            alias, expr = c.split(":", 1)
            path = expr.replace("->>", "->").split("->")
            v = r.get(path[0])
            for k in path[1:]:
                v = v.get(k) if isinstance(v, dict) else None
            return alias, v
        return [json.loads(json.dumps(dict(pick(r, c) for c in cols) if cols else r)) for r in sorted(rows, key=lambda r: str(r.get(order.split(".")[0])))]

    def select_keyset(self, table, columns="id", key="id", params=None, page=1000):
        return self.select_all(table, columns, order=key, params=params, page=page)   # same rows, same order; the paging itself is tested on the real client (test_keyset.py)

    def upsert(self, table, rows, on_conflict, batch=500):
        keys = on_conflict.split(",")
        tb = self.t.setdefault(table, [])
        idx = {tuple(str(r.get(k)) for k in keys): i for i, r in enumerate(tb)}
        for r in rows:
            k = tuple(str(r.get(x)) for x in keys)
            r = json.loads(json.dumps(r))
            if k in idx:
                tb[idx[k]].update(r)
            else:
                idx[k] = len(tb)
                tb.append(r)

    def insert(self, table, rows, batch=500, returning=False):
        out = []
        for r in rows:
            self.seq += 1
            r = dict(r, id=self.seq, started_at=datetime.now(timezone.utc).isoformat())
            self.t.setdefault(table, []).append(r)
            out.append(r)
        return out if returning else []

    def patch(self, table, filters, values):
        for r in self.t.get(table, []):
            if self._match(r, filters):
                r.update(values)

    def delete_in(self, table, column, values, chunk=200, extra=None):
        vals = {str(v).strip('"') for v in values}
        self.t[table] = [r for r in self.t.get(table, []) if not (str(r.get(column)) in vals and self._match(r, extra))]

    def rpc(self, name, args=None):
        if name == "dashboard_sync_mode":
            st = [r for r in self.t.get("dashboard_sync_state", []) if r["dashboard"] == args["p_dashboard"]]
            return "changes" if st and st[0].get("last_full_at") and any(r["dashboard"] == args["p_dashboard"] for r in self.t.get("dashboard_sync_snapshot", [])) else "full"
        if name == "dashboard_sync_prune":
            for r in self.t.get("dashboard_sync_state", []):
                if r["dashboard"] == args["p_dashboard"]:
                    r["last_full_at"] = datetime.now(timezone.utc).isoformat()
            return 0
        raise KeyError(name)


class FakeHub:
    """HubSpot's read API for the objects the CS sync uses. objects: {object type: {id: {'properties': {...}, 'assoc': {to: [ids]}}}};
    props: {object type: [{'name','label','options'}]}; pipelines: {object type: [{'id','label','stages': [{'id','label'}]}]}."""

    def __init__(self, objects, props, pipelines, portal, owners=None):
        self.o, self.p, self.pl, self.portal, self.own = objects, props, pipelines, portal, owners or []
        self.calls, self.log = 0, []

    def _num(self, v):
        try:
            return float(v)
        except (TypeError, ValueError):
            if isinstance(v, str) and "T" in v:
                return datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp() * 1000
            return None

    def _ok(self, rec, f):
        v = rec["properties"].get(f["propertyName"])
        op = f["operator"]
        if op == "HAS_PROPERTY":
            return v not in (None, "")
        if op == "EQ":
            return str(v) == str(f["value"])
        if op == "IN":
            return str(v) in [str(x) for x in f["values"]]
        x, y = self._num(v), self._num(f["value"])
        if x is None:
            return False
        return x >= y if op == "GTE" else x < y if op == "LT" else False

    def call(self, method, path, **kw):
        self.calls += 1
        self.log.append((method, path, kw))
        parts = path.strip("/").split("/")
        if path == "/account-info/v3/details":
            return {"portalId": self.portal}
        if path.startswith("/crm/v3/owners"):
            return {"results": self.own}
        if path.startswith("/crm/v3/pipelines/"):
            return {"results": self.pl.get(parts[3], [])}
        if path.startswith("/crm/v3/properties/"):
            defs = self.p.get(parts[3], [])
            if len(parts) > 4:
                d = next((x for x in defs if x["name"] == parts[4]), {"name": parts[4], "label": parts[4], "options": []})
                return d
            return {"results": defs}
        if path.startswith("/crm/v4/associations/"):
            frm, to = parts[3], parts[4]
            res = []
            for i in kw["json"]["inputs"]:
                rec = self.o.get(frm, {}).get(str(i["id"]))
                if rec and rec.get("assoc", {}).get(to):
                    res.append({"from": {"id": str(i["id"])}, "to": [{"toObjectId": t} for t in rec["assoc"][to]]})
            return {"results": res}
        obj = parts[3]
        recs = self.o.get(obj, {})
        if path.endswith("/batch/read"):
            want = kw["json"]["properties"]
            return {"results": [{"id": i["id"], "properties": {k: recs[str(i["id"])]["properties"].get(k) for k in want}} for i in kw["json"]["inputs"] if str(i["id"]) in recs]}
        if path.endswith("/search"):
            b = kw["json"]
            flt = (b.get("filterGroups") or [{}])[0].get("filters", []) if b.get("filterGroups") else []
            hits = [(i, r) for i, r in recs.items() if all(self._ok(r, f) for f in flt)]
            start = int(b.get("after") or 0)
            page = hits[start:start + b.get("limit", 100)]
            nxt = {"paging": {"next": {"after": str(start + len(page))}}} if start + len(page) < len(hits) else {}
            return {"total": len(hits), "results": [{"id": i, "properties": {k: r["properties"].get(k) for k in b.get("properties", [])}} for i, r in page], **nxt}
        if method == "GET":
            params = kw.get("params") or {}
            want = params.get("properties", "").split(",")
            assoc = [a for a in params.get("associations", "").split(",") if a]
            items = sorted(recs.items())
            start = int(params.get("after") or 0)
            page = items[start:start + params.get("limit", 100)]
            nxt = {"paging": {"next": {"after": str(start + len(page))}}} if start + len(page) < len(items) else {}
            return {"results": [{"id": i, "properties": {k: r["properties"].get(k) for k in want}, "associations": {a: {"results": [{"id": x} for x in r.get("assoc", {}).get(a, [])]} for a in assoc if r.get("assoc", {}).get(a)}}
                                for i, r in page], **nxt}
        raise KeyError(path)
