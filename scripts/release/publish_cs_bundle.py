#!/usr/bin/env python3
"""Publish the committed Customer Success dashboard bundle (scripts/release/cs_bundle/_dc.json) to the live `_dc` row of dashboard 'cs'.

Run by the manual workflow "Publish CS bundle" (SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY come from the repository secrets, read from the environment only and never printed):

    python scripts/release/publish_cs_bundle.py                                  # dry run: checks the bundle and compares it with the live row; writes nothing
    python scripts/release/publish_cs_bundle.py --publish                        # backs up the live `_dc` row to a protected kv_state row, publishes, then reads it back and verifies it
    python scripts/release/publish_cs_bundle.py --publish --dashboard cs_shadow  # the preview copy: no backup (a preview is rebuilt, not restored)

The bundle is the pages without data (built by tools/build_cs_dashboard.py from the design; its no-figures check ran when it was built). Before anything is written this script
refuses a bundle that is not a dict of pages, that holds data or contact details. Only counts and names of keys are printed."""
import datetime
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
BUNDLE = ROOT / "scripts" / "release" / "cs_bundle" / "_dc.json"


def check_bundle(b):
    """Why this bundle must not be published, or None."""
    if not isinstance(b, dict) or not isinstance(b.get("pages"), dict) or not b["pages"]:
        return "the bundle is not a dict with pages"
    if b.get("data") != "datasets":
        return "the bundle does not say its data comes from the synced datasets"
    text = json.dumps(b)
    if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text):
        return "the bundle holds an email address"
    if re.search(r"\b0\d{3,4}[ -]?\d{6,7}\b", text):
        return "the bundle holds a phone number"
    for name, page in b["pages"].items():
        if not isinstance(page, dict) or not ("tpl" in page or "script" in page):
            return f"page {name} has neither a template nor a script"
    return None


def run(rest, bundle, publish, now=None, dashboard="cs"):
    """-> (ok, lines). Writes only when publish is true."""
    out = []
    why = check_bundle(bundle)
    if why:
        return False, ["STOPPED, nothing was written: " + why]
    live = rest.select_all("dashboard_datasets", "name,version,payload", order="name", params={"dashboard": f"eq.{dashboard}", "name": "eq._dc"})
    if not live and dashboard == "cs":
        return False, ["STOPPED, nothing was written: there is no live _dc row to back up"]
    old = live[0] if live else {"version": 0, "payload": {}}
    out.append(f"{dashboard} _dc: version {old['version']}, {len(json.dumps(old['payload'])):,} bytes, {len(old['payload'].get('pages', {}))} pages")
    out.append(f"committed bundle: {len(json.dumps(bundle)):,} bytes, {len(bundle['pages'])} pages")
    out.append("the committed bundle is " + ("identical to the live one" if old["payload"] == bundle else "different from the live one"))
    if not publish:
        out.append("DRY RUN: nothing was written. Run the workflow again with publish = publish to publish.")
        return True, out
    if dashboard == "cs":
        stamp = (now or datetime.datetime.now(datetime.timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
        key = f"cs_backup_{stamp}_dc"
        rest.upsert("kv_state", [{"key": key, "value": {"version": old["version"], "payload": old["payload"]}}], "key")
        rest.rpc("protect_kv", {"p_key": key, "p_reason": "live Customer Success bundle before a release", "p_by": "Publish CS bundle workflow"})
        back = rest.select_all("kv_state", "key,value", order="key", params={"key": f"eq.{key}"})
        if not back or back[0]["value"].get("payload") != old["payload"]:
            out.append(f"STOPPED: the backup {key} could not be read back, so nothing was published")
            return False, out
        out.append(f"backup written and protected: {key}")
    rest.upsert("dashboard_datasets", [{"dashboard": dashboard, "name": "_dc", "version": old["version"] + 1, "payload": bundle, "updated_at": (now or datetime.datetime.now(datetime.timezone.utc)).isoformat()}], "dashboard,name")
    after = rest.select_all("dashboard_datasets", "name,version,payload", order="name", params={"dashboard": f"eq.{dashboard}", "name": "eq._dc"})[0]
    ok = after["version"] == old["version"] + 1 and after["payload"] == bundle
    out.append(f"{dashboard} _dc is now version {after['version']}: " + ("matches the committed bundle." if ok else "DOES NOT MATCH THE COMMITTED BUNDLE: restore it from the backup row."))
    return ok, out


def main():
    for name in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY"):
        if not os.environ.get(name):
            sys.exit(f"{name} is not set")
    from src.common import Rest
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    dash = sys.argv[sys.argv.index("--dashboard") + 1] if "--dashboard" in sys.argv else "cs"
    if dash not in ("cs", "cs_shadow"):
        sys.exit("--dashboard must be cs or cs_shadow")
    ok, lines = run(rest, json.loads(BUNDLE.read_text()), "--publish" in sys.argv, dashboard=dash)
    print("\n".join(lines))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
