"""Settings > Contact audit: the contacts held back because a person with the same or a similar name is already on the practice under another address. The push records each one here (table contact_audit);
a person decides in Atlas, and the next push honours it:
  same person      -> the Atlas contact is linked to the HubSpot contact chosen (nothing is created; with ADOPT_SECOND_EMAIL=1 the address is also added to it, in the safe order);
  different person -> it is created as a new contact, as if there had been no name match;
  dismissed        -> left alone (it keeps waiting, and is not listed again)."""
from datetime import datetime, timezone

KIND = "possible_duplicate"


def decisions(rest):
    """{contact_urn: row} for every decision a person has made and no push has applied yet. A missing table (migration not applied) reads as no decisions."""
    try:
        rows = rest.select_all("contact_audit", "contact_urn,decision,decision_contact,applied_at", order="contact_urn", params={"kind": f"eq.{KIND}", "decision": "not.is.null"})
    except Exception:  # noqa: BLE001
        return {}
    return {str(r["contact_urn"]): r for r in rows}


def record(rest, c, company_id, candidates, practice_name=None):
    """List the held contact for review (one row per Atlas contact; a decision already made is never overwritten)."""
    try:
        have = rest.select_all("contact_audit", "contact_urn", order="contact_urn", params={"kind": f"eq.{KIND}", "contact_urn": f"eq.{c['contact_urn']}"})
        row = {"id": f"{KIND}:{c['contact_urn']}", "kind": KIND, "contact_urn": str(c["contact_urn"]), "ods_code": c.get("ods_code"), "practice_name": practice_name,
               "atlas_name": c.get("full_name") or " ".join(x for x in (c.get("first_name"), c.get("last_name")) if x), "atlas_email": c.get("email"),
               "reason": "several" if len(candidates) > 1 else "similar",
               "candidates": [{"id": x["id"], "name": " ".join(y for y in (x.get("firstname"), x.get("lastname")) if y), "email": x.get("email") or "", "how": x.get("how", "")} for x in candidates]}
        if have:
            rest.patch("contact_audit", {"id": f"eq.{row['id']}"}, {k: row[k] for k in ("candidates", "reason", "practice_name")})
        else:
            rest.upsert("contact_audit", [row], "id")
    except Exception:  # noqa: BLE001  the listing is a convenience; the contact still waits
        pass


def applied(rest, contact_urn):
    try:
        rest.patch("contact_audit", {"kind": f"eq.{KIND}", "contact_urn": f"eq.{contact_urn}"}, {"applied_at": datetime.now(timezone.utc).isoformat()})
    except Exception:  # noqa: BLE001
        pass
