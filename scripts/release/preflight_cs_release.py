#!/usr/bin/env python3
"""Step 0 of the Customer Success release: checks this computer has everything the release needs and says exactly what is missing.

    python3 scripts/release/preflight_cs_release.py [<folder with the private design pages>]

It prints OK or MISSING lines only: the values of SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY and SUPABASE_DB_URL are never printed (it only says whether each is set and
looks right, and whether the service key is accepted by the project). It writes nothing."""
import importlib
import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
bad = []


def ok(msg):
    print("OK       " + msg)


def missing(msg, fix):
    bad.append(msg)
    print("MISSING  " + msg + "\n         -> " + fix)


def main():
    if sys.version_info >= (3, 10):
        ok(f"Python {sys.version_info.major}.{sys.version_info.minor}")
    else:
        missing(f"Python 3.10 or newer (this is {sys.version_info.major}.{sys.version_info.minor})", "brew install python@3.12, then run this with python3.12")
    for pkg in ("requests", "pandas"):
        try:
            importlib.import_module(pkg)
            ok(f"Python package {pkg}")
        except ImportError:
            missing(f"Python package {pkg}", f"python3 -m pip install -r {ROOT}/requirements.txt")
    for tool, fix in (("git", "xcode-select --install"), ("pg_dump", "brew install libpq && brew link --force libpq"), ("psql", "brew install libpq && brew link --force libpq"), ("supabase", "brew install supabase/tap/supabase, then: supabase login")):
        (ok if shutil.which(tool) else lambda m: missing(m, fix))(f"{tool} is installed" if shutil.which(tool) else f"{tool} is not installed")
    branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=ROOT, text=True, capture_output=True).stdout.strip()
    (ok if branch in ("main", "cs-fb-1-practices") else lambda m: missing(m, "git fetch && git checkout cs-fb-1-practices && git pull (before the merge) or git checkout main && git pull (after it)"))(f"on branch {branch}" if branch in ("main", "cs-fb-1-practices") else f"on branch {branch or '?'}, expected cs-fb-1-practices (before the merge) or main (after it)")
    try:
        importlib.import_module("playwright")
        ok("Python package playwright (only needed for the screenshot script)")
    except ImportError:
        print("optional  playwright is not installed (only the screenshot script needs it): python3 -m pip install playwright && python3 -m playwright install chromium")
    env = {"SUPABASE_URL": lambda v: v.startswith("https://") and ".supabase.co" in v, "SUPABASE_SERVICE_ROLE_KEY": lambda v: len(v) >= 20 and " " not in v,
           "SUPABASE_DB_URL": lambda v: v.startswith(("postgres://", "postgresql://"))}
    for name, good in env.items():
        v = os.environ.get(name, "")
        if not v:
            missing(f"{name} is not set in this terminal", "see the set-up commands in the release list (export " + name + "=...)")
        elif not good(v):
            missing(f"{name} is set but does not look right", "copy it again from the Supabase dashboard (see the release list)")
        else:
            ok(f"{name} is set")
    if os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_SERVICE_ROLE_KEY") and "requests" in sys.modules or importlib.util.find_spec("requests"):
        try:
            sys.path.insert(0, str(ROOT))
            from src.common import Rest
            Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"]).select_all("dashboards", "id", order="id", params={"limit": 1})
            ok("the service key is accepted by the project")
        except KeyError:
            pass
        except Exception as e:   # noqa: BLE001  the message never holds the key, only the status
            missing("the service key was refused or the project is unreachable (" + type(e).__name__ + ")", "copy SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY again from the Supabase dashboard")
    if len(sys.argv) > 1:
        d = pathlib.Path(sys.argv[1])
        (ok if (d / "cs_design_bind.py").exists() else lambda m: missing(m, "give the folder that holds the design pages and cs_design_bind.py"))(f"design folder {d}" if (d / "cs_design_bind.py").exists() else f"{d} has no cs_design_bind.py")
    print("\n" + ("READY: nothing is missing." if not bad else f"NOT READY: {len(bad)} thing(s) missing (above)."))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
