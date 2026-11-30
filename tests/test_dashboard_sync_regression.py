"""T2 regression: rebuild the 27 Nov 2026 datasets from the saved pulls in one pass (tools/dashboard_sync/pipeline.build_all) and compare with the published ones.
Needs private business data, so it only runs when DS_FIXTURES points at a folder holding  published/ (the datasets as published),  pulls/2026-11-27/  and  data/  (the toolkit's saved pulls). Never committed.
Result 1 Dec 2026: all 41 rebuilt datasets identical to the published ones (38 from the build, plus mkt_stage_x, pum_models and recon). Before the window fix a rebuild added 2 Nov to the daily series a
second time; test_a_rebuild_does_not_add_a_day_twice keeps that fixed."""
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
CODE = """
import json, sys
sys.path.insert(0, 'tools/dashboard_sync')
from datetime import date
import pipeline, settings
out, ctl, notes = pipeline.build_all(date(2026, 11, 27))
print(json.dumps({n: json.load(open(settings.ASSETS + n + '.json')) == v for n, v in out.items()}))
"""


def rebuild(tmp_path):
    work = tmp_path / "work"
    shutil.copytree(FIX, work)
    r = subprocess.run([sys.executable, "-c", CODE], env={**os.environ, "DS_WORKDIR": str(work)}, capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-500:]
    return work, json.loads(r.stdout.strip().splitlines()[-1])


def test_27_nov_rebuild_is_identical_to_the_published_datasets(tmp_path):
    _, same = rebuild(tmp_path)
    assert len(same) >= 41 and all(same.values()), [n for n, ok in same.items() if not ok]
    assert {"mkt_stage_x", "pum_models", "recon", "mkt_daily", "mkt_fnl"} <= set(same)


def test_a_rebuild_does_not_add_a_day_twice(tmp_path):
    work, _ = rebuild(tmp_path)
    for name in ("mkt_daily",):
        d = json.loads((work / "published" / f"{name}.json").read_text())
        for key in ("new", "engaged", "mql"):
            days = [x[0] for x in d[key]]
            assert len(days) == len(set(days)), f"{key} holds a day twice"
