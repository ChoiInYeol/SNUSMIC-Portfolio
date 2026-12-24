"""Shares that need prices though no report names them: the ones the strategy chose, its funds and the members of the indexes."""
from __future__ import annotations

import json

from verdict import lake
from verdict.backtest import allweather

FUNDS = {("US", fund) for fund in {*allweather.WEIGHTS, *allweather.SMALLER.values()}}


def chosen_shares() -> set[tuple[str, str]]:
    """Every share the strategy has listed: its record goes on though a report's ticker is corrected later."""
    return {(row["market"], row["ticker"]) for path in lake.GOLD_IDEAS_LOG.glob("*.json") for row in json.loads(path.read_text(encoding="utf-8"))["lists"].get("steady", [])}


def index_members() -> set[tuple[str, str]]:
    """The shares an index list may pick from this evening. Empty without the private database, which names them."""
    from verdict.market import members, naver
    return {("KR", code) for code in members.listed()} if naver.DB.exists() and naver.INDEX.exists() else set()
