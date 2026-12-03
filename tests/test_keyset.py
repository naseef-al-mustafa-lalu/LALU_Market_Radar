"""Rest.select_keyset pages by 'key greater than the last one seen' (no OFFSET), so a very large table stays fast (a fake HTTP session, no network)."""
from src.common import Rest


class FakeResponse:
    def __init__(self, data):
        self.data, self.ok, self.status_code, self.text = data, True, 200, ""

    def json(self):
        return self.data


class FakeSession:
    def __init__(self, ids):
        self.ids, self.queries = sorted(ids), []

    def get(self, url, params=None, timeout=None):
        self.queries.append(dict(params))
        rows = [{"id": i, "props": {"n": 1}} for i in self.ids if "id" not in params or i > params["id"].split(".", 1)[1]]
        return FakeResponse(rows[:int(params["limit"])])


def client(ids):
    r = Rest.__new__(Rest)
    r.base, r.s = "https://x.example/rest/v1", FakeSession(ids)
    r._ok = lambda resp: resp   # the fake always succeeds
    return r


def test_every_row_comes_back_once_in_key_order_without_offset():
    ids = [f"{n:04d}" for n in range(2500)]
    r = client(ids)
    rows = r.select_keyset("dashboard_sync_snapshot", "id,props", params={"dashboard": "eq.cs", "kind": "eq.report_deal"}, page=1000)
    assert [x["id"] for x in rows] == ids
    assert len(r.s.queries) == 3 and all("offset" not in q for q in r.s.queries)
    assert "id" not in r.s.queries[0] and r.s.queries[1]["id"] == "gt.0999" and r.s.queries[2]["id"] == "gt.1999"
    assert all(q["dashboard"] == "eq.cs" and q["order"] == "id" for q in r.s.queries)


def test_an_exact_multiple_of_the_page_size_ends_on_an_empty_page_and_the_key_is_added_to_the_columns():
    r = client([f"{n:03d}" for n in range(200)])
    assert len(r.select_keyset("t", "props", page=100)) == 200
    assert r.s.queries[0]["select"] == "props,id" and len(r.s.queries) == 3


def test_an_empty_table_returns_nothing():
    assert client([]).select_keyset("t", "id") == []
