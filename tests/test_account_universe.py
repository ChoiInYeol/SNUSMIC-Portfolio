"""Accounts keep their prices whatever the reports say later."""
import json

import account_universe
import lake


def test_every_share_an_account_recorded_is_named(tmp_path, monkeypatch):
    monkeypatch.setattr(lake, "BRONZE_PAPER_EXECUTION", tmp_path / "v2")
    monkeypatch.setattr(lake, "BRONZE_FUNDED", tmp_path / "funded")
    files = {
        "v2/2026-12-01.json": {"bootstrap": [{"market": "US", "ticker": "AAPL"}],
                               "report_events": [{"market": "KR", "ticker": "014580"}]},
        "funded/account.json": {"bootstrap": [], "seed": {"positions": [{"market": "KR", "ticker": "021240"}]}},
        "funded/signals/a.json": {"market": "US", "ticker": "MTCH"},
    }
    for name, doc in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(json.dumps(doc), encoding="utf-8")
    assert account_universe.recorded_shares() == {("US", "AAPL"), ("KR", "014580"), ("KR", "021240"), ("US", "MTCH")}


def test_no_account_yet_means_no_shares(tmp_path, monkeypatch):
    monkeypatch.setattr(lake, "BRONZE_PAPER_EXECUTION", tmp_path / "none")
    monkeypatch.setattr(lake, "BRONZE_FUNDED", tmp_path / "none")
    assert account_universe.recorded_shares() == set()
