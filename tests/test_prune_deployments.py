"""Pruning keeps the live production build and anything still in flight."""
import prune_deployments as prune


class Reply:
    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def test_vercel_keeps_newest_ready_production_and_builds_in_flight(monkeypatch):
    listed = [
        {"uid": "old", "target": "production", "state": "READY", "created": 1},
        {"uid": "live", "target": "production", "state": "READY", "created": 3},
        {"uid": "preview", "target": None, "state": "READY", "created": 2},
        {"uid": "failed", "target": "production", "state": "ERROR", "created": 4},
        {"uid": "building", "target": "production", "state": "BUILDING", "created": 5},
    ]
    deleted = []

    def call(method, url, **kwargs):
        if method == "GET":
            return Reply({"deployments": listed, "pagination": {"next": None}})
        deleted.append(url.rsplit("/", 1)[-1])
        return Reply({})

    monkeypatch.setattr(prune, "call", call)
    assert prune.prune_vercel("t", "p", "team") == 3
    assert sorted(deleted) == ["failed", "old", "preview"]


def test_nothing_is_deleted_without_a_ready_production_build(monkeypatch):
    monkeypatch.setattr(prune, "call", lambda method, url, **kw: Reply(
        {"deployments": [{"uid": "x", "target": "production", "state": "ERROR", "created": 1}], "pagination": {}}))
    assert prune.prune_vercel("t", "p", "team") == 0
