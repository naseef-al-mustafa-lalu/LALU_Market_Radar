"""One list of name cases, checked against the Python matcher (contact_adopt) and the two TypeScript copies (hubspot-push, hubspot-extras), so they cannot drift apart."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from src import contact_adopt as ca

ROOT = Path(__file__).resolve().parent.parent
CASES = json.loads((ROOT / "tests/fixtures/name_match_cases.json").read_text())


def split(n):
    w = n.split()
    return (w[0] if w else ""), " ".join(w[1:])


def py(a, b):
    (f1, l1), (f2, l2) = split(a), split(b)
    f1, l1, f2, l2 = ca.norm(f1), ca.norm(l1), ca.norm(f2), ca.norm(l2)
    if f1 and l1 and f1 == f2 and l1 == l2:
        return "exact"
    return "partial" if ca.partial(f1, l1, f2, l2) else "no"


def test_python_matcher_agrees_with_the_shared_cases():
    assert [(c["a"], c["b"], py(c["a"], c["b"])) for c in CASES] == [(c["a"], c["b"], c["expect"]) for c in CASES]


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
@pytest.mark.parametrize("fn", ["hubspot-push", "hubspot-extras"])
def test_typescript_copies_agree_with_the_shared_cases(fn, tmp_path):
    src = (ROOT / f"supabase/functions/{fn}/index.ts").read_text()
    block = re.search(r"// name-match:start.*?// name-match:end", src, re.S).group(0)
    script = tmp_path / "run.mjs"
    script.write_text("""import { stripTypeScriptTypes } from "node:module";
import fs from "node:fs";
const ts = fs.readFileSync(process.argv[2], "utf8");
const js = stripTypeScriptTypes(ts) + "\\nexport { nameKey, sameOrPartialName };";
fs.writeFileSync(process.argv[3], js);
const m = await import(process.argv[3]);
const cases = JSON.parse(fs.readFileSync(process.argv[4], "utf8"));
const split = (n) => { const [f, ...r] = n.trim().split(/\\s+/); return [m.nameKey(f), m.nameKey(r.join(" "))]; };
console.log(JSON.stringify(cases.map((c) => { const [f1, l1] = split(c.a), [f2, l2] = split(c.b); return m.sameOrPartialName(f1, l1, f2, l2); })));
""")
    (tmp_path / "block.ts").write_text(block)
    r = subprocess.run(["node", str(script), str(tmp_path / "block.ts"), str(tmp_path / "block.mjs"), str(ROOT / "tests/fixtures/name_match_cases.json")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout.strip().splitlines()[-1]) == [c["expect"] for c in CASES]


def test_both_typescript_copies_are_identical():
    blocks = [re.search(r"// name-match:start.*?// name-match:end", (ROOT / f"supabase/functions/{f}/index.ts").read_text(), re.S).group(0) for f in ("hubspot-push", "hubspot-extras")]
    assert blocks[0] == blocks[1]
