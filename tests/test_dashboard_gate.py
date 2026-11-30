import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "dashboard_sync"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gate as G  # noqa: E402
from src import dashboard_sync as DS  # noqa: E402


def fake(text, diffs=()):
    return lambda url, timeout_ms=0: (text, list(diffs), [])


def run(monkeypatch, text, diffs=()):
    monkeypatch.setattr(G, "read_panel", fake(text, diffs))
    monkeypatch.setattr(G, "serve", lambda rows: type("S", (), {"server_address": ("127.0.0.1", 1), "shutdown": lambda self: None})())
    monkeypatch.setattr(G, "load_datasets", lambda *a: [])
    return G.gate("x")


def test_all_agree(monkeypatch):
    r = run(monkeypatch, "No discrepancies. All 93 checks agree with the HubSpot figures pulled at the last sync (27 Nov 2026).")
    assert r["ok"] and r["agree"] == 93 and r["total"] == 93
    assert DS.gate(G.as_checks(r)) == (True, 93, 93)


def test_differences_block(monkeypatch):
    r = run(monkeypatch, "2 discrepancies found in 93 checks against the HubSpot figures pulled at the last sync.", ["Closed-won deals: HubSpot 143 vs dashboard 140"])
    assert not r["ok"] and r["agree"] == 91
    checks = G.as_checks(r)
    assert DS.gate(checks) == (False, 93, 91) and DS.disagreements(checks)[0].startswith("Closed-won deals: HubSpot 143")


def test_panel_that_never_rendered_publishes_nothing(monkeypatch):
    r = run(monkeypatch, "")
    assert not r["ok"] and DS.gate(G.as_checks(r))[0] is False
