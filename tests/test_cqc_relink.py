import pytest

from src.cqc_relink import codes_from, registered_only


def test_registered_only_drops_deregistered():
    found = {"A1": {"cqc_status": "Registered", "cqc_location_id": "1-new"}, "B2": {"cqc_status": "Deregistered", "cqc_location_id": "1-old"}}
    assert registered_only(found) == {"A1": found["A1"]}


def test_codes_from_splits_and_uppercases():
    assert codes_from(" y03755, g85030 ") == ["Y03755", "G85030"]


@pytest.mark.parametrize("bad", ["", None, "Y03755;G85030", "../x", ","])
def test_codes_from_rejects_bad_input(bad):
    with pytest.raises(SystemExit):
        codes_from(bad)
