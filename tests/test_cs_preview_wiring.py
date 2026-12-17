"""The Customer Success preview (cs_shadow) is wired into the top menu like live CS, only while the preview is the selected dashboard (js/dashboards.js csOn / csId / csGo run in node)."""
import json
import pathlib
import shutil
import subprocess

import pytest

SRC = (pathlib.Path(__file__).resolve().parent.parent / "js" / "dashboards.js").read_text()
BLOCK = SRC[SRC.index("const csOn = "):SRC.index("let csPendingPractice")]


def run(current, view):
    js = ("let dbCurrent = %s, dbFollowing = false; const dbFrames = {}, dbViews = {}, dbPending = {}; const sent = []; const location = { origin: 'o' }; const view = %s;\n" % (json.dumps(current), json.dumps(view)) + BLOCK
          + "\nfor (const id of ['cs', 'cs_shadow']) { dbFrames[id] = { contentWindow: { postMessage: (m) => sent.push([id, m.params.tab]) } }; dbViews[id] = view ? { tab: 'Main' } : undefined; }"
          + "\ncsGo('Practices'); console.log(JSON.stringify({ on: csOn(), id: csId(), sent, pending: dbPending }));")
    return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_preview_moves_its_own_frame_and_live_behaves_as_before():
    assert run("cs", True) == {"on": True, "id": "cs", "sent": [["cs", "Practices"]], "pending": {}}            # live: unchanged
    assert run("cs_shadow", True) == {"on": True, "id": "cs_shadow", "sent": [["cs_shadow", "Practices"]], "pending": {}}   # preview: its own frame
    assert run("cs_shadow", False)["pending"] == {"cs_shadow": "Practices"}                                   # frame not ready: the page waits for that frame
    assert run("sales", True) == {"on": False, "id": "cs", "sent": [], "pending": {}}                          # another dashboard: nothing moves
