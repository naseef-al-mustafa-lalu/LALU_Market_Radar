import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import archive_workflow_logs as A  # noqa: E402


class Resp:
    def __init__(self, status=200, content=b"", data=None, method="GET", url="http://x/y"):
        self.status_code, self.content, self._data = status, content, data
        self.request = type("Q", (), {"method": method, "url": url})()

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class GH:
    def __init__(self, runs, logs, delete_status=204):
        self.runs, self.logs, self.deleted, self.delete_status = runs, logs, [], delete_status

    def get(self, url, params=None, timeout=0):
        if url.endswith("/actions/runs"):
            p = params["page"]
            return Resp(data={"workflow_runs": self.runs[(p - 1) * 100:p * 100]})
        rid = int(url.split("/")[-2])
        return Resp(*self.logs[rid]) if rid in self.logs else Resp(404)

    def delete(self, url, timeout=0):
        self.deleted.append(int(url.split("/")[-2]))
        return Resp(self.delete_status)


class Supa:
    def __init__(self, existing=None, fail_upload=()):
        self.rows, self.objects, self.order, self.existing, self.fail_upload = {}, {}, [], existing or [], set(fail_upload)

    def get(self, url, params=None, timeout=0):
        return Resp(data=self.existing)

    def post(self, url, json=None, data=None, headers=None, timeout=0):
        if "/storage/" in url:
            rid = int(url.rsplit("/", 1)[-1][:-4])
            if rid in self.fail_upload:
                return Resp(500, method="POST", url=url)
            self.objects[url] = data
            self.order.append(("upload", rid))
            return Resp(200, method="POST", url=url)
        self.rows[json["run_id"]] = json
        self.order.append(("row", json["run_id"]))
        return Resp(201, method="POST", url=url)

    def patch(self, url, params=None, json=None, timeout=0):
        rid = int(params["run_id"].split(".")[1])
        self.rows[rid].update(json)
        self.order.append(("deleted", rid))
        return Resp(204, method="PATCH", url=url)


NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


def runs(*ids, status="completed"):
    return [{"id": i, "name": "Tests", "event": "push", "head_branch": "main", "status": status, "conclusion": "success", "run_started_at": "2026-11-30T10:00:00Z"} for i in ids]


def test_copy_is_stored_before_the_github_copy_is_deleted():
    gh, supa = GH(runs(1, 2), {1: (200, b"zip1"), 2: (200, b"zip2")}), Supa()
    c = A.run_all(gh, supa, "http://s", "o/r", NOW)
    assert c == {"archived": 2, "no logs": 0, "skipped": 0, "failed": 0} and gh.deleted == [1, 2]
    assert supa.order[:4] == [("upload", 1), ("row", 1), ("deleted", 1), ("upload", 2)]
    assert supa.rows[1]["size_bytes"] == 4 and supa.rows[1]["object_path"] == "2026/11/1.zip" and supa.rows[1]["deleted_from_github_at"]


def test_a_failed_upload_deletes_nothing_and_does_not_stop_the_rest():
    gh, supa = GH(runs(1, 2), {1: (200, b"a"), 2: (200, b"b")}), Supa(fail_upload=[1])
    c = A.run_all(gh, supa, "http://s", "o/r", NOW, sleep=lambda s: None)
    assert c["failed"] == 1 and c["archived"] == 1 and gh.deleted == [2] and 1 not in supa.rows


def test_running_this_run_and_already_archived_runs_are_skipped_and_expired_logs_are_noted():
    all_runs = runs(1) + runs(2, status="in_progress") + runs(3) + runs(4) + runs(5)
    gh, supa = GH(all_runs, {1: (200, b"a"), 4: (200, b"d")}), Supa(existing=[{"run_id": 4, "deleted_from_github_at": "2026-11-30T00:00:00Z"}])
    c = A.run_all(gh, supa, "http://s", "o/r", NOW, skip_run=3)
    assert gh.deleted == [1] and c["skipped"] == 3 and c["archived"] == 1 and c["no logs"] == 1   # run 5 has no logs on GitHub
    assert supa.rows[5]["note"] == "GitHub no longer had the logs" and supa.rows[5]["deleted_from_github_at"]


def test_limit_and_paging():
    gh, supa = GH(runs(*range(1, 251)), {i: (200, b"z") for i in range(1, 251)}), Supa()
    assert A.run_all(gh, supa, "http://s", "o/r", NOW, limit=120)["archived"] == 120 and len(gh.deleted) == 120
