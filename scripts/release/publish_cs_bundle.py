#!/usr/bin/env python3
"""Publish the Customer Success dashboard bundle (the `_dc` row of dashboard 'cs') in one guarded run.

    python scripts/release/publish_cs_bundle.py <folder with the private design pages>

Reads SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY from the ENVIRONMENT ONLY (never a file or an argument) and never prints them. It:
  1. refuses unless it runs in a git checkout whose dashboards/cs/index.html is unchanged;
  2. builds the bundle into build/cs (tools/build_cs_dashboard.py) and refuses if the build changed dashboards/cs/index.html (it restores the file first);
  3. dry-runs tools/publish_dashboard.py and refuses unless the only dataset it would write is `_dc`;
  4. asks you to type `publish`;
  5. backs up the live `_dc` row to a protected kv_state row `cs_backup_<UTC time>_dc`, publishes, and checks the new version holds exactly what was built.
Nothing is written before the prompt. The design folder and the bundle are private: never commit them."""
import datetime
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
SHELL = "dashboards/cs/index.html"


def run(cmd, **kw):
    return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, **kw)


def stop(msg):
    sys.exit("STOPPED, nothing was written: " + msg)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    design = pathlib.Path(sys.argv[1])
    if not (design / "cs_design_bind.py").exists():
        stop(f"{design} is not the design folder (no cs_design_bind.py in it)")
    for name in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY"):
        if not os.environ.get(name):
            stop(f"{name} is not set in the environment (set it in this terminal only; it is never read from a file or an argument)")
    if run(["git", "rev-parse", "--is-inside-work-tree"]).returncode != 0:
        stop("not run from the repository checkout")
    if run(["git", "diff", "--quiet", "--", SHELL]).returncode != 0:
        stop(f"{SHELL} already has changes; restore it with: git checkout -- {SHELL}")
    out = ROOT / "build" / "cs"
    b = run([sys.executable, "tools/build_cs_dashboard.py", str(design), str(out)])
    if b.returncode != 0:
        stop("the build failed:\n" + (b.stderr or b.stdout)[-1500:])
    if run(["git", "diff", "--quiet", "--", SHELL]).returncode != 0:
        run(["git", "checkout", "--", SHELL])
        stop(f"the build changed {SHELL} (restored). The shell must be committed in a pull request first")
    files = sorted(p.name for p in out.glob("*.json"))
    if files != ["_dc.json"]:
        stop(f"the build folder holds {files}, expected only ['_dc.json']")
    d = run([sys.executable, "tools/publish_dashboard.py", "cs", str(out), "--dry-run"])
    lines = [line.strip() for line in d.stdout.splitlines() if line.strip().startswith("- ")]
    if d.returncode != 0 or [line.split()[1] for line in lines] != ["_dc"]:
        stop("the dry run would write something other than _dc:\n" + d.stdout[-800:])
    from src.common import Rest
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    live = rest.select_all("dashboard_datasets", "name,version,payload", order="name", params={"dashboard": "eq.cs", "name": "eq._dc"})
    if not live:
        stop("there is no live _dc row to back up")
    new = json.loads((out / "_dc.json").read_text())
    print(f"Live _dc is version {live[0]['version']} ({len(json.dumps(live[0]['payload'])):,} bytes). The new bundle is {len(json.dumps(new)):,} bytes. The dry run would write only _dc.")
    if input("Type publish to back up the live _dc row and publish the new one: ").strip() != "publish":
        stop("not confirmed")
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    key = f"cs_backup_{stamp}_dc"
    rest.upsert("kv_state", [{"key": key, "value": {"version": live[0]["version"], "payload": live[0]["payload"]}}], "key")
    rest.rpc("protect_kv", {"p_key": key, "p_reason": "live Customer Success bundle before a release", "p_by": "publish_cs_bundle.py"})
    p = run([sys.executable, "tools/publish_dashboard.py", "cs", str(out)])
    if p.returncode != 0 or "published" not in p.stdout:
        sys.exit(f"PUBLISH FAILED (the backup {key} exists):\n" + (p.stderr or p.stdout)[-800:])
    after = rest.select_all("dashboard_datasets", "name,version,payload", order="name", params={"dashboard": "eq.cs", "name": "eq._dc"})[0]
    ok = after["version"] == live[0]["version"] + 1 and after["payload"] == new
    print(f"Backup: {key} (protected). Live _dc is now version {after['version']}: " + ("matches the build." if ok else "DOES NOT MATCH THE BUILD, restore from the backup."))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
