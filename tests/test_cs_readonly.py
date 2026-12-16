"""The HubSpot portals, the ops portal above all, are only ever read by the Customer Success sync (made-up calls, no network, no data)."""
import pathlib
import re

import pytest

from src.cs.props import GuardedHub, ReadOnlyHub, is_read

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Spy:
    def __init__(self):
        self.seen = []

    def call(self, method, path, **kw):
        self.seen.append((method, path))
        return {}


@pytest.mark.parametrize("method,path", [
    ("GET", "/crm/v3/objects/deals"), ("GET", "/crm/v3/properties/deals"), ("POST", "/crm/v3/objects/deals/search"),
    ("POST", "/crm/v3/objects/companies/batch/read"), ("POST", "/crm/v4/associations/deals/companies/batch/read"), ("GET", "/account-info/v3/details?x=1")])
def test_reads_pass(method, path):
    assert is_read(method, path)
    spy = Spy()
    ReadOnlyHub(spy).call(method, path)
    assert spy.seen == [(method, path)]


@pytest.mark.parametrize("method,path", [
    ("PUT", "/crm/v4/objects/deals/1/associations/companies/2"), ("PATCH", "/crm/v3/objects/deals/1"), ("DELETE", "/crm/v3/objects/deals/1"),
    ("POST", "/crm/v3/objects/deals"), ("POST", "/crm/v3/objects/deals/batch/create"), ("POST", "/crm/v3/objects/deals/batch/update"),
    ("POST", "/crm/v3/objects/deals/batch/archive"), ("POST", "/crm/v3/objects/deals/merge"), ("POST", "/crm/v3/objects/notes"),
    ("POST", "/crm/v3/properties/deals"), ("POST", "/crm/v3/objects/deals/../deals/batch/read"), ("POST", "https://api.hubapi.com/crm/v3/objects/deals/search"),
    ("get", "/crm/v3/objects/deals"), ("HEAD", "/crm/v3/objects/deals"), ("POST", "crm/v3/objects/deals/search"), ("POST", None)])
def test_nothing_that_changes_hubspot_leaves_the_process(method, path):
    assert not is_read(method, path)
    spy = Spy()
    with pytest.raises(PermissionError):
        ReadOnlyHub(spy).call(method, path)
    assert spy.seen == []   # the request was never made


def test_the_guarded_ops_client_is_read_only_underneath_too():
    spy = Spy()
    ops = GuardedHub(ReadOnlyHub(spy), "ops", {"deal": {"stage": "dealstage"}, "company": {"name": "name"}})
    with pytest.raises(PermissionError):
        ops.call("PATCH", "/crm/v3/objects/deals/1", json={"properties": {"dealstage": "x"}})
    with pytest.raises(PermissionError):
        ops.call("POST", "/crm/v3/objects/deals", json={"properties": {}})
    assert spy.seen == []


def test_the_ops_token_is_used_only_by_the_cs_sync_and_always_behind_the_read_only_client():
    users = []
    for p in list((ROOT / "src").rglob("*.py")) + list((ROOT / ".github" / "workflows").glob("*.yml")) + list((ROOT / "ops").rglob("*")) + list((ROOT / "tools").rglob("*.py")):
        if p.is_file():
            try:
                if "OPS_HUBSPOT_TOKEN" in p.read_text():
                    users.append(str(p.relative_to(ROOT)))
            except UnicodeDecodeError:
                pass
    allowed = {"src/cs_sync.py", "src/cs_probe.py", "src/cs/props.py", ".github/workflows/dashboard-sync.yml"} | {u for u in users if u.startswith("ops/n8n/")}
    assert set(users) <= allowed, sorted(set(users) - allowed)
    for name in ("cs_sync.py", "cs_probe.py"):
        src = (ROOT / "src" / name).read_text()
        assert re.search(r'ReadOnlyHub\(Hub\(os\.environ\["OPS_HUBSPOT_TOKEN"\]\)\)', src), "the ops client must be built behind ReadOnlyHub"
        assert not re.search(r'(?<!ReadOnlyHub\()Hub\(os\.environ\["OPS_HUBSPOT_TOKEN"\]\)', src), "an unguarded ops client exists"


def test_no_write_call_appears_in_the_cs_code():
    bad = []
    for p in list((ROOT / "src" / "cs").glob("*.py")) + [ROOT / "src" / "cs_sync.py", ROOT / "src" / "cs_probe.py"]:
        for n, line in enumerate(p.read_text().splitlines(), 1):
            if re.search(r'\.call\(\s*"(PUT|PATCH|DELETE)"', line) or re.search(r'requests\.(put|patch|delete|post)\(', line) or re.search(r'\.(put|patch|delete)\(', line) and "hub" in line.lower():
                bad.append(f"{p.name}:{n}")
            m = re.search(r'\.call\(\s*"POST",\s*f?"([^"]+)"', line)
            if m and not (m.group(1).endswith("/search") or m.group(1).endswith("/batch/read")):
                bad.append(f"{p.name}:{n}")
    assert not bad, bad
