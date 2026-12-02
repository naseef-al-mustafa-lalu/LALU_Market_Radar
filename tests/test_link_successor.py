import pytest

from src.link_successor import ident, pick_label


def test_pick_label_finds_by_name_ignoring_case_and_space():
    res = [{"label": "Federation", "category": "USER_DEFINED", "typeId": 5}, {"label": " successor practice ", "category": "USER_DEFINED", "typeId": 42}]
    assert pick_label(res) == ("USER_DEFINED", 42)


def test_pick_label_none_when_missing_or_empty():
    assert pick_label([{"label": "Federation", "typeId": 5}]) is None
    assert pick_label(None) is None


def test_ident_accepts_digits_only():
    assert ident("127013904597", "x") == "127013904597"
    for bad in ("", None, "12a", "1 2", "../x"):
        with pytest.raises(SystemExit):
            ident(bad, "x")
