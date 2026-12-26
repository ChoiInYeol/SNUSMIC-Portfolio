"""What the purchases of a strategy have made, told as a broker tells those of a model portfolio (docs/STRATEGY.md).

    signal of an item    the close on which a part of the money first asked for it, without a break since, the next open and its price, and
                         what the money has made from there, as idea_record.py counts it. The all-weather funds count like a share
    signal of the whole  a follower who began with the oldest of what is held now and has made every trade since (factory/track.py)
    leaving              what is still held, but sold at the next open
    sold                 what was sold within a year, each from its own purchase on: the last ones, what all have brought on average, and
                         the first close (`day`) that asked for one of them

Before a strategy was published nobody was told. What it bought then is what the same rule picks on the prices known at the time: the
last decisions of its backtest (factory/history.py).
"""
from __future__ import annotations

import pandas as pd

from verdict.factory import track
from verdict.factory.followed import Followed
from verdict.factory.live import Quotes
from verdict.portfolio.idea_record import averages, in_won, instant, picks, standing, trade
from verdict.prices.indices import INDEX_FUNDS, index_fund
from verdict.prices.yahoo import market_of

TOLD = ("day", "entry_date", "price", "return_pct", "index", "index_pct")
LISTED = 20  # of what was sold


def of(one: Followed, items: list[dict], records: list[dict], names: dict[str, dict], quotes: Quotes) -> dict:
    """`items` with the signal of each, that of the whole, `leaving` and `sold`. `records`: the decisions of the backtest, then the
    published ones."""
    funds = {("US", item["ticker"]): {k: item[k] for k in ("market", "ticker", "name")} for item in items if item["rs"] is None}
    stands = [{**record, "shares": [{"market": share[:2], "ticker": share[3:], "name": names.get(share, {}).get("name", share[3:])} for share in sorted(held - {""})] + (list(funds.values()) if "" in held else [])}
              for record, held in standing(one, records)]
    bought = picks(one, stands)
    there = {(p["market"], p["ticker"]): p for p in bought if p["status"] != "sold"}
    own = [there.pop((item["market"], item["ticker"]), None) for item in items]
    leaving, year = [p for p in there.values() if p["status"] == "held"], f"{quotes.days[-1] - pd.DateOffset(years=1):%Y-%m-%d}"
    sold = sorted((p for p in bought if p["status"] == "sold" and p["exit_date"] > year and (p["market"], p["ticker"]) not in funds), key=lambda p: p["exit_date"], reverse=True)
    return {"items": [{**item, "signal": pick and {k: pick[k] for k in TOLD}} for item, pick in zip(items, own)],
            "signal": whole(one, stands, [p for p in (*own, *leaving) if p and p["entry_date"]], quotes), "leaving": leaving,
            "sold": {"day": min((p["day"] for p in sold), default=None), **averages(sold), "won": sum(p["return_pct"] > 0 for p in sold if p["index_pct"] is not None), "picks": sold[:LISTED]}}


def whole(one: Followed, records: list[dict], held: list[dict], quotes: Quotes) -> dict | None:
    """What a follower has made since the oldest of these purchases. None before the first of them, and without the prices of a share
    that was held in between."""
    if not held:
        return None
    since = [record for record in records if record["as_of"] >= min(p["day"] for p in held)]
    if missing := {share for record in since for part in record["parts"].values() for share in part["shares"]} - set(quotes.shares):
        print(f"::warning::what following {one.key} since {since[0]['as_of']} has made is not known without the prices of {', '.join(sorted(missing))}")
        return None
    beside = {index: trade(in_won(index_fund(index), market), market, instant(since[0])) for index in one.against for market in [market_of(INDEX_FUNDS[index][0])]}
    return {"day": since[0]["as_of"], "entry_date": min(p["entry_date"] for p in held), "return_pct": round(100 * (float(track.follow(one, since, quotes, new=True).iloc[-1]) - 1), 2),
            "indexes": [{"key": index, "return_pct": fund and round(100 * (fund[2] - 1), 2)} for index, fund in beside.items()]}
