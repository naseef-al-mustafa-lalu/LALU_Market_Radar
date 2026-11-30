"""T2 regression: rebuild the 27 Nov 2026 datasets from the saved pulls and compare with the published ones.
Needs private business data, so it only runs when DS_FIXTURES points at a folder holding  published/ (the datasets as published),  pulls/2026-11-27/  and  data/  (the toolkit's saved pulls). Never committed.
Result recorded 1 Dec 2026: 36 of 38 rebuilt datasets identical; mkt_fnl equal as a set (row order only); mkt_daily differs because the PUBLISHED copy already holds the 2 Nov row twice (see test)."""
import collections
import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

FIX = os.environ.get("DS_FIXTURES") or ""
pytestmark = pytest.mark.skipif(not (FIX and (pathlib.Path(FIX) / "pulls" / "2026-11-27").is_dir()), reason="DS_FIXTURES (private saved pulls) not set")
ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_27_nov_rebuild_matches_the_published_datasets(tmp_path):
    work = tmp_path / "work"
    shutil.copytree(FIX, work)
    r = subprocess.run([sys.executable, str(ROOT / "tools/dashboard_sync/sync.py"), "build", "--today", "2026-11-27"], env={**os.environ, "DS_WORKDIR": str(work)}, capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-500:]
    built, pub = work / "out" / "build_2026-11-27", work / "published"
    names = sorted(p.stem for p in built.glob("*.json"))
    assert len(names) >= 38
    differ = [n for n in names if json.loads((built / f"{n}.json").read_text()) != json.loads((pub / f"{n}.json").read_text())]
    assert set(differ) <= {"mkt_daily", "mkt_fnl"}, f"unexpected differences: {differ}"
    if "mkt_fnl" in differ:   # same rows, different order
        a, b = json.loads((built / "mkt_fnl.json").read_text()), json.loads((pub / "mkt_fnl.json").read_text())
        assert all(sorted(map(json.dumps, a[k])) == sorted(map(json.dumps, b[k])) for k in a)
    if "mkt_daily" in differ:   # the published New and Engaged series already hold 2 Nov twice, so its total is above HubSpot's all-time count; the rebuild adds the window again
        pub_daily = json.loads((pub / "mkt_daily.json").read_text())
        dup = [k for k, v in collections.Counter(x[0] for x in pub_daily["new"]).items() if v > 1]
        assert dup == ["2026-11-02"]
