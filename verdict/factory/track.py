"""What following the published decisions has earned, all of the money counted: the only record that is evidence for a rule
made from past results.

Four parts of the money run side by side as in study.combined, by the same engine and costs as every backtest.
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
from verdict.portfolio.idea_record import decided
from verdict.prices.indices import load_usdkrw


def follow(plan: Plan, records: list[dict], quotes: Quotes) -> pd.Series:
    """What 1 has been worth each day since the evening of the first of `records`. It starts in the funds, in equal parts, and
    each part buys what is recorded for it at the next open."""
    days, shape = quotes.days, quotes.won.shape
    at, funds, zero = {share: j for j, share in enumerate(quotes.shares)}, parked(days), np.zeros(shape)
    evening = [int(days.searchsorted(pd.Timestamp(r["as_of"]), side="right")) - 1 for r in records]
    first, runs = evening[0] + 1, []
    for after in plan.after:
        decides, chosen, stands = np.zeros(len(days), bool), np.full(shape, np.nan), None
        for t, record in zip(evening, records):
            part = decided([record], record["as_of"]).get(after)
            if part and (part["day"], part["shares"]) != stands:  # every evening repeats what stands
                stands, decides[t] = (part["day"], part["shares"]), True
                for rank, share in enumerate(part["shares"]):
                    if share in at:
                        chosen[t, at[share]] = -rank
        runs.append(engine()(quotes.opened, quotes.won, chosen, zero.astype(bool), quotes.dead, zero, np.full(shape, np.nan), decides, np.ones(len(days)), funds,
                             plan.hold, plan.size, plan.hold, True, False, 0.0, 0.0, 0, 0, costs.BASE.buy, costs.BASE.sell, costs.BASE.park, first))
    earned = study.combined(runs, days[first:])[0] if first < len(days) else []
    return pd.Series([1.0, *earned], index=days[first - 1:])


def beside(line: pd.Series, others: dict[str, pd.Series], records: list[dict]) -> dict | None:
    """% since the evening of the first published decision, beside the KOSPI and the S&P 500 in won and with their dividends."""
    since = next((r["as_of"] for r in records if decided([r], r["as_of"])), None)
    if since is None or not len(days := line.index[line.index > since]):
        return None

    def moved(level: pd.Series) -> list[float]:
        return [round(100 * (float(v) - 1), 2) for v in level[days] / level[:since].iloc[-1]]
    return {"since": since, "dates": [f"{d:%Y-%m-%d}" for d in days], "rule": moved(line), "kospi": moved(others["KOSPI"]), "sp500": moved(others["SP500"])}


def parked(days: pd.DatetimeIndex) -> np.ndarray:
    """What the all-weather mix returned in won, on the prices the evening's batch stored."""
    def price(ticker: str) -> pd.Series:
        return pd.read_csv(lake.SILVER_PRICES / f"US_{ticker}.csv", index_col=0, parse_dates=True)["close"].dropna()
    return allweather.returns(days, price, load_usdkrw().dropna()).to_numpy()
