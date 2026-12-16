#!/usr/bin/env python3
"""Step 0 of the Customer Success release: checks this computer has everything the release needs and says exactly what is missing.

    python3 scripts/release/preflight_cs_release.py [<folder with the private design pages>]

Minimum versions: Python 3.10 (the project is tested on 3.12), pandas 2.2.3 and requests 2.32.5 (the versions in requirements.txt), pg_dump and psql 17 or newer (the live
database is PostgreSQL 17.11; an older pg_dump refuses to dump it), the Supabase CLI of any current release, linked to project qvdnpvouqecfsinsvvwf.
Every MISSING line ends with the exact Mac command that fixes it (Homebrew: https://brew.sh).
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
    brew = shutil.which("brew") is not None
    if not brew:
        missing("Homebrew is not installed (the fixes below use it)", '/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"')
    if sys.version_info >= (3, 10):
        ok(f"Python {sys.version_info.major}.{sys.version_info.minor}")
    else:
        missing(f"Python 3.10 or newer (this is {sys.version_info.major}.{sys.version_info.minor})", "brew install python@3.12   (then run every command here with python3.12 instead of python3)")
    for pkg in ("requests", "pandas", "playwright"):
        try:
            importlib.import_module(pkg)
            ok(f"Python package {pkg}")
        except ImportError:
            missing(f"Python package {pkg}", f"python3 -m pip install -r {ROOT}/requirements.txt" if pkg != "playwright" else "python3 -m pip install playwright && python3 -m playwright install chromium")
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            if pathlib.Path(pw.chromium.executable_path).exists():
                ok("Playwright's Chromium browser")
            else:
                missing("Playwright's Chromium browser is not downloaded", "python3 -m playwright install chromium")
    except ImportError:
        pass
    except Exception:   # noqa: BLE001
        missing("Playwright could not start", "python3 -m playwright install chromium")
    if shutil.which("git"):
        ok("git is installed")
    else:
        missing("git is not installed", "xcode-select --install")
    for tool in ("pg_dump", "psql"):
        path = shutil.which(tool)
        if not path:
            missing(f"{tool} is not installed", "brew install libpq && brew link --force libpq")
            continue
        v = subprocess.run([path, "--version"], text=True, capture_output=True).stdout
        major = next((int(w.split(".")[0]) for w in v.split() if w[:1].isdigit()), 0)
        (ok if major >= 17 else lambda m: missing(m, "brew install libpq && brew link --force libpq   (then open a new terminal; the live database is PostgreSQL 17.11)"))(f"{tool} {major}" if major >= 17 else f"{tool} is version {major}, 17 or newer is needed")
    if shutil.which("supabase"):
        ok("the Supabase CLI is installed")
        if (ROOT / "supabase" / ".temp" / "project-ref").exists():
            ok("the Supabase CLI is linked to the project")
        else:
            missing("the Supabase CLI is not linked to the project", "supabase login   then   supabase link --project-ref qvdnpvouqecfsinsvvwf   (from the project folder)")
    else:
        missing("the Supabase CLI is not installed", "brew install supabase/tap/supabase   then   supabase login   then   supabase link --project-ref qvdnpvouqecfsinsvvwf")
    branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=ROOT, text=True, capture_output=True).stdout.strip()
    (ok if branch in ("main", "cs-fb-1-practices") else lambda m: missing(m, "git fetch && git checkout cs-fb-1-practices && git pull   (before the merge)   or   git checkout main && git pull   (after it)"))(f"on branch {branch}" if branch in ("main", "cs-fb-1-practices") else f"on branch {branch or '?'}, expected cs-fb-1-practices (before the merge) or main (after it)")
    env = {"SUPABASE_URL": lambda v: v.startswith("https://") and ".supabase.co" in v, "SUPABASE_SERVICE_ROLE_KEY": lambda v: len(v) >= 20 and " " not in v,
           "SUPABASE_DB_URL": lambda v: v.startswith(("postgres://", "postgresql://"))}
    for name, good in env.items():
        v = os.environ.get(name, "")
        if not v:
            cmd = {"SUPABASE_URL": "export SUPABASE_URL='https://qvdnpvouqecfsinsvvwf.supabase.co'",
                   "SUPABASE_SERVICE_ROLE_KEY": 'read -s "SUPABASE_SERVICE_ROLE_KEY?Service key (hidden): "; export SUPABASE_SERVICE_ROLE_KEY; echo',
                   "SUPABASE_DB_URL": 'read -s "SUPABASE_DB_URL?Database URL (hidden): "; export SUPABASE_DB_URL; echo'}[name]
            missing(f"{name} is not set in this terminal", cmd + "   (zsh, this window only)")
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
    if os.environ.get("SUPABASE_DB_URL") and shutil.which("psql"):
        r = subprocess.run(["psql", os.environ["SUPABASE_DB_URL"], "-Atc", "select 1"], text=True, capture_output=True)
        (ok if r.returncode == 0 else lambda m: missing(m, "copy the Session pooler connection string again (Connect button, top bar of the Supabase dashboard)"))("the database URL connects" if r.returncode == 0 else "the database URL did not connect")
    if len(sys.argv) > 1:
        d = pathlib.Path(sys.argv[1])
        (ok if (d / "cs_design_bind.py").exists() else lambda m: missing(m, "give the folder that holds the design pages and cs_design_bind.py"))(f"design folder {d}" if (d / "cs_design_bind.py").exists() else f"{d} has no cs_design_bind.py")
    print("\n" + ("READY: nothing is missing." if not bad else f"NOT READY: {len(bad)} thing(s) missing (above)."))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
