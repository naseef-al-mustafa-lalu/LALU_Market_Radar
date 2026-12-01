"""Where the sync toolkit reads and writes. Nothing is fixed to a machine: one working folder per run (DS_WORKDIR), and business data stays out of the repo.
DS_WORKDIR   run folder (default ./ds_work):  published/ = the datasets as last published, pulls/<date>/ = the saved pulls, data/ = older saved pulls, out/ = what a build writes
DS_FIXTURES  private folder with saved HubSpot pulls for the regression tests (never committed)
DS_TOOL_RESULTS, DS_SNAP  only for the old chat-saved ingest scripts"""
import os

WORKDIR = os.path.abspath(os.environ.get("DS_WORKDIR") or "ds_work")
FIXTURES = os.environ.get("DS_FIXTURES") or ""
ASSETS = os.path.join(WORKDIR, "published") + os.sep      # the published copy of every dataset (kept in step by publish)
STAGING = os.path.join(WORKDIR, "staging", "up") + os.sep
PULLS = os.path.join(WORKDIR, "pulls")
DATA = os.path.join(WORKDIR, "data")
OUT = os.path.join(WORKDIR, "out")
TOOL_RESULTS = os.environ.get("DS_TOOL_RESULTS") or os.path.join(WORKDIR, "tool_results") + os.sep
SNAP = os.environ.get("DS_SNAP") or os.path.join(WORKDIR, "snap") + os.sep
PAGE_TEST_DIR = os.environ.get("DS_PAGE_TEST_DIR") or ""   # a folder with the dashboard page test harness (optional)


def ensure():
    for d in (ASSETS, STAGING, PULLS, DATA, OUT, SNAP):
        os.makedirs(d, exist_ok=True)
