from src import cqc_audit as a


def loc(ods, pc, status, name="X", dereg=None, lid="L1"):
    return {"odsCode": ods, "postalCode": pc, "registrationStatus": status, "name": name, "deregistrationDate": dereg, "locationId": lid, "providerId": "P1"}


def row(ods, pc="AB1 2CD", status="Active", cqc="Deregistered", pat=0, country="England"):
    return {"ods_code": ods, "postcode": pc, "status": status, "cqc_status": cqc, "total_patients": pat, "country": country}


def test_targets_pick_deregistered_or_zero_list_gp_practices_only():
    rows = [row("A11111", pat=500), row("A22222", cqc="Registered", pat=500), row("A33333", cqc="Registered", pat=0), row("Y11111", cqc="Registered", pat=0), row("A44444", status="Closed"), row("A55555", country="Northern Ireland")]
    assert [r["ods_code"] for r in a.targets(rows)] == ["A11111", "A33333"]


def test_classify_the_three_outcomes():
    rows = [row("A11111"), row("A22222"), row("A33333")]
    details = [loc("A11111", "AB12CD", "Deregistered", dereg="2025-01-02"), loc("A11111", "AB1 2CD", "Registered", lid="NEW"),
               loc("A22222", "AB12CD", "Deregistered", dereg="2024-05-06"), loc("B99999", "AB1 2CD", "Registered", name="Other Surgery"),
               loc("A33333", "ZZ99ZZ", "Deregistered")]
    out = {r["ods_code"]: r for r in a.classify([dict(r, postcode="AB1 2CD") if r["ods_code"] != "A33333" else dict(r, postcode="ZZ9 9ZZ") for r in rows], details)}
    assert out["A11111"]["category"] == "replacement_registered" and out["A11111"]["cqc_location_id"] == "NEW"
    assert out["A22222"]["category"] == "same_site_other_registration" and out["A22222"]["other_ods"] in ("A11111", "B99999") and out["A22222"]["dereg_date"] == "2024-05-06"
    assert out["A33333"]["category"] == "none_registered"


def test_relationship_links_read_predecessors_and_successors_between_different_ods_codes():
    loc_ods = {"NEW1": "B22222", "OLD1": "A11111", "OLD2": "A33333", "SAME": "B22222", "X": "C44444"}
    details = [
        {"locationId": "NEW1", "odsCode": "B22222", "relationships": [{"relatedLocationId": "OLD1", "type": "HSCA Predecessor", "reason": "Merger"},
                                                                       {"relatedLocationId": "OLD2", "type": "HSCA Predecessor", "reason": "Merger"},
                                                                       {"relatedLocationId": "SAME", "type": "HSCA Predecessor", "reason": "Change of provider"}]},
        {"locationId": "OLD1", "odsCode": "A11111", "relationships": [{"relatedLocationId": "NEW1", "type": "HSCA Successor", "reason": "Merger"}]},
        {"locationId": "X", "odsCode": "C44444", "relationships": [{"relatedLocationId": "NOT_HELD", "type": "HSCA Predecessor"}]},
    ]
    links = {(l["old_ods"], l["new_ods"]): l for l in a.relationship_links(details, loc_ods)}
    assert set(links) == {("A11111", "B22222"), ("A33333", "B22222")}      # same-code and unknown links dropped; the successor entry duplicates the predecessor one
    assert links[("A11111", "B22222")]["reason"] == "Merger"
