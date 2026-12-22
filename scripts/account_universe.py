"""Shares that need prices though no report names them: the paper accounts' and the US leaders.

A report's ticker can be corrected after an account bought the share it was first read as.
"""
from __future__ import annotations

import json

import lake


def recorded_shares() -> set[tuple[str, str]]:
    """(market, ticker) of every holding an account started with and every signal it took in."""
    docs = [json.loads(path.read_text(encoding="utf-8")) for path in (
        *lake.BRONZE_PAPER_EXECUTION.glob("*.json"), *lake.BRONZE_FUNDED.glob("account.json"),
        *(lake.BRONZE_FUNDED / "signals").glob("*.json"))]
    rows = [row for doc in docs for row in (
        doc, *doc.get("bootstrap", ()), *doc.get("report_events", ()), *(doc.get("seed") or {}).get("positions", ()))]
    return {(row["market"], row["ticker"]) for row in rows if "ticker" in row}


def leader_shares() -> set[tuple[str, str]]:
    """The US shares build_ideas.py chooses from, and every share it has recommended: their record goes on."""
    named = {(row["market"], row["ticker"]) for path in lake.GOLD_IDEAS_LOG.glob("*.json")
             for rows in json.loads(path.read_text(encoding="utf-8"))["lists"].values() for row in rows}
    if not lake.GOLD_MARKET_LEADERS.exists():
        return named
    return named | {("US", row["ticker"]) for row in json.loads(lake.GOLD_MARKET_LEADERS.read_text(encoding="utf-8"))["US"]}
