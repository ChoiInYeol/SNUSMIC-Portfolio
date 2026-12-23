"""Shares that need prices though no report names them: the funded account's, the recommended ones and the members of the indexes.

A report's ticker can be corrected after an account bought the share it was first read as.
"""
from __future__ import annotations

import json

from verdict import lake
from verdict.backtest import allweather
from verdict.portfolio.idea_record import LISTS


def recorded_shares() -> set[tuple[str, str]]:
    """(market, ticker) of every holding the account started with and every signal it took in."""
    docs = [json.loads(path.read_text(encoding="utf-8")) for path in (
        *lake.BRONZE_FUNDED.glob("account.json"),
        *(lake.BRONZE_FUNDED / "signals").glob("*.json"))]
    rows = [row for doc in docs for row in (
        doc, *doc.get("bootstrap", ()), *(doc.get("seed") or {}).get("positions", ()))]
    return {(row["market"], row["ticker"]) for row in rows if "ticker" in row}


def index_members() -> set[tuple[str, str]]:
    """The shares an index list may pick from this evening. Empty without the private database, which names them."""
    from verdict.market import members, naver
    return {("KR", code) for code in members.listed()} if naver.DB.exists() and naver.INDEX.exists() else set()


def recommended_shares() -> set[tuple[str, str]]:
    """Every share portfolio/ideas.py has recommended (its record goes on), and the ones the index rule may hold now."""
    trend = json.loads(lake.GOLD_INDEX_TREND.read_text(encoding="utf-8")) if lake.GOLD_INDEX_TREND.exists() else {"indexes": {}}
    dual = {tuple(share.split("_", 1)) for d in trend.get("dual", {}).values() for share in {*d["waiting"], *(s for p in d["parts"] for s in p["shares"])}}
    return dual | {("US", fund) for fund in {*allweather.WEIGHTS, *allweather.SMALLER.values()}} | {("KR", s["ticker"]) for i in trend["indexes"].values() for s in i["shares"]} | {(row["market"], row["ticker"]) for path in lake.GOLD_IDEAS_LOG.glob("*.json")
            for key, rows in json.loads(path.read_text(encoding="utf-8"))["lists"].items() if key in LISTS for row in rows}
