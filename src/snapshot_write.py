"""Writing the sync's snapshot rows without rewriting the ones that have not changed.

A full sync reads every record again and used to write every row back, whether or not anything had changed: tens of thousands of row updates each run, which is most of the project's disk IO.
Each row now carries a hash of its stored properties (props_md5); a row whose stored hash equals the new one is not written. The hash covers the whole stored record, associations included, so a change in
what a record is linked to is still written (HubSpot does not always move a record's modified date when an association changes). A row with no stored hash (the first run after the column was added)
is written once and gets one. Rows that HubSpot no longer lists are removed by id, as before, so skipping rows cannot make a live row look gone."""
import hashlib
import json


def props_md5(props):
    return hashlib.md5(json.dumps(props, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def changed_only(rest, dashboard, kind, rows):
    """rows: [{'id', 'props', ...}] -> those to write, each with props_md5. A rest without select_in (a test double) writes everything."""
    for r in rows:
        r["props_md5"] = props_md5(r["props"])
    look = getattr(rest, "select_in", None)
    if not rows or look is None:
        return rows
    stored = {r["id"]: r.get("props_md5") for r in look("dashboard_sync_snapshot", "id,props_md5", "id", [r["id"] for r in rows], params={"dashboard": f"eq.{dashboard}", "kind": f"eq.{kind}"})}
    return [r for r in rows if stored.get(r["id"]) != r["props_md5"]]
