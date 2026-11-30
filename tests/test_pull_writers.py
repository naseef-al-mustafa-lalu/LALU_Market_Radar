"""Offline tests of the snapshot -> pull file writers (made-up records)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
import leads as L  # noqa: E402
import pull_writers as W  # noqa: E402


def test_tool_props_gives_milliseconds_iso_twins_labels_and_blanks_as_the_tool_does():
    p = W.tool_props({"createdate": "2026-04-09T14:41:13.000Z", "closedate": "2026-04-09T14:41:13.250Z", "contract_start_date": "2025-06-05", "dealname": "A & B ", "dealstage": "s1", "amount": None,
                      "_assoc": {"contacts": ["1"]}}, 7, {"dealstage": {"s1": "Closed Won"}}, wanted=["amount", "dealtype"])
    assert p == {"hs_object_id": "7", "createdate": "1775745673000", "createdate_iso": "2026-04-09T14:41:13Z", "closedate": "1775745673250", "closedate_iso": "2026-04-09T14:41:13.250Z",
                 "contract_start_date": "1749081600000", "contract_start_date_iso": "2025-06-05T00:00:00Z", "dealname": "A &amp; B", "dealstage": "s1", "dealstage_formatted": "Closed Won", "amount": "", "dealtype": ""}


def test_the_written_file_is_read_back_by_the_build_loader_in_id_order(tmp_path):
    path = tmp_path / "deals.json"
    n = W.write_rows(str(path), "0-3", {"20": {"amount": "5"}, "3": {"amount": "7"}, "9": {"amount": "1"}}, keep=lambda p: p["amount"] != "1", wanted=["amount"])
    rows = L.load(str(path))
    assert n == 2 and [r["hs_object_id"] for r in rows] == ["3", "20"] and rows[0]["amount"] == "7"
    assert json.loads(json.load(open(path))[0]["text"])["results"][0]["content"]
