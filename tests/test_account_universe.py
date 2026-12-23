"""Accounts keep their prices whatever the reports say later."""

import json

from verdict import lake
from verdict.market import naver
from verdict.portfolio import universe


def test_every_share_an_account_recorded_is_named(tmp_path, monkeypatch):
    monkeypatch.setattr(lake, "BRONZE_FUNDED", tmp_path / "funded")
    files = {
        "funded/account.json": {"bootstrap": [{"market": "US", "ticker": "AAPL"}], "seed": {"positions": [{"market": "KR", "ticker": "021240"}]}},
        "funded/signals/a.json": {"market": "US", "ticker": "MTCH"},
    }
    for name, doc in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(json.dumps(doc), encoding="utf-8")
    assert universe.recorded_shares() == {("US", "AAPL"), ("KR", "021240"), ("US", "MTCH")}


def test_no_account_yet_means_no_shares(tmp_path, monkeypatch):
    monkeypatch.setattr(lake, "BRONZE_FUNDED", tmp_path / "none")
    assert universe.recorded_shares() == set()


def test_without_the_private_database_no_index_member_is_asked_for(tmp_path, monkeypatch):
    monkeypatch.setattr(naver, "DB", tmp_path / "missing.sqlite")
    assert universe.index_members() == set()
