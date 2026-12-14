"""The real hubspot-push and hubspot-extras source, run under node against a fake HubSpot (tests/edge_harness.mjs): the deal-lead rules, the lead properties and the similar-name check on profile and network adds."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node not installed")


@pytest.fixture(scope="module")
def run():
    r = subprocess.run(["node", "--no-warnings", str(ROOT / "tests/edge_harness.mjs")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_the_picker_offers_only_open_leads_without_a_deal_from_the_company_and_primary_contact(run):
    assert [x[0] for x in run["picker_with_contact"]] == ["5", "3", "1"]        # newest first; the closed lead (4) and the lead that has a deal (2) are left out
    assert run["picker_with_contact"][1][1:] == ["Strategic Business Development", "Awaiting Outreach"]
    assert run["picker_company_only"] == ["5", "1"]                              # without the contact, the contact's own SBD lead is not offered


def test_a_deal_needs_a_valid_open_lead_and_nothing_is_created_without_one(run):
    assert run["no_lead_error"].startswith("Pick an open lead") and run["no_lead_posted_deal"] is False
    assert run["has_deal_error"].startswith("Pick an open lead") and run["has_deal_posted_deal"] is False   # a lead that already has a deal is refused by the server
    assert run["closed_error"].startswith("Pick an open lead")


def test_the_deal_is_created_with_the_lead_linked_in_the_same_post_and_the_lead_moves_on(run):
    d = run["ok_deal"]
    assert d["ok"] is True and d["leadAssoc"] == [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 583}]
    assert not any("lead_source" in p or "converting" in p or "sdr" in p for p in d["props"])       # Atlas never writes the attribution fields
    assert d["leadNowStage"] == "s2" and "Lead: none → Open lead (moved to Qualified)" in d["note"] and d["warnings"] == []
    assert run["sbd"]["ok"] is True and run["sbd"]["leadNowStage"] == "b"                           # an SBD lead moves to Progressed to Sales


def test_a_lead_made_by_atlas_never_writes_the_calculated_ods_code(run):
    assert "gp_ods_code" not in run["create_lead_props"] and "prospecting_campaign" in run["create_lead_props"]
    e = run["extras_create_lead"]
    assert e["ok"] is True and "gp_ods_code" not in e["props"] and e["campaign"] == "General Group-Network-ICB-PCN-Fed-Expansion-Campaign"   # the Expansion campaign is accepted


def test_adding_a_person_already_on_the_practice_or_network_under_another_address_creates_nothing(run):
    assert run["profile_add"]["created"] is False and run["profile_add"]["imported"] == 0 and "similar name" in run["profile_add"]["warnings"][0]
    assert run["profile_add_different_person"]["created"] is True and run["profile_add_different_person"]["imported"] == 1     # a different person is still created
    assert run["network_add"]["created"] is False and "similar name" in run["network_add"]["warnings"][0]


def test_a_bulk_group_deal_for_a_practice_with_no_lead_makes_the_expansion_lead_then_links_the_deal(run):
    b = run["bulk"]
    assert b["first_error"].startswith("Pick an open lead") and b["deal_posted_first"] is False         # refused first: nothing is created without a lead
    assert b["lead"]["ok"] is True and b["lead"]["campaign"] == "General Group-Network-ICB-PCN-Fed-Expansion-Campaign"
    assert b["deal"]["ok"] is True and b["deal"]["linkedLead"] is True                                    # then the deal is created linked to the new lead (583)
