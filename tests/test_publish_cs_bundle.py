"""scripts/release/publish_cs_bundle.py refuses before it writes anything (no real key or design is used)."""
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "release" / "publish_cs_bundle.py"


def _run(args, env):
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=ROOT, text=True, capture_output=True, env=env, input="")


def test_it_refuses_without_the_design_folder_or_the_environment_and_never_takes_the_key_as_an_argument(tmp_path):
    base = {k: v for k, v in os.environ.items() if not k.startswith("SUPABASE_")}
    r = _run([str(tmp_path)], base)
    assert r.returncode != 0 and "STOPPED" in (r.stdout + r.stderr) and "no cs_design_bind.py" in (r.stdout + r.stderr)
    (tmp_path / "cs_design_bind.py").write_text("")
    r = _run([str(tmp_path)], base)
    assert r.returncode != 0 and "SUPABASE_URL is not set" in (r.stdout + r.stderr)
    r = _run([str(tmp_path), "SECRET-KEY"], {**base, "SUPABASE_URL": "x", "SUPABASE_SERVICE_ROLE_KEY": "SECRET-KEY"})
    assert r.returncode != 0 and "SECRET-KEY" not in (r.stdout + r.stderr)       # an extra argument is refused (usage text), and the key is never printed


def test_the_script_reads_the_key_from_the_environment_only():
    src = SCRIPT.read_text()
    assert 'os.environ["SUPABASE_SERVICE_ROLE_KEY"]' in src and "print(" in src
    assert "SERVICE_ROLE_KEY" not in "".join(line for line in src.splitlines() if "print(" in line)
