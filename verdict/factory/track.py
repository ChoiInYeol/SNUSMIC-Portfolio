"""What following the published decisions has earned, all of the money counted: the only record that is evidence for a rule
made from past results.

The parts of the money run side by side as in study.combined, by the same engine and costs as every backtest. One convention
is the backtest's too: a decision is traded in every market on the session after the close it was made on. A follower of dual
momentum can buy its American shares the night before that; portfolio/idea_record.py counts each share from there.
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import allweather, costs
from verdict.backtest.config import CASH_YIELD_DAILY
from verdict.factory import study
from verdict.factory.engine import engine
from verdict.factory.followed import Followed
from verdict.factory.live import Quotes
from verdict.factory.spec import Plan
from verdict.prices.calendars import is_trading_day, market_open
from verdict.prices.indices import load_usdkrw


def follow(one: Followed, records: list[dict], quotes: Quotes, new: bool = False) -> pd.Series:
    """What 1 has been worth each day since the evening of the first of `records` (portfolio/idea_record.py). It starts outside shares, in
    equal parts, and each part buys what is recorded for it at the next open. `new`: with money that is in nothing until that open."""
    plan, days, shape = one.plan, quotes.days, quotes.won.shape
    at, idle, zero = {share: j for j, share in enumerate(quotes.shares)}, outside(plan, days), np.zeros(shape)
    evening = [_evening(record, days, one.markets) for record in records]
    first, runs = evening[0] + 1, []
    if first == len(days):  # its first evening: no session has followed yet
        return pd.Series([1.0], index=days[-1:])
    if new:
        idle = np.where(np.arange(len(days)) == first, 0.0, idle)
    for after in plan.after:
        decides, chosen, stands = np.zeros(len(days), bool), np.full(shape, np.nan), None
        for t, record in zip(evening, records):
            part = record["parts"].get(after)
            # Every evening repeats what stands, and a plan may trade only when the shares are others.
            new = part and (sorted(part["shares"]) if plan.reweight == 2 else (part["day"], part["shares"]))
            if part and new != stands:
                stands, decides[t], chosen[t] = new, True, np.nan  # of two on one day the later counts
                for rank, share in enumerate(part["shares"]):
                    if share in at:
                        chosen[t, at[share]] = -rank
        runs.append(engine()(quotes.opened, quotes.won, chosen, zero.astype(bool), quotes.dead, zero, np.full(shape, np.nan), decides, np.ones(len(days)), idle,
                             plan.hold, plan.size, plan.hold, True, False, 0.0, 0.0, 0, 0, costs.BASE.buy, costs.BASE.sell, 0.0 if plan.parked == "cash" else costs.BASE.park, first))
    return pd.Series([1.0, *study.combined(runs, days[first:])[0]], index=days[first - 1:])


def _evening(record: dict, days: pd.DatetimeIndex, markets: tuple[str, ...]) -> int:
    """The row it is traded after: that of its close, or a later one if an open of the next had passed when it was told."""
    t, told = int(days.searchsorted(pd.Timestamp(record["as_of"]), side="right")) - 1, record.get("recorded_at")
    while told and t + 1 < len(days) and any(market_open(day, market) <= dt.datetime.fromisoformat(told) for day in [days[t + 1].date()] for market in markets if is_trading_day(day, market)):
        t += 1
    return t


def beside(line: pd.Series, others: dict[str, pd.Series], against: tuple[str, ...]) -> dict | None:
    """% since the first evening of a followed line, beside some indexes in won and with their dividends."""
    since, days = line.index[0], line.index[1:]
    if not len(days):
        return None

    def moved(level: pd.Series) -> list[float]:
        return [round(100 * (float(v) - 1), 2) for v in level[days] / level[:since].iloc[-1]]
    return {"since": f"{since:%Y-%m-%d}", "dates": [f"{d:%Y-%m-%d}" for d in days], "values": moved(line), "indexes": [{"key": name, "values": moved(others[name])} for name in against]}


def outside(plan: Plan, days: pd.DatetimeIndex) -> np.ndarray:
    """What the money outside shares returned in won: the interest on cash, or the all-weather mix on the prices the evening's batch stored."""
    def price(ticker: str) -> pd.Series:
        return pd.read_csv(lake.SILVER_PRICES / f"US_{ticker}.csv", index_col=0, parse_dates=True)["close"].dropna()
    return np.full(len(days), CASH_YIELD_DAILY) if plan.parked == "cash" else allweather.returns(days, price, load_usdkrw().dropna()).to_numpy()
