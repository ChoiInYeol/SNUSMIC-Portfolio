"""What a followed strategy has earned since its first published decision, all of its money counted: the only record that is
evidence for a rule made from past results. Worked out again each evening from the recorded decisions.

    rule     the shares that were decided, the all-weather funds for the rest
    basket   every share that passed the same tests, in equal parts: what choosing by RS adds
    switch   the index in place of the shares, moved on the same days: what the list and the choice add together
    index    the index with its distributions, always held

Four parts of the money run side by side as in study._parts, by the same engine and costs as every backtest.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import allweather, costs
from verdict.factory import study
from verdict.factory.engine import engine
from verdict.factory.live import Quotes
from verdict.factory.spec import Plan
from verdict.portfolio import idea_record
from verdict.prices.indices import load_kospi_total_return, load_usdkrw


def follow(plan: Plan, records: list[dict], quotes: Quotes) -> dict | None:
    """None until a session has passed since every part was first decided."""
    began = next((r["as_of"] for r in records if len(idea_record.decided([r], r["as_of"])) == len(plan.after)), None)
    days, shares, won = quotes.days, quotes.shares, quotes.won
    if began is None or (first := int(days.searchsorted(pd.Timestamp(began), side="right"))) >= len(days):
        return None
    funds = parked(days)
    index = load_kospi_total_return()
    level = index.reindex(index.index.union(days)).ffill().reindex(days).to_numpy(float)
    moves = level / np.concatenate([level[:1], level[:-1]]) - 1
    at, zero, shape = {s: j for j, s in enumerate(shares)}, np.zeros(won.shape), won.shape
    runs: dict[str, list[tuple]] = {"rule": [], "basket": [], "switch": []}
    for after in plan.after:
        known: dict[str, dict] = {}  # the evening each decision of this part was recorded
        for r in records:
            part = idea_record.decided([r], r["as_of"]).get(after)
            if part and r["as_of"] >= began and part["day"] not in {p["day"] for p in known.values()}:
                known[r["as_of"]] = part
        decides, on, wide = np.zeros(len(days), bool), np.zeros(len(days)), np.zeros(len(days))
        chosen, passed = np.full(shape, np.nan), np.full(shape, np.nan)
        for evening, part in known.items():
            t = int(days.searchsorted(pd.Timestamp(evening), side="right")) - 1
            decides[t], n = True, len(part.get("ranked", []))
            on[t:], wide[t:] = float(part["up"]), min(1.0, 1 / plan.size / n) if part["up"] and n else 0.0
            for scores, codes in ((chosen, part["shares"]), (passed, part.get("ranked", []))):
                for rank, share in enumerate(codes):
                    if share in at:
                        scores[t, at[share]] = -rank
        for name, scores, share_of, hold in (("rule", chosen, on, plan.hold), ("basket", passed, wide, len(shares))):
            runs[name].append(engine()(quotes.opened, won, scores, zero.astype(bool), quotes.dead, zero, np.full(shape, np.nan), decides, share_of, funds, hold, plan.size, hold, True, False,
                                       0.0, 0.0, 0, 0, costs.BASE.buy, costs.BASE.sell, costs.BASE.park, first))
        held = np.concatenate([[0.0], on[:-1]])  # moved at the close after the decision's next open: close enough for an index
        cost = np.abs(np.diff(held, prepend=0.0)) * (costs.BASE.buy + costs.BASE.park)
        nav = np.cumprod(1 + (held * moves + (1 - held) * funds - cost)[first:])
        runs["switch"].append((nav, held[first:], held[first:], 0.0))
    out = {name: study.combined(parts, days[first:])[0] for name, parts in runs.items()} | {"index": level[first:] / level[first - 1]}
    return {"since": began, "dates": [f"{d:%Y-%m-%d}" for d in days[first:]], **{name: [round(100 * (float(v) - 1), 2) for v in values] for name, values in out.items()}}


def parked(days: pd.DatetimeIndex) -> np.ndarray:
    """What the all-weather mix returned in won, on the prices the evening's batch stored."""
    def price(ticker: str) -> pd.Series:
        return pd.read_csv(lake.SILVER_PRICES / f"US_{ticker}.csv", index_col=0, parse_dates=True)["close"].dropna()
    return allweather.returns(days, price, load_usdkrw().dropna()).to_numpy()
