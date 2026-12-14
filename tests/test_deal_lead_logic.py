"""The deal-lead rules in hubspot-push, run under node with a fake HubSpot: which leads a new deal may be linked to, and which stage a lead moves to."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
BLOCK = re.search(r"// lead-stage:start.*?// lead-stage:end", (ROOT / "supabase/functions/hubspot-push/index.ts").read_text(), re.S).group(0)


def run(script):
    (ROOT / ".local-review").mkdir(exist_ok=True)
    src = ROOT / ".local-review" / "lead_logic.ts"
    src.write_text(BLOCK + "\n" + script)
    r = subprocess.run(["node", "--experimental-strip-types", "--no-warnings", str(src)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_a_lead_moves_to_qualified_else_progressed_to_sales_else_stays():
    out = run("""
const prospecting = [{ id: "1", label: "New" }, { id: "2", label: " Qualified " }, { id: "3", label: "Disqualified" }];
const sbd = [{ id: "a", label: "Awaiting Outreach" }, { id: "b", label: "Progressed to Sales" }, { id: "c", label: "Lost" }];
const both = [{ id: "x", label: "Progressed to Sales" }, { id: "y", label: "Qualified" }];
console.log(JSON.stringify([qualifiedStage(prospecting)?.id, qualifiedStage(sbd)?.id, qualifiedStage(both)?.id, qualifiedStage([{ id: "n", label: "New" }]), qualifiedStage([])]));""")
    assert out == ["2", "b", "y", None, None]


def test_only_open_leads_without_a_deal_on_the_company_or_primary_contact_are_offered_newest_first():
    out = run("""
const calls: string[] = [];
const cached = async (_k: string, fn: () => Promise<any>) => fn();
const lead = (id: string, name: string, open: string, created: string, stage = "s1") => ({ id, properties: { hs_lead_name: name, hs_pipeline: "p1", hs_pipeline_stage: stage, hs_lead_is_open_v2: open, hs_createdate: created } });
async function hs(path: string, init: any = {}) {
  calls.push(path);
  if (path.startsWith("/crm/v4/objects/companies/9/associations/leads")) return { results: [{ toObjectId: 1 }, { toObjectId: 2 }, { toObjectId: 3 }] };
  if (path.startsWith("/crm/v4/objects/contacts/7/associations/leads")) return { results: [{ toObjectId: 3 }, { toObjectId: 4 }] };
  if (path === "/crm/v3/objects/leads/batch/read") { const want = new Set(JSON.parse(init.body).inputs.map((x: any) => x.id)); return { results: [lead("1", "Old open", "true", "2026-01-01"), lead("2", "Has a deal", "true", "2026-02-01"), lead("3", "Closed", "false", "2026-03-01"), lead("4", "New open", "true", "2026-04-01")].filter((l) => want.has(l.id)) }; }
  if (path === "/crm/v4/associations/leads/deals/batch/read") return { results: [{ from: { id: "2" }, to: [{ toObjectId: 55 }] }, { from: { id: "1" }, to: [] }] };
  if (path === "/crm/v3/pipelines/leads") return { results: [{ id: "p1", label: "Prospecting Pipeline", stages: [{ id: "s1", label: "New" }] }] };
  throw new Error("unexpected " + path);
}
const withContact = await dealLeads("9", "7"), companyOnly = await dealLeads("9");
console.log(JSON.stringify({ withContact: withContact.map((l: any) => [l.id, l.pipeline, l.stage]), companyOnly: companyOnly.map((l: any) => l.id), contactAsked: calls.filter((c) => c.includes("/contacts/7/")).length }));""")
    assert out["withContact"] == [["4", "Prospecting Pipeline", "New"], ["1", "Prospecting Pipeline", "New"]]   # the closed lead and the lead that already has a deal are left out; newest first
    assert out["contactAsked"] == 1 and out["companyOnly"] == ["1"]                                                                      # without a contact, only the company's own open lead without a deal
