import pytest

from src.company_label import ids_from, pick_label


def test_pick_label_by_name():
    res = [{"label": "Federation", "category": "USER_DEFINED", "typeId": 5}, {"label": " operating provider ", "category": "USER_DEFINED", "typeId": 9}]
    assert pick_label(res, "Operating Provider") == ("USER_DEFINED", 9)
    assert pick_label(res, "Successor Practice") is None


def test_ids_from_accepts_digits_only():
    assert ids_from(" 12, 34 ", "x") == ["12", "34"]
    for bad in ("", None, "12;34", "a1", ","):
        with pytest.raises(SystemExit):
            ids_from(bad, "x")
