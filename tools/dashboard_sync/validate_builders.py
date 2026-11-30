"""Compare each snapshot builder with the published dataset. Run where the service key is (GitHub):  python -m ... needs SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY.
Prints counts only: how many entries are equal, only in the build, only in the published copy, and the same-key entries whose value differs. No names, no emails."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from src.common import Rest  # noqa: E402
from src.dashboard_pull import snapshot  # noqa: E402

import snapshot_builders as SB  # noqa: E402


def entries(x):
    """A dataset as {key: value} so two copies compare entry by entry."""
    if isinstance(x, dict):
        return {str(k): json.dumps(v, sort_keys=True) for k, v in x.items()}
    return {json.dumps(r, sort_keys=True) if not isinstance(r, dict) or "id" not in r else str(r["id"]): json.dumps(r, sort_keys=True) for r in x}


def compare(built, pub):
    b, p = entries(built), entries(pub)
    same = sum(1 for k in b if k in p and b[k] == p[k])
    return {"built": len(b), "published": len(p), "equal": same, "only_built": len([k for k in b if k not in p]), "only_published": len([k for k in p if k not in b]),
            "differ": len([k for k in b if k in p and b[k] != p[k]])}


def main():
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    dash = os.environ.get("DS_DASHBOARD") or "sales_shadow"
    snap = {k: snapshot(rest, dash, k) for k in ("contact", "deal", "lead", "company", "service")}
    print("snapshot:", {k: len(v) for k, v in snap.items()})
    pub = {r["name"]: r["payload"] for r in rest.select_all("dashboard_datasets", "name,payload", order="name", params={"dashboard": "eq.sales"})}
    for name, fn in SB.BUILDERS.items():
        print(name, json.dumps(compare(fn(snap), pub[name])))


if __name__ == "__main__":
    main()
